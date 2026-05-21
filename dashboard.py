from datetime import datetime, timedelta
import os
import markdown


def generate_dashboard(
    briefing_text, hn_stories, reddit_posts, youtube_videos, blog_posts
):
    from database import get_action_stats

    date_str = datetime.now().strftime("%A, %B %d %Y")
    time_str = datetime.now().strftime("%H:%M")

    # Get action stats for the chart
    stats = get_action_stats(days=7)
    not_acted = max(0, stats["saves"] - stats["acted"])

    from database import get_saves_by_day, get_recurring_tags
    saves_by_day = get_saves_by_day(days=14)
    saves_labels = list(saves_by_day.keys())
    saves_values = list(saves_by_day.values())

    tag_counts = get_recurring_tags(days=14, min_count=1)
    top_tags = sorted(tag_counts.items(), key=lambda x: x[1], reverse=True)[:10]
    tag_labels = [t[0] for t in top_tags]
    tag_values = [t[1] for t in top_tags]

    briefing_html = markdown.markdown(briefing_text)

    def source_cards(items, kind):
        html = ""
        for item in items[:5]:
            if kind == "hn":
                title = item["title"]
                url = item.get("url", "#")
                tag = f"HN ↑{item['score']}"
            elif kind == "reddit":
                title = item["title"]
                url = item["url"]
                tag = f"r/{item['subreddit']}"
            elif kind == "youtube":
                title = item["title"]
                url = item["url"]
                tag = item["channel"]
            elif kind == "blog":
                title = item["title"]
                url = item.get("url", "#")
                tag = item["source"]

            html += f"""
            <a href="{url}" target="_blank" class="source-card">
                <span class="source-tag">{tag}</span>
                <p class="source-title">{title}</p>
            </a>"""
        return html

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>✨ AI Briefing — {date_str}</title>
    <link href="https://fonts.googleapis.com/css2?family=Playfair+Display:ital,wght@0,400;0,700;1,400&family=DM+Sans:wght@300;400;500&display=swap" rel="stylesheet">
    <script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
    <style>
        :root {{
            --bg: #fdf6f0;
            --bg2: #fce4ec;
            --glass: rgba(255,255,255,0.45);
            --glass-border: rgba(255,255,255,0.7);
            --text: #2d1f2e;
            --text-muted: #8a7090;
            --accent: #e91e8c;
            --accent2: #ff6eb4;
            --card-shadow: 0 8px 32px rgba(233,30,140,0.08);
            --blob1: #ffd6e7;
            --blob2: #fce4ec;
            --blob3: #f8bbd0;
        }}

        [data-theme="dark"] {{
            --bg: #0f0a14;
            --bg2: #1a0f1f;
            --glass: rgba(30,15,40,0.6);
            --glass-border: rgba(255,110,180,0.15);
            --text: #f5e6f0;
            --text-muted: #9e7aaa;
            --accent: #ff6eb4;
            --accent2: #e91e8c;
            --card-shadow: 0 8px 32px rgba(255,110,180,0.08);
            --blob1: #2d0f2e;
            --blob2: #1f0a2a;
            --blob3: #3d1545;
        }}

        * {{ margin: 0; padding: 0; box-sizing: border-box; }}

        body {{
            font-family: 'DM Sans', sans-serif;
            background: var(--bg);
            color: var(--text);
            min-height: 100vh;
            overflow-x: hidden;
            transition: all 0.4s ease;
        }}

        .bg-blobs {{
            position: fixed;
            inset: 0;
            z-index: 0;
            overflow: hidden;
            pointer-events: none;
        }}

        .blob {{
            position: absolute;
            border-radius: 50%;
            filter: blur(80px);
            opacity: 0.5;
            animation: float 8s ease-in-out infinite;
        }}

        .blob-1 {{
            width: 500px; height: 500px;
            background: var(--blob1);
            top: -100px; left: -100px;
            animation-delay: 0s;
        }}

        .blob-2 {{
            width: 400px; height: 400px;
            background: var(--blob2);
            top: 40%; right: -80px;
            animation-delay: 3s;
        }}

        .blob-3 {{
            width: 350px; height: 350px;
            background: var(--blob3);
            bottom: -80px; left: 30%;
            animation-delay: 6s;
        }}

        @keyframes float {{
            0%, 100% {{ transform: translateY(0px) scale(1); }}
            50% {{ transform: translateY(-30px) scale(1.05); }}
        }}

        .container {{
            position: relative;
            z-index: 1;
            max-width: 900px;
            margin: 0 auto;
            padding: 40px 24px;
        }}

        header {{
            display: flex;
            justify-content: space-between;
            align-items: flex-start;
            margin-bottom: 48px;
            animation: fadeUp 0.6s ease both;
        }}

        .header-left h1 {{
            font-family: 'Playfair Display', serif;
            font-size: 48px;
            font-weight: 700;
            line-height: 1.1;
            background: linear-gradient(135deg, var(--accent), var(--accent2));
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
            background-clip: text;
        }}

        .header-left h1 em {{
            font-style: italic;
            font-weight: 400;
        }}

        .date-badge {{
            margin-top: 8px;
            font-size: 13px;
            color: var(--text-muted);
            letter-spacing: 1px;
            text-transform: uppercase;
        }}

        .theme-toggle {{
            background: var(--glass);
            border: 1px solid var(--glass-border);
            backdrop-filter: blur(12px);
            border-radius: 50px;
            padding: 8px 16px;
            cursor: pointer;
            font-size: 13px;
            color: var(--text);
            font-family: 'DM Sans', sans-serif;
            transition: all 0.3s ease;
            white-space: nowrap;
        }}

        .theme-toggle:hover {{
            border-color: var(--accent);
            color: var(--accent);
        }}

        .glass-card {{
            background: var(--glass);
            border: 1px solid var(--glass-border);
            backdrop-filter: blur(20px);
            -webkit-backdrop-filter: blur(20px);
            border-radius: 24px;
            padding: 32px;
            margin-bottom: 24px;
            box-shadow: var(--card-shadow);
            animation: fadeUp 0.6s ease both;
        }}

        .card-label {{
            font-size: 11px;
            font-weight: 500;
            letter-spacing: 3px;
            text-transform: uppercase;
            color: var(--accent);
            margin-bottom: 16px;
        }}

        .card-title {{
            font-family: 'Playfair Display', serif;
            font-size: 22px;
            font-weight: 700;
            margin-bottom: 20px;
            color: var(--text);
        }}

        /* Markdown rendered briefing */
        .briefing-content {{
            font-size: 15px;
            line-height: 1.8;
            color: var(--text);
        }}

        .briefing-content h1,
        .briefing-content h2,
        .briefing-content h3 {{
            font-family: 'Playfair Display', serif;
            color: var(--accent);
            margin: 28px 0 12px;
            font-size: 20px;
            font-weight: 700;
        }}

        .briefing-content h1:first-child,
        .briefing-content h2:first-child,
        .briefing-content h3:first-child {{
            margin-top: 0;
        }}

        .briefing-content p {{
            margin-bottom: 14px;
            line-height: 1.8;
        }}

        .briefing-content ul,
        .briefing-content ol {{
            padding-left: 0;
            margin-bottom: 20px;
            list-style: none;
        }}

        .briefing-content li {{
            margin-bottom: 10px;
            line-height: 1.7;
            font-size: 15px;
            padding-left: 24px;
            position: relative;
        }}

        .briefing-content ul li::before {{
            content: "✦";
            position: absolute;
            left: 0;
            color: var(--accent);
            font-size: 10px;
            top: 5px;
        }}

        .briefing-content ol {{
            counter-reset: list;
        }}

        .briefing-content ol li {{
            counter-increment: list;
        }}

        .briefing-content ol li::before {{
            content: counter(list);
            position: absolute;
            left: 0;
            color: var(--accent);
            font-weight: 700;
            font-family: 'Playfair Display', serif;
            font-size: 14px;
        }}

        .briefing-content strong,
        .briefing-content b {{
            color: var(--accent);
            font-weight: 600;
        }}

        .briefing-content em {{
            font-family: 'Playfair Display', serif;
            font-style: italic;
        }}

        .briefing-content a {{
            color: var(--accent);
            text-decoration: underline;
            text-underline-offset: 3px;
        }}

        /* Source cards */
        .sources-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fill, minmax(260px, 1fr));
            gap: 12px;
            margin-top: 8px;
        }}

        .source-card {{
            background: var(--glass);
            border: 1px solid var(--glass-border);
            backdrop-filter: blur(12px);
            border-radius: 16px;
            padding: 16px;
            text-decoration: none;
            color: var(--text);
            transition: all 0.25s ease;
            display: block;
        }}

        .source-card:hover {{
            border-color: var(--accent);
            transform: translateY(-2px);
            box-shadow: 0 12px 40px rgba(233,30,140,0.12);
        }}

        .source-tag {{
            font-size: 10px;
            font-weight: 500;
            letter-spacing: 2px;
            text-transform: uppercase;
            color: var(--accent);
            display: block;
            margin-bottom: 6px;
        }}

        .source-title {{
            font-size: 13px;
            line-height: 1.5;
            color: var(--text);
            font-weight: 400;
        }}

        .tabs {{
            display: flex;
            gap: 8px;
            margin-bottom: 20px;
            flex-wrap: wrap;
        }}

        .tab {{
            padding: 6px 16px;
            border-radius: 50px;
            font-size: 12px;
            font-weight: 500;
            cursor: pointer;
            border: 1px solid var(--glass-border);
            background: transparent;
            color: var(--text-muted);
            font-family: 'DM Sans', sans-serif;
            transition: all 0.2s ease;
        }}

        .tab.active, .tab:hover {{
            background: var(--accent);
            color: white;
            border-color: var(--accent);
        }}

        .tab-content {{ display: none; }}
        .tab-content.active {{ display: block; }}

        footer {{
            text-align: center;
            padding: 40px 0 20px;
            font-size: 12px;
            color: var(--text-muted);
            animation: fadeUp 0.6s ease 0.4s both;
        }}

        .stats-section {{
            margin-top: 40px;
            padding: 24px;
            background: var(--glass);
            border: 1px solid var(--glass-border);
            border-radius: 16px;
            backdrop-filter: blur(12px);
            animation: fadeUp 0.6s ease 0.5s both;
        }}

        .stats-section h2 {{
            font-family: 'Playfair Display', serif;
            font-size: 24px;
            margin-bottom: 20px;
            color: var(--text);
        }}

        .chart-container {{
            max-width: 400px;
            margin: 0 auto;
        }}

        @keyframes fadeUp {{
            from {{ opacity: 0; transform: translateY(20px); }}
            to {{ opacity: 1; transform: translateY(0); }}
        }}

        .glass-card:nth-child(2) {{ animation-delay: 0.1s; }}
        .glass-card:nth-child(3) {{ animation-delay: 0.2s; }}
        .glass-card:nth-child(4) {{ animation-delay: 0.3s; }}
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
                <h1>✨ Your <em>Daily</em><br>AI Briefing</h1>
                <p class="date-badge">📅 {date_str} · {time_str}</p>
            </div>
            <button class="theme-toggle" onclick="toggleTheme()">🌙 Dark mode</button>
        </header>

        <div class="glass-card">
            <p class="card-label">✦ Today's Analysis</p>
            <div class="briefing-content">{briefing_html}</div>
        </div>

        <div class="glass-card">
            <p class="card-label">✦ Sources</p>
            <p class="card-title">What we read today</p>

            <div class="tabs">
                <button class="tab active" onclick="showTab('hn', this)">Hacker News</button>
                <button class="tab" onclick="showTab('reddit', this)">Reddit</button>
                <button class="tab" onclick="showTab('youtube', this)">YouTube</button>
                <button class="tab" onclick="showTab('blogs', this)">AI Blogs</button>
            </div>

            <div id="hn" class="tab-content active">
                <div class="sources-grid">
                    {source_cards(hn_stories, "hn")}
                </div>
            </div>

            <div id="reddit" class="tab-content">
                <div class="sources-grid">
                    {source_cards(reddit_posts, "reddit")}
                </div>
            </div>

            <div id="youtube" class="tab-content">
                <div class="sources-grid">
                    {source_cards(youtube_videos, "youtube")}
                </div>
            </div>

            <div id="blogs" class="tab-content">
                <div class="sources-grid">
                    {source_cards(blog_posts, "blog")}
                </div>
            </div>
        </div>

        <!-- Stats Charts Section -->
        <section class="stats-section">
            <h2>📊 Your Activity</h2>
            <div style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:24px;align-items:start;">
                <div>
                    <p style="font-size:12px;text-transform:uppercase;letter-spacing:2px;color:var(--accent);margin-bottom:12px;">Saves (14 days)</p>
                    <canvas id="savesChart"></canvas>
                </div>
                <div>
                    <p style="font-size:12px;text-transform:uppercase;letter-spacing:2px;color:var(--accent);margin-bottom:12px;">Top Topics</p>
                    <canvas id="tagsChart"></canvas>
                </div>
                <div>
                    <p style="font-size:12px;text-transform:uppercase;letter-spacing:2px;color:var(--accent);margin-bottom:12px;">Action Rate (7 days)</p>
                    <canvas id="activityChart"></canvas>
                </div>
            </div>
        </section>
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

        function showTab(id, el) {{
            document.querySelectorAll('.tab-content').forEach(t => t.classList.remove('active'));
            document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
            document.getElementById(id).classList.add('active');
            el.classList.add('active');
        }}

        // Saves per day chart
        new Chart(document.getElementById('savesChart').getContext('2d'), {{
            type: 'bar',
            data: {{
                labels: {saves_labels},
                datasets: [{{
                    data: {saves_values},
                    backgroundColor: '#e91e8c99',
                    borderColor: '#e91e8c',
                    borderWidth: 1,
                    borderRadius: 4,
                }}]
            }},
            options: {{
                responsive: true,
                plugins: {{ legend: {{ display: false }} }},
                scales: {{
                    x: {{ ticks: {{ maxRotation: 45, font: {{ size: 9 }} }} }},
                    y: {{ beginAtZero: true, ticks: {{ stepSize: 1 }} }}
                }}
            }}
        }});

        // Top tags chart
        new Chart(document.getElementById('tagsChart').getContext('2d'), {{
            type: 'bar',
            data: {{
                labels: {tag_labels},
                datasets: [{{
                    data: {tag_values},
                    backgroundColor: '#ff6eb499',
                    borderColor: '#ff6eb4',
                    borderWidth: 1,
                    borderRadius: 4,
                }}]
            }},
            options: {{
                indexAxis: 'y',
                responsive: true,
                plugins: {{ legend: {{ display: false }} }},
                scales: {{
                    x: {{ beginAtZero: true, ticks: {{ stepSize: 1 }} }},
                    y: {{ ticks: {{ font: {{ size: 10 }} }} }}
                }}
            }}
        }});

        // Activity Chart
        const ctx = document.getElementById('activityChart').getContext('2d');
        new Chart(ctx, {{
            type: 'doughnut',
            data: {{
                labels: ['Acted On', 'Not Yet Acted'],
                datasets: [{{
                    data: [{stats["acted"]}, {not_acted}],
                    backgroundColor: ['#4caf50', '#e91e8c'],
                    borderWidth: 0
                }}]
            }},
            options: {{
                responsive: true,
                plugins: {{
                    legend: {{
                        position: 'bottom',
                        labels: {{ font: {{ family: 'DM Sans', size: 12 }} }}
                    }},
                    tooltip: {{
                        callbacks: {{
                            label: function(context) {{
                                return context.label + ': ' + context.raw;
                            }}
                        }}
                    }}
                }}
            }}
        }});
    </script>
</body>
</html>"""

    return html


def save_dashboard(html, filename=None):
    if filename is None:
        filename = "/Users/francescawright/Documents/AIBriefing/briefing.html"
    with open(filename, "w") as f:
        f.write(html)
    print(f"\n✅ Dashboard saved to {filename}")
    os.system(f"open {filename}")
