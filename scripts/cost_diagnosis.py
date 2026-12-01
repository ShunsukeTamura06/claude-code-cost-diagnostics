#!/usr/bin/env python3
"""Claude Code のローカル記録から費用診断用の集計を作る。"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
PRICE_FILE = ROOT / "references" / "pricing.json"
FIELDS = (
    "input_tokens",
    "output_tokens",
    "cache_read_input_tokens",
    "cache_creation_input_tokens",
)
SAFE_SETTINGS = (
    "model",
    "effortLevel",
    "modelSettings",
    "promptCacheTtl",
    "subagentPromptCacheTtl",
    "autoCompactEnabled",
    "autoCompactWindow",
    "modelPricing",
)
PROVIDER_FLAGS = (
    "ANTHROPIC_BASE_URL",
    "ANTHROPIC_VERTEX_BASE_URL",
    "CLAUDE_CODE_USE_VERTEX",
    "ANTHROPIC_VERTEX_PROJECT_ID",
    "CLAUDE_CODE_USE_BEDROCK",
    "ANTHROPIC_BEDROCK_BASE_URL",
    "CLAUDE_CODE_USE_FOUNDRY",
)
VERSION_RE = re.compile(r"\b\d+\.\d+\.\d+\b")


def nonnegative_int(value: Any) -> int | None:
    """非負の整数トークン値を返す。

    Args:
        value: ログに記録された値。

    Returns:
        妥当な整数。欠落または不正な値なら None。
    """
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        return None
    return value


def parse_time(value: Any) -> datetime | None:
    """ログの ISO 8601 時刻を UTC に正規化する。

    Args:
        value: 時刻文字列。

    Returns:
        UTC 時刻。解析不能なら None。
    """
    if not isinstance(value, str):
        return None
    try:
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if result.tzinfo is None:
        return None
    return result.astimezone(timezone.utc)


def safe_settings(path: Path) -> tuple[dict[str, Any], str | None]:
    """設定ファイルから公開しても秘密値になりにくい項目のみを読む。

    Args:
        path: 設定 JSON のパス。

    Returns:
        許可された設定と読み取りエラー。
    """
    if not path.is_file():
        return {}, None
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        return {}, f"設定ファイルを読めません: {type(exc).__name__}"
    if not isinstance(raw, dict):
        return {}, "設定ファイルの形式が JSON オブジェクトではありません"
    result: dict[str, Any] = {}
    for key in SAFE_SETTINGS:
        if key not in raw:
            continue
        value = raw[key]
        if key == "modelPricing":
            result[key] = "設定あり（値は表示しません）"
        elif key == "modelSettings" and isinstance(value, dict):
            result[key] = {
                str(model): {
                    field: settings[field]
                    for field in ("effortLevel", "autoCompactWindow", "maxEffortLevel")
                    if isinstance(settings, dict) and field in settings
                }
                for model, settings in value.items()
            }
        elif isinstance(value, (str, int, bool)):
            result[key] = value
    env = raw.get("env")
    if isinstance(env, dict):
        result["provider_env_present"] = sorted(
            key for key in PROVIDER_FLAGS if key in env
        )
        result["model_env_present"] = sorted(
            key for key in ("ANTHROPIC_MODEL", "CLAUDE_CODE_EFFORT_LEVEL") if key in env
        )
    return result, None


def provider_kind(settings: list[dict[str, Any]]) -> str:
    """設定と環境変数の存在だけから経路の候補を分類する。

    Args:
        settings: 各スコープで抽出した安全な設定。

    Returns:
        経路の候補。実際の請求先を証明するものではない。
    """
    flags = set(os.environ).intersection(PROVIDER_FLAGS)
    for item in settings:
        flags.update(item.get("provider_env_present", []))
    if "ANTHROPIC_BASE_URL" in flags:
        return "Anthropic互換ゲートウェイ候補（LiteLLM等）"
    if "ANTHROPIC_VERTEX_BASE_URL" in flags or "CLAUDE_CODE_USE_VERTEX" in flags:
        return "Google Cloud Agent Platform/Vertex候補"
    if "CLAUDE_CODE_USE_BEDROCK" in flags or "ANTHROPIC_BEDROCK_BASE_URL" in flags:
        return "Amazon Bedrock候補"
    if "CLAUDE_CODE_USE_FOUNDRY" in flags:
        return "Microsoft Foundry候補"
    return "不明（設定から第三者経路を検出できず）"


def canonical_model(model: Any) -> str | None:
    """確認済みのモデル ID だけを価格表のキーに結び付ける。

    Args:
        model: ログのモデル ID。

    Returns:
        価格表のキー。判別不能なら None。
    """
    if not isinstance(model, str):
        return None
    lowered = model.lower()
    for name in ("opus-5-5", "sonnet-5-5", "opus-5"):
        if name in lowered:
            return f"claude-{name}"
    return None


def usage_record(row: dict[str, Any]) -> tuple[dict[str, Any] | None, str | None]:
    """会話本文を捨て、assistant の利用量だけを抽出する。

    Args:
        row: JSONL の 1 行。

    Returns:
        メタデータと異常理由。
    """
    if row.get("type") != "assistant" or not isinstance(row.get("message"), dict):
        return None, None
    message = row["message"]
    usage = message.get("usage")
    if not isinstance(usage, dict):
        return None, None
    request_id = row.get("requestId") or message.get("id")
    if not isinstance(request_id, str) or not request_id:
        return None, "識別子なしの利用量行"
    tokens: dict[str, int] = {}
    for field in FIELDS:
        value = nonnegative_int(usage.get(field))
        if value is None:
            return None, f"{field} が欠落または不正"
        tokens[field] = value
    creation = usage.get("cache_creation")
    details_present = isinstance(creation, dict)
    if details_present:
        for field in ("ephemeral_5m_input_tokens", "ephemeral_1h_input_tokens"):
            if field in creation and nonnegative_int(creation[field]) is None:
                return None, f"{field} が不正"
    five = nonnegative_int(creation.get("ephemeral_5m_input_tokens")) if details_present else None
    hour = nonnegative_int(creation.get("ephemeral_1h_input_tokens")) if details_present else None
    five = five or 0
    hour = hour or 0
    if five + hour > tokens["cache_creation_input_tokens"]:
        return None, "キャッシュ内訳が総書き込み量を超過"
    tokens["cache_write_5m"] = five
    tokens["cache_write_1h"] = hour
    tokens["cache_write_unknown_ttl"] = tokens["cache_creation_input_tokens"] - five - hour
    tokens["ttl_breakdown_present"] = details_present
    return {
        "id": request_id,
        "session": row.get("sessionId") if isinstance(row.get("sessionId"), str) else "",
        "timestamp": parse_time(row.get("timestamp")),
        "model": message.get("model"),
        "version": row.get("version"),
        "tokens": tokens,
    }, None


def load_prices(path: Path) -> dict[str, Any]:
    """監査済みの価格表を読み込む。

    Args:
        path: 価格表 JSON。

    Returns:
        価格表。

    Raises:
        ValueError: 価格表が不正な場合。
    """
    try:
        table = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"価格表を読めません: {type(exc).__name__}") from exc
    if not isinstance(table, dict) or not isinstance(table.get("models"), dict):
        raise ValueError("価格表に models がありません")
    if not isinstance(table.get("checked_at"), str) or not table["checked_at"]:
        raise ValueError("価格表に checked_at がありません")
    if not isinstance(table.get("basis"), str) or not table["basis"]:
        raise ValueError("価格表に basis がありません")
    for model, rates in table["models"].items():
        if not isinstance(rates, dict):
            raise ValueError(f"{model} の単価形式が不正です")
        for field in ("input", "output", "cache_read", "cache_write_5m", "cache_write_1h"):
            try:
                rate = Decimal(str(rates[field]))
                if not rate.is_finite() or rate < 0:
                    raise ValueError
            except (KeyError, ValueError, ArithmeticError) as exc:
                raise ValueError(f"{model} の {field} が不正です") from exc
    return table


def cost_for_record(record: dict[str, Any], models: dict[str, Any]) -> tuple[Decimal | None, Decimal | None]:
    """重複しない各トークン区分を 1 回ずつ価格に掛ける。

    Args:
        record: 抽出済み利用量。
        models: モデル別単価。

    Returns:
        完全な参考費用と、判明した区分だけの参考下限。
    """
    raw_model = record["model"]
    model = raw_model if isinstance(raw_model, str) and raw_model in models else canonical_model(raw_model)
    if model not in models:
        return None, None
    rate = models[model]
    t = record["tokens"]
    components = (
        ("input_tokens", "input"),
        ("output_tokens", "output"),
        ("cache_read_input_tokens", "cache_read"),
        ("cache_write_5m", "cache_write_5m"),
        ("cache_write_1h", "cache_write_1h"),
    )
    known = sum(
        (Decimal(t[field]) * Decimal(str(rate[key])) / Decimal(1_000_000)
         for field, key in components),
        Decimal(0),
    )
    complete = t["cache_write_unknown_ttl"] == 0
    return (known if complete else None), known


def scan_logs(claude_dir: Path, since: datetime) -> tuple[list[dict[str, Any]], Counter[str]]:
    """指定期間の JSONL を逐次読み、同じ応答の最終利用量を採用する。

    Args:
        claude_dir: Claude 設定ディレクトリ。
        since: 対象期間の開始時刻。

    Returns:
        重複排除した利用量と診断警告。
    """
    warnings: Counter[str] = Counter()
    records: dict[str, dict[str, Any]] = {}
    project_root = claude_dir / "projects"
    if not project_root.is_dir():
        warnings["セッションディレクトリがありません"] += 1
        return [], warnings
    paths = sorted(project_root.rglob("*.jsonl"))
    for path in paths:
        if path.is_symlink():
            warnings["シンボリックリンクのログを除外"] += 1
            continue
        try:
            if datetime.fromtimestamp(path.stat().st_mtime, timezone.utc) < since:
                continue
            with path.open(encoding="utf-8", errors="replace") as stream:
                for line in stream:
                    try:
                        row = json.loads(line)
                    except json.JSONDecodeError:
                        warnings["破損した JSONL 行"] += 1
                        continue
                    if not isinstance(row, dict):
                        continue
                    record, error = usage_record(row)
                    if error:
                        warnings[error] += 1
                    if record is None or record["timestamp"] is None or record["timestamp"] < since:
                        continue
                    key = record["id"]
                    old = records.get(key)
                    if old is None:
                        records[key] = record
                    else:
                        # ストリーミング中は同一応答の usage が更新される。
                        old_sum = sum(old["tokens"].get(field, 0) for field in FIELDS)
                        new_sum = sum(record["tokens"].get(field, 0) for field in FIELDS)
                        if new_sum >= old_sum:
                            records[key] = record
                        warnings["重複した応答行を統合"] += 1
        except OSError as exc:
            warnings[f"ログ読み取り失敗: {type(exc).__name__}"] += 1
    return list(records.values()), warnings


def summarize(records: list[dict[str, Any]], prices: dict[str, Any]) -> dict[str, Any]:
    """トークン、参考費用、モデル、長い間隔の件数を集計する。

    Args:
        records: 重複排除済み利用量。
        prices: 公式参考単価。

    Returns:
        集計結果。
    """
    total: Counter[str] = Counter()
    models: Counter[str] = Counter()
    known_cost = Decimal(0)
    complete_cost = Decimal(0)
    complete_count = 0
    unknown_model = 0
    unknown_ttl = 0
    sessions: dict[tuple[str, str], list[datetime]] = defaultdict(list)
    versions: Counter[str] = Counter()
    for record in records:
        tokens = record["tokens"]
        total.update({field: tokens[field] for field in FIELDS})
        total.update({field: tokens[field] for field in ("cache_write_5m", "cache_write_1h", "cache_write_unknown_ttl")})
        model = canonical_model(record["model"])
        models[model or "未判別"] += 1
        complete, lower = cost_for_record(record, prices["models"])
        if lower is None:
            unknown_model += 1
        else:
            known_cost += lower
        if complete is not None:
            complete_cost += complete
            complete_count += 1
        if tokens["cache_write_unknown_ttl"]:
            unknown_ttl += 1
        version = record["version"]
        if isinstance(version, str) and VERSION_RE.search(version):
            versions[VERSION_RE.search(version).group()] += 1
        if record["session"] and record["timestamp"]:
            sessions[(record["session"], str(record["model"]))].append(record["timestamp"])
    gap_count = 0
    for times in sessions.values():
        times.sort()
        gap_count += sum(1 for first, second in zip(times, times[1:]) if timedelta(minutes=5) < second - first <= timedelta(hours=1))
    return {
        "requests": len(records),
        "tokens": dict(total),
        "models": dict(models),
        "versions": dict(versions),
        "complete_priced_requests": complete_count,
        "complete_reference_usd": str(complete_cost),
        "known_components_reference_usd": str(known_cost),
        "unpriced_model_requests": unknown_model,
        "unknown_ttl_requests": unknown_ttl,
        "same_session_gaps_5m_to_1h": gap_count,
    }


def render(summary: dict[str, Any], settings: list[tuple[str, dict[str, Any]]], provider: str, warnings: Counter[str], since: datetime, price_date: str, price_basis: str) -> str:
    """実測・参考試算・未確認を明示した日本語レポートを作る。

    Args:
        summary: 利用量集計。
        settings: スコープ名と安全な設定。
        provider: 経路候補。
        warnings: 集計警告。
        since: 開始時刻。
        price_date: 参考単価の確認日。
        price_basis: 価格表の根拠。

    Returns:
        Markdown レポート。
    """
    t = summary["tokens"]
    lines = [
        "# Claude Code コスト診断（ローカル）",
        "",
        f"対象開始: {since.date().isoformat()} UTC / 参考単価確認日: {price_date}",
        "",
        "## 実測メタデータ",
        f"- 応答数: {summary['requests']}（同一応答 ID は統合）",
        f"- 通常入力: {t.get('input_tokens', 0):,} tokens / 出力: {t.get('output_tokens', 0):,} tokens",
        f"- キャッシュ read: {t.get('cache_read_input_tokens', 0):,} tokens",
        f"- キャッシュ write 5m: {t.get('cache_write_5m', 0):,} / 1h: {t.get('cache_write_1h', 0):,} / TTL 不明: {t.get('cache_write_unknown_ttl', 0):,} tokens",
        f"- モデル別応答数: {json.dumps(summary['models'], ensure_ascii=False, sort_keys=True)}",
        f"- ログに記録されたバージョン: {json.dumps(summary['versions'], ensure_ascii=False, sort_keys=True)}",
        f"- 同一セッション・モデルで 5 分超〜1 時間以内の間隔: {summary['same_session_gaps_5m_to_1h']} 件（失効の証拠ではない）",
        f"- API 経路候補: {provider}（実際の請求先・契約単価は未確認）",
        "",
        "## 設定の観測値",
    ]
    for scope, value in settings:
        lines.append(f"- {scope}: {json.dumps(value, ensure_ascii=False, sort_keys=True)}")
    lines += [
        "",
        f"## 参考試算（{price_basis}）",
        f"- 完全な内訳が得られた応答: {summary['complete_priced_requests']}/{summary['requests']} 件、合計 ${Decimal(summary['complete_reference_usd']):.4f}",
        f"- 判明した区分だけの参考下限: ${Decimal(summary['known_components_reference_usd']):.4f}",
        f"- モデル未判別: {summary['unpriced_model_requests']} 件 / キャッシュ TTL 不明: {summary['unknown_ttl_requests']} 件",
        "- これは請求額ではありません。請求先の料金表と照合し、割引、税、上乗せ、Fast mode 等を別途確認してください。",
        "- 通常入力・キャッシュ read・5m/1h write・出力は重複させていません。TTL 不明の書き込みは合計に推定単価を混ぜていません。",
        "",
        "## 改善提案",
    ]
    high = any(
        isinstance(value.get("modelSettings"), dict)
        and any("opus-5-5" in model and data.get("effortLevel") == "high" for model, data in value["modelSettings"].items())
        for _, value in settings
    ) or any(value.get("effortLevel") == "high" for _, value in settings)
    if high and summary["models"].get("claude-opus-5-5", 0):
        lines += [
            "### 1. Opus 5.5 の effort を小規模に比較",
            "- 変更内容: High で実行している作業の一部を Medium で試験する。",
            "- 具体的な変更: 同種タスクを /effort medium と /effort high で比較し、完了率・手戻り・トークンを記録する。設定は自動変更しない。",
            "- 根拠（実データ）: 設定で High を検出し、Opus 5.5 の応答を確認。公式の既定値は Medium。削減率はこのログからは未測定。",
            "",
        ]
    if t.get("cache_write_5m", 0) and summary["same_session_gaps_5m_to_1h"]:
        lines += [
            "### 2. キャッシュ TTL を条件付きで比較",
            "- 変更内容: 長い作業間隔のある作業だけ 1h TTL を試験する。",
            "- 具体的な変更: 5m と 1h の同種セッションで cache write/read と実請求額を比較する。管理者の許可と経路の対応確認後に手動で設定する。",
            f"- 根拠（実データ）: 5m write {t['cache_write_5m']:,} tokens、5分超〜1時間以内の間隔 {summary['same_session_gaps_5m_to_1h']} 件。間隔だけでは TTL 失効や節約額を証明できない。",
            "",
        ]
    if t.get("cache_read_input_tokens", 0):
        lines += [
            "### 3. 大きなコンテキストの再読込を点検",
            "- 変更内容: 必要なファイルやツール出力を絞り、長いセッションは /context で確認する。",
            "- 具体的な変更: /context の内訳を確認し、不要な出力を減らす。自動圧縮の閾値は計測後に判断する。",
            f"- 根拠（実データ）: キャッシュ read {t['cache_read_input_tokens']:,} tokens。ログの集計だけでは、どのコンテンツが不要かは特定できない。",
            "",
        ]
    if not lines[-1].startswith("- 根拠") and lines[-1] == "## 改善提案":
        lines += ["- 提案に必要な利用量が不足しています。/usage と /context の表示を手動で確認してください。", ""]
    lines += [
        "## 未確認・警告",
        "- /usage の請求表示、/context の現時点の内訳、契約単価、ゲートウェイ変換、ログ外リクエストは自動取得できません。",
        "- セッションログにはプロンプト本文が含まれます。このツールは利用量の項目のみを読み、本文を出力しません。結果を Public リポジトリに保存しないでください。",
    ]
    for warning, count in sorted(warnings.items()):
        lines.append(f"- {warning}: {count} 件")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    """外部通信なしでローカル診断を標準出力へ表示する。

    Args:
        argv: CLI 引数。省略時は sys.argv を使う。

    Returns:
        正常なら 0、入力エラーなら 2。
    """
    parser = argparse.ArgumentParser(description="Claude Code の利用メタデータをローカルで診断")
    parser.add_argument("--claude-dir", type=Path, default=Path(os.environ.get("CLAUDE_CONFIG_DIR", Path.home() / ".claude")))
    parser.add_argument("--project-dir", type=Path, default=Path.cwd())
    parser.add_argument("--days", type=int, default=30)
    parser.add_argument("--pricing", type=Path, default=PRICE_FILE)
    parser.add_argument("--json", action="store_true", help="本文を含まない集計 JSON を表示")
    args = parser.parse_args(argv)
    if args.days < 1 or args.days > 3650:
        parser.error("--days は 1〜3650 の整数にしてください")
    try:
        prices = load_prices(args.pricing)
    except ValueError as exc:
        parser.error(str(exc))
    since = datetime.now(timezone.utc) - timedelta(days=args.days)
    settings: list[tuple[str, dict[str, Any]]] = []
    warnings: Counter[str] = Counter()
    for label, path in (
        ("user", args.claude_dir / "settings.json"),
        ("project", args.project_dir / ".claude" / "settings.json"),
        ("project-local", args.project_dir / ".claude" / "settings.local.json"),
    ):
        value, error = safe_settings(path)
        settings.append((label, value))
        if error:
            warnings[error] += 1
    records, log_warnings = scan_logs(args.claude_dir, since)
    warnings.update(log_warnings)
    summary = summarize(records, prices)
    provider = provider_kind([value for _, value in settings])
    if args.json:
        print(json.dumps({"since_utc": since.isoformat(), "provider_candidate": provider, "settings": dict(settings), "summary": summary, "warnings": dict(warnings)}, ensure_ascii=False, indent=2))
    else:
        print(render(summary, settings, provider, warnings, since, prices["checked_at"], prices.get("basis", "指定価格表")), end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
