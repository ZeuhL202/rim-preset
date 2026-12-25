# rimworld-mod-scaffold

RimWorld の Mod プロジェクトのひな形を **AI（Claude Code）が自動生成する**ためのスキルとジェネレーターです。
[RimWorld Wiki の Modding Tutorials](https://rimworldwiki.com/wiki/Modding_Tutorials) の構成（About.xml / LoadFolders / Defs / Patches / Languages / C# + Harmony）に沿ったプロジェクトを作り、
要望に合わせて中身を作り込み、静的検証とビルド確認まで行います。

## 使い方（Claude Code）

このリポジトリを開いた Claude Code に、作りたい Mod を伝えるだけです。

```
RimWorld 1.6 と 1.7 対応で、作者 Zeuhl の「Better Beds」という Mod を作って。
ベッドの快適度を上げる設定画面付きで。
```

`/rimworld-mod-scaffold` で明示的に呼び出すこともできます。Claude は次の流れで作業します。

1. 依頼から Mod 名・作者・packageId・対応バージョン・C#/Harmony/設定画面の要否を決める
2. `rimmod.py new` で決定的にひな形を生成
3. `references/modding-reference.md` を参照して Def・パッチ・C#・翻訳を作り込む
4. `rimmod.py validate` で検証、C# があれば `dotnet build` でビルド確認
5. `rimmod.py defcheck` で Defs の XML を RimWorld の実際の C# 型と照合
6. 結果と残作業（テクスチャ差し替えなど）を報告

### 他のプロジェクトでも使う

スキルのフォルダをユーザーのスキルディレクトリにコピーすると、どこでも使えます。

```bash
cp -r .claude/skills/rimworld-mod-scaffold ~/.claude/skills/
```

## ジェネレーターを直接使う

Python 3.8 以降（標準ライブラリのみ）で動きます。

```bash
python3 .claude/skills/rimworld-mod-scaffold/scripts/rimmod.py new \
  --name "Better Beds" --author Zeuhl --versions 1.6 1.7 --harmony --settings -o ./BetterBeds
```

```bash
python3 .claude/skills/rimworld-mod-scaffold/scripts/rimmod.py new --spec .claude/skills/rimworld-mod-scaffold/assets/example-spec.json
```

```bash
python3 .claude/skills/rimworld-mod-scaffold/scripts/rimmod.py validate ./BetterBeds
```

| オプション | 説明 |
|---|---|
| `--name` / `--author` | 表示名・作者（必須） |
| `--package-id` | 既定 `Author.CodeName`（英数字とドットのみ、60 文字以内） |
| `--code-name` | フォルダ名・C# 名前空間（日本語名のときは必須） |
| `--prefix` | defName・翻訳キーの接頭辞（既定 codeName） |
| `--versions` | 対応バージョン（既定 `1.7`） |
| `--languages` | 翻訳フォルダ（既定 `English Japanese`） |
| `--csharp` / `--harmony` / `--settings` | C# プロジェクト / Harmony パッチ / Mod 設定画面 |
| `--no-examples` | サンプル Def・テクスチャを生成しない |
| `--json` | 結果を JSON で出力（AI 向け） |

### ゲームの参照環境（バニラ Defs と C# ソース）

```bash
python3 .claude/skills/rimworld-mod-scaffold/scripts/rimmod.py gameref --game-dir "C:/Program Files (x86)/Steam/steamapps/common/RimWorld"
```

エージェントが grep できるように、`~/.cache/rimmod/gameref/<version>/` へ次を用意します。Mod フォルダの外に置くので、Mod と一緒にコピーされたり Workshop に上がったりしません（`-o` で別の場所も指定できますが、空のフォルダに限ります）。

| 中身 | ゲームがある場合 | ゲームが無い場合（クラウド等） |
|---|---|---|
| `Data/<Core, DLC>/Defs` | バニラの Defs をコピー | なし |
| `src/` | `Assembly-CSharp.dll` を逆コンパイルした全ソース | NuGet の参照アセンブリから逆コンパイル（シグネチャのみ） |

`--game-dir` を省略すると、環境変数 `RIMWORLD_DIR` と Steam の既定パスを探します。逆コンパイルには ilspycmd（初回に自動インストール）と .NET SDK を使います。
ゲームのファイルを含むため、コミットや再配布はしないでください。

### Def チェッカー

```bash
python3 .claude/skills/rimworld-mod-scaffold/scripts/rimmod.py defcheck ./BetterBeds
```

Defs の XML を、RimWorld の参照アセンブリ（NuGet の Krafs.Rimworld.Ref、初回に自動ダウンロードして `~/.cache/rimmod` に保存）の実際の C# 型と照合します。
About.xml の対応バージョンごとに、そのバージョンで読み込まれるフォルダだけを検査します。

- 存在しないフィールド名（`<restFalFactor>` のような打ち間違い）
- enum の不正な値（`<drugCategory>Sociall</drugCategory>` など）
- `Class="..."` の型が存在しない／代入できない（Mod 自身の DLL の型も解決）
- Mod 自身の Def への参照の打ち間違い（`HerbalTea_Relaxd` など）
- リストの子が `<li>` でない

`gameref` でゲームからバニラ Defs を用意してあれば、`ParentName` とバニラ/DLC の defName への参照（`<MarketValu>` のような StatDef 名の打ち間違いなど）も照合します（別の場所なら `--gameref` で指定）。

.NET 10 SDK が必要です。ゲームが無い環境ではバニラ Defs との照合は行われません。

## 生成されるもの

```
BetterBeds/
├── About/                     About.xml, Preview.png(仮), ModIcon.png(仮)
├── LoadFolders.xml            バージョン別の読み込みフォルダ
├── Common/                    全バージョン共通
│   ├── Defs/                  サンプル ThingDef
│   ├── Patches/               PatchOperation の例
│   ├── Languages/English|Japanese/Keyed, DefInjected
│   ├── Textures/<prefix>/     サンプルテクスチャ
│   └── Sounds/
├── 1.6/ 1.7/                  バージョン専用 (Assemblies, Defs, Patches)
├── Source/                    C# (.sln, .csproj, Mod クラス, 設定, Harmony パッチ, DefOf)
├── CLAUDE.md                  生成した Mod で AI が作業するための規約
└── README.md
```

完成例として、このスキルで生成して作り込んだ [`examples/HerbalTea`](examples/HerbalTea)（ハーブティーを追加する Mod）があります。
CI の成果物 `HerbalTea` から、ビルド済みの Mod をダウンロードできます。

## C# ビルドについて

参照アセンブリは NuGet の [Krafs.Rimworld.Ref](https://github.com/krafs/RimRef) を使うため、ゲーム本体なしでビルドできます。
**RimWorld 1.7 は .NET 10 上で動作する**ため、1.7 向けは `net10.0`（.NET 10 SDK が必要）、1.1〜1.6 向けは `net472` でビルドします。
`.csproj` は `RimWorldVersion` プロパティから自動で切り替えます。

```bash
dotnet build BetterBeds/Source/BetterBeds.sln -c Release                         # 最新 (1.7)
```

```bash
dotnet build BetterBeds/Source/BetterBeds.sln -c Release -p:RimWorldVersion=1.6  # 1.6 向け
```

## 開発

```bash
python3 -m unittest discover tests
```

CI（GitHub Actions）では単体テストに加え、ひな形を生成して検証し、1.7 / 1.6 向けに実際にビルドします。
