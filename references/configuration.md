# Claude Code v2.1.332 の設定仕様

取得・確認日: 2026-12-01。

- [Skills](https://code.claude.com/docs/en/skills): 原文短句 “Every skill needs a `SKILL.md` file”。`.claude/skills/cost-diagnosis/SKILL.md` が `/cost-diagnosis` になる。`--add-dir` で追加したディレクトリの Skill を読み込める。`${CLAUDE_SKILL_DIR}` と `${CLAUDE_PROJECT_DIR}` は Skill 本文内で置換される。
- [Settings files and precedence](https://code.claude.com/docs/en/settings): 原文短句 “Managed is the top level”。管理・ローカル・共有プロジェクト・ユーザー設定、コマンド引数、環境変数の優先順位はキーごとに異なる。単一ファイルから「有効値」を断定しない。
- [All settings](https://code.claude.com/docs/en/settings-reference): `promptCacheTtl` と `subagentPromptCacheTtl` は `5m` / `1h`。`promptCacheTtl` は v2.1.242 以降。`modelSettings` はモデル別 `effortLevel` と `autoCompactWindow` を保持する。`autoCompactWindow` は 100,000 token 以上で、未設定時はモデル向けの値が選ばれる。
- [Environment variables](https://code.claude.com/docs/en/env-vars): `CLAUDE_CODE_AUTO_COMPACT_WINDOW` は v2.1.304 以降に `200k` のような接尾辞を受け付ける。`CLAUDE_CODE_EFFORT_LEVEL` は `/effort` や設定より優先される。環境変数の存在だけでは実際の API 経路を証明しない。
- [Commands](https://code.claude.com/docs/en/commands): `/usage` はセッション費用やプランの利用状況、`/context` は現在のコンテキスト内訳、`/autocompact` は圧縮窓を扱う。これらの対話画面はスクリプトから自動取得しない。
- [Model configuration](https://code.claude.com/docs/en/model-config): Opus 5.5 は v2.1.280 以降で利用でき、既定の effort は Medium。`/effort`、起動引数、`modelSettings`、環境変数が有効値に影響する。

公式資料はネイティブ 1M ウィンドウで既定の自動圧縮が約 967K と説明している。ゲートウェイ別名では Claude Code が想定するウィンドウによって変わる。`/autocompact 400k` から一律に 33K を引く挙動は確認できなかった。運用中は `/autocompact` で設定値、`/context all` で使用量を見る。[自動圧縮の既定値](https://code.claude.com/docs/en/model-config#default-auto-compact-thresholds)

## 提案を手動で試す

対象プロジェクトで試し、変更は一項目ずつ行う。シェルでの起動例には、普段使っている `--add-dir` やプロバイダー設定も引き継ぐ。次の JSON は既存ファイルへ組み込む例。試験前の値を控え、比較が終わったら元の値を戻す。試験のために追加した項目は削除する。

### Opus 5.5 の effort

シェルで `claude --effort medium` を実行する。比較する別セッションは `claude --effort high` で起動し、同じモデルと同種の作業を使う。各セッションの Claude Code 入力欄で `/effort status` を実行して適用値を確認する。採用する場合、対象プロジェクトだけで使う値は `.claude/settings.local.json` に保存する。ゲートウェイの別名を使う場合は、Claude Code が Opus 5.5 と識別できていることを確認する。

```json
{
  "modelSettings": {
    "claude-opus-5-5": { "effortLevel": "medium" }
  }
}
```

セッション内で直接設定する `/effort medium` は保存される場合がある。単発試験には `--effort` を使う。`CLAUDE_CODE_EFFORT_LEVEL` や組織の上限が適用値に影響する。[effort の設定と優先順位](https://code.claude.com/docs/en/model-config#adjust-effort-level)

### メイン会話のキャッシュ TTL

GCP 独自 API や LiteLLM の経路が 1 時間の TTL を上流へ渡せることを確認する。対象プロジェクトの `.claude/settings.local.json` に次の項目を加え、新しいセッションを開始する。5 分の比較条件では値に `"5m"` を指定する。

```json
{
  "promptCacheTtl": "1h"
}
```

各条件で同じ会話を 5 分超〜1 時間以内に続け、セッション別の利用記録で 5m・1h の書き込み、読み込み、契約に基づく費用を比較する。`/cost-diagnosis` の既定集計には両条件の利用が混ざるため、条件別の比較には試験セッションが識別できるゲートウェイなどの利用記録を使う。1h write が見つからない場合は TTL の伝達、管理設定、`FORCE_PROMPT_CACHING_5M` と `CLAUDE_CODE_PROMPT_CACHE_TTL` の有無を確認する。サブエージェント等を別途設定する場合の項目は `subagentPromptCacheTtl`。[キャッシュ TTL の設定](https://code.claude.com/docs/en/settings-reference#promptcachettl)

### コンテキストが大きい場合

Claude Code の入力欄で `/context all` を実行する。会話履歴が大きいときは、要約に残す項目を指定して圧縮し、再度 `/context all` で確認する。

```text
/compact 変更したファイル、決定事項、未完了項目、失敗したテストを残す
```

1M コンテキストで先に圧縮する試験を行う場合、シェルで `claude --autocompact 400k` を実行する。Claude Code の入力欄で `/autocompact` を開き、設定値を確認する。次の起動でこのオプションを外せば、以前の設定を使う。400k は比較用の例。`CLAUDE_CODE_AUTO_COMPACT_WINDOW` が指定されている場合はその値が優先される。[自動圧縮ウィンドウの設定](https://code.claude.com/docs/en/model-config#set-the-auto-compact-window)

採用する場合は、例として Opus 5.5 の `.claude/settings.local.json` に次の値を設定する。同じモデルの `effortLevel` など既存項目があれば併記する。

```json
{
  "modelSettings": {
    "claude-opus-5-5": { "autoCompactWindow": 400000 }
  }
}
```
