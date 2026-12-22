#!/usr/bin/env python3
"""RimWorld Mod scaffolder & validator (Python 3.8+, standard library only).

Subcommands:
  new       Generate a new mod project skeleton.
  validate  Statically check a mod folder (XML, About.xml, Defs, Patches, textures ...).
  defcheck  Check Defs XML element names / enum values / Class= / own-def references against
            RimWorld's real C# types (reference assemblies from NuGet; needs the .NET 10 SDK).

Examples:
  python3 rimmod.py new --name "Better Beds" --author Zeuhl --csharp --harmony --settings
  python3 rimmod.py new --spec spec.json
  python3 rimmod.py validate ./BetterBeds
  python3 rimmod.py defcheck ./BetterBeds
  python3 rimmod.py gameref                      # ~/.cache/rimmod/gameref/ に参照用のバニラ Defs と C# ソースを用意
"""

from __future__ import annotations

import argparse
import io
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import urllib.request
import uuid
import zipfile
import zlib
from pathlib import Path
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

LATEST_RIMWORLD_VERSION = "1.7"
KNOWN_VERSIONS = ["1.0", "1.1", "1.2", "1.3", "1.4", "1.5", "1.6", "1.7"]
HARMONY_PACKAGE_ID = "brrainz.harmony"
HARMONY_WORKSHOP_ID = "2009463077"
HARMONY_NUGET_VERSION = "2.4.*"

# Same rule RimWorld's ModMetaData uses for packageId.
PACKAGE_ID_RE = re.compile(r"(?=.{1,60}$)^(?!\.)(?=.*?[.])(?!.*([.])\1+)[a-zA-Z0-9.]{1,}[a-zA-Z0-9]{1}$")
DEF_NAME_RE = re.compile(r"^[A-Za-z0-9_\-]+$")
CODE_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
VERSION_RE = re.compile(r"^\d+\.\d+$")

LANGUAGE_FOLDERS = {
    # alias -> RimWorld language folder name
    "english": "English", "en": "English",
    "japanese": "Japanese", "ja": "Japanese", "jp": "Japanese", "日本語": "Japanese",
    "chinesesimplified": "ChineseSimplified", "zh": "ChineseSimplified", "zh-cn": "ChineseSimplified",
    "chinesetraditional": "ChineseTraditional", "zh-tw": "ChineseTraditional",
    "korean": "Korean", "ko": "Korean",
    "german": "German", "de": "German",
    "french": "French", "fr": "French",
    "russian": "Russian", "ru": "Russian",
    "spanish": "Spanish", "es": "Spanish",
    "portuguesebrazilian": "PortugueseBrazilian", "pt-br": "PortugueseBrazilian",
}


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------

def to_pascal(text: str) -> str:
    words = re.findall(r"[A-Za-z0-9]+", text)
    out = "".join(w[:1].upper() + w[1:] for w in words)
    if out and out[0].isdigit():
        out = "M" + out
    return out


def x(text: str) -> str:
    """Escape text for XML element content."""
    return escape(text or "")


def cs_str(text: str) -> str:
    return (text or "").replace("\\", "\\\\").replace('"', '\\"')


def png_bytes(width: int, height: int, pixel) -> bytes:
    """Encode an RGBA PNG. pixel(x, y) -> (r, g, b, a)."""
    raw = bytearray()
    for yy in range(height):
        raw.append(0)
        for xx in range(width):
            raw.extend(pixel(xx, yy))

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(bytes(raw), 9)) + chunk(b"IEND", b"")


def placeholder_png(width: int, height: int, seed: str) -> bytes:
    h = zlib.crc32(seed.encode("utf-8"))
    base = ((h >> 16) & 0x7F) + 40, ((h >> 8) & 0x7F) + 40, (h & 0x7F) + 40
    border = max(2, min(width, height) // 32)

    def pixel(xx, yy):
        if xx < border or yy < border or xx >= width - border or yy >= height - border:
            return (230, 230, 230, 255)
        t = (xx + yy) / float(width + height)
        r, g, b = (int(c * (0.6 + 0.6 * t)) for c in base)
        stripe = ((xx // max(1, width // 16)) + (yy // max(1, height // 9))) % 2 == 0
        k = 1.0 if stripe else 0.88
        return (min(255, int(r * k)), min(255, int(g * k)), min(255, int(b * k)), 255)

    return png_bytes(width, height, pixel)


def item_png(size: int, seed: str) -> bytes:
    """Transparent icon with a filled circle (for example item textures)."""
    h = zlib.crc32(seed.encode("utf-8"))
    col = ((h >> 16) & 0x7F) + 100, ((h >> 8) & 0x7F) + 100, (h & 0x7F) + 100
    c = (size - 1) / 2.0
    rad = size * 0.38

    def pixel(xx, yy):
        d = ((xx - c) ** 2 + (yy - c) ** 2) ** 0.5
        if d <= rad - 2:
            return (*col, 255)
        if d <= rad:
            return (40, 40, 40, 255)
        return (0, 0, 0, 0)

    return png_bytes(size, size, pixel)


# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

class Config:
    def __init__(self, d: dict):
        self.name: str = (d.get("name") or "").strip()
        self.author: str = (d.get("author") or "").strip()
        self.description: str = (d.get("description") or "").strip()
        self.url: str = (d.get("url") or "").strip()
        self.code_name: str = (d.get("codeName") or "").strip() or to_pascal(self.name)
        self.prefix: str = (d.get("prefix") or "").strip() or self.code_name
        author_part = to_pascal(self.author)
        self.package_id: str = (d.get("packageId") or "").strip() or (
            f"{author_part}.{self.code_name}" if author_part and self.code_name else "")
        versions = d.get("versions") or [LATEST_RIMWORLD_VERSION]
        self.versions: list = sorted({str(v).strip() for v in versions}, key=lambda v: [int(p) for p in v.split(".")])
        self.harmony: bool = bool(d.get("harmony"))
        self.settings: bool = bool(d.get("settings"))
        self.csharp: bool = bool(d.get("csharp")) or self.harmony or self.settings
        self.examples: bool = d.get("examples", True) is not False
        langs = d.get("languages") or ["English", "Japanese"]
        self.languages: list = []
        for lang in langs:
            folder = LANGUAGE_FOLDERS.get(str(lang).strip().lower(), str(lang).strip())
            if folder and folder not in self.languages:
                self.languages.append(folder)
        if "English" not in self.languages:
            self.languages.insert(0, "English")
        self.output: str = (d.get("output") or "").strip()
        self.force: bool = bool(d.get("force"))
        self.mod_class = self.code_name + ("Main" if self.code_name.endswith("Mod") else "Mod")

    @property
    def latest(self) -> str:
        return self.versions[-1]

    def errors(self) -> list:
        errs = []
        if not self.name:
            errs.append("--name は必須です。")
        if not self.author:
            errs.append("--author は必須です。")
        if not self.code_name or not CODE_NAME_RE.match(self.code_name):
            errs.append(f"codeName '{self.code_name}' が不正です。英数字の名前を --code-name で指定してください（例: BetterBeds）。")
        if not CODE_NAME_RE.match(self.prefix or ""):
            errs.append(f"prefix '{self.prefix}' が不正です（英数字と _ のみ）。")
        if not PACKAGE_ID_RE.match(self.package_id or ""):
            errs.append(f"packageId '{self.package_id}' が不正です。'Author.ModName' 形式（英数字とドットのみ、60文字以内）で --package-id を指定してください。")
        if self.package_id.lower().startswith("ludeon."):
            errs.append("packageId に 'Ludeon.' は使えません。")
        for v in self.versions:
            if not VERSION_RE.match(v):
                errs.append(f"バージョン '{v}' が不正です（例: 1.6, 1.7）。")
        return errs


# ---------------------------------------------------------------------------
# Templates
# ---------------------------------------------------------------------------

XML_HEADER = '<?xml version="1.0" encoding="utf-8"?>\n'


def tpl_about(c: Config) -> str:
    lines = [XML_HEADER + "<ModMetaData>",
             f"  <name>{x(c.name)}</name>",
             f"  <author>{x(c.author)}</author>",
             f"  <packageId>{x(c.package_id)}</packageId>"]
    if c.url:
        lines.append(f"  <url>{x(c.url)}</url>")
    lines.append("  <supportedVersions>")
    lines += [f"    <li>{v}</li>" for v in c.versions]
    lines.append("  </supportedVersions>")
    if c.harmony:
        lines += [
            "  <modDependencies>",
            "    <li>",
            f"      <packageId>{HARMONY_PACKAGE_ID}</packageId>",
            "      <displayName>Harmony</displayName>",
            f"      <steamWorkshopUrl>steam://url/CommunityFilePage/{HARMONY_WORKSHOP_ID}</steamWorkshopUrl>",
            "      <downloadUrl>https://github.com/pardeike/HarmonyRimWorld/releases/latest</downloadUrl>",
            "    </li>",
            "  </modDependencies>",
            "  <loadAfter>",
            f"    <li>{HARMONY_PACKAGE_ID}</li>",
            "  </loadAfter>",
        ]
    desc = c.description or f"{c.name} - RimWorld mod."
    lines += [f"  <description>{x(desc)}</description>", "</ModMetaData>", ""]
    return "\n".join(lines)


def tpl_load_folders(c: Config) -> str:
    lines = [XML_HEADER + "<loadFolders>"]
    for v in c.versions:
        lines += [f"  <v{v}>", "    <li>/</li>", "    <li>Common</li>", f"    <li>{v}</li>", f"  </v{v}>"]
    lines += ["</loadFolders>", ""]
    return "\n".join(lines)


def tpl_example_defs(c: Config) -> str:
    p = c.prefix
    return XML_HEADER + f"""<Defs>

  <!-- サンプル: 素材アイテム。不要なら削除してください。 -->
  <ThingDef ParentName="ResourceBase">
    <defName>{p}_ExampleResource</defName>
    <label>example resource</label>
    <description>An example resource added by {x(c.name)}.</description>
    <graphicData>
      <texPath>{p}/Things/ExampleResource</texPath>
      <graphicClass>Graphic_Single</graphicClass>
    </graphicData>
    <stackLimit>75</stackLimit>
    <statBases>
      <MaxHitPoints>100</MaxHitPoints>
      <MarketValue>2</MarketValue>
      <Mass>0.5</Mass>
    </statBases>
    <thingCategories>
      <li>ResourcesRaw</li>
    </thingCategories>
  </ThingDef>

</Defs>
"""


def tpl_example_patch(c: Config) -> str:
    return XML_HEADER + f"""<Patch>

  <!--
    PatchOperation の例（コメントを外して使います）。
    既存 Def を XPath で書き換えます。defName は実在するものに置き換えてください。

  <Operation Class="PatchOperationReplace">
    <xpath>Defs/ThingDef[defName="Steel"]/stackLimit</xpath>
    <value>
      <stackLimit>150</stackLimit>
    </value>
  </Operation>

  <Operation Class="PatchOperationFindMod">
    <mods>
      <li>Some Other Mod Name</li>
    </mods>
    <match Class="PatchOperationAdd">
      <xpath>Defs/ThingDef[defName="{c.prefix}_ExampleResource"]</xpath>
      <value>
        <tradeability>All</tradeability>
      </value>
    </match>
  </Operation>
  -->

</Patch>
"""


def tpl_keyed(c: Config, lang: str) -> str:
    p = c.prefix
    ja = lang == "Japanese"
    entries = {
        f"{p}_ModLoaded": "{0} を読み込みました。" if ja else "{0} loaded.",
    }
    if c.settings:
        entries.update({
            f"{p}_Settings_EnableFeature": "機能を有効にする" if ja else "Enable feature",
            f"{p}_Settings_EnableFeatureDesc": "この Mod の主要機能を有効/無効にします。" if ja else "Enables or disables the main feature of this mod.",
            f"{p}_Settings_Multiplier": "倍率: {0}" if ja else "Multiplier: {0}",
            f"{p}_Settings_Reset": "初期値に戻す" if ja else "Reset to defaults",
        })
    body = "\n".join(f"  <{k}>{x(v)}</{k}>" for k, v in entries.items())
    return XML_HEADER + f"<LanguageData>\n\n{body}\n\n</LanguageData>\n"


def tpl_definjected_ja(c: Config) -> str:
    p = c.prefix
    return XML_HEADER + f"""<LanguageData>

  <{p}_ExampleResource.label>サンプル素材</{p}_ExampleResource.label>
  <{p}_ExampleResource.description>{x(c.name)} が追加するサンプル素材です。</{p}_ExampleResource.description>

</LanguageData>
"""


def tpl_csproj(c: Config) -> str:
    harmony_ref = (f'    <PackageReference Include="Lib.Harmony" Version="{HARMONY_NUGET_VERSION}" ExcludeAssets="runtime" />\n'
                   if c.harmony else "")
    return f"""<Project Sdk="Microsoft.NET.Sdk">

  <PropertyGroup>
    <!-- ビルド対象の RimWorld バージョン。旧版向け: dotnet build -p:RimWorldVersion=1.6 -->
    <RimWorldVersion Condition="'$(RimWorldVersion)' == ''">{c.latest}</RimWorldVersion>

    <!--
      RimWorld 1.7 以降は .NET 10 上で動作する（net10.0）。
      1.1 - 1.6 は Unity/Mono（net472）、1.0 は net35。
    -->
    <TargetFramework Condition="'$(RimWorldVersion)' == '1.0'">net35</TargetFramework>
    <TargetFramework Condition="'$(TargetFramework)' == '' And $([System.Version]::Parse('$(RimWorldVersion)').CompareTo($([System.Version]::Parse('1.7')))) &lt; 0">net472</TargetFramework>
    <TargetFramework Condition="'$(TargetFramework)' == ''">net10.0</TargetFramework>

    <LangVersion>latest</LangVersion>
    <RootNamespace>{c.code_name}</RootNamespace>
    <AssemblyName>{c.code_name}</AssemblyName>
    <Nullable>disable</Nullable>
    <ImplicitUsings>disable</ImplicitUsings>

    <!-- DLL は Mod 直下の <バージョン>/Assemblies に出力する -->
    <OutputPath>..\\..\\$(RimWorldVersion)\\Assemblies\\</OutputPath>
    <AppendTargetFrameworkToOutputPath>false</AppendTargetFrameworkToOutputPath>
    <AppendRuntimeIdentifierToOutputPath>false</AppendRuntimeIdentifierToOutputPath>
    <GenerateDependencyFile>false</GenerateDependencyFile>
    <GenerateRuntimeConfigurationFiles>false</GenerateRuntimeConfigurationFiles>
    <CopyLocalLockFileAssemblies>false</CopyLocalLockFileAssemblies>
    <DebugType>none</DebugType>
    <Optimize>true</Optimize>
  </PropertyGroup>

  <ItemGroup>
    <!-- RimWorld の参照アセンブリ（ゲーム本体のインストール不要）。https://github.com/krafs/RimRef -->
    <PackageReference Include="Krafs.Rimworld.Ref" Version="$(RimWorldVersion).*" />
{harmony_ref}  </ItemGroup>

</Project>
"""


def tpl_sln(c: Config) -> str:
    g = "{" + str(uuid.uuid5(uuid.NAMESPACE_URL, c.package_id)).upper() + "}"
    return f"""Microsoft Visual Studio Solution File, Format Version 12.00
# Visual Studio Version 17
VisualStudioVersion = 17.0.31903.59
MinimumVisualStudioVersion = 10.0.40219.1
Project("{{9A19103F-16F7-4668-BE54-9A1E7A4F7556}}") = "{c.code_name}", "{c.code_name}\\{c.code_name}.csproj", "{g}"
EndProject
Global
\tGlobalSection(SolutionConfigurationPlatforms) = preSolution
\t\tDebug|Any CPU = Debug|Any CPU
\t\tRelease|Any CPU = Release|Any CPU
\tEndGlobalSection
\tGlobalSection(ProjectConfigurationPlatforms) = postSolution
\t\t{g}.Debug|Any CPU.ActiveCfg = Debug|Any CPU
\t\t{g}.Debug|Any CPU.Build.0 = Debug|Any CPU
\t\t{g}.Release|Any CPU.ActiveCfg = Release|Any CPU
\t\t{g}.Release|Any CPU.Build.0 = Release|Any CPU
\tEndGlobalSection
EndGlobal
"""


def tpl_mod_class(c: Config) -> str:
    usings = ["using UnityEngine;", "using Verse;"]
    if c.harmony:
        usings.insert(0, "using HarmonyLib;")
    ctor = []
    if c.settings:
        ctor.append(f"            Settings = GetSettings<{c.code_name}Settings>();")
    if c.harmony:
        ctor.append("            new Harmony(HarmonyId).PatchAll();")
    ctor.append(f'            Log.Message($"[{cs_str(c.name)}] loaded.");')
    members = [f'        public const string HarmonyId = "{c.package_id.lower()}";'] if c.harmony else []
    if c.settings:
        members.append(f"        public static {c.code_name}Settings Settings;")
    settings_methods = ""
    if c.settings:
        settings_methods = f"""

        public override void DoSettingsWindowContents(Rect inRect)
        {{
            Settings.DoWindowContents(inRect);
        }}

        public override string SettingsCategory() => "{cs_str(c.name)}";"""
    return "\n".join(usings) + f"""

namespace {c.code_name}
{{
    /// <summary>Mod のエントリポイント。ゲーム起動時（Def 読み込み前）に生成されます。</summary>
    public class {c.mod_class} : Mod
    {{
{chr(10).join(members)}{chr(10) if members else ""}
        public {c.mod_class}(ModContentPack content) : base(content)
        {{
{chr(10).join(ctor)}
        }}{settings_methods}
    }}

    /// <summary>全 Def の読み込み完了後に一度だけ実行されます。Def を参照する初期化はここで。</summary>
    [StaticConstructorOnStartup]
    public static class {c.code_name}Startup
    {{
        static {c.code_name}Startup()
        {{
            // 例: DefDatabase<ThingDef>.AllDefs を走査して値を書き換える等
        }}
    }}
}}
"""


def tpl_settings(c: Config) -> str:
    p = c.prefix
    return f"""using UnityEngine;
using Verse;

namespace {c.code_name}
{{
    /// <summary>Mod 設定。値は ExposeData でセーブされます（ゲームのセーブとは別の設定ファイル）。</summary>
    public class {c.code_name}Settings : ModSettings
    {{
        public bool enableFeature = true;
        public float multiplier = 1f;

        public override void ExposeData()
        {{
            base.ExposeData();
            Scribe_Values.Look(ref enableFeature, "enableFeature", true);
            Scribe_Values.Look(ref multiplier, "multiplier", 1f);
        }}

        public void DoWindowContents(Rect inRect)
        {{
            var listing = new Listing_Standard();
            listing.Begin(inRect);
            listing.CheckboxLabeled("{p}_Settings_EnableFeature".Translate(), ref enableFeature,
                "{p}_Settings_EnableFeatureDesc".Translate());
            listing.Gap();
            listing.Label("{p}_Settings_Multiplier".Translate(multiplier.ToString("0.00")));
            multiplier = listing.Slider(multiplier, 0.1f, 5f);
            listing.Gap();
            if (listing.ButtonText("{p}_Settings_Reset".Translate()))
            {{
                enableFeature = true;
                multiplier = 1f;
            }}
            listing.End();
        }}
    }}
}}
"""


def tpl_harmony_patch(c: Config) -> str:
    return f"""using HarmonyLib;
using Verse;

namespace {c.code_name}.HarmonyPatches
{{
    /// <summary>
    /// Harmony パッチの例: ゲーム（マップ）初期化完了後にログを出します。
    /// [HarmonyPatch(typeof(対象クラス), nameof(対象クラス.メソッド))] で対象を指定し、
    /// Prefix / Postfix / Transpiler を static メソッドとして定義します。
    /// パッチは {c.mod_class} のコンストラクタで PatchAll() により自動適用されます。
    /// </summary>
    [HarmonyPatch(typeof(Game), nameof(Game.FinalizeInit))]
    public static class Game_FinalizeInit_Patch
    {{
        public static void Postfix()
        {{
            Log.Message("[{cs_str(c.name)}] Game.FinalizeInit postfix called.");
        }}
    }}
}}
"""


def tpl_defof(c: Config) -> str:
    p = c.prefix
    return f"""using RimWorld;
using Verse;

namespace {c.code_name}
{{
    /// <summary>XML で定義した Def を C# から型安全に参照するためのクラス。フィールド名 = defName。</summary>
    [DefOf]
    public static class {c.code_name}DefOf
    {{
        public static ThingDef {p}_ExampleResource;

        static {c.code_name}DefOf()
        {{
            DefOfHelper.EnsureInitializedInCtor(typeof({c.code_name}DefOf));
        }}
    }}
}}
"""


GITIGNORE = """# Build output
Source/**/bin/
Source/**/obj/
*.pdb
*.user
*.suo
.vs/
.idea/
.vscode/

# Harmony is provided by the Harmony mod - never ship it
0Harmony.dll

# OS
.DS_Store
Thumbs.db
"""


def tpl_readme(c: Config) -> str:
    tree = [f"{c.code_name}/",
            "├── About/            About.xml, Preview.png, ModIcon.png",
            "├── LoadFolders.xml   バージョンごとの読み込みフォルダ",
            "├── Common/           全バージョン共通 (Defs, Patches, Languages, Textures, Sounds)"]
    tree += [f"├── {v}/               {v} 専用 (Assemblies, Defs, Patches)" for v in c.versions]
    if c.csharp:
        tree.append("└── Source/           C# ソース (ゲーム配布物には不要)")
    features = [f"- 対応バージョン: {', '.join(c.versions)}", f"- packageId: `{c.package_id}`", f"- Def プレフィックス: `{c.prefix}_`"]
    if c.csharp:
        features.append("- C# アセンブリ: あり" + ("（Harmony 使用）" if c.harmony else "") + ("（Mod 設定あり）" if c.settings else ""))
    build = ""
    if c.csharp:
        build = f"""
## ビルド

.NET SDK があれば、ゲーム本体なしでビルドできます（参照は NuGet の `Krafs.Rimworld.Ref`）。\nRimWorld 1.7 以降は `net10.0` 向けなので **.NET 10 SDK** が必要です（1.6 以前は `net472`）。

```bash
dotnet build Source/{c.code_name}.sln -c Release
```

DLL は `{c.latest}/Assemblies/{c.code_name}.dll` に出力されます。旧バージョン向けは:

```bash
dotnet build Source/{c.code_name}.sln -c Release -p:RimWorldVersion=1.6
```
"""
        if c.harmony:
            build += "\n`0Harmony.dll` は同梱しないでください（Harmony Mod への依存で提供されます）。\n"
    return f"""# {c.name}

{c.description or "RimWorld Mod."}

{chr(10).join(features)}

## 構成

```
{chr(10).join(tree)}
```
{build}
## インストール（テスト）

このフォルダを RimWorld の `Mods/` にコピー（またはシンボリックリンク）し、ゲーム内で有効化します。
"""


def tpl_claude_md(c: Config) -> str:
    cs = ""
    if c.csharp:
        cs = f"""
## C#
- ソース: `Source/{c.code_name}/`、名前空間 `{c.code_name}`。エントリポイントは `{c.mod_class}`。
- ビルド: `dotnet build Source/{c.code_name}.sln -c Release` → `{c.latest}/Assemblies/` に DLL 出力。
- Def を C# から参照するときは `[DefOf]` クラスにフィールドを追加（フィールド名 = defName）。
"""
        if c.harmony:
            cs += "- Harmony パッチは `Source/" + c.code_name + "/HarmonyPatches/` に 1 対象 1 クラスで追加。Postfix を優先し、元処理を潰す Prefix は避ける。\n"
    return f"""# {c.name} — AI 作業ガイド

RimWorld Mod `{c.package_id}`（対応: {', '.join(c.versions)}）。

## 規約
- Def の defName と翻訳キーには必ずプレフィックス `{c.prefix}_` を付ける（他 Mod との衝突回避）。
- 全バージョン共通の XML は `Common/`、バージョン固有は `<バージョン>/` に置く（`LoadFolders.xml` 参照）。
- テクスチャは `Common/Textures/{c.prefix}/...`。`texPath` は Textures/ からの相対パスで拡張子なし。
- プレイヤーに見える文字列は `Languages/<言語>/Keyed`（C# 用）か `DefInjected`（Def の label/description 用）に置く。
- 既存 Def の変更は Def を上書きせず `Patches/` の PatchOperation で行う。
- バニラの Defs や RimWorld の C# を確かめるときは `~/.cache/rimmod/gameref/<version>/Data/*/Defs` と `.../src` を grep する。無ければ `python3 <skill>/scripts/rimmod.py gameref` で用意する（ゲームのファイルなので、Mod フォルダやリポジトリにコピーしない）。
{cs}
## 検証
変更後は rimworld-mod-scaffold スキルの検証を実行する:
`python3 <skill>/scripts/rimmod.py validate .`
Defs を変更したら、XML の要素名・enum 値・Class・自作 Def への参照も実際の C# 型と照合する（.NET 10 SDK が必要。C# があれば先にビルド）:
`python3 <skill>/scripts/rimmod.py defcheck .`
"""


# ---------------------------------------------------------------------------
# Generator
# ---------------------------------------------------------------------------

def build_files(c: Config) -> dict:
    """Return {relative_path: str|bytes}."""
    f: dict = {}
    f["About/About.xml"] = tpl_about(c)
    f["About/Preview.png"] = placeholder_png(640, 360, c.package_id)
    f["About/ModIcon.png"] = placeholder_png(64, 64, c.package_id + "icon")
    f["LoadFolders.xml"] = tpl_load_folders(c)
    f[".gitignore"] = GITIGNORE
    f["README.md"] = tpl_readme(c)
    f["CLAUDE.md"] = tpl_claude_md(c)

    f[f"Common/Patches/{c.prefix}_Patches.xml"] = tpl_example_patch(c)
    f["Common/Sounds/.gitkeep"] = ""
    for lang in c.languages:
        f[f"Common/Languages/{lang}/Keyed/{c.prefix}_Keys.xml"] = tpl_keyed(c, lang)
    if c.examples:
        f[f"Common/Defs/{c.prefix}_ThingDefs.xml"] = tpl_example_defs(c)
        f[f"Common/Textures/{c.prefix}/Things/ExampleResource.png"] = item_png(64, c.prefix)
        if "Japanese" in c.languages:
            f[f"Common/Languages/Japanese/DefInjected/ThingDef/{c.prefix}_ThingDefs.xml"] = tpl_definjected_ja(c)
    else:
        f["Common/Defs/.gitkeep"] = ""
        f["Common/Textures/.gitkeep"] = ""

    for v in c.versions:
        f[f"{v}/Defs/.gitkeep"] = ""
        f[f"{v}/Patches/.gitkeep"] = ""
        if c.csharp:
            f[f"{v}/Assemblies/.gitkeep"] = ""

    if c.csharp:
        src = f"Source/{c.code_name}"
        f[f"Source/{c.code_name}.sln"] = tpl_sln(c)
        f[f"{src}/{c.code_name}.csproj"] = tpl_csproj(c)
        f[f"{src}/{c.mod_class}.cs"] = tpl_mod_class(c)
        if c.settings:
            f[f"{src}/{c.code_name}Settings.cs"] = tpl_settings(c)
        if c.harmony:
            f[f"{src}/HarmonyPatches/Game_FinalizeInit_Patch.cs"] = tpl_harmony_patch(c)
        if c.examples:
            f[f"{src}/{c.code_name}DefOf.cs"] = tpl_defof(c)
    return f


def cmd_new(args) -> int:
    spec: dict = {}
    if args.spec:
        spec = json.loads(Path(args.spec).read_text(encoding="utf-8"))
    cli = {
        "name": args.name, "author": args.author, "description": args.description, "url": args.url,
        "packageId": args.package_id, "codeName": args.code_name, "prefix": args.prefix,
        "versions": args.versions, "languages": args.languages, "output": args.output,
    }
    for k, v in cli.items():
        if v:
            spec[k] = v
    for flag in ("csharp", "harmony", "settings", "force"):
        if getattr(args, flag):
            spec[flag] = True
    if args.no_examples:
        spec["examples"] = False

    c = Config(spec)
    errs = c.errors()
    if errs:
        for e in errs:
            print(f"ERROR: {e}", file=sys.stderr)
        return 2

    out = Path(c.output or c.code_name).resolve()
    if out.exists() and any(out.iterdir()) and not c.force:
        print(f"ERROR: 出力先 {out} は空ではありません。--force で上書きできます。", file=sys.stderr)
        return 2

    files = build_files(c)
    for rel, content in sorted(files.items()):
        p = out / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            p.write_bytes(content)
        else:
            p.write_text(content, encoding="utf-8", newline="\n")

    summary = {
        "output": str(out), "name": c.name, "packageId": c.package_id, "codeName": c.code_name,
        "prefix": c.prefix, "versions": c.versions, "languages": c.languages,
        "csharp": c.csharp, "harmony": c.harmony, "settings": c.settings, "examples": c.examples,
        "files": sorted(files.keys()),
    }
    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    else:
        print(f"生成しました: {out}  ({len(files)} files)")
        for rel in sorted(files):
            print(f"  {rel}")
        if c.csharp:
            print(f"\n次: dotnet build \"{out / 'Source' / (c.code_name + '.sln')}\" -c Release")
        print(f"検証: python3 {Path(__file__).name} validate \"{out}\"")
    return 0


# ---------------------------------------------------------------------------
# Validator
# ---------------------------------------------------------------------------

class Report:
    def __init__(self):
        self.errors: list = []
        self.warnings: list = []

    def err(self, msg):
        self.errors.append(msg)

    def warn(self, msg):
        self.warnings.append(msg)


def parse_xml(path: Path, rep: Report, root: Path):
    try:
        return ET.parse(path).getroot()
    except ET.ParseError as e:
        rep.err(f"{path.relative_to(root)}: XML 構文エラー: {e}")
        return None


def content_dirs(root: Path, rep: Report) -> list:
    """Folders RimWorld would load, per LoadFolders.xml (union over all versions)."""
    lf = root / "LoadFolders.xml"
    dirs = []
    if lf.exists():
        el = parse_xml(lf, rep, root)
        if el is not None:
            for ver in el:
                for li in ver.findall("li"):
                    d = (li.text or "").strip().strip("/")
                    dp = root / d if d else root
                    if not dp.is_dir():
                        rep.err(f"LoadFolders.xml: <{ver.tag}> のフォルダ '{li.text}' が存在しません。")
                    elif dp not in dirs:
                        dirs.append(dp)
    else:
        dirs.append(root)
        for child in root.iterdir():
            if child.is_dir() and (VERSION_RE.match(child.name) or child.name == "Common"):
                dirs.append(child)
    return dirs


def texture_exists(tex_roots: list, tex_path: str, graphic_class: str) -> bool:
    for t in tex_roots:
        base = t / tex_path
        if graphic_class in ("Graphic_Multi", "Graphic_Appearances") or graphic_class.endswith("Multi"):
            if (base.parent / (base.name + "_south.png")).exists() or (base.parent / (base.name + "_north.png")).exists():
                return True
        if graphic_class in ("Graphic_Random", "Graphic_StackCount", "Graphic_Flicker", "Graphic_Indexed") and base.is_dir():
            if any(base.glob("*.png")):
                return True
        if base.with_suffix(".png").exists() or (base.parent / (base.name + ".png")).exists():
            return True
        if base.is_dir() and any(base.glob("*.png")):
            return True
    return False


def cmd_validate(args) -> int:
    root = Path(args.path).resolve()
    rep = Report()
    if not root.is_dir():
        print(f"ERROR: {root} はフォルダではありません。", file=sys.stderr)
        return 2

    # --- About.xml
    about_p = root / "About" / "About.xml"
    supported: list = []
    deps: list = []
    if not about_p.exists():
        rep.err("About/About.xml がありません。")
    else:
        about = parse_xml(about_p, rep, root)
        if about is not None:
            if about.tag != "ModMetaData":
                rep.err(f"About.xml のルート要素が <{about.tag}> です（<ModMetaData> が必要）。")
            for field in ("name", "packageId", "description"):
                if not (about.findtext(field) or "").strip():
                    rep.err(f"About.xml: <{field}> がありません。")
            if not (about.findtext("author") or "").strip() and about.find("authors") is None:
                rep.err("About.xml: <author> または <authors> がありません。")
            pid = (about.findtext("packageId") or "").strip()
            if pid and not PACKAGE_ID_RE.match(pid):
                rep.err(f"About.xml: packageId '{pid}' は RimWorld の形式（英数字とドット、'Author.ModName'、60文字以内）に合いません。")
            sv = about.find("supportedVersions")
            supported = [(li.text or "").strip() for li in sv.findall("li")] if sv is not None else []
            if not supported:
                rep.err("About.xml: <supportedVersions> が空です。")
            for v in supported:
                if not VERSION_RE.match(v):
                    rep.err(f"About.xml: supportedVersions の '{v}' が不正です。")
                elif v not in KNOWN_VERSIONS:
                    rep.warn(f"About.xml: supportedVersions の '{v}' は既知のバージョンではありません。")
            md = about.find("modDependencies")
            if md is not None:
                for li in md.findall("li"):
                    dpid = (li.findtext("packageId") or "").strip()
                    if not dpid:
                        rep.err("About.xml: modDependencies の <li> に packageId がありません。")
                    else:
                        deps.append(dpid.lower())
                    if not (li.findtext("displayName") or "").strip():
                        rep.warn(f"About.xml: 依存 '{dpid}' に displayName がありません。")
    if not (root / "About" / "Preview.png").exists():
        rep.warn("About/Preview.png がありません（Mod 一覧と Steam で表示されます）。")
    if (root / "About" / "PublishedFileId.txt").exists():
        txt = (root / "About" / "PublishedFileId.txt").read_text(encoding="utf-8", errors="replace").strip()
        if not txt.isdigit():
            rep.err("About/PublishedFileId.txt は数字のみである必要があります。")

    # --- LoadFolders
    dirs = content_dirs(root, rep)
    lf = root / "LoadFolders.xml"
    if lf.exists() and supported:
        try:
            tags = {c.tag[1:] for c in ET.parse(lf).getroot() if c.tag.startswith("v")}
        except ET.ParseError:
            tags = set()
        for v in supported:
            if v not in tags:
                rep.warn(f"LoadFolders.xml に v{v} がありません（そのバージョンでは既定のフォルダ規則で読み込まれます）。")

    # --- XML files
    def_names: dict = {}
    keyed: dict = {}
    tex_roots = [d / "Textures" for d in dirs if (d / "Textures").is_dir()]
    texture_refs = []
    for d in dirs:
        for kind in ("Defs", "Patches", "Languages"):
            base = d / kind
            if not base.is_dir():
                continue
            for xf in sorted(base.rglob("*.xml")):
                el = parse_xml(xf, rep, root)
                if el is None:
                    continue
                rel = xf.relative_to(root)
                if kind == "Defs":
                    if el.tag != "Defs":
                        rep.err(f"{rel}: ルート要素は <Defs> である必要があります（<{el.tag}>）。")
                        continue
                    for de in el:
                        if not isinstance(de.tag, str):
                            continue
                        abstract = de.get("Abstract", "").lower() == "true"
                        dn = (de.findtext("defName") or "").strip()
                        if not dn:
                            if not abstract:
                                rep.err(f"{rel}: <{de.tag}> に defName がありません（抽象定義なら Abstract=\"True\"）。")
                            continue
                        if not DEF_NAME_RE.match(dn):
                            rep.err(f"{rel}: defName '{dn}' に使えない文字があります（英数字, _, - のみ）。")
                        key = (de.tag, dn)
                        if key in def_names and def_names[key][1] == d:
                            rep.err(f"{rel}: {de.tag} '{dn}' が重複しています（{def_names[key][2]} にも定義）。")
                        def_names.setdefault(key, (None, d, rel))
                        # ThoughtDef は stages の各 li に label を持つのが普通なので、それがあれば良しとする
                        stage_labels = de.tag == "ThoughtDef" and de.find("stages/li/label") is not None
                        if not abstract and not stage_labels and de.find("label") is None and de.tag in (
                                "ThingDef", "RecipeDef", "ResearchProjectDef", "HediffDef", "ThoughtDef", "JobDef"):
                            rep.warn(f"{rel}: {de.tag} '{dn}' に label がありません。")
                        for gd in de.iter("graphicData"):
                            tp = (gd.findtext("texPath") or "").strip()
                            gc = (gd.findtext("graphicClass") or "Graphic_Single").strip()
                            if tp:
                                texture_refs.append((rel, dn, tp, gc))
                        for tag in ("uiIconPath",):
                            for ui in de.iter(tag):
                                if (ui.text or "").strip():
                                    texture_refs.append((rel, dn, ui.text.strip(), "Graphic_Single"))
                elif kind == "Patches":
                    if el.tag != "Patch":
                        rep.err(f"{rel}: ルート要素は <Patch> である必要があります（<{el.tag}>）。")
                        continue
                    for op in el:
                        if not isinstance(op.tag, str):
                            continue
                        if op.tag != "Operation":
                            rep.err(f"{rel}: <Patch> の子は <Operation> である必要があります（<{op.tag}>）。")
                        elif not op.get("Class"):
                            rep.err(f"{rel}: <Operation> に Class 属性がありません。")
                        else:
                            for sub in op.iter("Operation"):
                                cls = sub.get("Class", "")
                                needs_xpath = cls in ("PatchOperationAdd", "PatchOperationInsert", "PatchOperationRemove",
                                                      "PatchOperationReplace", "PatchOperationAttributeAdd",
                                                      "PatchOperationAttributeSet", "PatchOperationAttributeRemove",
                                                      "PatchOperationAddModExtension", "PatchOperationSetName")
                                if needs_xpath and sub.find("xpath") is None:
                                    rep.err(f"{rel}: {cls} に <xpath> がありません。")
                else:  # Languages
                    parts = rel.parts
                    if el.tag != "LanguageData":
                        rep.err(f"{rel}: ルート要素は <LanguageData> である必要があります（<{el.tag}>）。")
                        continue
                    if "Keyed" in parts:
                        lang = parts[parts.index("Languages") + 1]
                        for k in el:
                            if not isinstance(k.tag, str):
                                continue
                            kk = (lang, k.tag)
                            if kk in keyed and keyed[kk][0] == d:
                                rep.err(f"{rel}: 翻訳キー '{k.tag}' が重複しています（{keyed[kk][1]} にも定義）。")
                            keyed.setdefault(kk, (d, rel))

    for rel, dn, tp, gc in texture_refs:
        if not texture_exists(tex_roots, tp, gc):
            rep.warn(f"{rel}: '{dn}' のテクスチャ '{tp}' ({gc}) が Mod 内に見つかりません（バニラのテクスチャなら問題なし）。")

    # Keyed: compare languages against English
    langs = {lang for lang, _ in keyed}
    if "English" in langs:
        en_keys = {k for lang, k in keyed if lang == "English"}
        for lang in sorted(langs - {"English"}):
            lk = {k for l2, k in keyed if l2 == lang}
            for missing in sorted(en_keys - lk):
                rep.warn(f"Languages/{lang}/Keyed: キー '{missing}' の翻訳がありません。")

    # --- C#
    src = root / "Source"
    if src.is_dir():
        cs_files = list(src.rglob("*.cs"))
        uses_harmony = any("HarmonyLib" in p.read_text(encoding="utf-8", errors="replace") for p in cs_files)
        if uses_harmony and HARMONY_PACKAGE_ID not in deps:
            rep.err(f"C# で HarmonyLib を使っていますが About.xml の modDependencies に {HARMONY_PACKAGE_ID} がありません。")
        for p in root.rglob("0Harmony.dll"):
            rep.err(f"{p.relative_to(root)}: 0Harmony.dll を同梱しないでください（Harmony Mod が提供します）。")
        csprojs = list(src.rglob("*.csproj"))
        if not csprojs:
            rep.warn("Source/ に .csproj がありません。")
        has_dll = any(any((d / "Assemblies").glob("*.dll")) for d in dirs if (d / "Assemblies").is_dir())
        if cs_files and not has_dll:
            rep.warn("Assemblies/ に DLL がありません。配布前に dotnet build を実行してください。")

    # --- Output
    result = {"path": str(root), "errors": rep.errors, "warnings": rep.warnings,
              "ok": not rep.errors and (not args.strict or not rep.warnings)}
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        for e in rep.errors:
            print(f"ERROR   {e}")
        for w in rep.warnings:
            print(f"WARNING {w}")
        print(f"\n{len(rep.errors)} error(s), {len(rep.warnings)} warning(s)  —  {'OK' if result['ok'] else 'NG'}")
    return 0 if result["ok"] else 1


# ---------------------------------------------------------------------------
# Def checker (Python wrapper around tools/defcheck, a .NET tool)
# ---------------------------------------------------------------------------

NUGET_FLAT = "https://api.nuget.org/v3-flatcontainer/krafs.rimworld.ref"
SKILL_DIR = Path(__file__).resolve().parent.parent
DEFCHECK_DIR = SKILL_DIR / "tools" / "defcheck"


def rimmod_cache() -> Path:
    if os.environ.get("RIMMOD_CACHE"):
        return Path(os.environ["RIMMOD_CACHE"])
    base = os.environ.get("XDG_CACHE_HOME") or str(Path.home() / ".cache")
    return Path(base) / "rimmod"


def version_key(v: str) -> list:
    return [int(p) if p.isdigit() else 0 for p in re.split(r"[.\-]", v)]


def pick_ref_version(available: list, rw_version: str):
    """Latest stable Krafs.Rimworld.Ref version for a RimWorld version like '1.7'."""
    stable = [v for v in available if "-" not in v and v.startswith(rw_version + ".")]
    return max(stable, key=version_key) if stable else None


def fetch_ref_assemblies(rw_version: str, log) -> tuple:
    """Download (once) and extract the reference assemblies. Returns (ref_version, ref_dir)."""
    cache = rimmod_cache() / "refs"
    ref_version = None
    try:
        with urllib.request.urlopen(f"{NUGET_FLAT}/index.json", timeout=60) as r:
            ref_version = pick_ref_version(json.load(r)["versions"], rw_version)
    except Exception as e:  # offline: fall back to the newest cached copy
        cached = [p.name for p in cache.glob(f"{rw_version}.*") if p.is_dir()] if cache.is_dir() else []
        ref_version = pick_ref_version(cached, rw_version)
        if not ref_version:
            raise RuntimeError(f"NuGet に接続できず、キャッシュもありません: {e}")
    if not ref_version:
        raise RuntimeError(f"Krafs.Rimworld.Ref に RimWorld {rw_version} 用の安定版がありません。")
    dest = cache / ref_version
    if not (dest / "ref").is_dir():
        log(f"参照アセンブリを取得中: Krafs.Rimworld.Ref {ref_version} ...")
        url = f"{NUGET_FLAT}/{ref_version}/krafs.rimworld.ref.{ref_version}.nupkg"
        with urllib.request.urlopen(url, timeout=300) as r:
            data = r.read()
        tmp = cache / (ref_version + ".tmp")
        shutil.rmtree(tmp, ignore_errors=True)
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            for name in z.namelist():
                if name.startswith("ref/") and not name.endswith("/"):
                    z.extract(name, tmp)
        shutil.rmtree(dest, ignore_errors=True)
        tmp.rename(dest)
    tfms = [p for p in (dest / "ref").iterdir() if p.is_dir()]
    if len(tfms) != 1:
        raise RuntimeError(f"{dest / 'ref'} にターゲットフレームワークのフォルダが 1 つではありません。")
    return ref_version, tfms[0]


def load_folders_for(root: Path, version: str) -> list:
    """Content folders RimWorld loads for this version (relative paths, '/' = root)."""
    lf = root / "LoadFolders.xml"
    if lf.exists():
        try:
            el = ET.parse(lf).getroot().find(f"v{version}")
        except ET.ParseError:
            el = None
        if el is not None:
            out = []
            for li in el.findall("li"):
                d = (li.text or "").strip().strip("/") or "/"
                if d not in out:
                    out.append(d)
            return out
    out = ["/"]
    for d in ("Common", version):
        if (root / d).is_dir():
            out.append(d)
    return out


def ensure_defcheck_built(log) -> Path:
    if not shutil.which("dotnet"):
        raise RuntimeError("dotnet が見つかりません。.NET 10 SDK をインストールしてください。")
    artifacts = rimmod_cache() / "defcheck-artifacts"
    dll = artifacts / "bin" / "defcheck" / "release" / "defcheck.dll"
    sources = [DEFCHECK_DIR / "Program.cs", DEFCHECK_DIR / "defcheck.csproj"]
    if dll.exists() and all(s.stat().st_mtime <= dll.stat().st_mtime for s in sources):
        return dll
    log("defcheck をビルド中 ...")
    env = dict(os.environ, DOTNET_NOLOGO="1", DOTNET_CLI_TELEMETRY_OPTOUT="1")
    r = subprocess.run(["dotnet", "build", str(DEFCHECK_DIR / "defcheck.csproj"), "-c", "Release",
                        "--artifacts-path", str(artifacts), "-v", "q", "-nologo"],
                       capture_output=True, text=True, env=env)
    if r.returncode != 0 or not dll.exists():
        raise RuntimeError("defcheck のビルドに失敗しました:\n" + (r.stdout + r.stderr)[-3000:])
    return dll


def cmd_defcheck(args) -> int:
    root = Path(args.path).resolve()
    log = (lambda m: print(m, file=sys.stderr)) if args.json else print
    if not root.is_dir():
        print(f"ERROR: {root} はフォルダではありません。", file=sys.stderr)
        return 2
    versions = args.versions
    if not versions:
        try:
            sv = ET.parse(root / "About" / "About.xml").getroot().find("supportedVersions")
            versions = [(li.text or "").strip() for li in sv.findall("li")] if sv is not None else []
        except (OSError, ET.ParseError):
            versions = []
    versions = [v for v in versions if VERSION_RE.match(v)]
    if not versions:
        print("ERROR: 対象バージョンが分かりません。--versions で指定してください。", file=sys.stderr)
        return 2
    try:
        dll = ensure_defcheck_built(log)
    except RuntimeError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 2

    results, ok = [], True
    for v in sorted(set(versions), key=version_key, reverse=True):
        try:
            ref_version, ref_dir = fetch_ref_assemblies(v, log)
        except Exception as e:
            print(f"ERROR: RimWorld {v}: {e}", file=sys.stderr)
            return 2
        folders = load_folders_for(root, v)
        asms = []
        for f in folders:
            adir = root if f == "/" else root / f
            asms += sorted(p for p in (adir / "Assemblies").glob("*.dll") if p.name != "0Harmony.dll")
        cmd = ["dotnet", str(dll), "--refs", str(ref_dir), "--mod", str(root), "--json"]
        for f in folders:
            cmd += ["--folder", f]
        for a in asms:
            cmd += ["--asm", str(a)]
        vanilla = Path(args.gameref or gameref_dir()).resolve() / v / "Data"
        if vanilla.is_dir():
            cmd += ["--vanilla", str(vanilla)]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode not in (0, 1):
            print(f"ERROR: defcheck が失敗しました (RimWorld {v}):\n{r.stderr.strip()}", file=sys.stderr)
            return 2
        data = json.loads(r.stdout)
        notes = [] if vanilla.is_dir() else [
            "バニラ Defs なし: ParentName とバニラの defName は未照合（ゲームがあれば先に gameref を実行）。"]
        if (root / "Source").is_dir() and not asms:
            notes.append("Assemblies/ に DLL がありません。Mod 独自の C# 型は「not found」と報告されます。先に dotnet build してください。")
        results.append({"version": v, "refVersion": ref_version, "folders": folders,
                        "vanilla": str(vanilla) if vanilla.is_dir() else None,
                         "files": data.get("files", 0), "defs": data.get("defs", 0),
                         "problems": data.get("problems", []), "notes": notes})
        ok = ok and not data.get("problems")

    if args.json:
        print(json.dumps({"path": str(root), "ok": ok, "results": results}, ensure_ascii=False, indent=2))
    else:
        for res in results:
            print(f"== RimWorld {res['version']} (Krafs.Rimworld.Ref {res['refVersion']}, "
                  f"folders: {', '.join(res['folders'])}) — {res['defs']} def(s)")
            for n in res["notes"]:
                print(f"NOTE    {n}")
            for p in res["problems"]:
                print(f"ERROR   {p['file']}:{p['line']}  {p['message']}")
        total = sum(len(r_["problems"]) for r_ in results)
        print(f"\n{total} problem(s)  —  {'OK' if ok else 'NG'}")
    return 0 if ok else 1


# ---------------------------------------------------------------------------
# Game reference (vanilla Defs + decompiled Assembly-CSharp for the agent to grep)
# ---------------------------------------------------------------------------

# shortcut: default Steam paths only; other Steam libraries / GOG need --game-dir or RIMWORLD_DIR.
STEAM_GAME_DIRS = [
    r"C:\Program Files (x86)\Steam\steamapps\common\RimWorld",
    r"C:\Program Files\Steam\steamapps\common\RimWorld",
    "~/.steam/steam/steamapps/common/RimWorld",
    "~/.local/share/Steam/steamapps/common/RimWorld",
    "~/Library/Application Support/Steam/steamapps/common/RimWorld",
]


def gameref_dir() -> Path:
    # Outside any mod folder, so game files are never copied into Mods/ or uploaded with a mod.
    return rimmod_cache() / "gameref"


def find_game_dir(explicit):
    """RimWorld install folder (the one holding Data/Core/Defs), or None."""
    cands = [explicit] if explicit else [os.environ.get("RIMWORLD_DIR")] + STEAM_GAME_DIRS
    for c in cands:
        if not c:
            continue
        base = Path(c).expanduser()
        for d in (base, base / "RimWorldMac.app"):
            if (d / "Data" / "Core" / "Defs").is_dir():
                return d
    return None


def game_version(game: Path) -> str:
    for f in (game / "Version.txt", game.parent / "Version.txt"):
        if f.exists():
            m = re.match(r"\s*(\d+\.\d+)", f.read_text(encoding="utf-8", errors="replace"))
            if m:
                return m.group(1)
    return "unknown"


def decompile(dll: Path, out: Path, log) -> None:
    """Decompile one assembly to a folder of .cs files (one per type) with ilspycmd."""
    if not shutil.which("dotnet"):
        raise RuntimeError("dotnet が見つかりません。.NET SDK をインストールしてください。")
    tools = rimmod_cache() / "tools"
    exe = tools / ("ilspycmd.exe" if os.name == "nt" else "ilspycmd")
    env = dict(os.environ, DOTNET_NOLOGO="1", DOTNET_CLI_TELEMETRY_OPTOUT="1", DOTNET_ROLL_FORWARD="Major")
    if not exe.exists():
        log("ilspycmd をインストール中 ...")
        r = subprocess.run(["dotnet", "tool", "install", "ilspycmd", "--tool-path", str(tools)],
                           capture_output=True, text=True, env=env)
        if r.returncode != 0:
            raise RuntimeError("ilspycmd のインストールに失敗しました:\n" + (r.stdout + r.stderr)[-2000:])
    log(f"{dll.name} を逆コンパイル中 ...")
    shutil.rmtree(out, ignore_errors=True)
    r = subprocess.run([str(exe), "-p", "-o", str(out), "-r", str(dll.parent), str(dll)],
                       capture_output=True, text=True, env=env)
    if r.returncode != 0 or not any(out.rglob("*.cs")):
        raise RuntimeError("逆コンパイルに失敗しました:\n" + (r.stdout + r.stderr)[-2000:])


def cmd_gameref(args) -> int:
    log = print
    out = Path(args.out or gameref_dir()).resolve()
    marker = out / ".gitignore"
    # Only an empty folder or one made by gameref (its .gitignore is "*"): never a mod or repo folder.
    if out.exists() and any(out.iterdir()) and not (
            marker.is_file() and marker.read_text(encoding="utf-8", errors="replace") == "*\n"):
        print(f"ERROR: {out} は空ではありません。gameref 専用のフォルダを指定してください（既存の Mod やリポジトリは不可）。",
              file=sys.stderr)
        return 2
    game = find_game_dir(args.game_dir)
    if args.game_dir and not game:
        print(f"ERROR: {args.game_dir} に RimWorld（Data/Core/Defs）が見つかりません。", file=sys.stderr)
        return 2
    out.mkdir(parents=True, exist_ok=True)
    # Game files must never be committed or redistributed: ignore the whole folder.
    marker.write_text("*\n", encoding="utf-8")
    try:
        if game:
            ver = game_version(game)
            dest = out / ver
            dlls = sorted(game.rglob("Assembly-CSharp.dll"))
            if not dlls:
                raise RuntimeError(f"{game} に Assembly-CSharp.dll が見つかりません。")
            shutil.rmtree(dest / "Data", ignore_errors=True)
            for pack in sorted(p for p in (game / "Data").iterdir() if p.is_dir()):
                for sub in ("Defs", "Patches"):
                    if (pack / sub).is_dir():
                        shutil.copytree(pack / sub, dest / "Data" / pack.name / sub)
            log(f"バニラ Defs をコピーしました: {dest / 'Data'}")
            decompile(dlls[0], dest / "src", log)
            (dest / "SOURCE.txt").write_text(
                f"game install {game} (RimWorld {ver}); src = full decompiled source of {dlls[0].name}\n",
                encoding="utf-8")
            targets = [dest]
        else:
            log("RimWorld のインストール先が見つからないため、NuGet の参照アセンブリ（シグネチャのみ）を使います。"
                "バニラ Defs も使うには --game-dir を指定してください。")
            targets = []
            for v in args.versions or [LATEST_RIMWORLD_VERSION]:
                ref_version, ref_dir = fetch_ref_assemblies(v, log)
                dest = out / v
                decompile(ref_dir / "Assembly-CSharp.dll", dest / "src", log)
                (dest / "SOURCE.txt").write_text(
                    f"Krafs.Rimworld.Ref {ref_version}; src = signatures only (method bodies are empty), "
                    "no vanilla Defs\n", encoding="utf-8")
                targets.append(dest)
    except RuntimeError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 2
    for t in targets:
        n = sum(1 for _ in (t / "src").rglob("*.cs"))
        log(f"準備完了: {t}  (C# {n} files{', Data/<Core|DLC>/Defs' if (t / 'Data').is_dir() else ''})")
    return 0


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="rimmod", description="RimWorld Mod scaffolder / validator")
    sub = ap.add_subparsers(dest="cmd", required=True)

    n = sub.add_parser("new", help="新しい Mod プロジェクトを生成")
    n.add_argument("--spec", help="JSON 仕様ファイル（CLI 引数が優先）")
    n.add_argument("--name", help="Mod の表示名（例: \"Better Beds\"）")
    n.add_argument("--author", help="作者名")
    n.add_argument("--description", help="説明文")
    n.add_argument("--url", help="Mod のURL（GitHub 等）")
    n.add_argument("--package-id", help="packageId（既定: Author.CodeName）")
    n.add_argument("--code-name", help="C# 名前空間/フォルダ名（既定: name を PascalCase 化）")
    n.add_argument("--prefix", help="defName/翻訳キーのプレフィックス（既定: codeName）")
    n.add_argument("--versions", nargs="+", help=f"対応 RimWorld バージョン（既定: {LATEST_RIMWORLD_VERSION}）")
    n.add_argument("--languages", nargs="+", help="翻訳フォルダ（既定: English Japanese）")
    n.add_argument("--csharp", action="store_true", help="C# アセンブリのプロジェクトを含める")
    n.add_argument("--harmony", action="store_true", help="Harmony パッチ（--csharp を含意）")
    n.add_argument("--settings", action="store_true", help="Mod 設定画面（--csharp を含意）")
    n.add_argument("--no-examples", action="store_true", help="サンプル Def/テクスチャを生成しない")
    n.add_argument("-o", "--output", help="出力先フォルダ（既定: ./<codeName>）")
    n.add_argument("--force", action="store_true", help="空でない出力先に上書き")
    n.add_argument("--json", action="store_true", help="結果を JSON で出力")
    n.set_defaults(func=cmd_new)

    v = sub.add_parser("validate", help="Mod フォルダを静的検証")
    v.add_argument("path", help="Mod のルートフォルダ")
    v.add_argument("--strict", action="store_true", help="警告もエラー扱い")
    v.add_argument("--json", action="store_true", help="結果を JSON で出力")
    v.set_defaults(func=cmd_validate)

    dc = sub.add_parser("defcheck", help="Defs XML を RimWorld の実際の C# 型と照合（.NET 10 SDK が必要）")
    dc.add_argument("path", help="Mod のルートフォルダ")
    dc.add_argument("--versions", nargs="+", help="照合する RimWorld バージョン（既定: About.xml の supportedVersions）")
    dc.add_argument("--gameref", help="gameref の出力先（既定: ~/.cache/rimmod/gameref）。<version>/Data があればバニラ Defs とも照合")
    dc.add_argument("--json", action="store_true", help="結果を JSON で出力")
    dc.set_defaults(func=cmd_defcheck)

    g = sub.add_parser("gameref", help="エージェントが参照できるバニラ Defs と逆コンパイル済み C# を用意")
    g.add_argument("--game-dir", help="RimWorld のインストール先（既定: 環境変数 RIMWORLD_DIR か Steam の既定パス）")
    g.add_argument("--versions", nargs="+", help=f"ゲームが無いとき参照アセンブリを使うバージョン（既定: {LATEST_RIMWORLD_VERSION}）")
    g.add_argument("-o", "--out", help="出力先（既定: ~/.cache/rimmod/gameref）。既存のフォルダは指定できない")
    g.set_defaults(func=cmd_gameref)

    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
