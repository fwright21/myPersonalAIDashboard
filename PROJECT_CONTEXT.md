# AIBriefing

## What this is
A personal AI briefing system that fetches content from HackerNews, Reddit, and other sources,
stores and embeds it in a local database, delivers daily/evening digests via Telegram bot,
and exposes a CLI chatbot (chat.py) to query the full knowledge base with semantic search.

## V2 Updates (March 31, 2026)
- Added `/acted` command to Telegram bot — track actions on saved items
- Added `chat.py progress` — 4-week action tracking
- Wired learning_paths.py into evening_digest.py — generates learning path for top tag
- Added Chart.js to dashboard.py — doughnut chart showing saves vs actions
- Added Relay.app webhook endpoint (commented out) — ready for LinkedIn/Instagram integration

## Key files
| File | Purpose |
|------|---------|
| `briefing.py` | Fetches content from HackerNews, Reddit etc. and generates the briefing |
| `telegram_bot.py` | Telegram bot — delivers briefings and handles user commands |
| `chat.py` | CLI chatbot to query the knowledge base (uses Groq + semantic search) |
| `database.py` | SQLAlchemy models and DB helpers — core data layer |
| `embeddings.py` | Generates and queries embeddings for semantic search |
| `evaluator.py` | Evaluates and scores saved resources |
| `learning_paths.py` | Generates learning paths from trending topics |
| `evening_digest.py` | Evening digest generation |
| `dashboard.py` | Visual dashboard for the briefing system |
| `video.py` | Video generation for briefings |
| `visualize_embeddings.py` | Embedding visualisation |
| `backfill_transcripts.py` | Backfills missing transcripts in the DB |
| `recover_messages.py` | Recovery utility for Telegram messages |
| `run_bot.sh` | Shell script to run the Telegram bot |
| `aibriefing.db` | SQLite database |

## Stack
- Python, LangChain (where applicable)
- Groq API (llama-3.3-70b-versatile) for LLM calls
- Google Gemini (genai) for image handling in Telegram bot
- SQLAlchemy + SQLite for storage
- Telegram Bot API
- Typer + Rich for CLI
- Chart.js for dashboard visualisations

## Current status
Active project. Core pipeline (fetch → store → embed → deliver) is working.
Telegram bot is running. chat.py is functional as a knowledge base query interface.
V2 action tracking features complete. Relay.app integration ready (webhook pending).

## Session history
| Date | What was done |
|------|--------------|
| 2026-03-26 | Created PROJECT_CONTEXT.md and master CLAUDE.md workflow system |
| 2026-03-31 | V2 updates: /acted command, progress tracking, learning paths wired in, Chart.js dashboard |
