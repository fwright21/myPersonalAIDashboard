from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from ground_ai_web.routes import home, topic, browse, sources, search, api, career

app = FastAPI(title="Ground AI", docs_url=None, redoc_url=None)

app.mount(
    "/static",
    StaticFiles(directory=str(Path(__file__).parent / "static")),
    name="static",
)

app.include_router(home.router)
app.include_router(topic.router)
app.include_router(browse.router)
app.include_router(sources.router)
app.include_router(search.router)
app.include_router(career.router)
app.include_router(api.router, prefix="/api")


# ---------------------------------------------------------------------------
# Jinja2 filters
# ---------------------------------------------------------------------------

def timeago(dt_str: str) -> str:
    if not dt_str:
        return ""
    try:
        dt = datetime.fromisoformat(str(dt_str).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        diff = datetime.now(timezone.utc) - dt
        s = int(diff.total_seconds())
        if s < 60:
            return "just now"
        if s < 3600:
            m = s // 60
            return f"{m} minute{'s' if m != 1 else ''} ago"
        if s < 86400:
            h = s // 3600
            return f"{h} hour{'s' if h != 1 else ''} ago"
        d = s // 86400
        if d < 30:
            return f"{d} day{'s' if d != 1 else ''} ago"
        mo = d // 30
        return f"{mo} month{'s' if mo != 1 else ''} ago"
    except Exception:
        return str(dt_str)


def dateformat(dt_str: str) -> str:
    if not dt_str:
        return ""
    try:
        dt = datetime.fromisoformat(str(dt_str).replace("Z", "+00:00"))
        return dt.strftime("%-d %B %Y")
    except Exception:
        return str(dt_str)


def domain_filter(url: str) -> str:
    try:
        return urlparse(url).netloc.lstrip("www.")
    except Exception:
        return ""


def truncate_filter(s: str, length: int = 30) -> str:
    if not s:
        return ""
    return s if len(s) <= length else s[: length - 1] + "\u2026"


FILTERS = {
    "timeago": timeago,
    "dateformat": dateformat,
    "domain": domain_filter,
    "truncate": truncate_filter,
}

# Register on every templates instance created by routers
for _route_module in [home, topic, browse, sources, search, career]:
    for k, v in FILTERS.items():
        _route_module.templates.env.filters[k] = v

# Shared templates for app-level routes (about)
_templates = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))
for k, v in FILTERS.items():
    _templates.env.filters[k] = v


# ---------------------------------------------------------------------------
# App-level routes
# ---------------------------------------------------------------------------

@app.get("/health")
async def health():
    from ground_ai_web.db import get_db
    with get_db() as db:
        active_topics = db.execute(
            "SELECT COUNT(*) FROM topics WHERE status = 'active'"
        ).fetchone()[0]
        active_claims = db.execute(
            """
            SELECT COUNT(*)
            FROM topic_claims tc
            JOIN topics t ON t.id = tc.topic_id
            WHERE t.status = 'active'
            """
        ).fetchone()[0]
    return {"status": "ok", "active_topics": active_topics, "active_claims": active_claims}


@app.get("/about", response_class=HTMLResponse)
async def about_page(request: Request):
    return _templates.TemplateResponse(request, "about.html")
