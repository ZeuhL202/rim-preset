# Herbal Tea — AI 作業ガイド

RimWorld Mod `ZeuhL.HerbalTea`（対応: 1.6, 1.7）。

## 規約
- Def の defName と翻訳キーには必ずプレフィックス `HerbalTea_` を付ける（他 Mod との衝突回避）。
- 全バージョン共通の XML は `Common/`、バージョン固有は `<バージョン>/` に置く（`LoadFolders.xml` 参照）。
- テクスチャは `Common/Textures/HerbalTea/...`。`texPath` は Textures/ からの相対パスで拡張子なし。
- プレイヤーに見える文字列は `Languages/<言語>/Keyed`（C# 用）か `DefInjected`（Def の label/description 用）に置く。
- 日本語訳は rimworld-mod-scaffold スキルの `references/japanese-translation.md` に従う（句読点は半角 `,` `.`、説明文は「です・ます」、心情は常体）。
- 既存 Def の変更は Def を上書きせず `Patches/` の PatchOperation で行う。
- バニラの Defs や RimWorld の C# を確かめるときは `~/.cache/rimmod/gameref/<version>/Data/*/Defs` と `.../src` を grep する。無ければ `python3 <skill>/scripts/rimmod.py gameref` で用意する（ゲームのファイルなので、Mod フォルダやリポジトリにコピーしない）。

## C#
- ソース: `Source/HerbalTea/`、名前空間 `HerbalTea`。エントリポイントは `HerbalTeaMod`。
- ビルド: `dotnet build Source/HerbalTea.sln -c Release` → `1.7/Assemblies/` に DLL 出力。
- Def を C# から参照するときは `[DefOf]` クラスにフィールドを追加（フィールド名 = defName）。

## 検証
変更後は rimworld-mod-scaffold スキルの検証を実行する:
`python3 <skill>/scripts/rimmod.py validate .`
Defs を変更したら、XML の要素名・enum 値・Class・自作 Def への参照も実際の C# 型と照合する（.NET 10 SDK が必要。C# があれば先にビルド）:
`python3 <skill>/scripts/rimmod.py defcheck .`
