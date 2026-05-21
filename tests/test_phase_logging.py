import json
from pathlib import Path

from phase_logging.phase_logger import log_phase_entry
from phase_logging.phase_reporter import summarize_entries


def test_log_phase_entry_writes_jsonl(tmp_path: Path) -> None:
    project_dir = tmp_path / "demo"
    session_file = log_phase_entry(
        project=str(project_dir),
        session_id="testsession",
        phase="Task assessment",
        model="Haiku",
        prompt_tokens=123,
        completion_tokens=77,
        notes="Planning",
        baseline_tokens=400,
        baseline_model="Sonnet",
    )

    assert session_file.exists()
    with session_file.open("r", encoding="utf-8") as fh:
        rows = [json.loads(line) for line in fh if line.strip()]

    assert len(rows) == 1
    row = rows[0]
    assert row["phase"] == "Task assessment"
    assert row["model"] == "Haiku"
    assert row["total_tokens"] == 200
    assert row["baseline_tokens"] == 400
    assert "cost_usd" in row
    assert row["cost_usd"] > 0


def test_summarize_entries_computes_savings() -> None:
    entries = [
        {
            "phase": "Planning",
            "model": "Haiku",
            "total_tokens": 300,
            "cost_usd": 0.003,
            "baseline_model": "Sonnet",
            "baseline_tokens": 900,
        },
        {
            "phase": "Execution",
            "model": "Sonnet",
            "total_tokens": 450,
            "cost_usd": 0.020,
            "baseline_model": "Sonnet",
            "baseline_tokens": 450,
        },
    ]
    summary = summarize_entries(entries, baseline_model="Sonnet")
    assert summary["total_actual_tokens"] == 750
    assert summary["total_baseline_tokens"] == 1350
    assert summary["savings_pct"] == round(1 - 750 / 1350, 4)
    assert summary["entry_count"] == 2
