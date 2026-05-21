import json
import os
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).parent / ".env")

from database import (
    get_action_stats,
    get_recurring_tags,
    get_recent_insights,
    get_saves_by_day,
    get_saves_with_insights,
    get_topic_velocity,
    get_topic_timeline,
    get_prediction_sources,
)
from trends import generate_trend_takeaways, generate_focus_predictions


def generate_insights_dashboard():
    date_str = datetime.now().strftime("%A, %B %d %Y")
    time_str = datetime.now().strftime("%H:%M")

    # --- Data ---
    stats = get_action_stats(days=7)
    not_acted = max(0, stats["saves"] - stats["acted"])
    action_rate_str = (
        "{}%".format(round(stats["acted"] / stats["saves"] * 100))
        if stats["saves"]
        else "—"
    )

    # Get remedy count
    try:
        from remedies import get_remedy_count

        pending_remedies = get_remedy_count()
    except Exception:
        pending_remedies = 0

    # Get ailment frequency for chart
    try:
        from remedies import get_ailment_frequency

        ailment_freq = get_ailment_frequency(days=7)
    except Exception:
        ailment_freq = {}
    ailment_labels_json = json.dumps(list(ailment_freq.keys())[:5])
    ailment_values_json = json.dumps(list(ailment_freq.values())[:5])

    if ailment_freq:
        ailment_chart_html = f"""
        <div class="glass-card">
            <p class="card-label">🩺 Agent Health Trends</p>
            <p class="chart-label">Top ailments (7 days)</p>
            <canvas id="ailmentChart"></canvas>
        </div>"""
    else:
        ailment_chart_html = ""

    # Get bot frequency
    try:
        from remedies import get_bot_frequency

        bot_freq = get_bot_frequency(days=7)
    except Exception:
        bot_freq = {}
    bot_labels_json = json.dumps(list(bot_freq.keys())[:5])
    bot_values_json = json.dumps(list(bot_freq.values())[:5])

    if bot_freq:
        bot_chart_html = f"""
        <div class="glass-card">
            <p class="card-label">🤖 Bot Issues</p>
            <p class="chart-label">Issues by bot (7 days)</p>
            <canvas id="botChart"></canvas>
        </div>"""
    else:
        bot_chart_html = ""

    # Get clinic failure type breakdown
    failure_breakdown = {}
    failure_labels_json = "[]"
    failure_values_json = "[]"
    try:
        import asyncio
        from clinic_reader import get_failure_type_breakdown

        failure_breakdown = asyncio.run(get_failure_type_breakdown(days=7))
        if failure_breakdown:
            failure_labels_json = json.dumps(list(failure_breakdown.keys()))
            failure_values_json = json.dumps(list(failure_breakdown.values()))
    except Exception:
        pass

    saves_by_day = get_saves_by_day(days=14)
    saves_labels = list(saves_by_day.keys())
    saves_values = list(saves_by_day.values())

    tag_counts = get_recurring_tags(days=14, min_count=1)
    top_tags = sorted(tag_counts.items(), key=lambda x: x[1], reverse=True)[:10]
    tag_labels = [t[0] for t in top_tags]
    tag_values = [t[1] for t in top_tags]

    saves = get_saves_with_insights(days=14)

    recent_insights = get_recent_insights(days=7)
    trend_items = [
        i
        for i in recent_insights
        if i.title
        and i.title
        not in (
            "Unknown item",
            "Instagram Reel",
            "Instagram Post",
            "LinkedIn Post",
            "Image Analysis",
        )
    ][:5]

    # --- Topic velocity & trend takeaways ---
    topic_velocity = get_topic_velocity(days=7)
    velocity_html = ""
    if topic_velocity:
        sorted_velocity = sorted(
            topic_velocity.items(), key=lambda x: x[1]["current"], reverse=True
        )[:6]
        velocity_rows = ""
        for tag, data in sorted_velocity:
            arrow = (
                "↑"
                if data["velocity"] == "rising"
                else "↓"
                if data["velocity"] == "falling"
                else "→"
            )
            color_class = (
                "vel-rising"
                if data["velocity"] == "rising"
                else "vel-falling"
                if data["velocity"] == "falling"
                else "vel-stable"
            )
            velocity_rows += f"""
            <div class="velocity-row">
                <span class="velocity-tag">{tag}</span>
                <span class="velocity-arrow {color_class}">{arrow}</span>
                <span class="velocity-count">{data["current"]} <small>vs {data["previous"]}</small></span>
            </div>"""
        velocity_html = f"""
        <div class="glass-card">
            <p class="card-label">✦ Topic Velocity</p>
            <p class="card-title">This Week vs Last Week</p>
            {velocity_rows}
        </div>"""

    trend_takeaways = generate_trend_takeaways(topic_velocity, saves)

    # --- Topic timeline for line chart ---
    topic_timeline = get_topic_timeline(days=14)

    # Get top 5 tags from velocity for the chart
    top_5_tags = []
    if topic_velocity:
        top_5_tags = [
            t
            for t, d in sorted(
                topic_velocity.items(), key=lambda x: x[1]["current"], reverse=True
            )[:5]
        ]

    # Prepare chart data
    timeline_labels = list(topic_timeline.keys())
    timeline_datasets = []
    colors = ["#ff6eb4", "#6366f1", "#10b981", "#f59e0b", "#ef4444"]
    for i, tag in enumerate(top_5_tags):
        values = [topic_timeline.get(d, {}).get(tag, 0) for d in timeline_labels]
        timeline_datasets.append(
            {
                "label": tag,
                "data": values,
                "borderColor": colors[i % len(colors)],
                "backgroundColor": colors[i % len(colors)] + "33",
                "tension": 0.4,
                "fill": False,
            }
        )

    timeline_labels_short = [d[5:] for d in timeline_labels]  # Remove "2026-" prefix

    # --- Prediction sources & focus predictions ---
    prediction_sources = get_prediction_sources(days=14)
    focus_predictions = generate_focus_predictions(topic_velocity, prediction_sources)

    # --- Learning plan ---
    learning_plan_html = ""
    your_move = ""
    top_tag = tag_labels[0] if tag_labels else None
    if top_tag:
        try:
            from learning_paths import generate_learning_path

            path_result = generate_learning_path(top_tag)
            if path_result and path_result.get("path"):
                your_move = path_result.get("your_move", "")
                steps = path_result["path"][:5]
                steps_html = ""
                for i, step in enumerate(steps, 1):
                    resource = step.get("resource", "")
                    why_now = step.get("why_now", "")
                    trend_signal = step.get("trend_signal", "")
                    steps_html += f"""
                    <div class="learning-step">
                        <span class="step-num">{i}</span>
                        <div class="step-body">
                            <div class="step-resource">{resource}</div>
                            <div class="step-why">{why_now}</div>
                            {"<div class='step-signal'>📡 " + trend_signal + "</div>" if trend_signal else ""}
                        </div>
                    </div>"""
                learning_plan_html = f"""
                <div class="glass-card">
                    <p class="card-label">✦ Learning Plan</p>
                    <p class="card-title">Focus: {top_tag}</p>
                    {steps_html}
                </div>"""
        except Exception:
            pass

    # --- What to do today ---
    top_unacted = next((s for s in saves if not s["acted"] and s["title"]), None)
    what_to_do_html = ""
    if your_move or top_unacted:
        top_save_html = ""
        if top_unacted:
            top_save_html = f"""
            <div class="todo-save">
                <div class="todo-save-label">TOP UNACTED SAVE</div>
                <div class="todo-save-title">{top_unacted["title"] or top_unacted["content"][:80]}</div>
                {"<div class='todo-save-why'>" + top_unacted["why_interesting"] + "</div>" if top_unacted["why_interesting"] else ""}
                {"<a href='" + top_unacted["url"] + "' target='_blank' class='todo-link'>↗ Open</a>" if top_unacted["url"] else ""}
            </div>"""
        your_move_html = ""
        if your_move:
            your_move_html = f'<div class="your-move"><span class="your-move-label">ONE THING TO DO TODAY</span>{your_move}</div>'
        what_to_do_html = f"""
        <div class="glass-card what-to-do">
            <p class="card-label">✦ Today's Focus</p>
            {your_move_html}
            {top_save_html}
        </div>"""

    # --- Trending insights cards ---
    trends_html = ""
    for item in trend_items:
        tags = []
        try:
            tags = json.loads(item.tags_json or "[]")
        except Exception:
            pass
        tag_pills = "".join(f'<span class="tag-pill">{t}</span>' for t in tags[:4])
        trends_html += f"""
        <div class="insight-row">
            <div class="insight-title">{item.title or ""}</div>
            <div class="insight-why">{item.why_interesting or item.summary or ""}</div>
            <div class="tag-row">{tag_pills}</div>
        </div>"""

    # --- Format trend takeaways for HTML ---
    takeaways_html = ""
    if trend_takeaways:
        takeaway_lines = [l.strip() for l in trend_takeaways.split("\n") if l.strip()]
        for line in takeaway_lines:
            takeaways_html += f"<p class='takeaway-line'>{line}</p>"

    # --- Format focus predictions for HTML ---
    predictions_html = ""
    if focus_predictions:
        pred_lines = [l.strip() for l in focus_predictions.split("\n") if l.strip()]
        for line in pred_lines:
            predictions_html += f"<p class='prediction-line'>{line}</p>"

    # --- Saves cards ---
    saves_cards_html = ""
    for s in saves:
        tag_pills = "".join(f'<span class="tag-pill">{t}</span>' for t in s["tags"][:5])
        acted_badge = (
            '<span class="acted-badge">✅ Acted</span>'
            if s["acted"]
            else '<span class="pending-badge">⏳ Pending</span>'
        )
        title = s["title"] or s["content"][:80].replace("\n", " ")
        summary = s["summary"] or ""
        why = s["why_interesting"] or ""
        url_html = (
            f'<a href="{s["url"]}" target="_blank" class="save-link">↗ Source</a>'
            if s["url"]
            else ""
        )
        saves_cards_html += f"""
        <div class="save-card" data-acted='{"true" if s["acted"] else "false"}'>
            <div class="save-card-header">
                <span class="save-date">{s["date"]}</span>
                {acted_badge}
                {url_html}
            </div>
            <div class="save-title">{title}</div>
            {"<div class='save-summary'>" + summary + "</div>" if summary else ""}
            {"<div class='save-why'><strong>Why:</strong> " + why + "</div>" if why else ""}
            <div class="tag-row">{tag_pills}</div>
        </div>"""

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>🧠 Insights — {date_str}</title>
    <link href="https://fonts.googleapis.com/css2?family=Playfair+Display:ital,wght@0,400;0,700;1,400&family=DM+Sans:wght@300;400;500&display=swap" rel="stylesheet">
    <script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
    <style>
        :root {{
            --bg: #fdf6f0; --bg2: #fce4ec;
            --glass: rgba(255,255,255,0.45);
            --glass-border: rgba(255,255,255,0.7);
            --text: #2d1f2e; --text-muted: #8a7090;
            --accent: #e91e8c; --accent2: #ff6eb4;
            --card-shadow: 0 8px 32px rgba(233,30,140,0.08);
            --blob1: #ffd6e7; --blob2: #fce4ec; --blob3: #f8bbd0;
            --green: #4caf50;
        }}
        [data-theme="dark"] {{
            --bg: #0f0a14; --bg2: #1a0f1f;
            --glass: rgba(30,15,40,0.6);
            --glass-border: rgba(255,110,180,0.15);
            --text: #f5e6f0; --text-muted: #9e7aaa;
            --accent: #ff6eb4; --accent2: #e91e8c;
            --card-shadow: 0 8px 32px rgba(255,110,180,0.08);
            --blob1: #2d0f2e; --blob2: #1f0a2a; --blob3: #3d1545;
        }}
        * {{ margin: 0; padding: 0; box-sizing: border-box; }}
        body {{ font-family: 'DM Sans', sans-serif; font-size: 15px; background: var(--bg); color: var(--text); min-height: 100vh; overflow-x: hidden; transition: all 0.4s ease; line-height: 1.6; }}
        .bg-blobs {{ position: fixed; inset: 0; z-index: 0; overflow: hidden; pointer-events: none; }}
        .blob {{ position: absolute; border-radius: 50%; filter: blur(80px); opacity: 0.5; animation: float 8s ease-in-out infinite; }}
        .blob-1 {{ width: 500px; height: 500px; background: var(--blob1); top: -100px; left: -100px; }}
        .blob-2 {{ width: 400px; height: 400px; background: var(--blob2); top: 40%; right: -80px; animation-delay: 3s; }}
        .blob-3 {{ width: 350px; height: 350px; background: var(--blob3); bottom: -80px; left: 30%; animation-delay: 6s; }}
        @keyframes float {{ 0%, 100% {{ transform: translateY(0) scale(1); }} 50% {{ transform: translateY(-30px) scale(1.05); }} }}
        .container {{ position: relative; z-index: 1; max-width: 880px; margin: 0 auto; padding: 40px 24px; }}
        header {{ display: flex; justify-content: space-between; align-items: flex-start; margin-bottom: 36px; }}
        .header-left h1 {{ font-family: 'Playfair Display', serif; font-size: 40px; font-weight: 700; line-height: 1.1; background: linear-gradient(135deg, var(--accent), var(--accent2)); -webkit-background-clip: text; -webkit-text-fill-color: transparent; background-clip: text; }}
        .date-badge {{ margin-top: 8px; font-size: 12px; color: var(--text-muted); letter-spacing: 1px; text-transform: uppercase; }}
        .theme-toggle {{ background: var(--glass); border: 1px solid var(--glass-border); backdrop-filter: blur(12px); border-radius: 50px; padding: 8px 16px; cursor: pointer; font-size: 13px; color: var(--text); font-family: 'DM Sans', sans-serif; transition: all 0.3s; }}
        .theme-toggle:hover {{ border-color: var(--accent); color: var(--accent); }}

        /* Stat boxes */
        .stat-row {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 16px; margin-bottom: 24px; }}
        .stat-box {{ background: var(--glass); border: 1px solid var(--glass-border); backdrop-filter: blur(12px); border-radius: 20px; padding: 24px; text-align: center; }}
        .stat-number {{ font-family: 'Playfair Display', serif; font-size: 40px; color: var(--accent); font-weight: 700; line-height: 1; }}
        .stat-label {{ font-size: 11px; color: var(--text-muted); margin-top: 6px; text-transform: uppercase; letter-spacing: 1px; }}

        /* Glass card */
        .glass-card {{ background: var(--glass); border: 1px solid var(--glass-border); backdrop-filter: blur(20px); -webkit-backdrop-filter: blur(20px); border-radius: 24px; padding: 32px; margin-bottom: 24px; box-shadow: var(--card-shadow); animation: fadeUp 0.5s ease both; }}
        .card-label {{ font-size: 11px; font-weight: 500; letter-spacing: 3px; text-transform: uppercase; color: var(--accent); margin-bottom: 12px; }}
        .card-title {{ font-family: 'Playfair Display', serif; font-size: 22px; font-weight: 700; margin-bottom: 20px; }}

        /* What to do today */
        .what-to-do {{ border-left: 3px solid var(--accent); }}
        .your-move {{ background: rgba(233,30,140,0.08); border: 1px solid rgba(233,30,140,0.2); border-radius: 16px; padding: 20px 24px; margin-bottom: 20px; font-size: 16px; line-height: 1.7; }}
        .your-move-label {{ display: block; font-size: 10px; font-weight: 600; letter-spacing: 3px; text-transform: uppercase; color: var(--accent); margin-bottom: 8px; }}
        .todo-save {{ border-top: 1px solid var(--glass-border); padding-top: 20px; }}
        .todo-save-label {{ font-size: 10px; font-weight: 600; letter-spacing: 3px; text-transform: uppercase; color: var(--text-muted); margin-bottom: 8px; }}
        .todo-save-title {{ font-size: 17px; font-weight: 600; margin-bottom: 8px; }}
        .todo-save-why {{ font-size: 14px; color: var(--text-muted); line-height: 1.6; margin-bottom: 12px; }}
        .todo-link {{ color: var(--accent); text-decoration: none; font-size: 13px; font-weight: 500; }}

        /* Trends */
        .insight-row {{ padding: 18px 0; border-bottom: 1px solid var(--glass-border); }}
        .insight-row:last-child {{ border-bottom: none; }}
        .insight-title {{ font-size: 16px; font-weight: 600; margin-bottom: 6px; }}
        .insight-why {{ font-size: 14px; color: var(--text-muted); line-height: 1.6; margin-bottom: 8px; }}

        /* Tags */
        .tag-row {{ display: flex; flex-wrap: wrap; gap: 6px; margin-top: 8px; }}
        .tag-pill {{ font-size: 10px; font-weight: 500; letter-spacing: 1px; text-transform: uppercase; background: rgba(233,30,140,0.08); color: var(--accent); border: 1px solid rgba(233,30,140,0.18); border-radius: 50px; padding: 3px 10px; }}

        /* Topic velocity */
        .velocity-row {{ display: flex; align-items: center; gap: 12px; padding: 10px 0; border-bottom: 1px solid var(--glass-border); }}
        .velocity-row:last-child {{ border-bottom: none; }}
        .velocity-tag {{ font-weight: 600; font-size: 14px; flex: 1; }}
        .velocity-arrow {{ font-size: 16px; font-weight: 700; width: 24px; text-align: center; }}
        .vel-rising {{ color: #10b981; }}
        .vel-falling {{ color: #ef4444; }}
        .vel-stable {{ color: #6b7280; }}
        .velocity-count {{ font-size: 13px; color: var(--text-muted); }}
        .velocity-count small {{ font-size: 11px; opacity: 0.7; }}

        /* Trend takeaways */
        .takeaway-card {{ background: linear-gradient(135deg, rgba(233,30,140,0.06), rgba(99,102,241,0.06)); border-color: var(--accent); }}
        .takeaway-line {{ font-size: 15px; line-height: 1.7; margin-bottom: 12px; color: var(--text); }}
        .takeaway-line:last-child {{ margin-bottom: 0; }}

        /* Predictions */
        .prediction-card {{ background: linear-gradient(135deg, rgba(16,185,129,0.06), rgba(59,130,246,0.06)); border-color: #10b981; }}
        .prediction-line {{ font-size: 15px; line-height: 1.7; margin-bottom: 12px; color: var(--text); }}
        .prediction-line:last-child {{ margin-bottom: 0; }}

        /* Charts */
        .charts-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 32px; align-items: start; }}
        .chart-label {{ font-size: 11px; text-transform: uppercase; letter-spacing: 2px; color: var(--accent); margin-bottom: 12px; }}

        /* Learning plan */
        .learning-step {{ display: flex; gap: 16px; margin-bottom: 20px; }}
        .step-num {{ flex-shrink: 0; width: 28px; height: 28px; border-radius: 50%; background: var(--accent); color: white; display: flex; align-items: center; justify-content: center; font-size: 13px; font-weight: 700; margin-top: 2px; }}
        .step-body {{ flex: 1; }}
        .step-resource {{ font-size: 15px; font-weight: 600; margin-bottom: 4px; }}
        .step-why {{ font-size: 14px; color: var(--text-muted); line-height: 1.6; }}
        .step-signal {{ font-size: 12px; color: var(--accent); margin-top: 4px; }}

        /* Saves archive */
        .filters {{ display: flex; gap: 8px; margin-bottom: 20px; flex-wrap: wrap; }}
        .filter-btn {{ padding: 7px 18px; border-radius: 50px; font-size: 13px; cursor: pointer; border: 1px solid var(--glass-border); background: transparent; color: var(--text-muted); font-family: 'DM Sans', sans-serif; transition: all 0.2s; }}
        .filter-btn.active, .filter-btn:hover {{ background: var(--accent); color: white; border-color: var(--accent); }}
        .saves-list {{ display: flex; flex-direction: column; gap: 12px; max-height: 640px; overflow-y: auto; padding-right: 4px; }}
        .save-card {{ background: var(--glass); border: 1px solid var(--glass-border); border-radius: 16px; padding: 18px; transition: border-color 0.2s; }}
        .save-card:hover {{ border-color: var(--accent); }}
        .save-card.hidden {{ display: none; }}
        .save-card-header {{ display: flex; align-items: center; gap: 10px; margin-bottom: 10px; }}
        .save-date {{ font-size: 12px; color: var(--text-muted); }}
        .save-link {{ color: var(--accent); text-decoration: none; margin-left: auto; font-size: 13px; }}
        .save-title {{ font-size: 16px; font-weight: 600; margin-bottom: 6px; }}
        .save-summary {{ font-size: 14px; color: var(--text-muted); line-height: 1.6; margin-bottom: 6px; }}
        .save-why {{ font-size: 13px; color: var(--text-muted); line-height: 1.5; margin-bottom: 8px; font-style: italic; }}
        .acted-badge {{ font-size: 11px; background: rgba(76,175,80,0.12); color: var(--green); border: 1px solid rgba(76,175,80,0.25); border-radius: 50px; padding: 3px 10px; }}
        .pending-badge {{ font-size: 11px; background: rgba(233,30,140,0.08); color: var(--accent); border: 1px solid rgba(233,30,140,0.18); border-radius: 50px; padding: 3px 10px; }}

        footer {{ text-align: center; padding: 40px 0 20px; font-size: 12px; color: var(--text-muted); }}
        @keyframes fadeUp {{ from {{ opacity: 0; transform: translateY(16px); }} to {{ opacity: 1; transform: translateY(0); }} }}
        .glass-card:nth-child(2) {{ animation-delay: 0.05s; }}
        .glass-card:nth-child(3) {{ animation-delay: 0.1s; }}
        .glass-card:nth-child(4) {{ animation-delay: 0.15s; }}
        .glass-card:nth-child(5) {{ animation-delay: 0.2s; }}
    </style>
</head>
<body>
    <div class="bg-blobs">
        <div class="blob blob-1"></div>
        <div class="blob blob-2"></div>
        <div class="blob blob-3"></div>
    </div>

    <div class="container">
        <header>
            <div class="header-left">
                <h1>🧠 Your <em>Insights</em><br>Dashboard</h1>
                <p class="date-badge">📅 {date_str} · {time_str}</p>
            </div>
            <button class="theme-toggle" onclick="toggleTheme()">🌙 Dark mode</button>
        </header>

        <!-- 1. Stats -->
        <div class="stat-row">
            <div class="stat-box">
                <div class="stat-number">{stats["saves"]}</div>
                <div class="stat-label">Saved (7 days)</div>
            </div>
            <div class="stat-box">
                <div class="stat-number">{stats["acted"]}</div>
                <div class="stat-label">Acted on</div>
            </div>
            <div class="stat-box">
                <div class="stat-number">{action_rate_str}</div>
                <div class="stat-label">Action rate</div>
            </div>
            <div class="stat-box">
                <div class="stat-number">{pending_remedies}</div>
                <div class="stat-label">🩺 Remedies</div>
            </div>
        </div>

        <!-- 2. What to do today -->
        {what_to_do_html}

        <!-- 3. Topic velocity -->
        {velocity_html}

        <!-- 4. Agent Health Trends -->
        {ailment_chart_html}

        <!-- 5. Bot Issues -->
        {bot_chart_html}

        <!-- 6. Trend takeaways -->
        {
        ""
        if not takeaways_html
        else f'''
        <div class="glass-card takeaway-card">
            <p class="card-label">✦ Trend Insights</p>
            {takeaways_html}
        </div>'''
    }

        <!-- What's Next: Predictions -->
        {
        ""
        if not predictions_html
        else f'''
        <div class="glass-card prediction-card">
            <p class="card-label">✦ What's Coming</p>
            <p class="card-title">Based on specialist predictions</p>
            {predictions_html}
        </div>'''
    }

        <!-- 5. Trends & patterns -->
        {
        ""
        if not trends_html
        else f'''
        <div class="glass-card">
            <p class="card-label">✦ Trends &amp; Patterns</p>
            <p class="card-title">What keeps coming up this week</p>
            {trends_html}
        </div>'''
    }

        <!-- 4. Learning plan -->
        {learning_plan_html}

        <!-- 5. Activity charts -->
        <div class="glass-card">
            <p class="card-label">✦ Activity</p>
            <div class="charts-grid">
                <div>
                    <p class="chart-label">Saves per day (14d)</p>
                    <canvas id="savesChart"></canvas>
                </div>
                <div>
                    <p class="chart-label">Topic momentum (14d)</p>
                    <canvas id="topicLineChart"></canvas>
                </div>
            </div>
            <div style="margin-top: 24px;">
                <p class="chart-label">Top topics (14d)</p>
                <canvas id="tagsChart"></canvas>
            </div>
        </div>

        <!-- 6. Saves archive -->
        <div class="glass-card">
            <p class="card-label">✦ Saves Archive</p>
            <p class="card-title">Last 14 days</p>
            <div class="filters">
                <button class="filter-btn active" onclick="filterSaves('all', this)">All ({
        len(saves)
    })</button>
                <button class="filter-btn" onclick="filterSaves('pending', this)">Pending ({
        sum(1 for s in saves if not s["acted"])
    })</button>
                <button class="filter-btn" onclick="filterSaves('acted', this)">Acted ({
        sum(1 for s in saves if s["acted"])
    })</button>
            </div>
            <div class="saves-list" id="savesList">
                {saves_cards_html}
            </div>
        </div>

        <footer>Made with 💗 · Powered by LangChain + Groq · AIBriefing</footer>
    </div>

    <script>
        function toggleTheme() {{
            const html = document.documentElement;
            const btn = document.querySelector('.theme-toggle');
            if (html.getAttribute('data-theme') === 'dark') {{
                html.removeAttribute('data-theme');
                btn.textContent = '🌙 Dark mode';
            }} else {{
                html.setAttribute('data-theme', 'dark');
                btn.textContent = '☀️ Light mode';
            }}
        }}

        function filterSaves(mode, el) {{
            document.querySelectorAll('.filter-btn').forEach(b => b.classList.remove('active'));
            el.classList.add('active');
            document.querySelectorAll('.save-card').forEach(card => {{
                const acted = card.dataset.acted === 'true';
                if (mode === 'all') card.classList.remove('hidden');
                else if (mode === 'acted') card.classList.toggle('hidden', !acted);
                else if (mode === 'pending') card.classList.toggle('hidden', acted);
            }});
        }}

        new Chart(document.getElementById('savesChart').getContext('2d'), {{
            type: 'bar',
            data: {{
                labels: {saves_labels},
                datasets: [{{ data: {
        saves_values
    }, backgroundColor: '#e91e8c99', borderColor: '#e91e8c', borderWidth: 1, borderRadius: 4 }}]
            }},
            options: {{ responsive: true, plugins: {{ legend: {{ display: false }} }}, scales: {{ x: {{ ticks: {{ maxRotation: 45, font: {{ size: 9 }} }} }}, y: {{ beginAtZero: true, ticks: {{ stepSize: 1 }} }} }} }}
        }});

        {
        ""
        if not timeline_datasets
        else f'''
        new Chart(document.getElementById('topicLineChart').getContext('2d'), {{
            type: 'line',
            data: {{
                labels: {timeline_labels_short},
                datasets: {json.dumps(timeline_datasets)}
            }},
            options: {{ responsive: true, plugins: {{ legend: {{ display: true, position: 'bottom', labels: {{ boxWidth: 12, padding: 15, font: {{ size: 10 }} }} }} }}, scales: {{ x: {{ ticks: {{ maxRotation: 45, font: {{ size: 9 }} }} }}, y: {{ beginAtZero: true, ticks: {{ stepSize: 1 }} }} }} }}
        }});
        '''
    }

        new Chart(document.getElementById('tagsChart').getContext('2d'), {{
            type: 'bar',
            data: {{
                labels: {tag_labels},
                datasets: [{{ data: {
        tag_values
    }, backgroundColor: '#ff6eb499', borderColor: '#ff6eb4', borderWidth: 1, borderRadius: 4 }}]
            }},
            options: {{ indexAxis: 'y', responsive: true, plugins: {{ legend: {{ display: false }} }}, scales: {{ x: {{ beginAtZero: true, ticks: {{ stepSize: 1 }} }}, y: {{ ticks: {{ font: {{ size: 11 }} }} }} }} }}
        }});
        
        {
        ""
        if not ailment_freq
        else f'''
        new Chart(document.getElementById('ailmentChart').getContext('2d'), {{
            type: 'bar',
            data: {{
                labels: {ailment_labels_json},
                datasets: [{{ data: {ailment_values_json}, backgroundColor: '#00d4ff99', borderColor: '#00d4ff', borderWidth: 1, borderRadius: 4 }}]
            }},
            options: {{ responsive: true, plugins: {{ legend: {{ display: false }} }}, scales: {{ x: {{ ticks: {{ maxRotation: 45, font: {{ size: 9 }} }} }}, y: {{ beginAtZero: true, ticks: {{ stepSize: 1 }} }} }}
        }});
        '''
    }
    
    {{
    ""
    if not bot_freq
    else f'''
    new Chart(document.getElementById('botChart').getContext('2d'), {{
        type: 'bar',
        data: {{
            labels: {bot_labels_json},
            datasets: [{{ data: {bot_values_json}, backgroundColor: '#ff6eb499', borderColor: '#ff6eb4', borderWidth: 1, borderRadius: 4 }}]
        }},
        options: {{ indexAxis: 'y', responsive: true, plugins: {{ legend: {{ display: false }} }}, scales: {{ x: {{ beginAtZero: true, ticks: {{ stepSize: 1 }} }}, y: {{ ticks: {{ font: {{ size: 11 }} }} }} }}
    }});
    '''
    }}
    </script>
</body>
</html>"""

    return html


def save_insights_dashboard(html=None):
    if html is None:
        html = generate_insights_dashboard()
    output_path = "/Users/francescawright/Documents/AIBriefing/insights.html"
    with open(output_path, "w") as f:
        f.write(html)
    print(f"✅ Insights dashboard saved to {output_path}")
    os.system(f"open {output_path}")
    return output_path


if __name__ == "__main__":
    save_insights_dashboard()
