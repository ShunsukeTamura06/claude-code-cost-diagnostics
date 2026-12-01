# API 経路と請求の制約

取得・確認日: 2026-12-01。

- [Claude Code gateway documentation](https://code.claude.com/docs/en/llm-gateway): 原文短句 “Route Claude Code through an LLM gateway”。ゲートウェイは Claude Code とモデル提供元の間に入る。`ANTHROPIC_BASE_URL` 等がある場合も、実際にどのモデルと請求先へ到達したかはローカル設定だけでは保証できない。
- [Environment variables](https://code.claude.com/docs/en/env-vars): `ANTHROPIC_VERTEX_BASE_URL` は Google Cloud Agent Platform 側のエンドポイント、`ANTHROPIC_BASE_URL` は Anthropic 互換ゲートウェイに使われる。LiteLLM はゲートウェイ検出の例として記載されるが、環境変数だけで LiteLLM と確定しない。
- [LiteLLM Prometheus metrics](https://docs.litellm.ai/docs/proxy/prometheus): 原文短句 “cache_creation_tokens”。LiteLLM はプロバイダー由来のキャッシュ区分をメトリクスに載せる場合がある。ただし、Claude Code のローカル JSONL の値と社内請求値が一致するとは限らない。

本ツールは経路を**候補**として示し、価格は同梱の Anthropic 公開 API 単価による参考試算に限る。GCP 独自 LLM API、LiteLLM のルーティング、契約単価、課金メトリクスは管理者の資料と `/usage` で確認する。利用者が社内の価格表を `--pricing` で指定しても、割引や付帯費用を含めた請求額の証明にはならない。
