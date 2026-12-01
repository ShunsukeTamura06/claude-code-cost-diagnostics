---
name: cost-diagnosis
description: ローカル Claude Code の利用メタデータから費用構造を診断し、根拠付きの改善候補を示す。ユーザーが /cost-diagnosis を実行したときに使う。
disable-model-invocation: true
---

# コスト診断

1. この Skill と同じ配布物の `README.md`、`references/README.md`、`references/pricing.json` を確認する。オフライン作業中に Web 検索、外部 API、テレメトリ、設定変更を行わない。
2. 対象プロジェクトで次を一回実行する。Python 3.10 以降を使い、`--project-dir` には対象プロジェクトのディレクトリを渡す。標準出力だけで扱い、Public リポジトリ内へ結果を保存しない。

   `python3 "${CLAUDE_SKILL_DIR}/../../../scripts/cost_diagnosis.py" --project-dir "${CLAUDE_PROJECT_DIR}"`

3. レポートの「実測メタデータ」「参考試算」「未確認」を混同しない。経路が GCP 独自 API や LiteLLM の場合、Anthropic 公開価格の試算を実際の請求額と呼ばない。契約単価が手元にある場合のみ、README の形式で別の価格表をローカルに作り `--pricing` で指定できる。価格表自体も公開しない。
4. ログがない、TTL の内訳がない、実請求額が必要な場合は、ユーザーに `/usage` と `/context` の表示から必要な**数値だけ**を手入力してもらう。バージョンがログにない場合は `/status` のバージョン表示を確認してもらう。必要項目は請求期間、モデル、通常入力、出力、cache read、cache write の 5m/1h 内訳、合計金額、コンテキストの内訳。認証情報、会話本文、ファイルパス、利用者 ID は要求しない。ユーザーが数字を提供しなければ不足のまま報告する。
5. 変更案は一件ずつ次の 3 行で簡潔にまとめる。`変更内容`、`具体的な変更`、`根拠（実データ）`。根拠には測定期間と数字を明示する。キャッシュ失効、圧縮効果、品質への影響をログだけから断定しない。複数施策の削減額を単純合算しない。
6. 以前の会話にある 95.3%/92.8%、$0.29/$0.21、`/autocompact 400k` の 33K 差し引き等を検証済みの事実として再利用しない。`references/benchmarks.md` と `references/configuration.md` の確認結果を使う。

この Skill は設定を一切変更しない。提案を適用する場合も利用者が自分で判断して実行する。
