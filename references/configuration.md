# Claude Code v2.1.332 の設定仕様

取得・確認日: 2026-12-01。

- [Skills](https://code.claude.com/docs/en/skills): 原文短句 “Every skill needs a `SKILL.md` file”。`.claude/skills/cost-diagnosis/SKILL.md` が `/cost-diagnosis` になる。`--add-dir` で追加したディレクトリの Skill を読み込める。`${CLAUDE_SKILL_DIR}` と `${CLAUDE_PROJECT_DIR}` は Skill 本文内で置換される。
- [Settings files and precedence](https://code.claude.com/docs/en/settings): 原文短句 “Managed is the top level”。管理・ローカル・共有プロジェクト・ユーザー設定、コマンド引数、環境変数の優先順位はキーごとに異なる。単一ファイルから「有効値」を断定しない。
- [All settings](https://code.claude.com/docs/en/settings-reference): `promptCacheTtl` と `subagentPromptCacheTtl` は `5m` / `1h`。`promptCacheTtl` は v2.1.242 以降。`modelSettings` はモデル別 `effortLevel` と `autoCompactWindow` を保持する。`autoCompactWindow` は 100,000 token 以上で、未設定時はモデル向けの値が選ばれる。
- [Environment variables](https://code.claude.com/docs/en/env-vars): `CLAUDE_CODE_AUTO_COMPACT_WINDOW` は v2.1.304 以降に `200k` のような接尾辞を受け付ける。`CLAUDE_CODE_EFFORT_LEVEL` は `/effort` や設定より優先される。環境変数の存在だけでは実際の API 経路を証明しない。
- [Commands](https://code.claude.com/docs/en/commands): `/usage` はセッション費用やプランの利用状況、`/context` は現在のコンテキスト内訳、`/autocompact` は圧縮窓を扱う。これらの対話画面はスクリプトから自動取得しない。
- [Model configuration](https://code.claude.com/docs/en/model-config): Opus 5.5 は v2.1.280 以降で利用でき、既定の effort は Medium。`/effort`、起動引数、`modelSettings`、環境変数が有効値に影響する。

以前の調査にある「標準 1M に 33K を差し引いた 967K」「`/autocompact 400k` の実発動は 367K」という固定値は、上記仕様の一般則として確認できなかった。本 Skill は閾値と発動点を同一視せず、現在の `/context` 表示で確認する。キャッシュ設定は存在するが、経路やゲートウェイが TTL を適用するかは別途確認する。
