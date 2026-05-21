#!/usr/bin/env python3
"""
Claude Skill Reviewer - Review and install pending Claude skills
"""

import json
import os
import re
import shutil
import subprocess
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Optional

import requests
import yaml
from dotenv import load_dotenv
from groq import Groq
from rich.console import Console
from rich.panel import Panel
from rich.prompt import Confirm, Prompt
from rich.rule import Rule
from rich.table import Table
from rich import box
from tavily import TavilyClient

load_dotenv()
console = Console()

# Paths
PENDING_FOLDER = Path.home() / "Documents" / "AIBriefing" / "pending_claude_skills" / "pending"
APPROVED_FOLDER = Path.home() / "Documents" / "AIBriefing" / "pending_claude_skills" / "approved"
REJECTED_FOLDER = Path.home() / "Documents" / "AIBriefing" / "pending_claude_skills" / "rejected"
PARKED_FOLDER = Path.home() / "Documents" / "AIBriefing" / "pending_claude_skills" / "parked"
SKILLS_FOLDER = Path.home() / ".claude" / "skills"
CLAUDE_MD = Path.home() / ".claude" / "CLAUDE.md"

# Clients
groq_client = Groq(api_key=os.getenv("GROQ_API_KEY"))
GROQ_MODEL = "llama-3.3-70b-versatile"
tavily_client = None
TAVILY_API_KEY = os.getenv("TAVILY_API_KEY")

STOP_WORDS = {
    "what", "is", "it", "this", "the", "a", "an", "does", "do", "can",
    "could", "how", "about", "you", "i", "me", "my", "have", "has", "been",
    "being", "review", "from", "that", "of", "all", "did", "done", "doing",
    "for", "in", "on", "with", "are", "were",
}


def get_tavily_client():
    global tavily_client
    if tavily_client is None and TAVILY_API_KEY:
        tavily_client = TavilyClient(api_key=TAVILY_API_KEY)
    return tavily_client


def fetch_github_info(repo_url: str) -> dict:
    try:
        parts = repo_url.split("github.com/")[-1].split("/")
        if len(parts) < 2:
            return {}
        owner, repo = parts[0], parts[1].split("?")[0].split("#")[0]
        resp = requests.get(f"https://api.github.com/repos/{owner}/{repo}", timeout=10)
        if resp.status_code != 200:
            return {}
        data = resp.json()
        return {
            "stars": data.get("stargazers_count", 0),
            "forks": data.get("forks_count", 0),
            "license": data.get("license", {}).get("name", "Unknown"),
            "description": data.get("description", ""),
            "last_updated": data.get("updated_at", "")[:10],
            "language": data.get("language", ""),
            "topics": data.get("topics", [])[:5],
        }
    except Exception:
        return {}


def extract_search_topic(question: str, content: str, title: str) -> str:
    question_lower = question.lower()

    skill_references = [
        "that repo", "this repo", "this tool", "that tool",
        "the skills from this", "specific skills of that",
        "skills from this", "the skills", "available skills",
        "what skills", "list of skills", "skill list",
    ]
    for ref in skill_references:
        if ref in question_lower:
            return title

    quoted = re.findall(r'"([^"]+)"', question)
    if quoted:
        quoted_term = quoted[0]
        if quoted_term.lower() in content.lower() or quoted_term.lower() in title.lower():
            return quoted_term

    patterns = [
        r"what is ([a-z0-9\-]+)",
        r"how does ([a-z0-9\-]+) work",
        r"about ([a-z0-9\-]+)",
    ]
    for pattern in patterns:
        match = re.search(pattern, question_lower)
        if match:
            term = match.group(1)
            if term in content.lower() or term in title.lower():
                return term

    topics = []
    for line in content.split("\n"):
        if line.startswith("TOPICS:"):
            topics = [t.strip() for t in line.replace("TOPICS:", "").split(",")]
            break

    skill_keywords = ["skill", "skills", "list", "available", "review"]
    if any(kw in question_lower for kw in skill_keywords) and topics:
        return f"{title} {' '.join(topics[:3])}"

    words = [w for w in question.split() if w.lower() not in STOP_WORDS and len(w) > 2]
    return " ".join([title] + words[:3])


def search_web(question: str, skill_title: str, url: str, content: str) -> str:
    question_lower = question.lower()
    search_parts = [skill_title]

    if any(w in question_lower for w in ("price", "cost", "free")):
        search_parts.append("pricing cost free")
    if any(w in question_lower for w in ("install", "setup", "download")):
        search_parts.append("install setup")
    if any(w in question_lower for w in ("cloud", "local")):
        search_parts.append("cloud local")
    if any(w in question_lower for w in ("skills", "list")):
        search_parts.append("skills list available")
    if "github" in question_lower:
        search_parts.append("github")
    if any(w in question_lower for w in ("update", "recent")):
        search_parts.append("recent update")

    words = [
        w.lower()
        for w in re.findall(r"\b\w+\b", question)
        if w.lower() not in STOP_WORDS and len(w) > 3
    ]
    relevant_words = [w for w in words if w not in skill_title.lower().split()]
    search_parts.extend(relevant_words[:4])

    search_query = " ".join(search_parts[:8])

    client = get_tavily_client()
    if not client:
        return "[yellow]Tavily not configured. Add TAVILY_API_KEY to .env to enable web search.[/yellow]"

    try:
        results = client.search(query=search_query, max_results=5, include_answer=True)
        if not results.get("results"):
            return "No results found."

        answer_lines = []
        if results.get("answer"):
            answer_lines.append(f"[bold]{results['answer']}[/bold]")

        for r in results["results"][:3]:
            snippet = r.get("content", "")[:250]
            link = r.get("url", "")
            rtitle = r.get("title", "")
            answer_lines.append(f"[cyan]{rtitle}[/cyan]\n  {snippet}...\n  [dim]{link}[/dim]")

        return "\n\n".join(answer_lines).strip()
    except Exception as e:
        return f"[red]Search error: {e}[/red]"


def fetch_repo_skills(url: str) -> list:
    if not url or "github.com" not in url:
        return []
    try:
        parts = url.split("github.com/")[-1].split("/")
        if len(parts) < 2:
            return []
        owner, repo = parts[0], parts[1].split("?")[0].split("#")[0]
        repo = repo.replace(".git", "")

        temp_dir = Path(tempfile.mkdtemp())
        clone_dir = temp_dir / repo

        result = subprocess.run(
            ["git", "clone", "--depth", "1", f"https://github.com/{owner}/{repo}.git", str(clone_dir)],
            capture_output=True,
            timeout=30,
        )
        if result.returncode != 0:
            return []

        skills = []
        for pattern in ["**/*.skill", "**/SKILL.md", "**/skills.json", "**/README.md"]:
            for f in clone_dir.glob(pattern):
                if f.is_file():
                    name = f.stem if f.suffix == ".skill" else f.name
                    if name.lower() not in ("readme", "changelog"):
                        skills.append({
                            "name": name.replace("_", "-").replace(" ", "-").lower(),
                            "path": str(f),
                            "file": f.name,
                        })

        readme = clone_dir / "README.md"
        if readme.exists():
            skill_patterns = re.findall(
                r"`?([a-z0-9\-]+[/][a-z0-9\-]+/?skill[a-z0-9\-]*)`?",
                readme.read_text(),
                re.IGNORECASE,
            )
            for sp in skill_patterns:
                name = sp.split("/")[-1].replace("skill", "").strip("-")
                if name and not any(s["name"] == name for s in skills):
                    skills.append({"name": name, "path": f"README: {sp}", "file": "README"})

        shutil.rmtree(temp_dir, ignore_errors=True)
        return skills
    except Exception as e:
        console.print(f"[dim]Could not fetch repo skills: {e}[/dim]")
        return []


def analyze_repo_skills(skills: list, content: str, claude_md_context: str) -> list:
    if not skills:
        return []

    skills_text = "\n".join([f"- {s['name']} ({s['file']})" for s in skills])
    prompt = f"""You are a skill-match analyst. Evaluate these available skills for Francesca.

## About Francesca
- AI engineer transitioning from conversational AI design (voice AI/healthcare)
- Primary stack: Python, LangChain
- Uses Claude Code daily
- Follows Pre-Build Pipeline for new projects

## Available skills in the repo:
{skills_text}

## Her recent interests (from context):
{content[:500]}

For each skill, return a JSON array with:
- "name": the skill name
- "match": "high", "medium", or "low"
- "why": one sentence explaining why it matches (or doesn't)

Return ONLY a JSON array, no markdown:"""

    try:
        response = groq_client.chat.completions.create(
            model=GROQ_MODEL,
            messages=[
                {"role": "system", "content": "You are skill-match analyst. Return valid JSON array only."},
                {"role": "user", "content": prompt},
            ],
        )
        result_text = response.choices[0].message.content.strip()
        if "```json" in result_text:
            result_text = result_text.split("```json")[1].split("```")[0]
        elif "```" in result_text:
            result_text = result_text.split("```")[1].split("```")[0]
        return json.loads(result_text)
    except Exception as e:
        console.print(f"[dim]Skill analysis error: {e}[/dim]")
        return []


def load_claude_md() -> str:
    try:
        return CLAUDE_MD.read_text()
    except Exception as e:
        console.print(f"[red]Warning: Could not load CLAUDE.md: {e}[/red]")
        return ""


def analyze_skill(content: str, url: str, claude_md_context: str) -> dict:
    extracted_text = ""
    summary = ""
    topics = ""

    current_section = None
    for line in content.split("\n"):
        if line.startswith("EXTRACTED_TEXT:"):
            current_section = "extracted"
            extracted_text = line.replace("EXTRACTED_TEXT:", "").strip()
        elif line.startswith("SUMMARY:"):
            current_section = "summary"
            summary = line.replace("SUMMARY:", "").strip()
        elif line.startswith("TOPICS:"):
            current_section = "topics"
            topics = line.replace("TOPICS:", "").strip()
        elif current_section == "extracted" and line.strip():
            extracted_text += " " + line.strip()
        elif current_section == "summary" and line.strip():
            summary += " " + line.strip()
        elif current_section == "topics" and line.strip():
            topics += " " + line.strip()

    full_context = f"""## Extracted from screenshot:
{extracted_text[:500] if extracted_text else "N/A"}

## Summary:
{summary if summary else "N/A"}

## Topics:
{topics if topics else "N/A"}"""

    prompt = f"""You are a skill-relevance-reviewer. Your job is to evaluate Claude skills/agents for Francesca.

## About Francesca
- AI engineer transitioning from conversational AI design (voice AI/healthcare)
- Primary stack: Python, LangChain
- Uses Claude Code daily for coding tasks
- Following Pre-Build Pipeline for new projects

## Skill to Evaluate
{full_context}

## Source: {url or "Screenshot/image"}

Evaluate and return ONLY this JSON with detailed analysis:
{{"what_it_does": "2-3 sentences on what this skill/tool does", "why_useful": "2-3 sentences why Francesca would find this useful given her context", "when_to_use": "2-3 specific use cases for this skill", "relevant": true/false, "confidence": "high/medium/low", "suggested_placement": "Skills/Agents/MCPs"}}"""

    try:
        response = groq_client.chat.completions.create(
            model=GROQ_MODEL,
            messages=[
                {"role": "system", "content": "You are skill-relevance-reviewer. Be concise. Return valid JSON only."},
                {"role": "user", "content": prompt},
            ],
        )
        result_text = response.choices[0].message.content.strip()
        if "```json" in result_text:
            result_text = result_text.split("```json")[1].split("```")[0]
        elif "```" in result_text:
            result_text = result_text.split("```")[1].split("```")[0]
        return json.loads(result_text)
    except Exception as e:
        console.print(f"[red]Analysis error: {e}[/red]")
        return {
            "what_it_does": "Could not analyze",
            "why_useful": "Could not analyze",
            "when_to_use": "Could not analyze",
            "suggested_placement": "Skills",
            "relevant": False,
            "confidence": "low",
        }


def parse_skill_file(file_path: Path) -> dict:
    content = file_path.read_text()
    metadata = {}
    main_content = content

    if content.startswith("---"):
        parts = content.split("---", 2)
        if len(parts) >= 3:
            try:
                metadata = yaml.safe_load(parts[1]) or {}
                main_content = parts[2].strip()
            except Exception:
                pass

    return {"metadata": metadata, "content": main_content, "raw": content}


def extract_title(content: str, url: str) -> str:
    if url and "github.com" in url:
        match = url.split("github.com/")[-1].split("/")[0:2]
        if len(match) >= 2:
            return f"{match[0]}/{match[1]}"

    lines = content.strip().split("\n")

    for line in lines:
        if "/" in line and ("github" in line.lower() or "http" in line.lower()):
            parts = line.split("/")
            if len(parts) >= 2:
                for i, part in enumerate(parts):
                    if "github" in part.lower() and i + 2 < len(parts):
                        return f"{parts[i + 1]}/{parts[i + 2].split()[0].split('?')[0]}"

    for line in lines:
        line = line.strip()
        if not line or line.startswith(("EXTRACTED_TEXT", "SUMMARY", "TOPICS")):
            continue
        if line.startswith("#"):
            line = line.strip("#").strip()
        if any(x in line.lower() for x in ["agent", "skill", "repo", "tool"]):
            if 3 < len(line) < 60:
                return line

    for line in lines:
        if "@" in line:
            parts = line.split("@")
            if len(parts) >= 2:
                username = parts[1].split()[0].split("/")[0].strip()
                if username and len(username) > 2:
                    return f"@{username}"

    return url.split("/")[-1][:50] if url else "Claude Skill"


def download_github_skill(url: str, skill_name: str) -> Optional[Path]:
    if "github.com" not in url:
        return None
    try:
        parts = url.split("github.com/")[-1].split("/")
        if len(parts) < 2:
            return None
        owner, repo = parts[0], parts[1].split("?")[0].split("#")[0]
        repo = repo.replace(".git", "")

        clone_dir = Path.home() / "Documents" / "AIBriefing" / "temp_skills" / repo
        clone_dir.parent.mkdir(parents=True, exist_ok=True)

        if clone_dir.exists():
            subprocess.run(["git", "pull"], cwd=clone_dir, capture_output=True)
        else:
            subprocess.run(
                ["git", "clone", f"https://github.com/{owner}/{repo}.git", str(clone_dir)],
                capture_output=True,
            )

        skill_files = list(clone_dir.rglob("*.skill")) + list(clone_dir.glob("SKILL.md"))
        if skill_files:
            return skill_files[0]
        return clone_dir
    except Exception as e:
        console.print(f"[yellow]Could not download GitHub repo: {e}[/yellow]")
        return None


def install_skill(skill_data: dict, skill_file: Path, analysis: dict, url: str = "", content: str = "", customize: bool = False):
    skill_name = skill_file.stem.replace("_", "-").replace(" ", "-").lower()

    if url and "github.com" in url:
        console.print("\n[dim]Checking for repo skills...[/dim]")
        repo_skills = fetch_repo_skills(url)

        if repo_skills:
            console.print(f"[cyan]Found {len(repo_skills)} skills in repo[/cyan]")
            skill_analysis = analyze_repo_skills(repo_skills, content, load_claude_md())
            selected = [s for s in skill_analysis if s.get("match") in ("high", "medium")]

            if selected:
                console.print(f"\n[green]Best matches for you:[/green]")
                for s in selected[:10]:
                    match = s.get("match", "low").upper()
                    emoji = "✅" if match == "HIGH" else "⚠️"
                    console.print(f"  {emoji} {s.get('name', 'unknown')} ({match})")

                installed = 0
                for s in selected:
                    sname = s.get("name", "").lower()
                    if not sname:
                        continue
                    skill_folder = SKILLS_FOLDER / f"{sname}.skill"
                    skill_folder.mkdir(parents=True, exist_ok=True)
                    (skill_folder / "SKILL.md").write_text(f"""---
name: {sname}
description: {s.get("why", "Claude skill")}
---

# {sname}

## What it does
{s.get("why", "Claude skill")}

## Match level
{s.get("match", "unknown")}

## Source
{url}
""")
                    update_claude_md(sname, {
                        "what_it_does": s.get("why", "Claude skill"),
                        "when_to_use": s.get("why", "As needed"),
                        "suggested_placement": analysis.get("suggested_placement", "Skills"),
                    })
                    installed += 1

                console.print(f"\n[green]✓ Installed {installed} skills from repo[/green]")
                return
            else:
                console.print("[yellow]No matching skills found in repo[/yellow]")

    # Single skill installation
    skill_folder = SKILLS_FOLDER / f"{skill_name}.skill"
    skill_folder.mkdir(parents=True, exist_ok=True)

    if skill_file.is_file():
        shutil.copy(skill_file, skill_folder / "SKILL.md")
    else:
        (skill_folder / "SKILL.md").write_text(f"""---
name: {skill_name}
description: {analysis.get("what_it_does", "Claude skill")}
---

# {skill_name}

## What it does
{analysis.get("what_it_does", "N/A")}

## When to use
{analysis.get("when_to_use", "N/A")}

## Original content
{skill_data.get("raw", skill_data.get("content", ""))[:1000]}
""")

    update_claude_md(skill_name, analysis)
    console.print(f"[green]✓ Installed: {skill_name}[/green]")


def update_claude_md(skill_name: str, analysis: dict):
    """Add skill reference to CLAUDE.md, inserting after the |---|---| separator."""
    try:
        claude_content = CLAUDE_MD.read_text()
        placement = analysis.get("suggested_placement", "Skills").lower()

        if "agent" in placement:
            table_header = "| Agent | Activate when... |"
        elif "mcp" in placement:
            table_header = "| MCP | Purpose | When to use |"
        else:
            table_header = "| Skill | Auto-trigger when... |"

        # Truncate when_to_use to keep table readable
        when_to_use = analysis.get("when_to_use", "N/A")
        if len(when_to_use) > 80:
            when_to_use = when_to_use[:77] + "..."

        new_row = f"| `{skill_name}` | {when_to_use} |"

        if table_header not in claude_content:
            console.print(f"[yellow]Warning: Could not find table '{table_header}' in CLAUDE.md[/yellow]")
            return

        # Find the separator row after the header and insert after it
        header_pos = claude_content.index(table_header)
        after_header = claude_content[header_pos:]
        separator = "|---|---|"
        if separator in after_header:
            sep_pos = header_pos + after_header.index(separator) + len(separator)
            claude_content = claude_content[:sep_pos] + "\n" + new_row + claude_content[sep_pos:]
        else:
            # Fallback: insert directly after header
            claude_content = claude_content.replace(table_header, table_header + "\n" + new_row)

        CLAUDE_MD.write_text(claude_content)
        console.print(f"[green]✓ Updated CLAUDE.md ({placement} table)[/green]")
    except Exception as e:
        console.print(f"[yellow]Warning: Could not update CLAUDE.md: {e}[/yellow]")


def move_skill(source: Path, dest_folder: Path):
    dest_folder.mkdir(parents=True, exist_ok=True)
    shutil.move(str(source), str(dest_folder / source.name))


def park_skill(source: Path, note: str = ""):
    PARKED_FOLDER.mkdir(parents=True, exist_ok=True)
    content = source.read_text()
    if note:
        note_line = f"parked_note: {note}"
        if content.startswith("---"):
            parts = content.split("---", 2)
            if len(parts) >= 2:
                frontmatter = parts[1].strip()
                frontmatter += f"\nnote: {note}"
                content = f"---\n{frontmatter}\n---{parts[2]}"
        parked_file = PARKED_FOLDER / source.name
        parked_file.write_text(content)
        source.unlink()
    else:
        shutil.move(str(source), str(PARKED_FOLDER / source.name))


def print_banner():
    console.print()
    console.print(Panel(
        "[bold cyan]Claude Skill Reviewer[/bold cyan]\n"
        "[dim]Review, question, and install pending skills[/dim]",
        box=box.DOUBLE_EDGE,
        padding=(0, 4),
    ))
    console.print()


def print_skill_card(title: str, analysis: dict, github_info: dict, url: str, is_parked: bool, parked_note: str, topics_str: str, confidence: str, i: int, total: int):
    conf_bar = {"high": "[green]■■■[/green]", "medium": "[yellow]■■□[/yellow]", "low": "[red]■□□[/red]"}.get(confidence, "[yellow]■■□[/yellow]")
    placement = analysis.get("suggested_placement", "Skills")

    # Header line
    source_line = f"[cyan]{url}[/cyan]" if url else "[yellow]📷 Screenshot (no URL)[/yellow]"
    if github_info:
        stars = github_info.get("stars", 0)
        stars_str = f"⭐ {stars:,}" if stars else ""
        lic = github_info.get("license", "")
        updated = github_info.get("last_updated", "")
        meta = "  ".join(filter(None, [stars_str, lic, updated]))
        if meta:
            source_line += f"\n[dim]{meta}[/dim]"

    if is_parked:
        source_line = f"[yellow]📌 Parked: {parked_note or 'no note'}[/yellow]\n" + source_line

    body = (
        f"[bold green]What it does[/bold green]\n{analysis.get('what_it_does', 'N/A')}\n\n"
        f"[bold yellow]Why useful for you[/bold yellow]\n{analysis.get('why_useful', 'N/A')}\n\n"
        f"[bold blue]When to use[/bold blue]\n{analysis.get('when_to_use', 'N/A')}"
    )
    if topics_str:
        body += f"\n\n[dim]Topics: {topics_str}[/dim]"

    body += f"\n\n{conf_bar} [bold]{confidence.upper()}[/bold] confidence  ·  Place: [cyan]{placement}[/cyan]"

    console.print(Panel(
        f"{source_line}\n\n{body}",
        title=f"[bold]{i}/{total} — {title}[/bold]",
        border_style="cyan",
        padding=(1, 2),
    ))


def review_approved_skills():
    APPROVED_FOLDER.mkdir(parents=True, exist_ok=True)
    approved_files = list(APPROVED_FOLDER.glob("*.md"))

    console.print()
    console.print(Rule("[bold green]Installed Skills[/bold green]"))

    installed_skills = []
    if SKILLS_FOLDER.exists():
        for skill_dir in sorted(SKILLS_FOLDER.glob("*.skill")):
            skill_md = skill_dir / "SKILL.md"
            if skill_md.exists():
                desc = ""
                content = skill_md.read_text()
                if content.startswith("---"):
                    parts = content.split("---", 2)
                    if len(parts) >= 2:
                        for line in parts[1].split("\n"):
                            if line.startswith("description:"):
                                desc = line.replace("description:", "").strip()
                                break
                installed_skills.append({
                    "name": skill_dir.name.replace(".skill", ""),
                    "description": desc or "No description",
                    "path": skill_dir,
                })

    if installed_skills:
        table = Table(box=box.SIMPLE, show_header=True, header_style="bold")
        table.add_column("#", style="dim", width=3)
        table.add_column("Skill", style="cyan")
        table.add_column("Description")
        for i, skill in enumerate(installed_skills[:20], 1):
            desc = skill["description"]
            if len(desc) > 70:
                desc = desc[:67] + "..."
            table.add_row(str(i), skill["name"], desc)
        console.print(table)
    else:
        console.print("[yellow]No skills installed yet.[/yellow]")

    console.print("\n[dim][[u] Uninstall a skill  |  [Enter] Back][/dim]")
    action = Prompt.ask("Choose", default="")

    if action == "u" and installed_skills:
        num = Prompt.ask("Skill number to uninstall")
        try:
            idx = int(num) - 1
            if 0 <= idx < len(installed_skills):
                skill_to_remove = installed_skills[idx]
                if Confirm.ask(f"Uninstall [cyan]{skill_to_remove['name']}[/cyan]?"):
                    shutil.rmtree(skill_to_remove["path"])
                    try:
                        claude_content = CLAUDE_MD.read_text()
                        lines = claude_content.split("\n")
                        lines = [l for l in lines if f"`{skill_to_remove['name']}`" not in l]
                        CLAUDE_MD.write_text("\n".join(lines))
                    except Exception:
                        pass
                    console.print(f"[red]✓ Uninstalled: {skill_to_remove['name']}[/red]")
        except Exception:
            pass

    console.print()


def review_skills():
    for folder in (PENDING_FOLDER, APPROVED_FOLDER, REJECTED_FOLDER, PARKED_FOLDER):
        folder.mkdir(parents=True, exist_ok=True)

    claude_md_context = load_claude_md()
    pending_files = list(PENDING_FOLDER.glob("*.md"))
    parked_files = list(PARKED_FOLDER.glob("*.md"))
    all_files = pending_files + parked_files

    print_banner()

    if not all_files:
        console.print("[bold cyan]No pending Claude skills to review.[/bold cyan]\n")
        return

    console.print(f"[bold]{len(pending_files)} pending[/bold]  ·  [dim]{len(parked_files)} parked[/dim]\n")

    for i, skill_file in enumerate(all_files, 1):
        skill_data = parse_skill_file(skill_file)
        content = skill_data.get("content", skill_data.get("raw", ""))
        metadata = skill_data.get("metadata", {})
        url = metadata.get("url", "")
        parked_note = metadata.get("note", "")
        is_parked = skill_file in parked_files
        title = extract_title(content, url)

        # Fetch extra info
        github_info = {}
        if url and "github.com" in url:
            with console.status("[dim]Fetching GitHub info...[/dim]"):
                github_info = fetch_github_info(url)

        with console.status("[dim]Analysing...[/dim]"):
            analysis = analyze_skill(content, url, claude_md_context)

        confidence = analysis.get("confidence", "medium")

        topics_str = ""
        for line in content.split("\n"):
            if line.startswith("TOPICS:"):
                topics_str = line.replace("TOPICS:", "").strip()
                break

        print_skill_card(title, analysis, github_info, url, is_parked, parked_note, topics_str, confidence, i, len(all_files))

        # Action loop
        done = False
        while not done:
            console.print("\n[dim]  [i] Install   [x] Skip   [p] Park   [q] Question   [r] Review installed[/dim]")
            action = Prompt.ask(
                "  [bold yellow]>[/bold yellow]",
                choices=["i", "x", "p", "q", "r"],
                default="x",
            )

            if action == "r":
                review_approved_skills()
                continue

            if action == "q":
                while True:
                    question = Prompt.ask("\n  [cyan]Question (or 'done')[/cyan]")
                    if question.lower().strip() == "done":
                        break
                    with console.status("[dim]Searching...[/dim]"):
                        result = search_web(question, title, url, content)
                    console.print(Panel(result, title=f"[cyan]{question}[/cyan]", border_style="dim", padding=(1, 2)))
                    another = Prompt.ask("  Ask another?", choices=["y", "n"], default="n")
                    if another == "n":
                        break
                continue

            elif action == "i":
                skill_path = skill_file
                if url and "github.com" in url:
                    with console.status("[dim]Downloading from GitHub...[/dim]"):
                        downloaded = download_github_skill(url, title)
                    if downloaded:
                        skill_path = downloaded
                install_skill(skill_data, skill_path, analysis, url=url, content=content)
                move_skill(skill_file, APPROVED_FOLDER)
                done = True

            elif action == "x":
                if is_parked:
                    shutil.move(str(skill_file), str(PENDING_FOLDER / skill_file.name))
                console.print("[dim]Skipped.[/dim]")
                done = True

            elif action == "p":
                note = Prompt.ask("  [cyan]Note (optional)[/cyan]", default="")
                park_skill(skill_file, note)
                console.print("[yellow]📌 Parked.[/yellow]")
                done = True

    console.print()
    console.print(Rule("[bold green]Review complete[/bold green]"))
    console.print()


def check_pending_count() -> int:
    try:
        PENDING_FOLDER.mkdir(parents=True, exist_ok=True)
        return len(list(PENDING_FOLDER.glob("*.md")))
    except Exception:
        return 0


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1 and sys.argv[1] == "--count":
        print(check_pending_count())
    else:
        review_skills()
