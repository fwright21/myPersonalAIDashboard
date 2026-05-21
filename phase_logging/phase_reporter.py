"""Analyze phase logs and report Claude token savings."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

from phase_logging.phase_logger import MODEL_COSTS_PER_1K as COSTS  # reuse map

BASELINE_MODEL_TOKENS = {
    "Haiku": 500,
    "Sonnet": 1100,
    "Opus": 2200,
}

DEFAULT_LOG_DIR = "phase_logs"


def _read_session(session_file: Path) -> List[Dict[str, Any]]:
    if not session_file.exists():
        return []
    entries: List[Dict[str, Any]] = []
    with session_file.open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            entries.append(json.loads(line))
    return entries


def _sessions(log_dir: Path, session: Optional[str]) -> List[Path]:
    if session:
        candidate = log_dir / f"session_{session}.jsonl"
        return [candidate] if candidate.exists() else []
    return sorted(log_dir.glob("session_*.jsonl"))


def _baseline_tokens(entry: Dict[str, Any], fallback: str) -> int:
    tokens = entry.get("baseline_tokens")
    if tokens:
        return tokens
    model = entry.get("baseline_model") or fallback
    return BASELINE_MODEL_TOKENS.get(model, BASELINE_MODEL_TOKENS[fallback])


def _baseline_cost(entry: Dict[str, Any], fallback: str) -> float:
    tokens = _baseline_tokens(entry, fallback)
    model = entry.get("baseline_model") or fallback
    rate = COSTS.get(model, COSTS[fallback])
    return tokens / 1000 * rate


def summarize_entries(entries: Iterable[Dict[str, Any]], baseline_model: str) -> Dict[str, Any]:
    entries = list(entries)
    total_actual_tokens = sum(entry.get("total_tokens", 0) for entry in entries)
    total_actual_cost = sum(entry.get("cost_usd", 0.0) for entry in entries)
    total_baseline_tokens = sum(_baseline_tokens(entry, baseline_model) for entry in entries)
    total_baseline_cost = sum(_baseline_cost(entry, baseline_model) for entry in entries)
    savings_pct = (
        0.0
        if total_baseline_tokens == 0
        else round(1 - total_actual_tokens / total_baseline_tokens, 4)
    )

    phases_on_expensive = [entry.get("phase") for entry in entries if entry.get("model", "").lower() not in ("haiku", "compact")]

    return {
        "entry_count": len(entries),
        "total_actual_tokens": total_actual_tokens,
        "total_baseline_tokens": total_baseline_tokens,
        "total_actual_cost": round(total_actual_cost, 6),
        "total_baseline_cost": round(total_baseline_cost, 6),
        "savings_pct": savings_pct,
        "expensive_phases": [phase for phase in phases_on_expensive if phase],
        "entries": entries,
    }


def _print_table(summary: Dict[str, Any], baseline_model: str) -> None:
    print("Phase token report")
    print("==================")
    print(f"Entries: {summary['entry_count']}")
    print(f"Baseline model: {baseline_model}")
    print(f"Total tokens (actual): {summary['total_actual_tokens']}")
    print(f"Total tokens (baseline): {summary['total_baseline_tokens']}")
    print(f"Total cost (actual): ${summary['total_actual_cost']:.6f}")
    print(f"Total cost (baseline): ${summary['total_baseline_cost']:.6f}")
    print(f"Savings vs baseline: {summary['savings_pct'] * 100:.1f}%")
    if summary['expensive_phases']:
        print("Phases still hitting Sonnet/Opus:")
        for phase in summary['expensive_phases']:
            print(f"  - {phase}")
    if summary['entries']:
        print("\nPer-phase detail:")
        for entry in summary['entries']:
            tokens = entry.get("total_tokens", 0)
            baseline_tokens = _baseline_tokens(entry, baseline_model)
            print(
                f"  {entry.get('phase')} ({entry.get('model')}): {tokens} tokens vs {baseline_tokens} baseline"
            )


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Report Claude phase token savings.")
    parser.add_argument("--project", default=".", help="Project root containing phase_logs")
    parser.add_argument("--session", help="Session ID (omit to scan all sessions)")
    parser.add_argument(
        "--log-dir",
        default=DEFAULT_LOG_DIR,
        help="Subdirectory inside project where logs are stored",
    )
    parser.add_argument(
        "--baseline-model",
        default="Sonnet",
        help="Model used when a baseline token count is missing",
    )
    parser.add_argument(
        "--output-format",
        choices=("table", "json"),
        default="table",
        help="Display format for the summary",
    )
    return parser.parse_args()


def main() -> None:
    args = _parse_args()
    project_path = Path(args.project).expanduser().resolve()
    log_path = project_path / args.log_dir
    sessions = _sessions(log_path, args.session)
    if not sessions:
        print("No session logs found.")
        return
    aggregated: List[Dict[str, Any]] = []
    for session_file in sessions:
        aggregated.extend(_read_session(session_file))

    summary = summarize_entries(aggregated, args.baseline_model)

    if args.output_format == "json":
        print(json.dumps(summary, indent=2))
    else:
        _print_table(summary, args.baseline_model)


if __name__ == "__main__":
    main()
