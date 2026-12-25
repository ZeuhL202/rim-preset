# rim-preset

RimWorld Mod のひな形を生成する Claude Code スキル `rimworld-mod-scaffold` のリポジトリ。

- スキル本体: `.claude/skills/rimworld-mod-scaffold/`（`SKILL.md`, `scripts/rimmod.py`, `references/modding-reference.md`）
- ユーザーが RimWorld Mod の作成を依頼したら、このスキルを使う。
- ユーザー向けの文章は日本語で書く。
- Mod の日本語訳（テンプレートと `examples/` を含む）は `references/japanese-translation.md` の規則に従う。

## 開発ルール
- `rimmod.py` は Python 標準ライブラリのみで書く（AI がどの環境でもそのまま実行できるように）。
- テンプレートを変えたら `python3 -m unittest discover tests` を通し、C# テンプレートを変えたら生成物を `dotnet build` で 1.7（net10.0）と 1.6（net472）の両方確認する。
- RimWorld の最新バージョンは `rimmod.py` の `LATEST_RIMWORLD_VERSION` / `KNOWN_VERSIONS` で管理する。新バージョンが出たら Krafs.Rimworld.Ref の対応 TFM を確認して csproj テンプレートの条件も更新する。
- `tools/defcheck/`（C#）を変えたら、`rimmod.py defcheck --gameref tests/fixtures/defcheck/vanilla` を `tests/fixtures/defcheck/good`（問題 0）と `bad`（`expected.txt` の全項目が出る）、`examples/HerbalTea` に対して 1.7 / 1.6 で実行して確認する。
