import requests
from groq import Groq
from dotenv import load_dotenv
from datetime import datetime
import os
from pathlib import Path
import xml.etree.ElementTree as ET
import re

load_dotenv(Path(__file__).parent / ".env")
client = Groq(api_key=os.getenv("GROQ_API_KEY"))


def fetch_hackernews():
    print("Fetching Hacker News...")
    try:
        top_stories = requests.get(
            "https://hacker-news.firebaseio.com/v0/topstories.json",
            timeout=15,
        ).json()

        stories = []
        for id in top_stories[:30]:
            story = requests.get(
                f"https://hacker-news.firebaseio.com/v0/item/{id}.json",
                timeout=10,
            ).json()
            if story and story.get("title"):
                stories.append(
                    {
                        "title": story.get("title"),
                        "url": story.get("url", ""),
                        "score": story.get("score", 0),
                    }
                )
        return stories
    except Exception as e:
        print(f"  Skipping Hacker News: {e}")
        return []


def fetch_reddit():
    print("Fetching Reddit...")
    headers = {"User-Agent": "AIBriefing/1.0"}
    subreddits = [
        "ClaudeAI",
        "artificial",
        "ChatGPT",
        "PromptEngineering",
        "LLMDevs",
        "vibecoding",
        "AIAssistants",
        "SpeechTechnology",
        "ConversationalAI",
        "nocode",
        "SideProject",
    ]

    posts = []
    for sub in subreddits:
        try:
            response = requests.get(
                f"https://www.reddit.com/r/{sub}/hot.json?limit=10",
                headers=headers,
                timeout=10,
            )
            data = response.json()
            children = data.get("data", {}).get("children", [])
            for post in children:
                p = post.get("data", {})
                if not p:
                    continue
                permalink = p.get("permalink")
                if not permalink:
                    continue
                posts.append(
                    {
                        "title": p.get("title", "No title"),
                        "url": f"https://reddit.com{permalink}",
                        "score": p.get("score", 0),
                        "subreddit": sub,
                    }
                )
        except Exception as e:
            print(f"  Skipping r/{sub}: {e}")

    return posts


def fetch_youtube_rss():
    print("Fetching YouTube...")
    channels = {
        "Matt Wolfe": "UChpleBmo18P08aKCIgti38g",
        "Fireship": "UCsBjURrPoezykLs9EqgamOA",
        "AI Explained": "UCNJ1Ymd5yFuUPtn21xtRbbw",
        "Two Minute Papers": "UCbfYPyITQ-7l4upoX8nvctg",
        "Matthew Berman": "UCBOKpYBjPe2kD8FSvGRhJwA",
        "Theo": "UCbRP3c757lWg9M-U7TyEkXA",
    }

    videos = []
    for name, channel_id in channels.items():
        try:
            url = f"https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}"
            response = requests.get(url, timeout=10)
            response.encoding = "utf-8"
            root = ET.fromstring(response.content)
            ns = {"atom": "http://www.w3.org/2005/Atom"}
            entries = root.findall("atom:entry", ns)[:3]
            for entry in entries:
                title_el = entry.find("atom:title", ns)
                link_el = entry.find("atom:link", ns)
                if title_el is not None and link_el is not None:
                    videos.append(
                        {
                            "title": title_el.text,
                            "url": link_el.attrib["href"],
                            "channel": name,
                        }
                    )
        except Exception as e:
            print(f"  Skipping {name}: {e}")

    return videos


def fetch_ai_blogs():
    print("Fetching AI company blogs...")

    feeds = {
        "OpenAI": "https://openai.com/blog/rss.xml",
        "Google DeepMind": "https://deepmind.google/blog/rss.xml",
        "Hugging Face": "https://huggingface.co/blog/feed.xml",
        "LangChain": "https://blog.langchain.dev/rss/",
        "Groq": "https://groq.com/blog/feed/",
        "Mistral": "https://mistral.ai/news/rss.xml",
    }

    posts = []
    for name, url in feeds.items():
        try:
            response = requests.get(
                url,
                timeout=8,
                headers={
                    "User-Agent": "AIBriefing/1.0",
                    "Accept": "application/rss+xml, application/xml, text/xml",
                },
            )
            content = response.content.replace(b"\x00", b"")
            try:
                root = ET.fromstring(content)
            except ET.ParseError:
                text = response.text
                text = re.sub(r"&(?!amp;|lt;|gt;|quot;|apos;)", "&amp;", text)
                root = ET.fromstring(text.encode("utf-8"))

            ns = {"atom": "http://www.w3.org/2005/Atom"}
            items = root.findall(".//item")
            is_atom = not items
            if is_atom:
                items = root.findall("atom:entry", ns)

            for item in items[:3]:
                if is_atom:
                    title_el = item.find("atom:title", ns)
                    link_el = item.find("atom:link", ns)
                    title = (
                        title_el.text.strip()
                        if title_el is not None and title_el.text
                        else None
                    )
                    url = (
                        link_el.attrib.get("href", "").strip()
                        if link_el is not None
                        else ""
                    )
                else:
                    title_el = item.find("title")
                    link_el = item.find("link")
                    title = (
                        title_el.text.strip()
                        if title_el is not None and title_el.text
                        else None
                    )
                    url = (
                        link_el.text.strip()
                        if link_el is not None and link_el.text
                        else ""
                    )
                if title:
                    posts.append({"title": title, "url": url, "source": name})
        except Exception as e:
            print(f"  Skipping {name}: {e}")

    return posts


def fetch_github_trending():
    print("Fetching GitHub trending...")
    try:
        response = requests.get(
            "https://api.github.com/search/repositories",
            params={
                "q": "topic:llm OR topic:ai OR topic:mcp OR topic:open-source created:>2026-02-01",
                "sort": "stars",
                "order": "desc",
                "per_page": 15,
            },
            headers={"Accept": "application/vnd.github.v3+json"},
            timeout=10,
        )
        data = response.json()
        repos = []
        for repo in data.get("items", []):
            repos.append(
                {
                    "title": repo["full_name"],
                    "description": repo.get("description", ""),
                    "stars": repo["stargazers_count"],
                    "url": repo["html_url"],
                    "language": repo.get("language", ""),
                }
            )
        return repos
    except Exception as e:
        print(f"  Skipping GitHub: {e}")
        return []


def fetch_arxiv():
    print("Fetching arXiv papers...")
    try:
        response = requests.get(
            "http://export.arxiv.org/api/query",
            params={
                "search_query": "cat:cs.AI OR cat:cs.LG OR cat:cs.CL",
                "sortBy": "submittedDate",
                "sortOrder": "descending",
                "max_results": 10,
            },
            timeout=10,
        )
        root = ET.fromstring(response.content)
        ns = {"atom": "http://www.w3.org/2005/Atom"}
        papers = []
        for entry in root.findall("atom:entry", ns):
            title = entry.find("atom:title", ns)
            link = entry.find("atom:id", ns)
            summary = entry.find("atom:summary", ns)
            if title is not None:
                papers.append(
                    {
                        "title": title.text.strip().replace("\n", " "),
                        "url": link.text.strip() if link is not None else "",
                        "summary": summary.text.strip()[:200]
                        if summary is not None
                        else "",
                    }
                )
        return papers
    except Exception as e:
        print(f"  Skipping arXiv: {e}")
        return []


def fetch_state_of_ai():
    """Fetch State of AI newsletter (Nathan Benaich) for predictions."""
    print("Fetching State of AI...")
    try:
        response = requests.get(
            "https://nathanbenaich.substack.com/feed",
            timeout=15,
        )
        root = ET.fromstring(response.content)
        entries = []

        # RSS uses 'item', Atom uses 'entry'
        items = root.findall(".//item")
        for item in items[:5]:
            title_elem = item.find("title")
            desc_elem = item.find("description")
            link_elem = item.find("link")
            pub_date = item.find("pubDate")
            if title_elem is not None:
                summary_text = ""
                if desc_elem is not None and desc_elem.text:
                    summary_text = desc_elem.text[:300]
                entries.append(
                    {
                        "title": title_elem.text.strip() if title_elem.text else "",
                        "summary": summary_text,
                        "url": link_elem.text.strip()
                        if link_elem is not None and link_elem.text
                        else "",
                        "published": pub_date.text.strip()
                        if pub_date is not None and pub_date.text
                        else "",
                    }
                )
        return entries
    except Exception as e:
        print(f"  Skipping State of AI: {e}")
        return []


def fetch_latent_space():
    """Fetch Latent Space newsletter for AI engineering trends."""
    print("Fetching Latent Space...")
    try:
        response = requests.get(
            "https://www.latent.space/feed",
            timeout=15,
        )
        root = ET.fromstring(response.content)
        entries = []

        # Try Atom first (latent.space uses Atom)
        ns = {"atom": "http://www.w3.org/2005/Atom"}
        atom_entries = root.findall("atom:entry", ns)

        if atom_entries:
            for entry in atom_entries[:5]:
                title_elem = entry.find("atom:title", ns)
                summary_elem = entry.find("atom:summary", ns)
                link_elem = entry.find("atom:link", ns)
                published = entry.find("atom:published", ns)
                if title_elem is not None:
                    entries.append(
                        {
                            "title": title_elem.text.strip() if title_elem.text else "",
                            "summary": summary_elem.text.strip()[:300]
                            if summary_elem is not None and summary_elem.text
                            else "",
                            "url": link_elem.get("href")
                            if link_elem is not None
                            else "",
                            "published": published.text.strip()
                            if published is not None
                            else "",
                        }
                    )
        else:
            # Fallback to RSS
            items = root.findall(".//item")
            for item in items[:5]:
                title_elem = item.find("title")
                desc_elem = item.find("description")
                link_elem = item.find("link")
                pub_date = item.find("pubDate")
                if title_elem is not None:
                    entries.append(
                        {
                            "title": title_elem.text.strip() if title_elem.text else "",
                            "summary": desc_elem.text[:300]
                            if desc_elem is not None and desc_elem.text
                            else "",
                            "url": link_elem.text.strip()
                            if link_elem is not None and link_elem.text
                            else "",
                            "published": pub_date.text.strip()
                            if pub_date is not None and pub_date.text
                            else "",
                        }
                    )
        return entries
    except Exception as e:
        print(f"  Skipping Latent Space: {e}")
        return []


def fetch_youtube_predictions():
    """Search YouTube for AI prediction videos."""
    print("Fetching YouTube AI predictions...")
    try:
        import requests

        api_key = os.getenv("YOUTUBE_API_KEY")
        if not api_key:
            print("  No YouTube API key, skipping predictions search")
            return []
        response = requests.get(
            "https://www.googleapis.com/youtube/v3/search",
            params={
                "part": "snippet",
                "q": "AI predictions 2026 OR LLM trends 2026 OR AI trends forecast",
                "type": "video",
                "maxResults": 5,
                "order": "date",
            },
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=15,
        )
        items = response.json().get("items", [])
        videos = []
        for item in items:
            snippet = item.get("snippet", {})
            videos.append(
                {
                    "title": snippet.get("title", ""),
                    "channel": snippet.get("channelTitle", ""),
                    "description": snippet.get("description", "")[:150],
                    "video_id": item.get("id", {}).get("videoId", ""),
                }
            )
        return videos
    except Exception as e:
        print(f"  Skipping YouTube predictions: {e}")
        return []


def analyse_with_groq(
    hn_stories, reddit_posts, youtube_videos, blog_posts, github_repos, arxiv_papers
):
    print("\n🤖 Analysing with Groq...")

    content = "HACKER NEWS (sorted by popularity):\n"
    for s in sorted(hn_stories, key=lambda x: x["score"], reverse=True)[:10]:
        content += f"- [score:{s['score']}] {s['title']}\n"

    content += "\nREDDIT (sorted by popularity):\n"
    for p in sorted(reddit_posts, key=lambda x: x["score"], reverse=True)[:15]:
        content += f"- [score:{p['score']}] [r/{p['subreddit']}] {p['title']}\n"

    content += "\nYOUTUBE:\n"
    for v in youtube_videos[:5]:
        content += f"- [{v['channel']}] {v['title']}\n"

    content += "\nAI COMPANY BLOGS:\n"
    for b in blog_posts[:10]:
        content += f"- [{b['source']}] {b['title']}\n"

    content += "\nGITHUB TRENDING (AI/LLM/MCP repos):\n"
    for r in sorted(github_repos, key=lambda x: x["stars"], reverse=True)[:10]:
        content += f"- ⭐{r['stars']} {r['title']}: {r['description']}\n"

    content += "\nLATEST ARXIV PAPERS:\n"
    for p in arxiv_papers[:5]:
        content += f"- {p['title']}\n"

    response = client.chat.completions.create(
        model="llama-3.3-70b-versatile",
        messages=[
            {
                "role": "user",
                "content": f"""You are an AI trends analyst. Based on this content give me:

1. TOP 5 STORIES worth reading today — prioritise by score/popularity, not just recency
2. KEY TRENDS — what themes keep coming up across multiple sources
3. NEW MODELS, TOOLS, LIBRARIES OR MCPs — anything newly released or open sourced
4. HOT GITHUB REPOS — what developers are actually building and starring right now
5. ONE RESEARCH PAPER worth knowing about — explain it in plain English

Be detailed, opinionated and genuinely useful. For each story give context on why it matters,
what the implications are, and what to watch next. Write like a smart friend who really knows AI
explaining it to you over coffee. Prioritise high score content as it means more people care about it.
Do NOT end with offers to help or phrases like "I hope this helps".
End with a punchy hot take about the state of AI right now.

{content}""",
            }
        ],
    )

    return response.choices[0].message.content


def extract_briefing_topics(briefing_text: str) -> list[str]:
    import json

    try:
        response = client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[
                {
                    "role": "user",
                    "content": (
                        "Extract the key AI topics from this briefing. "
                        "Return a JSON array of short topic strings only, e.g. [\"LLMs\", \"RAG\", \"robotics\"]. "
                        "No explanation, no markdown, just the JSON array.\n\n"
                        + briefing_text[:3000]
                    ),
                }
            ],
        )
        raw = response.choices[0].message.content.strip()
        topics = json.loads(raw)
        if isinstance(topics, list):
            return [t.lower().strip() for t in topics if isinstance(t, str)]
        return []
    except Exception:
        return []


if __name__ == "__main__":

    import time
    from pathlib import Path

    # Run once per day — exit if already ran today
    lock_file = Path(__file__).parent / ".last_briefing_run"
    today = datetime.now().strftime("%Y-%m-%d")
    if lock_file.exists() and lock_file.read_text().strip() == today:
        print(f"Already ran today ({today}), skipping.")
        exit(0)

    # Wait for network — LaunchAgent can fire before DNS is ready on wake-from-sleep
    for attempt in range(12):
        try:
            requests.get("https://www.google.com", timeout=5)
            break
        except Exception:
            print(f"  Network not ready, waiting 10s... ({attempt + 1}/12)")
            time.sleep(10)

    # Fetch everything
    hn = fetch_hackernews()
    reddit = fetch_reddit()
    youtube = fetch_youtube_rss()
    blogs = fetch_ai_blogs()
    github = fetch_github_trending()
    arxiv = fetch_arxiv()
    state_of_ai = fetch_state_of_ai()
    latent_space = fetch_latent_space()
    yt_predictions = fetch_youtube_predictions()

    print(f"\n✅ Hacker News: {len(hn)} stories")
    print(f"✅ Reddit: {len(reddit)} posts")
    print(f"✅ YouTube: {len(youtube)} videos")
    print(f"✅ AI Blogs: {len(blogs)} posts")
    print(f"✅ GitHub Trending: {len(github)} repos")
    print(f"✅ arXiv Papers: {len(arxiv)} papers")
    print(f"✅ State of AI: {len(state_of_ai)} posts")
    print(f"✅ Latent Space: {len(latent_space)} posts")
    print(f"✅ YouTube Predictions: {len(yt_predictions)} videos")

    # Analyse
    briefing = analyse_with_groq(hn, reddit, youtube, blogs, github, arxiv)
    print("\n" + "=" * 50)
    print("YOUR AI BRIEFING")
    print("=" * 50)
    print(briefing)

    # Check for Claude skills stats
    pending_folder = (
        Path.home() / "Documents" / "AIBriefing" / "pending_claude_skills" / "pending"
    )
    parked_folder = (
        Path.home() / "Documents" / "AIBriefing" / "pending_claude_skills" / "parked"
    )
    approved_folder = (
        Path.home() / "Documents" / "AIBriefing" / "pending_claude_skills" / "approved"
    )

    try:
        pending_folder.mkdir(parents=True, exist_ok=True)
        parked_folder.mkdir(parents=True, exist_ok=True)
        approved_folder.mkdir(parents=True, exist_ok=True)

        pending_skills = list(pending_folder.glob("*.md"))
        parked_skills = list(parked_folder.glob("*.md"))
        approved_today = [
            f
            for f in approved_folder.glob("*.md")
            if (datetime.now() - datetime.fromtimestamp(f.stat().st_mtime)).days == 0
        ]

        pending_count = len(pending_skills)
        parked_count = len(parked_skills)
        approved_today_count = len(approved_today)
    except:
        pending_count = 0
        parked_count = 0
        approved_today_count = 0

    if pending_count > 0 or parked_count > 0 or approved_today_count > 0:
        skills_parts = []
        if pending_count > 0:
            skills_parts.append(f"{pending_count} pending")
        if parked_count > 0:
            skills_parts.append(f"{parked_count} parked")
        if approved_today_count > 0:
            skills_parts.append(f"{approved_today_count} installed today")

        skills_msg = (
            f"\n\n🔧 Skills: {', '.join(skills_parts)}!\nRun: python skill_reviewer.py"
        )
        briefing += skills_msg
        print(skills_msg)

    # Generate dashboard
    from dashboard import generate_dashboard, save_dashboard

    html = generate_dashboard(briefing, hn, reddit, youtube, blogs)
    save_dashboard(html)

    from insights_dashboard import save_insights_dashboard

    save_insights_dashboard()

    from database import init_db, save_daily_briefing, save_prediction_sources

    init_db()
    topics = extract_briefing_topics(briefing)
    save_daily_briefing(briefing, hn, reddit, youtube, blogs, github, arxiv, topics=topics)
    save_prediction_sources("state_of_ai", state_of_ai)
    save_prediction_sources("latent_space", latent_space)
    save_prediction_sources("youtube_predictions", yt_predictions)

    # Ground AI: normalize coverage, detect topics, and refresh evidence layers.
    try:
        from ground_ai.coverage import backfill_coverage_items, attach_coverage_to_existing_topics
        from ground_ai.topics import detect_topics_from_recent_items
        from ground_ai.aggregator import refresh_aggregations
        from ground_ai.claims import refresh_claims
        from ground_ai.career import refresh_career_impact_signals

        coverage_result = backfill_coverage_items(days=14)
        print(f"Ground AI coverage: {coverage_result}")
        attach_result = attach_coverage_to_existing_topics(days=30)
        print(f"Ground AI coverage assignment: {attach_result}")
        ground_ai_result = detect_topics_from_recent_items(days=7)
        print(f"Ground AI topics: {ground_ai_result}")
        agg_result = refresh_aggregations(updated_only=True)
        print(f"Ground AI aggregations: {agg_result}")
        claim_result = refresh_claims(updated_only=True)
        print(f"Ground AI claims: {claim_result}")
        career_result = refresh_career_impact_signals(updated_only=True)
        print(f"Ground AI career signals: {career_result}")
    except Exception as e:
        print(f"Ground AI pipeline failed (non-fatal): {e}")

    # Mark today's run so the hourly check doesn't re-run
    lock_file.write_text(today)

    # Video maker — coming soon!
    # from video import make_video
    # make_video(briefing)


# =============================================================================
# RELAY.APP WEBHOOK ENDPOINT (commented out — enable when Relay is set up)
# =============================================================================
# To enable:
# 1. Sign up at relay.app (free tier)
# 2. Create a workflow: LinkedIn/Instagram → filter AI content → HTTP request
# 3. Add Flask to requirements.txt: pip install flask
# 4. Uncomment this function and run: python briefing.py
# 5. Point Relay webhook to: http://your-ip:5000/relay-webhook
#
# Example Relay workflow:
# - Trigger: LinkedIn new post (filter by AI/tech keywords)
# - Action: Filter AI (use AI to check if post is about AI/LLMs/agents)
# - Action: HTTP POST to your webhook URL with JSON: {"title": "...", "url": "...", "source": "linkedin"}
# =============================================================================
#
# from flask import Flask, request, jsonify
# from database import save_telegram_post
#
# app = Flask(__name__)
#
# @app.route('/relay-webhook', methods=['POST'])
# def relay_webhook():
#     """Receive posts from Relay.app workflow."""
#     data = request.get_json()
#     title = data.get('title', '')
#     url = data.get('url', '')
#     source = data.get('source', 'relay')  # 'linkedin' or 'instagram'
#
#     content = f"[{source.upper()}] {title}\n\nURL: {url}"
#     save_id = save_telegram_post(content, url=url)
#     print(f"✅ Saved relay post {save_id} from {source}")
#
#     return jsonify({"status": "ok", "save_id": save_id})
#
# if __name__ == '__main__':
#     app.run(host='0.0.0.0', port=5000)
