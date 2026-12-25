---
name: rimworld-mod-scaffold
description: RimWorld の Mod プロジェクトのひな形（About.xml, LoadFolders.xml, Defs, Patches, Languages, Textures, C#/Harmony プロジェクト）を生成し、要望に合わせて中身を作り込み、静的検証とビルドまで行う。ユーザーが「RimWorld の Mod を作りたい」「Mod のひな形/テンプレート」「新しい Mod プロジェクト」「アイテム/建物/武器を追加する Mod」等を求めたとき、既存 RimWorld Mod フォルダの検証を求めたとき、または Mod に日本語訳を追加・修正するときに使う。
---

# RimWorld Mod スキャフォルダー

RimWorld Mod の新規プロジェクトを、決定的なジェネレーター（`scripts/rimmod.py`、Python 標準ライブラリのみ）で生成し、
その上でユーザーの要望（追加したいアイテム・機能）に合わせて Def や C# を書き足す。

- ジェネレーター: `scripts/rimmod.py`（このファイルと同じフォルダ基準のパス）
- モッディング知識: `references/modding-reference.md`（Def/パッチ/C#/Harmony/翻訳の正しい書き方）。**中身を書き足す前に必ず該当節を読む。**
- 日本語訳の規則: `references/japanese-translation.md`（文体、句読点、文章量、フレーバーの頻度）。**日本語訳を書く前に必ず読む。**
- 仕様ファイルの例: `assets/example-spec.json`
- Def チェッカー: `tools/defcheck/`（.NET ツール。`rimmod.py defcheck` から自動でビルド・実行される）
- 完成例: リポジトリの `examples/HerbalTea/`（このスキルで生成して作り込んだ Mod）

## 手順

### 1. 要件を決める
ユーザーの依頼から次を決める。明示が無いものは既定値を使い、**作者名と Mod 名だけ**は不明なら確認する。

| 項目 | 既定値 | 備考 |
|---|---|---|
| name | （必須） | 表示名。英語推奨（日本語名なら `codeName` を英字で決める） |
| author | （必須） | |
| codeName | name を PascalCase 化 | フォルダ名・C# 名前空間 |
| packageId | `Author.CodeName` | 英数字とドットのみ・60 文字以内・ドット必須 |
| prefix | codeName | defName と翻訳キーの接頭辞 |
| versions | `1.7` | 例: `1.6 1.7`。最新が C# の既定ビルド対象 |
| languages | English Japanese | English は常に含まれる |
| csharp / harmony / settings | false | 下の判断基準を参照 |
| examples | true | サンプル素材アイテム + テクスチャ + 翻訳 |

**C# が必要かの判断:**
- XML だけで済む: 新しいアイテム・建物・武器・レシピ・研究・Hediff・特性・ムードの追加、既存 Def の数値変更（PatchOperation）。→ C# なし
- C# が必要: 新しい挙動（Comp, JobDriver, Incident 等のクラス）、Mod 設定画面（`--settings`）。
- Harmony が必要: バニラのメソッドの挙動そのものを変える場合のみ（`--harmony`、About.xml に Harmony 依存が自動追加される）。

### 2. 生成する
```bash
python3 <skill>/scripts/rimmod.py new \
  --name "Better Beds" --author "Zeuhl" \
  --description "ベッドの快適度と睡眠効率を調整します。" \
  --versions 1.6 1.7 --csharp --harmony --settings \
  -o ./BetterBeds --json
```
または JSON 仕様（`assets/example-spec.json` と同じキー）を書いて `--spec spec.json`。
`--json` で生成結果（ファイル一覧・確定した packageId 等）が機械可読で返る。出力先が空でないとエラー（`--force` で上書き）。
サンプルが不要なら `--no-examples`。

### 3. 要望に合わせて作り込む
**まずゲームの参照環境を用意する**（一度だけ。既に `~/.cache/rimmod/gameref/` があれば不要）:
```bash
python3 <skill>/scripts/rimmod.py gameref                         # RimWorld を自動検出（環境変数 RIMWORLD_DIR / Steam 既定パス）
python3 <skill>/scripts/rimmod.py gameref --game-dir "D:/Games/RimWorld"
```
`~/.cache/rimmod/gameref/<version>/`（環境変数 `RIMMOD_CACHE` があれば `$RIMMOD_CACHE/gameref/`）に次ができる。Mod フォルダの外に置くのは、Mod と一緒に `Mods/` へコピーされたり Workshop に上がったりしないため。**ゲームのファイルなので、Mod フォルダやリポジトリにコピーしない**:
- `Data/<Core|DLC名>/Defs/` … バニラの Defs（ゲームがある場合のみ）。`ParentName`・defName・フィールドの実例はここを grep して確かめる。
- `src/` … `Assembly-CSharp.dll` を逆コンパイルした C#（1 型 1 ファイル、名前空間ごとのフォルダ）。API やシグネチャはここを grep して確かめる。
- `SOURCE.txt` … 出どころ。ゲームが無い環境では NuGet の参照アセンブリから作るため、`src/` は**シグネチャのみ（メソッド本体なし）**で、バニラ Defs は無い。

`references/modding-reference.md` を読み、生成物の**規約を守って**追加・置換する:
- defName・翻訳キー・テクスチャのサブフォルダには必ず `<prefix>_` / `<prefix>/` を付ける。
- 全バージョン共通は `Common/`、特定バージョン専用は `<version>/`。
- 既存 Def の変更は上書きせず `Common/Patches/` の PatchOperation で。
- プレイヤーに見える文字列: Def の label/description は英語で書き、日本語は `Languages/Japanese/DefInjected/<DefType>/` に。C# の文字列は `Keyed` + `.Translate()`。
- 新しいテクスチャが必要なら、仮画像を置くかユーザーに用意を依頼する（パスを明示）。サンプル用 `ExampleResource` が不要になったら Def・テクスチャ・DefOf・翻訳をまとめて削除する。
- 親 Def（`ParentName`）やバニラの defName は、`~/.cache/rimmod/gameref/<version>/Data/*/Defs` を grep して実在を確かめてから使う。バニラ Defs が無い環境では、リファレンスの一覧から選び、ユーザーにゲームでの確認を依頼する。

### 4. 検証する（必須）
```bash
python3 <skill>/scripts/rimmod.py validate ./BetterBeds        # --json で機械可読, --strict で警告もNG
```
XML 構文、About.xml 必須項目と packageId 形式、LoadFolders、defName の重複/文字種、Patch の構造、翻訳キーの重複/欠落、テクスチャの存在、Harmony 依存漏れ、0Harmony.dll の同梱を検出する。**エラー 0 になるまで直す。**

C# を含む場合、`dotnet` があればビルドも確認する（RimWorld 1.7 は `net10.0` で .NET 10 SDK が必要、1.6 以前は `net472`）:
```bash
dotnet build ./BetterBeds/Source/BetterBeds.sln -c Release
dotnet build ./BetterBeds/Source/BetterBeds.sln -c Release -p:RimWorldVersion=1.6   # 旧バージョンも対応する場合
```

続けて、Defs の中身を **RimWorld の実際の C# 型と照合**する（`dotnet` が必要。C# がある場合は上のビルドの後に実行）:
```bash
python3 <skill>/scripts/rimmod.py defcheck ./BetterBeds        # --versions 1.7 で絞り込み, --json で機械可読
```
About.xml の対応バージョンごとに、NuGet から参照アセンブリ（Krafs.Rimworld.Ref）を取得し（`~/.cache/rimmod` にキャッシュ）、そのバージョンで読み込まれるフォルダの Defs を検査する:
- XML 要素名が実在するフィールドか（例: `restFalFactor` → エラー）
- enum の値（`foodType`, `drugCategory`, `techLevel` など）
- `Class="..."` の型が存在し、代入可能か（Mod 自身の DLL の型も解決する）
- Mod 自身の Def への参照の打ち間違い（例: `HerbalTea_Relaxd`）
- リストの子が `<li>` か
- `gameref` の出力（`<version>/Data`）があれば、`ParentName` とバニラ/DLC の defName への参照（StatDef 名、カテゴリ、作業台など）も照合する。`MayRequire` 付きの参照と、実行時に生成される Def（`Make_` レシピなど）は対象外

**問題 0 になるまで直す。** バニラ Defs が無い環境（クラウド等）では `ParentName` とバニラの defName は検査されない（結果に NOTE が出る）。その場合、不確かなものはユーザーにゲームでの確認を依頼する。依存 Mod の Def を参照するときは `MayRequire` を付ける（付けないと「not found」と報告される）。
`dotnet` が無い場合、Linux（クラウド環境を含む）なら `apt-get install -y dotnet-sdk-10.0`（root でなければ `sudo`）で入れてから続ける。入れられない環境では、ビルドと Def 照合が未実施であることを報告する。

### 5. 報告する
生成先、packageId、対応バージョン、追加した Def/クラス、検証・ビルド・Def 照合の結果、ユーザーがやること（テクスチャ差し替え、Preview.png 差し替え、`Mods/` へのコピーとゲーム内テスト）を日本語で簡潔に伝える。

## 既存 Mod に日本語訳を追加するとき
`references/japanese-translation.md` を読み、原文（Defs と `Languages/English`）と対訳にして `Languages/Japanese/` に書く。最後に同文書の §9 を確認し、`validate` を実行する。

## 既存 Mod の検証だけを頼まれたとき
`validate`（と、`dotnet` があれば `defcheck`）を実行し、エラー/警告を日本語で説明して修正案を出す（修正はユーザーの了承後）。
