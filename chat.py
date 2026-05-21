# chat.py
"""
Interactive CLI chatbot - query your entire briefing system with deep analysis
"""

import os
import json
from datetime import datetime, timedelta
from pathlib import Path

import typer
from rich.console import Console
from rich.markdown import Markdown
from rich.table import Table
from groq import Groq
from dotenv import load_dotenv

from embeddings import semantic_search
from learning_paths import generate_learning_path, print_trend_path
from evaluator import evaluate_resource
from remedies import get_pending_remedies, get_remedy, update_remedy_status, update_remedy_context, save_refinement_result
from database import (
    Session,
    SavedPost,
    ItemInsight,
    DailyDigest,
    get_recurring_tags,
    UserAction,
)

load_dotenv(Path(__file__).parent / ".env")

console = Console()
app = typer.Typer()
groq_client = Groq(api_key=os.getenv("GROQ_API_KEY"))

GROQ_MODEL = "llama-3.3-70b-versatile"

# Conversational memory within session
chat_history = []


# ─── Groq helper ────────────────────────────────────────────────────────────


def groq_chat(system: str, user: str, include_history: bool = False) -> str:
    """Call Groq with optional conversation history."""
    messages = []
    if include_history and chat_history:
        messages.extend(chat_history[-6:])  # last 3 exchanges
    messages.append({"role": "user", "content": user})

    try:
        response = groq_client.chat.completions.create(
            model=GROQ_MODEL,
            messages=[{"role": "system", "content": system}] + messages,
        )
        reply = response.choices[0].message.content
        if include_history:
            chat_history.append({"role": "user", "content": user})
            chat_history.append({"role": "assistant", "content": reply})
        return reply
    except Exception as e:
        return f"Error calling Groq: {e}"


# ─── Display helpers ─────────────────────────────────────────────────────────


def show_sources(results: list):
    """Display found sources as a table before analysis."""
    table = Table(show_header=True, header_style="bold cyan", box=None, padding=(0, 1))
    table.add_column("#", style="dim", width=3)
    table.add_column("Date", style="dim", width=10)
    table.add_column("Title", style="bold", min_width=30)
    table.add_column("Match", justify="right", width=6)
    table.add_column("Link", style="cyan")

    for i, r in enumerate(results, 1):
        title = r.get("title") or r.get("source") or "Untitled"
        url = r.get("url", "")
        url_short = (url[:55] + "…") if len(url) > 55 else url
        date = r.get("date", "")
        table.add_row(str(i), date, title, f"{r['similarity']:.0%}", url_short)

    console.print(table)


# ─── Core functions ──────────────────────────────────────────────────────────


def summarize_search_results(query: str, results: list) -> str:
    results_text = "\n".join(
        [
            f"- [{r.get('title') or r['source']}] {r['text'][:300]}"
            + (f"\n  Link: {r['url']}" if r.get("url") else "")
            for r in results[:5]
        ]
    )

    system = """You are a sharp personal AI analyst reviewing someone's saved resources.
Be specific, cite actual items by name, and give genuinely useful insights — not generic summaries.
When referencing items, mention their titles. When URLs are available, note them."""

    user = f"""The user searched for: "{query}"

Here are their most relevant saved resources:
{results_text}

Provide:
1. KEY FINDINGS — What are the main insights from these specific resources?
2. PATTERNS — What themes emerge across them?
3. ACTIONABLE NEXT STEPS — What should they do with this knowledge?
4. GAPS — What's missing from their research on this topic?

Be specific. Reference actual item titles. No filler."""

    return groq_chat(system, user, include_history=True)


def detect_trends_detailed() -> str:
    """Analyse recent ItemInsights for trends."""
    session = Session()
    cutoff = (datetime.now() - timedelta(days=7)).strftime("%Y-%m-%d")
    insights = (
        session.query(ItemInsight)
        .filter(
            ItemInsight.date >= cutoff,
            ItemInsight.title != "Unknown item",
            ItemInsight.signal_level != "low",
        )
        .order_by(ItemInsight.created_at.desc())
        .all()
    )
    session.close()

    if not insights:
        return "No saves in the last 7 days."

    insights_text = "\n".join(
        [
            f"- [{i.date}] {i.title}: {i.summary or ''} | Tags: {i.tags_json}"
            for i in insights
        ]
    )

    system = (
        "You are an AI trend analyst. Be specific, opinionated, and forward-looking."
    )
    user = f"""Analyse these saved items from the last 7 days:

{insights_text}

Provide:
1. TOP TRENDS — What topics keep appearing? Be specific, name items.
2. EMERGING PATTERNS — What's new or unexpected?
3. INDUSTRY SHIFTS — What's changing based on these signals?
4. WHAT TO WATCH — What's the next wave?

Be concrete. Reference specific items by title."""

    return groq_chat(system, user)


def smart_insights() -> str:
    """Generate a world-trend intelligence report, grounded in live feeds and personal saves."""
    from briefing import (
        fetch_hackernews,
        fetch_reddit,
        fetch_ai_blogs,
        fetch_github_trending,
        fetch_arxiv,
    )

    console.print("[dim]Fetching live world data...[/dim]")
    hn = fetch_hackernews()
    reddit = fetch_reddit()
    blogs = fetch_ai_blogs()
    github = fetch_github_trending()
    arxiv = fetch_arxiv()

    # Build live world snapshot
    world_lines = "HACKER NEWS (top stories):\n"
    for s in sorted(hn, key=lambda x: x["score"], reverse=True)[:8]:
        world_lines += f"- [score:{s['score']}] {s['title']}\n"

    world_lines += "\nREDDIT (top posts):\n"
    for p in sorted(reddit, key=lambda x: x["score"], reverse=True)[:10]:
        world_lines += f"- [score:{p['score']}] [r/{p['subreddit']}] {p['title']}\n"

    world_lines += "\nAI COMPANY BLOGS:\n"
    for b in blogs[:8]:
        world_lines += f"- [{b['source']}] {b['title']}\n"

    world_lines += "\nGITHUB TRENDING (AI/LLM repos):\n"
    for r in sorted(github, key=lambda x: x["stars"], reverse=True)[:8]:
        world_lines += f"- ⭐{r['stars']} {r['title']}: {r['description']}\n"

    world_lines += "\nLATEST ARXIV PAPERS:\n"
    for p in arxiv[:5]:
        world_lines += f"- {p['title']}\n"

    # Load user's existing knowledge context (what they already know / care about)
    session = Session()
    cutoff = (datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d")
    saved = (
        session.query(ItemInsight)
        .filter(
            ItemInsight.date >= cutoff,
            ItemInsight.title != "Unknown item",
            ItemInsight.signal_level != "low",
        )
        .order_by(ItemInsight.created_at.desc())
        .all()
    )
    session.close()

    noise_tags = {
        "ai",
        "post",
        "linkedin",
        "instagram",
        "link",
        "unknown",
        "update",
        "progress",
        "technology",
        "machinelearning",
        "socialmedia",
        "innovation",
    }
    recurring = get_recurring_tags(days=30, min_count=2)
    meaningful_tags = {
        tag: count
        for tag, count in recurring.items()
        if tag not in noise_tags and len(tag) > 2
    }
    tag_lines = "\n".join(
        [
            f"  '{tag}': {count}x"
            for tag, count in sorted(meaningful_tags.items(), key=lambda x: -x[1])[:12]
        ]
    )

    generic_titles = {
        "Instagram Post",
        "Instagram Reel",
        "LinkedIn Post",
        "Image Analysis",
        "Link",
    }
    good_saves = [i for i in saved if i.title not in generic_titles and i.summary]
    save_lines = "\n".join(
        [f"- [{i.date}] {i.title} — {i.summary}" for i in good_saves[:20]]
    )

    system = """You are a world-facing intelligence analyst. Your job is to look at what is actually
happening right now across the AI/tech world — real stories, real trends, real momentum —
and tell someone what it means for them personally.

Focus on the world first. Derive the relevance to the person second.
Be direct, specific, opinionated. Sound like a sharp analyst who reads everything."""

    user = f"""Here is what's happening in the world RIGHT NOW (live data):

{world_lines}

---

Here is what this person has been following and saving (their existing knowledge base):

THEIR RECURRING INTERESTS:
{tag_lines if tag_lines else "Not enough data yet"}

THEIR RECENT SAVES:
{save_lines if save_lines else "No saves yet"}

---

Based on what's actually moving in the world right now, give them a sharp intelligence briefing:

## 🌍 WHAT'S ACTUALLY HAPPENING RIGHT NOW
The 3-4 most significant things moving in the world today. Be specific — name stories, repos, papers.
Why do each of these matter? What's the signal vs noise?

## 📈 EMERGING TRENDS ACROSS SOURCES
What themes are appearing across HN + Reddit + blogs + GitHub simultaneously?
Cross-source convergence = real signal. Name the trend, name the evidence.

## 🔗 WHAT THIS MEANS FOR YOU
Given their interests and saves, which of these world trends are directly relevant?
Where does what's happening in the world intersect with what they care about?

## ⚡ WHAT YOU NEED TO KNOW THIS WEEK
2-3 specific things to go learn, watch, or read RIGHT NOW — based on world momentum, not just personal interest.
Name exact resources, papers, or repos where possible.

## 🌊 THE WAVE FORMING THAT ISN'T OBVIOUS YET
What pattern in today's data suggests something bigger is coming?
What should they be watching that most people aren't talking about yet?

## ➡️ ONE THING TO DO TODAY
The single highest-leverage action based on what's happening in the world right now.

Be direct. Be specific. Ground everything in the actual data above."""

    return groq_chat(system, user)


def personal_insights() -> str:
    """Generate a self-reflective report on how the user is working, learning, and building."""
    session = Session()
    cutoff = (datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d")
    saved = (
        session.query(ItemInsight)
        .filter(
            ItemInsight.date >= cutoff,
            ItemInsight.title != "Unknown item",
            ItemInsight.signal_level != "low",
        )
        .order_by(ItemInsight.created_at.desc())
        .all()
    )

    digests = (
        session.query(DailyDigest)
        .order_by(DailyDigest.created_at.desc())
        .limit(5)
        .all()
    )
    session.close()

    if not saved:
        return "Not enough saved data yet — keep saving content and run this again."

    noise_tags = {
        "ai",
        "post",
        "linkedin",
        "instagram",
        "link",
        "unknown",
        "update",
        "progress",
        "technology",
        "machinelearning",
        "socialmedia",
        "innovation",
    }
    recurring = get_recurring_tags(days=30, min_count=2)
    meaningful_tags = {
        tag: count
        for tag, count in recurring.items()
        if tag not in noise_tags and len(tag) > 2
    }
    tag_lines = "\n".join(
        [
            f"  '{tag}': {count}x"
            for tag, count in sorted(meaningful_tags.items(), key=lambda x: -x[1])[:15]
        ]
    )

    generic_titles = {
        "Instagram Post",
        "Instagram Reel",
        "LinkedIn Post",
        "Image Analysis",
        "Link",
    }
    good_saves = [i for i in saved if i.title not in generic_titles and i.summary]
    save_lines = "\n".join(
        [f"- [{i.date}] {i.title} — {i.summary}" for i in good_saves[:35]]
    )

    digest_context = ""
    for d in digests[:3]:
        digest_context += f"\n--- {d.digest_date} ---\n{d.digest_text[:600]}\n"

    system = """You are a sharp personal analyst. You've been watching how someone learns, builds, and works.
Your job is to give them honest, direct feedback on their patterns — what's working, what isn't,
where they're spinning their wheels, and what would actually move them forward.

You're not a cheerleader. You're a trusted advisor who tells them the truth.
Be specific, reference what they've actually been doing, and give genuinely actionable guidance."""

    user = f"""Here is everything I've been saving, researching, and building over the last 30 days:

RECURRING THEMES (how often each topic appears):
{tag_lines if tag_lines else "Not enough data yet"}

SAVED ITEMS (my research trail):
{save_lines if save_lines else "No saves yet"}

EVENING DIGEST SYNTHESIS (patterns already noticed):
{digest_context if digest_context else "No digests yet"}

Give me an honest personal intelligence report:

## 🧠 WHERE MY THINKING IS SHARP
What am I genuinely tracking well? Where is my understanding actually strong?
Be specific — name topics and saved items that show depth.

## ⚠️ WHERE I'M GOING IN CIRCLES
What patterns suggest I'm stuck, repeating myself, or consuming without building?
What's the honest diagnosis?

## 🔧 HOW I'M WORKING (PROCESS AUDIT)
Based on what I've been saving — am I learning systematically or randomly?
Am I using Claude/AI tools well or just firefighting?
What does my save pattern say about how I actually spend my time?

## ⚡ WHAT I SHOULD ACTUALLY BUILD NEXT
Not what's interesting — what's the highest-leverage thing to actually create or ship,
given where my knowledge is strongest right now?

## 🎯 THE HONEST GAP
What's the one thing I'm clearly avoiding or not doing that I should be?
No hedging — what does the data actually suggest?

## ➡️ THIS WEEK'S FOCUS
One specific, concrete thing to do differently this week. Make it actionable.

Be direct. Be honest. Reference what I've actually been doing."""

    return groq_chat(system, user)


def query_digests(query: str) -> str:
    """Search through historical evening digests."""
    session = Session()
    digests = (
        session.query(DailyDigest)
        .order_by(DailyDigest.created_at.desc())
        .limit(14)
        .all()
    )
    session.close()

    if not digests:
        return "No digests saved yet — run the evening digest first."

    digest_text = ""
    for d in digests:
        digest_text += f"\n--- {d.digest_date} ---\n{d.digest_text[:800]}\n"

    system = "You are helping someone find information from their personal AI briefing digests. Be specific and reference exact dates and findings."
    user = f"""The user wants to know: "{query}"

Here are their recent evening digests:
{digest_text}

Answer their question using information from these digests. Quote specific dates and findings where relevant."""

    return groq_chat(system, user, include_history=True)


# ─── Chat loop ───────────────────────────────────────────────────────────────


def chat_loop():
    """Main chat loop"""
    console.print("\n" + "=" * 60)
    console.print("[bold cyan]🚀 AI Briefing Chat[/bold cyan]")
    console.print(
        "[dim]Commands: /search, /learn, /trends, /insights, /insights me, /digest, /eval, /clear, /exit[/dim]"
    )
    console.print(
        "[dim]Or just ask anything — I'll search your saves and answer.[/dim]"
    )
    console.print("=" * 60 + "\n")

    while True:
        try:
            user_input = console.input("[bold yellow]You:[/bold yellow] ").strip()

            if not user_input:
                continue

            # ── Exit ──────────────────────────────────────────────────────
            if user_input.lower() in ["/exit", "exit", "quit", "q"]:
                console.print("[dim]Goodbye![/dim]")
                break

            # ── Clear history ─────────────────────────────────────────────
            elif user_input.lower() == "/clear":
                chat_history.clear()
                console.print("[dim]Conversation history cleared.[/dim]")

            # ── /search ───────────────────────────────────────────────────
            elif user_input.startswith("/search"):
                query = user_input.replace("/search", "").strip()
                if not query:
                    console.print("[red]Usage: /search [topic][/red]")
                    continue

                console.print(f"\n[dim]Searching for '{query}'...[/dim]")
                results = semantic_search(query, limit=6)

                if results:
                    console.print(
                        f"\n[bold cyan]📎 Found {len(results)} resources:[/bold cyan]"
                    )
                    show_sources(results)
                    console.print(f"\n[bold]📚 Analysis:[/bold]\n")
                    analysis = summarize_search_results(query, results)
                    console.print(Markdown(analysis))
                else:
                    console.print(f"[dim]No resources found for '{query}'[/dim]")

            # ── /learn ────────────────────────────────────────────────────
            elif user_input.startswith("/learn"):
                topic = user_input.replace("/learn", "").strip()
                if not topic:
                    console.print("[red]Usage: /learn [topic][/red]")
                    continue

                console.print(
                    f"\n[dim]Generating trend expert briefing for '{topic}'...[/dim]"
                )
                result = generate_learning_path(topic)

                if result and "path" in result:
                    print_trend_path(result, topic)
                else:
                    console.print(f"[dim]No resources found for '{topic}'[/dim]")

            # ── /trends ───────────────────────────────────────────────────
            elif user_input.startswith("/trends"):
                console.print("\n[dim]Analysing recent trends in your saves...[/dim]\n")
                analysis = detect_trends_detailed()
                console.print(Markdown(analysis))

            # ── /insights ─────────────────────────────────────────────────
            elif user_input.startswith("/insights me"):
                console.print(
                    "\n[dim]Analysing your saves, patterns, and working style...[/dim]\n"
                )
                report = personal_insights()
                console.print(Markdown(report))

            elif user_input.startswith("/insights"):
                console.print(
                    "\n[dim]Pulling live world data and generating intelligence report...[/dim]\n"
                )
                report = smart_insights()
                console.print(Markdown(report))

            # ── /digest ───────────────────────────────────────────────────
            elif user_input.startswith("/digest"):
                query = user_input.replace("/digest", "").strip()
                if not query:
                    console.print(
                        "[red]Usage: /digest [question about past digests][/red]"
                    )
                    console.print(
                        "[dim]Example: /digest what was trending last week?[/dim]"
                    )
                    continue

                console.print(f"\n[dim]Searching your digest history...[/dim]\n")
                answer = query_digests(query)
                console.print(Markdown(answer))

            # ── /eval ─────────────────────────────────────────────────────
            elif user_input.startswith("/eval"):
                content = user_input.replace("/eval", "").strip()
                if not content:
                    console.print("[red]Usage: /eval [text to evaluate][/red]")
                    continue

                console.print(f"\n[dim]Evaluating...[/dim]")
                result = evaluate_resource(content)

                if result:
                    console.print(f"\n[bold]📊 Evaluation:[/bold]")
                    console.print(
                        f"Substance: [bold]{result.get('substance', 0):.0%}[/bold]  |  Hype: [bold]{result.get('hype', 0):.0%}[/bold]"
                    )
                    console.print(
                        f"Recommendation: [bold cyan]{result.get('recommendation', 'skim').upper()}[/bold cyan]"
                    )
                    console.print(
                        f"\nKey takeaway: {result.get('key_takeaway', 'N/A')}"
                    )
                    for adv in result.get("advantages", []):
                        console.print(f"  ✓ {adv}")
                    for dis in result.get("disadvantages", []):
                        console.print(f"  ✗ {dis}")

            # ── Free-form (conversational with memory) ────────────────────
            else:
                console.print(f"\n[dim]Searching your saves...[/dim]")
                results = semantic_search(user_input, limit=6)

                if results:
                    console.print(
                        f"\n[bold cyan]📎 {len(results)} relevant resources:[/bold cyan]"
                    )
                    show_sources(results)
                    console.print(f"\n[bold]💬 Answer:[/bold]\n")
                    analysis = summarize_search_results(user_input, results)
                    console.print(Markdown(analysis))
                else:
                    # No saved resources — answer from conversation history + general knowledge
                    system = "You are a knowledgeable AI assistant. Answer based on the conversation so far and your general knowledge."
                    reply = groq_chat(system, user_input, include_history=True)
                    console.print(Markdown(reply))

        except KeyboardInterrupt:
            console.print("\n[dim]Goodbye![/dim]")
            break
        except Exception as e:
            console.print(f"[red]Error: {e}[/red]")


@app.command()
def remedies(
    action: str = typer.Argument("", help="approve|reject [id]"),
    id: int = typer.Option(None, "--id", help="Specific remedy ID"),
):
    """Review and approve/reject pending remedies."""
    if not action:
        pending = get_pending_remedies()
        if not pending:
            console.print("[dim]No pending remedies.[/dim]")
            return

        table = Table(
            title="Pending Remedies", show_header=True, header_style="bold cyan"
        )
        table.add_column("ID", style="dim", width=3)
        table.add_column("Agent", style="bold")
        table.add_column("Session", width=10)
        table.add_column("Ailment", width=20)
        table.add_column("Therapy", width=18)
        table.add_column("Status", width=14)

        for r in pending:
            status_display = (
                "[yellow]needs context[/yellow]"
                if r["status"] == "NEEDS_CONTEXT"
                else "[dim]pending[/dim]"
            )
            table.add_row(
                str(r["id"]),
                r["agent_name"],
                r["session_type"],
                r["ailment"],
                r["therapy"],
                status_display,
            )
        console.print(table)
        needs_ctx = [r for r in pending if r["status"] == "NEEDS_CONTEXT"]
        if needs_ctx:
            console.print(
                f"\n[yellow]⚠ {len(needs_ctx)} remedy(s) need context before approval. "
                "Run: /remedies context --id ID[/yellow]"
            )
        return

    if action == "context":
        if not id:
            pending = get_pending_remedies()
            ctx_pending = [r for r in pending if r["status"] == "NEEDS_CONTEXT"]
            if not ctx_pending:
                console.print("[dim]No remedies waiting for context.[/dim]")
                return
            id = ctx_pending[0]["id"]

        remedy = get_remedy(id)
        if not remedy:
            console.print(f"[red]Remedy {id} not found.[/red]")
            return
        if remedy["status"] != "NEEDS_CONTEXT":
            console.print(f"[dim]Remedy {id} does not need context (status: {remedy['status']}).[/dim]")
            return

        console.print(f"\n[bold cyan]Context interview — {remedy['agent_name']} / {remedy['ailment']}[/bold cyan]")
        console.print("[dim]Answer 3 questions to generate a refined prompt.[/dim]\n")

        original_prompt = typer.prompt("1. What was the original prompt or task the agent was given?")
        failure_desc = typer.prompt("2. What was wrong with the output?")
        expected = typer.prompt("3. What should it have done instead?")

        context_data = {
            "original_prompt": original_prompt,
            "failure_description": failure_desc,
            "expected_behaviour": expected,
        }

        success = update_remedy_context(id, context_data)
        if success:
            console.print(f"\n[green]✓ Context saved for remedy {id}. Status → PENDING.[/green]")

            # Call prompt refiner to generate refined prompt
            try:
                import sys
                sys.path.insert(0, str(__import__("pathlib").Path.home() / "Documents" / "agentclinic-python" / "src"))
                from prompt_refiner import refine_prompt
                import asyncio
                result = asyncio.run(refine_prompt(
                    context_data["original_prompt"],
                    context_data["failure_description"],
                    context_data["expected_behaviour"],
                ))
                save_refinement_result(id, result)
                if result.get("root_cause"):
                    console.print(f"\n[dim]Root cause:[/dim] {result['root_cause']}")
                console.print(f"\n[cyan]Refined prompt:[/cyan]")
                console.print(f"[yellow]{result['refined_prompt'][:500]}{'...' if len(result['refined_prompt']) > 500 else ''}[/yellow]")
                console.print(f"\n[dim]Changes made:[/dim]")
                for change in result["changes_made"]:
                    console.print(f"  • {change}")
            except Exception as e:
                console.print(f"[dim]Note: Could not generate refined prompt: {e}[/dim]")
        else:
            console.print(f"[red]✗ Could not save context for remedy {id}.[/red]")
        return

    if action not in ["approve", "reject", "context"]:
        console.print("[red]Usage: /remedies [approve|reject|context] [--id ID][/red]")
        return

    if not id:
        pending = get_pending_remedies()
        if not pending:
            console.print("[dim]No pending remedies.[/dim]")
            return
        id = pending[0]["id"]

    status = "APPROVED" if action == "approve" else "REJECTED"
    success = update_remedy_status(id, status)

    if success and status == "APPROVED":
        try:
            import requests

            diagnosis_id = id
            requests.patch(
                f"http://localhost:8000/api/diagnose/{diagnosis_id}/approve",
                timeout=5,
            )
        except Exception as e:
            console.print(f"[dim]Note: Could not sync to AgentClinic: {e}[/dim]")

    if success:
        console.print(f"[green]Remedy {id} {status}.[/green]")
    else:
        console.print(f"[red]Remedy {id} not found.[/red]")


@app.command()
def progress():
    """Show 4-week action tracking: saves vs acted-on per week."""
    session = Session()
    table = Table(
        title="4-Week Progress", show_header=True, header_style="bold magenta"
    )
    table.add_column("Week of", style="dim")
    table.add_column("Saved", justify="right")
    table.add_column("Acted on", justify="right")
    table.add_column("Rate", justify="right")

    for week_offset in range(3, -1, -1):
        week_start = datetime.now() - timedelta(weeks=week_offset + 1)
        week_end = datetime.now() - timedelta(weeks=week_offset)
        label = week_start.strftime("%b %d")

        saves = (
            session.query(SavedPost)
            .filter(SavedPost.created_at >= week_start)
            .filter(SavedPost.created_at < week_end)
            .count()
        )
        acted = (
            session.query(UserAction)
            .filter(UserAction.acted_at >= week_start)
            .filter(UserAction.acted_at < week_end)
            .filter(UserAction.action_type == "acted")
            .count()
        )
        rate = f"{(acted / saves * 100):.0f}%" if saves > 0 else "—"
        table.add_row(label, str(saves), str(acted), rate)

    session.close()
    console.print(table)


@app.command()
def report(
    agent: str = typer.Argument(..., help="Agent or project name"),
    description: str = typer.Argument("", help="What went wrong (free text)"),
    failure_type: str = typer.Option("quality", help="Failure type: loop, crash, quality, timeout, unknown"),
):
    """Report an agent failure to AgentClinic for diagnosis."""
    import subprocess
    import sys

    if not description:
        console.print("[red]Usage: /report <agent-name> '<description>' [--failure-type TYPE][/red]")
        console.print("[dim]Example: /report job-pipeline 'All candidates passed' --failure-type quality[/dim]")
        return

    # Call report.py at agentclinic root
    report_script = Path.home() / "Documents" / "agentclinic-python" / "report.py"
    clinic_python = Path.home() / "Documents" / "agentclinic-python" / "venv" / "bin" / "python"
    python_exe = str(clinic_python) if clinic_python.exists() else sys.executable

    try:
        result = subprocess.run(
            [
                python_exe,
                str(report_script),
                "--agent", agent,
                "--session-type", "aibriefing",
                "--symptom", description,
                "--failure-type", failure_type,
            ],
            capture_output=True,
            text=True,
            timeout=60,
        )

        if result.returncode == 0:
            console.print(f"[green]✓ {result.stdout.strip()}[/green]")
        else:
            console.print(f"[red]✗ {result.stderr.strip()}[/red]")
    except subprocess.TimeoutExpired:
        console.print("[red]✗ Diagnosis timed out.[/red]")
    except Exception as e:
        console.print(f"[red]✗ Error reporting failure: {e}[/red]")


@app.command()
def main():
    """Start the AI Briefing chatbot"""
    chat_loop()


if __name__ == "__main__":
    app()
