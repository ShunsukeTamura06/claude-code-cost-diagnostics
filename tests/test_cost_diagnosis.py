"""架空データで診断の振る舞いを確認する。"""

from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import cost_diagnosis as diag  # noqa: E402


def row(request_id: str, *, creation: dict | None = None, created: int = 0, input_tokens: int = 1000, output_tokens: int = 100, read: int = 1000, timestamp: str = "2026-11-30T10:00:00Z") -> dict:
    """本文と秘密値を含む架空の応答行を作る。

    Args:
        request_id: 架空の応答 ID。
        creation: TTL 別の架空内訳。
        created: 書き込み総量。
        input_tokens: 通常入力。
        output_tokens: 出力。
        read: キャッシュ読み込み。
        timestamp: 応答時刻。

    Returns:
        JSONL 行用オブジェクト。
    """
    usage = {
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "cache_read_input_tokens": read,
        "cache_creation_input_tokens": created,
    }
    if creation is not None:
        usage["cache_creation"] = creation
    return {
        "type": "assistant",
        "requestId": request_id,
        "sessionId": "fake-session",
        "timestamp": timestamp,
        "version": "2.1.332",
        "message": {
            "id": f"msg-{request_id}",
            "model": "claude-opus-5-5",
            "content": [{"type": "text", "text": "SECRET_PROMPT_BODY"}],
            "usage": usage,
        },
    }


class DiagnosisTests(unittest.TestCase):
    """費用計算、重複、欠落、秘密値の非出力を検証する。"""

    def setUp(self) -> None:
        """各テスト専用の一時ディレクトリを用意する。"""
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.claude = self.root / "claude"
        self.log = self.claude / "projects" / "fake" / "session.jsonl"
        self.log.parent.mkdir(parents=True)
        self.project = self.root / "project"
        (self.project / ".claude").mkdir(parents=True)
        self.prices = diag.load_prices(diag.PRICE_FILE)

    def write_log(self, *items: object) -> None:
        """一時 JSONL へ架空の行を書き込む。

        Args:
            items: JSON 化可能な行。
        """
        self.log.write_text("\n".join(json.dumps(item, ensure_ascii=False) for item in items) + "\n", encoding="utf-8")

    def test_components_are_not_double_counted(self) -> None:
        """書き込み総量と TTL 内訳を二重計上しない。"""
        record, error = diag.usage_record(row("one", creation={"ephemeral_5m_input_tokens": 300, "ephemeral_1h_input_tokens": 200}, created=500))
        self.assertIsNone(error)
        complete, lower = diag.cost_for_record(record, self.prices["models"])
        expected = Decimal("0.004") + Decimal("0.002") + Decimal("0.0002") + Decimal("0.0015") + Decimal("0.0016")
        self.assertEqual(complete, expected)
        self.assertEqual(lower, expected)

    def test_unknown_ttl_is_not_guessed(self) -> None:
        """内訳がない書き込みには恣意的な単価を掛けない。"""
        record, error = diag.usage_record(row("one", created=500))
        self.assertIsNone(error)
        self.assertEqual(record["tokens"]["cache_write_unknown_ttl"], 500)
        complete, lower = diag.cost_for_record(record, self.prices["models"])
        self.assertIsNone(complete)
        self.assertEqual(lower, Decimal("0.0062"))

    def test_invalid_breakdown_rejected(self) -> None:
        """総書き込み量を超える内訳を受け付けない。"""
        record, error = diag.usage_record(row("one", creation={"ephemeral_5m_input_tokens": 600}, created=500))
        self.assertIsNone(record)
        self.assertIn("超過", error)

    def test_missing_usage_field_rejected(self) -> None:
        """欠落したキャッシュ利用量をゼロとみなさない。"""
        item = row("one")
        del item["message"]["usage"]["cache_read_input_tokens"]
        record, error = diag.usage_record(item)
        self.assertIsNone(record)
        self.assertIn("cache_read_input_tokens", error)

    def test_invalid_ttl_detail_rejected(self) -> None:
        """不正な TTL 内訳をゼロとして処理しない。"""
        record, error = diag.usage_record(row("one", creation={"ephemeral_5m_input_tokens": -1}, created=5))
        self.assertIsNone(record)
        self.assertIn("ephemeral_5m", error)

    def test_stream_updates_deduplicated(self) -> None:
        """同一応答の途中行ではなく最終利用量だけを採用する。"""
        self.write_log(row("one", output_tokens=10), row("one", output_tokens=100))
        records, warnings = diag.scan_logs(self.claude, datetime(2026, 1, 1, tzinfo=timezone.utc))
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["tokens"]["output_tokens"], 100)
        self.assertEqual(warnings["重複した応答行を統合"], 1)

    def test_report_excludes_body_and_secret_settings(self) -> None:
        """レポートと JSON 出力に会話本文や認証値を含めない。"""
        self.write_log(row("one", creation={"ephemeral_5m_input_tokens": 10}, created=10))
        (self.project / ".claude" / "settings.json").write_text(json.dumps({"model": "claude-opus-5-5", "apiKeyHelper": "SECRET_HELPER", "env": {"ANTHROPIC_BASE_URL": "https://secret.invalid", "ANTHROPIC_API_KEY": "SECRET_KEY"}}), encoding="utf-8")
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            result = diag.main(["--claude-dir", str(self.claude), "--project-dir", str(self.project), "--json"])
        self.assertEqual(result, 0)
        value = output.getvalue()
        self.assertNotIn("SECRET_", value)
        self.assertNotIn("secret.invalid", value)
        self.assertIn("ANTHROPIC_BASE_URL", value)

    def test_report_gives_manual_steps_for_supported_proposals(self) -> None:
        """根拠のある提案に、試験・確認用コマンドと設定先を表示する。"""
        start = datetime.now(timezone.utc) - timedelta(minutes=20)
        self.write_log(
            row(
                "one", timestamp=start.isoformat(), created=1500,
                creation={"ephemeral_5m_input_tokens": 1500},
            ),
            row("two", timestamp=(start + timedelta(minutes=12)).isoformat()),
        )
        settings_path = self.project / ".claude" / "settings.json"
        settings = '{"modelSettings":{"claude-opus-5-5":{"effortLevel":"high"}}}'
        settings_path.write_text(settings, encoding="utf-8")
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            result = diag.main([
                "--claude-dir", str(self.claude), "--project-dir", str(self.project),
            ])
        self.assertEqual(result, 0)
        report = output.getvalue().split("## 改善提案", maxsplit=1)[1]
        for instruction in (
            "`claude --effort medium`", "`/effort status`", "`.claude/settings.local.json`",
            '`"promptCacheTtl": "1h"`', "セッション別の利用記録", "5m write 1,500 トークン",
            "`/context all`", "`/compact 変更したファイル", "`claude --autocompact 400k`",
            '`"autoCompactWindow": 400000`',
        ):
            with self.subTest(instruction=instruction):
                self.assertIn(instruction, report)
        self.assertEqual(settings_path.read_text(encoding="utf-8"), settings)
        self.assertFalse((settings_path.parent / "settings.local.json").exists())

    def test_malformed_line_and_missing_directory(self) -> None:
        """壊れたログを警告し、ログ未作成時も正常に終了する。"""
        records, warnings = diag.scan_logs(self.root / "missing", datetime.now(timezone.utc) - timedelta(days=1))
        self.assertEqual(records, [])
        self.assertEqual(warnings["セッションディレクトリがありません"], 1)
        self.log.write_text("{broken\n", encoding="utf-8")
        records, warnings = diag.scan_logs(self.claude, datetime(2026, 1, 1, tzinfo=timezone.utc))
        self.assertEqual(records, [])
        self.assertEqual(warnings["破損した JSONL 行"], 1)

    def test_custom_model_rate(self) -> None:
        """独自モデル ID には明示された社内価格表だけを使う。"""
        record, _ = diag.usage_record(row("one", creation={"ephemeral_5m_input_tokens": 0}, created=0))
        record["model"] = "internal-model-alias"
        self.assertEqual(diag.cost_for_record(record, self.prices["models"]), (None, None))
        custom = {"internal-model-alias": self.prices["models"]["claude-opus-5-5"]}
        self.assertIsNotNone(diag.cost_for_record(record, custom)[0])

    def test_invalid_price_rejected(self) -> None:
        """無効な単価を計算前に拒否する。"""
        custom = dict(self.prices)
        custom["models"] = {"internal-model": {**self.prices["models"]["claude-opus-5-5"], "input": "NaN"}}
        path = self.root / "bad-pricing.json"
        path.write_text(json.dumps(custom), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "input"):
            diag.load_prices(path)


if __name__ == "__main__":
    unittest.main()
