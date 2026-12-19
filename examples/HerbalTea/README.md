# Herbal Tea

`rimworld-mod-scaffold` スキルで生成し、中身を作り込んだサンプル Mod です。

焚き火やコンロで「ハーブティー」を淹れられるようになります。飲むと約半日リラックス状態になり、気分が少し上がって疲れにくくなります。

- 対応バージョン: 1.6, 1.7
- packageId: `ZeuhL.HerbalTea`
- 依存 Mod: なし（Harmony 不要）

## 内容

| 種類 | defName | 内容 |
|---|---|---|
| 研究 | `HerbalTea_TeaBrewing` | お茶の淹れ方（新石器、300） |
| アイテム | `HerbalTea_Tea` | ハーブティー。ベリー 4 個から、焚き火・コンロで調理スキルを使って作る。社交ドラッグ扱い（ビールと同じ枠、中毒性なし）で、娯楽として飲まれる |
| Hediff | `HerbalTea_Relaxed` | リラックス。休息の減少が 85% になる。約半日で消える |
| Thought | `HerbalTea_RelaxedMood` | リラックス中は気分 +4 |

Mod 設定で気分ボーナス（+1〜+10）と疲れやすさ（50%〜100%）を変えられます。翻訳は英語と日本語です。

## 構成

```
HerbalTea/
├── About/                 About.xml, Preview.png, ModIcon.png
├── LoadFolders.xml
├── Common/
│   ├── Defs/              ThingDef, HediffDef, ThoughtDef, ResearchProjectDef
│   ├── Languages/         English/Keyed, Japanese/Keyed, Japanese/DefInjected
│   └── Textures/HerbalTea/Things/HerbalTea.png
├── 1.6/Assemblies/        ビルド出力 (net472)
├── 1.7/Assemblies/        ビルド出力 (net10.0)
└── Source/HerbalTea/      Mod クラス, 設定, DefOf
```

## ビルド

```bash
dotnet build Source/HerbalTea.sln -c Release
```

```bash
dotnet build Source/HerbalTea.sln -c Release -p:RimWorldVersion=1.6
```

1.7 向けには .NET 10 SDK が必要です。ビルド済みの Mod は、リポジトリの GitHub Actions の成果物 `HerbalTea` からもダウンロードできます。

## インストール

ビルド後、このフォルダ（`Source/` は不要）を RimWorld の `Mods/` にコピーし、ゲーム内で有効化します。
