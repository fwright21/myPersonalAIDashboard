"""CLI for logging Claude Pre-Build phases with tokens/cost."""
from __future__ import annotations

import argparse
import csv
import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

MODEL_COSTS_PER_1K = {
    "Haiku": 0.00001,
    "Sonnet": 0.000045,
    "Opus": 0.0001,
}
DEFAULT_LOG_DIR = "phase_logs"


def _ensure_project_dir(project: Path) -> Path:
    project = project.expanduser().resolve()
    project.mkdir(parents=True, exist_ok=True)
    return project


def _get_log_dir(project: Path, log_dir: str) -> Path:
    directory = project / log_dir
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def _session_file(log_dir: Path, session_id: str) -> Path:
    return log_dir / f"session_{session_id}.jsonl"


def _total_tokens(prompt_tokens: int, completion_tokens: int) -> int:
    return prompt_tokens + completion_tokens


def _cost_usd(model: str, total_tokens: int) -> float:
    cost = MODEL_COSTS_PER_1K.get(model, MODEL_COSTS_PER_1K["Sonnet"])
    return round(total_tokens / 1000 * cost, 8)


def _serialize(entry: Dict[str, Any]) -> str:
    return json.dumps(entry)


def _append_entry(entry: Dict[str, Any], path: Path) -> None:
    with path.open("a", encoding="utf-8") as fh:
        fh.write(_serialize(entry))
        fh.write("\n")


def _read_entries(path: Path) -> List[Dict[str, Any]]:
    if not path.exists():
        return []
    entries: List[Dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            entries.append(json.loads(line))
    return entries


def _export_as_json(entries: List[Dict[str, Any]], dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open("w", encoding="utf-8") as fh:
        json.dump(entries, fh, ensure_ascii=False, indent=2)


def _export_as_csv(entries: List[Dict[str, Any]], dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if not entries:
        return
    fieldnames = list(entries[0].keys())
    with dest.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(entries)


def log_phase_entry(
    *,
    project: str,
    session_id: Optional[str],
    phase: str,
    model: str,
    prompt_tokens: int,
    completion_tokens: int,
    notes: Optional[str],
    baseline_tokens: Optional[int],
    baseline_model: str,
    log_dir: str = DEFAULT_LOG_DIR,
    export_json: Optional[str] = None,
    export_csv: Optional[str] = None,
) -> Path:
    project_path = _ensure_project_dir(Path(project))
    log_path = _get_log_dir(project_path, log_dir)
    session = session_id or datetime.now().strftime("%Y%m%dT%H%M%S")
    session_file = _session_file(log_path, session)

    total = _total_tokens(prompt_tokens, completion_tokens)
    entry: Dict[str, Any] = {
        "project": str(project_path),
        "session_id": session,
        "phase": phase,
        "model": model,
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "total_tokens": total,
        "baseline_model": baseline_model,
        "baseline_tokens": baseline_tokens,
        "cost_per_1k": MODEL_COSTS_PER_1K.get(model, MODEL_COSTS_PER_1K["Sonnet"]),
        "cost_usd": _cost_usd(model, total),
        "notes": notes or "",
        "recorded_at": datetime.utcnow().isoformat() + "Z",
    }

    _append_entry(entry, session_file)

    entries = _read_entries(session_file)
    if export_json:
        _export_as_json(entries, Path(export_json))
    if export_csv:
        _export_as_csv(entries, Path(export_csv))

    return session_file


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Log Claude phase token usage.")
    parser.add_argument("--project", default=".", help="Project root (default: current dir)")
    parser.add_argument("--session", help="Optional session identifier")
    parser.add_argument("--phase", required=True, help="Phase name (e.g., Task assessment)")
    parser.add_argument("--model", required=True, help="Model used for this phase")
    parser.add_argument("--prompt-tokens", type=int, default=0)
    parser.add_argument("--completion-tokens", type=int, default=0)
    parser.add_argument("--notes", help="Optional notes about the phase")
    parser.add_argument("--baseline-tokens", type=int, help="Tokens Sonnet would have consumed")
    parser.add_argument(
        "--baseline-model",
        default="Sonnet",
        help="Baseline model to compare against when baseline-tokens missing",
    )
    parser.add_argument("--log-dir", default=DEFAULT_LOG_DIR, help="Subfolder for logs")
    parser.add_argument("--export-json", help="Write all session rows to a JSON file")
    parser.add_argument("--export-csv", help="Write all session rows to a CSV file")
    return parser.parse_args()


def main() -> None:
    args = _parse_args()
    log_phase_entry(
        project=args.project,
        session_id=args.session,
        phase=args.phase,
        model=args.model,
        prompt_tokens=args.prompt_tokens,
        completion_tokens=args.completion_tokens,
        notes=args.notes,
        baseline_tokens=args.baseline_tokens,
        baseline_model=args.baseline_model,
        log_dir=args.log_dir,
        export_json=args.export_json,
        export_csv=args.export_csv,
    )


if __name__ == "__main__":
    main()
