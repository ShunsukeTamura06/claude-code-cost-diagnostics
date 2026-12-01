# Opus 5.5 の性能データと解釈

取得・確認日: 2026-12-01。対象発表日: 2026-09-22。

- [Anthropic の Opus 5.5 発表](https://www.anthropic.com/claude-opus-5-5): 原文短句 “At default effort (medium)”。Anthropic は FrontierCode の Medium 設定で 54.6%、CursorBench 4.0 の Medium 設定で 52.5% と報告している。タスクの種類、ハーネス、採点方法が異なる社内業務に、そのまま成功率を当てはめない。
- 同じ発表は、既定設定で Opus 5 より典型的な作業費用が約 40% 低いと報告する。これは **Opus 5.5 の High と Medium の比較ではない**。
- [Claude Code model configuration](https://code.claude.com/docs/en/model-config): 原文短句 “Opus 5.5 defaults to `medium`”。公式は、日常の明確な開発作業で Medium から開始し、難しい作業には上位 effort を試すよう説明している。
- [Opus 5.5 prompting guide](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-opus-5-5): 以前の Opus 5 の設定を機械的に引き継がず、自分の評価課題で effort を比較するよう勧めている。

以前の会話で提示された SWE-bench Pro subset の「High 95.3% / Medium 92.8%」「タスク単価 $0.29 / $0.21」「Medium 失敗後 High で約 97%」は、2026-12-01 の一次資料調査で該当する表と条件を確認できなかった。**本リポジトリでは実証値として使用しない**。社内での High→Medium の効果は、同種タスクの完了率、手戻り、所要時間、token と実請求額で測定する。
