# claude-code-cost-diagnostics

Claude Code のローカル利用メタデータを読み、費用構造と改善候補を日本語で示す、オフライン用の `/cost-diagnosis` Skill です。Python 標準ライブラリのみを使用します。既存プロジェクトの設定やログを書き換えません。

## 導入

1. このリポジトリ一式を、社内の利用端末へ許可された方法でコピーします。インターネット接続は不要です。
2. 診断したいプロジェクトのディレクトリから、Claude Code を次のように起動します。`/path/to/claude-code-cost-diagnostics` はコピー先の絶対パスに置き換えます。

   ```sh
   claude --add-dir /path/to/claude-code-cost-diagnostics
   ```

3. Claude Code で `/cost-diagnosis` を入力します。`--add-dir` で追加したディレクトリの Skill を読み込む機能は Claude Code v2.1.332 で確認した公式仕様です。組織の Skill 制限がある場合は管理者の設定に従ってください。

Claude Code を使わず集計だけ確認する場合:

```sh
python3 /path/to/claude-code-cost-diagnostics/scripts/cost_diagnosis.py --project-dir /path/to/target-project
```

## 提案を試す

診断結果の「具体的な変更」に、入力先が分かるコマンドや設定ファイルのパス、変更後の確認方法を表示します。手で適用するときに使える JSON の例と元に戻す方法は [設定仕様の適用例](references/configuration.md#提案を手動で試す) にあります。

## 集計範囲と安全性

- `CLAUDE_CONFIG_DIR` または `~/.claude` の `projects/**/*.jsonl` を直近 30 日分読みます。`--days 7` などで変更できます。`--project-dir` のユーザー・共有・ローカル設定を読みます。
- ログの `assistant.message.usage`、モデル ID、時刻、バージョンだけを抽出します。会話本文、ツール入出力、認証情報、API URL、プロジェクト ID は出力しません。設定値は費用に関係する許可リストのみ表示します。セッションログ自体には機密情報が含まれうるため、このツールの出力も社内で扱ってください。
- 同じ API 応答の複数のストリーム行を ID で統合します。通常入力、出力、cache read、cache write 5m、cache write 1h を独立区分として計算します。cache write の合計値と TTL 内訳を二重計上しません。
- ログには保存期間や欠落、モデル別名、ゲートウェイ変換があり、全請求の監査資料にはなりません。`/usage` と `/context` は自動取得できないため、必要な場合は表示された数値のみを手入力してください。
- プログラムはネットワーク接続、設定変更、ファイル書き込みを行いません。診断結果を Public リポジトリにコミットしないでください。`fixtures/` は架空値のみです。

## 価格の扱い

同梱の `references/pricing.json` は 2026-12-01 に確認した Anthropic 公開 API 単価です。GCP 独自 LLM API、LiteLLM、独自契約の請求額ではありません。Fast mode、追加料金、割引、税も含みません。1 時間と 5 分のキャッシュ write は単価が異なるため、ログに TTL 内訳がない場合、その部分は未確定として表示します。

社内の契約単価を使う場合、`references/pricing.json` を**リポジトリ外**にコピーし、`basis`、`checked_at` とモデルごとの `input`、`output`、`cache_read`、`cache_write_5m`、`cache_write_1h` を更新して `--pricing /private/path/pricing.json` と指定します。ゲートウェイが独自モデル ID を記録する場合は、その ID を価格表の `models` のキーにできます。請求処理に別の料金要素がある場合は、まだ請求額とは呼べません。

## 開発・検証

```sh
python3 -m unittest discover -s tests -v
python3 scripts/cost_diagnosis.py --claude-dir fixtures/example-claude --project-dir fixtures/example-project --days 3650
```

Python の集計・秘匿・異常系はテスト済みです。制作環境にある Claude Code は v2.1.160 のため、対象の v2.1.332 で `/cost-diagnosis` を実際に呼び出す統合確認は未実施です。導入先で初回実行し、組織の Skill 許可設定と `${CLAUDE_SKILL_DIR}` の展開を確認してください。

公開資料は全文を転載せず、短い原文引用、取得日、URL、独自要約を `references/` に収録しています。価格・仕様は変更されるため、利用前に社内で配布した版の確認日を見てください。更新時は一次資料を再確認し、テストを実行してください。

本リポジトリの独自コードと文章は MIT License です。Anthropic および LiteLLM の公式資料は各権利者に帰属し、リンク先の文書は同梱していません。
