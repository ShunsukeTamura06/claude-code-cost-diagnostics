# 料金計算とキャッシュ

取得・確認日: 2026-12-01。

## 公式情報

- [Anthropic Pricing](https://platform.claude.com/docs/en/about-claude/pricing): 原文短句 “5-minute cache write”。Opus 5.5 の公開 API 単価は USD/100 万 token で通常入力 4、出力 20、cache read 0.20、5m write 5、1h write 8。Sonnet 5.5、Opus 5 の価格も `pricing.json` に数値化した。
- [Prompt caching](https://platform.claude.com/docs/en/build-with-claude/prompt-caching): 原文短句 “The `cache_creation_input_tokens` field equals the sum”。API の `cache_creation_input_tokens` は 5m/1h の内訳の合計。したがって合計と内訳を同時加算しない。`input_tokens` は非キャッシュ入力、`cache_read_input_tokens` は cache hit。TTL が分からない write に 5m 単価を仮定しない。
- 同じ [Prompt caching](https://platform.claude.com/docs/en/build-with-claude/prompt-caching): 5m は使われるたびに期限が更新される。1h は書き込み単価が高く、5 分超〜1 時間以内に同じ prefix を再利用する場合の候補。リクエスト時刻の差だけでは cache hit、失効、節約額は確定しない。

## 計算式

`参考額 = (通常入力×入力単価 + 出力×出力単価 + cache read×read単価 + 5m write×5m単価 + 1h write×1h単価) / 1,000,000`

5m/1h の write 内訳が一部または全部欠けた応答は、判明した区分の下限だけを表示する。計算結果は**公開 API 価格による参考額**で、請求額ではない。請求額にはプロバイダー、契約、Fast mode、追加サービス、割引、税等が影響する。価格表の `checked_at` を必ず確認する。
