# Phase logging + savings reporter

Drop `phase_logging` into any Claude project to capture how many tokens each
Pre-Build phase consumes, compare them to a Sonnet baseline, and export the
small data for reuse.

## Logging phases

Use the CLI after each CLAUDE.md step (task-optimizer, planning, execution,
etc.):

```bash
phase_logger \
  --phase "Task assessment" \
  --model Haiku \
  --prompt-tokens 120 \
  --completion-tokens 45 \
  --baseline-model Sonnet \
  --baseline-tokens 400 \
  --notes "Haiku locked the plan"
```

The tool writes JSONL rows into `<project>/phase_logs/session_<session>.jsonl`
and derives total tokens/costs using the Haiku/Sonnet/Opus price map. Pass
`--export-json` or `--export-csv` when you need a portable snapshot for another
repo.

## Reporting savings

Once you have the session logs, run the reporter to compare against the
Sonnet baseline:

```bash
phase_reporter --session 20260402T101530 --output-format table
```

When a record does not include `baseline_tokens`, the reporter falls back to the
baseline model's average tokens. It prints total tokens, cost, and a `% savings`
line alongside each phase's actual vs. baseline comparison.

## Reuse

Because everything lives under `phase_logs`, you can copy the folder into any
other project, point the CLI at that directory with `--project`, and the
reporter works verbatim. The JSON/CSV exports are simple lists of the same rows
if you need to embed them in a write-up or share with teammates.
