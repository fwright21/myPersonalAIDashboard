# Phase 12 - Hosting + Auto-Update Wiring

**Routing:** `dockerfile` / `ci_cd` tag → mistralai/codestral-22b-instruct-v0.1 via NIM (free-first; verified working)
**Effort:** Low — standard Railway/Fly deploy pattern; config from spec
**Output:** Deployed public site on Railway or Fly.io; launchd job wires coverage, topic, aggregation, claim, and private career-signal refresh post-ingestion

---

## Objective

Get Ground AI webfront publicly accessible. Connect it to the local AiBriefing ingestion pipeline so topics auto-update after each ingest cycle. Minimum viable: a real URL, self-updating daily.

---

## Architecture decision: split deployment

```
Local machine (Mac):
  AiBriefing ingestion pipeline (existing launchd schedule)
  → briefing.py runs hourly
  → backfill_coverage_items() normalizes new raw/prediction rows
  → detect_topics_from_recent_items() runs after coverage backfill
  → refresh_aggregations() runs after detect
  → refresh_claims() updates claim/evidence verdicts
  → refresh_career_impact_signals() updates private career signals
  → aibriefing.db updated in place

Cloud (Railway or Fly.io):
  ground_ai_web/ FastAPI app
  → reads aibriefing.db from mounted volume or synced copy
  → public routes enabled
  → /career disabled unless auth/local-only mode is configured
```

**DB sync strategy (v1):** Push updated `aibriefing.db` to cloud after each ingestion cycle (rsync to cloud volume or a daily cron push). Not real-time — acceptable for a daily-cadence site.

Alternative (simpler for v1): **Cloudflare Tunnel** — expose webfront running on local machine directly via a public URL. No cloud deployment needed. Zero cost, zero sync issue. Downside: site goes down when machine is off.

**Recommended v1 path:** Cloudflare Tunnel first (fastest to ship, zero ops). Migrate to Railway if availability becomes a problem.

---

## Option A: Cloudflare Tunnel (recommended v1)

### Setup

```bash
# Install cloudflared
brew install cloudflared

# Authenticate
cloudflared tunnel login

# Create tunnel
cloudflared tunnel create ground-ai

# Configure tunnel
cat > ~/.cloudflared/config.yml << 'EOF'
tunnel: <tunnel-id>
credentials-file: /Users/francescawright/.cloudflared/<tunnel-id>.json

ingress:
  - hostname: groundai.yourdomain.com
    service: http://localhost:8080
  - service: http_status:404
EOF

# Route DNS
cloudflared tunnel route dns ground-ai groundai.yourdomain.com

# Run tunnel
cloudflared tunnel run ground-ai
```

### launchd plist for tunnel autostart

```xml
<!-- ~/Library/LaunchAgents/com.groundai.tunnel.plist -->
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>com.groundai.tunnel</string>
  <key>ProgramArguments</key>
  <array>
    <string>/opt/homebrew/bin/cloudflared</string>
    <string>tunnel</string>
    <string>run</string>
    <string>ground-ai</string>
  </array>
  <key>RunAtLoad</key>
  <true/>
  <key>KeepAlive</key>
  <true/>
  <key>StandardOutPath</key>
  <string>/tmp/groundai-tunnel.log</string>
  <key>StandardErrorPath</key>
  <string>/tmp/groundai-tunnel-err.log</string>
</dict>
</plist>
```

```bash
launchctl load ~/Library/LaunchAgents/com.groundai.tunnel.plist
```

### launchd plist for webfront autostart

```xml
<!-- ~/Library/LaunchAgents/com.groundai.web.plist -->
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>com.groundai.web</string>
  <key>ProgramArguments</key>
  <array>
    <string>/usr/local/bin/uvicorn</string>
    <string>ground_ai_web.app:app</string>
    <string>--host</string>
    <string>127.0.0.1</string>
    <string>--port</string>
    <string>8080</string>
  </array>
  <key>WorkingDirectory</key>
  <string>/Users/francescawright/Documents/AiBriefing</string>
  <key>RunAtLoad</key>
  <true/>
  <key>KeepAlive</key>
  <true/>
  <key>EnvironmentVariables</key>
  <dict>
    <key>PYTHONPATH</key>
    <string>/Users/francescawright/Documents/AiBriefing</string>
  </dict>
  <key>StandardOutPath</key>
  <string>/tmp/groundai-web.log</string>
  <key>StandardErrorPath</key>
  <string>/tmp/groundai-web-err.log</string>
</dict>
</plist>
```

```bash
launchctl load ~/Library/LaunchAgents/com.groundai.web.plist
```

---

## Option B: Railway (cloud deployment)

Use if Cloudflare Tunnel availability is unacceptable (machine off = site down).

### `Dockerfile` (in `AiBriefing/` root)

```dockerfile
FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY ground_ai/ ./ground_ai/
COPY ground_ai_web/ ./ground_ai_web/

# DB is mounted as a volume at runtime — not baked in
ENV DB_PATH=/data/aibriefing.db

EXPOSE 8080
CMD ["uvicorn", "ground_ai_web.app:app", "--host", "0.0.0.0", "--port", "8080"]
```

### Railway setup

```bash
# Install Railway CLI
npm install -g @railway/cli
railway login

# Init project
cd AiBriefing
railway init

# Add volume for DB at /data
# → configure in Railway dashboard: Storage → Add Volume → mount at /data

# Deploy
railway up
```

### DB sync: local → Railway volume

```bash
# Add to briefing.py post-ingest (after aggregations refresh):
# Requires railway CLI installed on local machine

railway volume sync /path/to/aibriefing.db /data/aibriefing.db
```

Or use `rsync` to a DigitalOcean Spaces / S3 bucket as intermediary if Railway volume sync is too slow.

---

## Auto-update wiring in `briefing.py`

The complete addition to `briefing.py` (end of main ingestion function):

```python
def run_ground_ai_pipeline():
    """Runs after each AiBriefing ingestion cycle. Non-fatal if it fails."""
    try:
        from ground_ai.coverage import backfill_coverage_items
        from ground_ai.topics import detect_topics_from_recent_items
        from ground_ai.aggregator import refresh_aggregations
        from ground_ai.claims import refresh_claims
        from ground_ai.career import refresh_career_impact_signals

        coverage_result = backfill_coverage_items(days=14)
        logger.info(f"Ground AI coverage: {coverage_result}")

        result = detect_topics_from_recent_items(days=7)
        logger.info(f"Ground AI topics: {result}")

        agg_result = refresh_aggregations(updated_only=True)
        logger.info(f"Ground AI aggregations: {agg_result}")

        claim_result = refresh_claims(updated_only=True)
        logger.info(f"Ground AI claims: {claim_result}")

        career_result = refresh_career_impact_signals(updated_only=True)
        logger.info(f"Ground AI career signals: {career_result}")

    except ImportError:
        logger.debug("ground_ai module not installed, skipping")
    except Exception as e:
        logger.error(f"Ground AI pipeline error: {e}", exc_info=True)
        # Never raise — briefing must complete regardless
```

Call at end of `main()` in `briefing.py`:
```python
run_ground_ai_pipeline()
```

---

## Environment variables

```bash
# Required by webfront
DB_PATH=/Users/francescawright/Documents/AiBriefing/aibriefing.db  # local
# or
DB_PATH=/data/aibriefing.db  # Railway

# Optional
GROUND_AI_PORT=8080
LOG_LEVEL=info
```

Set in `.env` (not committed) or in Railway dashboard.

---

## Domain options

Current known availability (check before purchase):
- `aiground.io` — check
- `hypecheck.ai` — check
- `calibrated.ai` — check
- `groundai.io` — check

Cheap route: use Cloudflare Tunnel with a subdomain of an existing domain you own.

---

## Health check endpoint

Add to `app.py`:

```python
@app.get("/health")
async def health():
    with get_db() as db:
        topic_count = db.execute("SELECT COUNT(*) FROM topics WHERE status='active'").fetchone()[0]
    return {"status": "ok", "active_topics": topic_count}
```

Railway uses this for deploy health checks.

---

## Definition of done

- [ ] Site accessible on public URL (Cloudflare Tunnel or Railway)
- [ ] `GET /health` returns 200 with non-zero `active_topics`
- [ ] `briefing.py` runs Ground AI pipeline after ingestion — confirmed in logs
- [ ] Coverage backfill, topic detection, aggregation, claims, and career-signal refresh all run non-fatally
- [ ] New topics appear on site within 2 hours of first item ingestion
- [ ] Webfront and tunnel/app auto-restart on machine reboot (launchd plists loaded)
- [ ] No hardcoded local paths in `ground_ai_web/` (all via env vars or relative to repo root)
- [ ] `/career` is disabled on public deploy unless auth/local-only mode is explicitly configured
- [ ] `about` page live and accurate
