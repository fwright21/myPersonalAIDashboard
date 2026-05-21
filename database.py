import json
from sqlalchemy import (
    create_engine,
    Column,
    Integer,
    String,
    Text,
    DateTime,
    Float,
    func,
    distinct,
)
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from datetime import datetime, timedelta

Base = declarative_base()
engine = create_engine(
    "sqlite:////Users/francescawright/Documents/AIBriefing/aibriefing.db"
)
Session = sessionmaker(bind=engine)


class DailyBriefing(Base):
    __tablename__ = "daily_briefings"
    id = Column(Integer, primary_key=True)
    date = Column(String, unique=True)
    briefing_text = Column(Text)
    hn_count = Column(Integer)
    reddit_count = Column(Integer)
    youtube_count = Column(Integer)
    blog_count = Column(Integer)
    github_count = Column(Integer)
    arxiv_count = Column(Integer)
    topics_json = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.now)


class SavedPost(Base):
    __tablename__ = "saved_posts"
    id = Column(Integer, primary_key=True)
    date = Column(String)
    source = Column(String)
    content = Column(Text)
    url = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.now)


class RawSource(Base):
    __tablename__ = "raw_sources"
    id = Column(Integer, primary_key=True)
    date = Column(String)
    source_type = Column(String)
    title = Column(Text)
    url = Column(String, nullable=True)
    score = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=datetime.now)


class ItemInsight(Base):
    __tablename__ = "item_insights"
    id = Column(Integer, primary_key=True)
    save_id = Column(Integer, nullable=True)
    date = Column(String)
    title = Column(Text)
    summary = Column(Text)
    why_interesting = Column(Text)
    tags_json = Column(Text)  # stored as JSON string
    item_type = Column(String)
    signal_level = Column(String, default="normal")  # normal, low, high
    created_at = Column(DateTime, default=datetime.now)


class DailyDigest(Base):
    __tablename__ = "daily_digests"
    id = Column(Integer, primary_key=True)
    digest_date = Column(String, unique=True)
    digest_text = Column(Text)
    top_trends_json = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.now)


# NEW: Tables for embeddings and evaluations
class ResourceEmbedding(Base):
    __tablename__ = "resource_embeddings"
    id = Column(Integer, primary_key=True)
    source_id = Column(Integer)
    source_type = Column(String)  # "telegram", "hn", "reddit", etc.
    embedding_vector = Column(Text)  # JSON string of the 768-dim vector
    created_at = Column(DateTime, default=datetime.now)


class ResourceEvaluation(Base):
    __tablename__ = "resource_evaluations"
    id = Column(Integer, primary_key=True)
    source_id = Column(Integer)
    substance_score = Column(Float)
    hype_score = Column(Float)
    advantages = Column(Text)  # JSON list
    disadvantages = Column(Text)  # JSON list
    key_takeaway = Column(Text)
    time_investment = Column(String)
    topics = Column(Text)  # JSON list
    recommendation = Column(String)  # "deep_dive", "skim", "archive"
    created_at = Column(DateTime, default=datetime.now)


class UserAction(Base):
    __tablename__ = "user_actions"
    id = Column(Integer, primary_key=True)
    save_id = Column(Integer)  # references SavedPost.id
    action_type = Column(String)  # "acted", "skipped"
    notes = Column(Text, nullable=True)
    acted_at = Column(DateTime, default=datetime.now)


class PredictionSource(Base):
    __tablename__ = "prediction_sources"
    id = Column(Integer, primary_key=True)
    source_name = Column(String)  # "state_of_ai", "latent_space", "youtube_predictions"
    title = Column(Text)
    summary = Column(Text)
    url = Column(String, nullable=True)
    published_date = Column(String, nullable=True)
    fetched_at = Column(DateTime, default=datetime.now)


class Remedy(Base):
    __tablename__ = "remedies"
    id = Column(Integer, primary_key=True)
    diagnosis_id = Column(Integer)
    agent_name = Column(String)
    session_type = Column(String)
    ailment = Column(String)
    therapy = Column(String)
    treatment_steps = Column(Text)
    status = Column(String, default="PENDING")
    created_at = Column(DateTime, default=datetime.now)
    reviewed_at = Column(DateTime, nullable=True)
    reviewed_by = Column(String, nullable=True)


def init_db():
    Base.metadata.create_all(engine)
    # Idempotent migration: add topics_json column if it doesn't exist
    try:
        with engine.connect() as conn:
            conn.execute("ALTER TABLE daily_briefings ADD COLUMN topics_json TEXT")
            conn.commit()
    except Exception:
        # Column already exists or other error — safe to ignore
        pass
    print("✅ Database initialised")


def save_daily_briefing(
    briefing_text, hn, reddit, youtube, blogs, github, arxiv, topics=None
):
    session = Session()
    date_str = datetime.now().strftime("%Y-%m-%d")

    existing = session.query(DailyBriefing).filter_by(date=date_str).first()
    if existing:
        existing.briefing_text = briefing_text
        existing.hn_count = len(hn)
        existing.reddit_count = len(reddit)
        existing.youtube_count = len(youtube)
        existing.blog_count = len(blogs)
        existing.github_count = len(github)
        existing.arxiv_count = len(arxiv)
        existing.topics_json = json.dumps(topics) if topics else None
        # Remove stale raw sources so re-runs don't produce duplicate rows
        session.query(RawSource).filter_by(date=date_str).delete()
    else:
        briefing = DailyBriefing(
            date=date_str,
            briefing_text=briefing_text,
            hn_count=len(hn),
            reddit_count=len(reddit),
            youtube_count=len(youtube),
            blog_count=len(blogs),
            github_count=len(github),
            arxiv_count=len(arxiv),
            topics_json=json.dumps(topics) if topics else None,
        )
        session.add(briefing)

    for item in hn:
        session.add(
            RawSource(
                date=date_str,
                source_type="hn",
                title=item["title"],
                url=item.get("url"),
                score=item.get("score"),
            )
        )
    for item in reddit:
        session.add(
            RawSource(
                date=date_str,
                source_type="reddit",
                title=item["title"],
                url=item.get("url"),
                score=item.get("score"),
            )
        )
    for item in youtube:
        session.add(
            RawSource(
                date=date_str,
                source_type="youtube",
                title=item["title"],
                url=item.get("url"),
            )
        )
    for item in blogs:
        session.add(
            RawSource(
                date=date_str,
                source_type="blog",
                title=item["title"],
                url=item.get("url"),
            )
        )
    for item in github:
        session.add(
            RawSource(
                date=date_str,
                source_type="github",
                title=item["title"],
                url=item.get("url"),
                score=item.get("stars"),
            )
        )
    for item in arxiv:
        session.add(
            RawSource(
                date=date_str,
                source_type="arxiv",
                title=item["title"],
                url=item.get("url"),
            )
        )

    session.commit()
    session.close()
    print(f"✅ Saved today's briefing to database")


def save_telegram_post(content, url=None):
    session = Session()
    post = SavedPost(
        date=datetime.now().strftime("%Y-%m-%d"),
        source="telegram",
        content=content,
        url=url,
    )
    session.add(post)
    session.commit()
    save_id = post.id
    session.close()
    return save_id


def upsert_item_insight(
    save_id, title, summary, why_interesting, tags, item_type, signal_level="normal"
):
    """Update existing insight for a save, or create one if it doesn't exist."""
    session = Session()
    date_str = datetime.now().strftime("%Y-%m-%d")
    existing = session.query(ItemInsight).filter_by(save_id=save_id).first()
    if existing:
        existing.title = title
        existing.summary = summary
        existing.why_interesting = why_interesting
        existing.tags_json = json.dumps(tags)
        existing.item_type = item_type
        existing.signal_level = signal_level
    else:
        session.add(
            ItemInsight(
                save_id=save_id,
                date=date_str,
                title=title,
                summary=summary,
                why_interesting=why_interesting,
                tags_json=json.dumps(tags),
                item_type=item_type,
                signal_level=signal_level,
            )
        )
    session.commit()
    session.close()


def get_saves_needing_fresh_insights():
    """Return saves that have useful content (IMAGE ANALYSIS) but still have poor/missing insights."""
    session = Session()
    posts = session.query(SavedPost).all()
    poor_insight_save_ids = {
        i.save_id
        for i in session.query(ItemInsight).all()
        if i.title
        in (
            "Unknown item",
            "Instagram Reel",
            "Instagram Post",
            "LinkedIn Post",
            "Image Analysis",
        )
        or i.signal_level == "low"
    }
    session.close()
    result = []
    for p in posts:
        content = p.content or ""
        has_useful_content = any(
            marker in content
            for marker in [
                "IMAGE ANALYSIS:",
                "INSTAGRAM REEL TRANSCRIPT:",
                "GITHUB REPO:",
            ]
        )
        if has_useful_content and p.id in poor_insight_save_ids:
            result.append(p)
    return result


def save_item_insight(
    save_id, title, summary, why_interesting, tags, item_type, signal_level="normal"
):
    session = Session()
    date_str = datetime.now().strftime("%Y-%m-%d")
    insight = ItemInsight(
        save_id=save_id,
        date=date_str,
        title=title,
        summary=summary,
        why_interesting=why_interesting,
        tags_json=json.dumps(tags),
        item_type=item_type,
        signal_level=signal_level,
    )
    session.add(insight)
    session.commit()
    session.close()


def save_daily_digest(digest_text, top_trends=None):
    session = Session()
    date_str = datetime.now().strftime("%Y-%m-%d")
    existing = session.query(DailyDigest).filter_by(digest_date=date_str).first()
    if existing:
        existing.digest_text = digest_text
        existing.top_trends_json = json.dumps(top_trends) if top_trends else None
    else:
        digest = DailyDigest(
            digest_date=date_str,
            digest_text=digest_text,
            top_trends_json=json.dumps(top_trends) if top_trends else None,
        )
        session.add(digest)
    session.commit()
    session.close()
    print("✅ Saved daily digest to database")


def save_prediction_sources(source_name: str, entries: list):
    """Save prediction source entries to database."""
    if not entries:
        return
    session = Session()
    for entry in entries:
        existing = (
            session.query(PredictionSource)
            .filter_by(source_name=source_name, title=entry.get("title", ""))
            .first()
        )
        if not existing:
            pred = PredictionSource(
                source_name=source_name,
                title=entry.get("title", ""),
                summary=entry.get("summary", ""),
                url=entry.get("url", ""),
                published_date=entry.get("published", ""),
            )
            session.add(pred)
    session.commit()
    session.close()
    print(f"✅ Saved {len(entries)} prediction entries from {source_name}")


def get_prediction_sources(days=7):
    """Get recent prediction sources."""
    session = Session()
    cutoff = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
    preds = (
        session.query(PredictionSource)
        .filter(PredictionSource.fetched_at >= cutoff)
        .order_by(PredictionSource.fetched_at.desc())
        .all()
    )
    session.close()
    return preds


# NEW: Store evaluation results
def store_evaluation(source_id: int, eval_result: dict):
    """Store evaluation in database"""
    session = Session()
    evaluation = ResourceEvaluation(
        source_id=source_id,
        substance_score=eval_result.get("substance", 0),
        hype_score=eval_result.get("hype", 0),
        advantages=json.dumps(eval_result.get("advantages", [])),
        disadvantages=json.dumps(eval_result.get("disadvantages", [])),
        key_takeaway=eval_result.get("key_takeaway", ""),
        time_investment=eval_result.get("time_investment", ""),
        topics=json.dumps(eval_result.get("topics", [])),
        recommendation=eval_result.get("recommendation", "skim"),
    )
    session.add(evaluation)
    session.commit()
    session.close()
    print(f"✅ Stored evaluation for source {source_id}")


# NEW: Get evaluation for a source
def get_evaluation(source_id: int):
    """Get evaluation for a source"""
    session = Session()
    eval = session.query(ResourceEvaluation).filter_by(source_id=source_id).first()
    session.close()
    return eval


def update_post_content(post_id: int, content: str):
    """Update the content of an existing SavedPost (used for backfill)."""
    session = Session()
    post = session.query(SavedPost).filter_by(id=post_id).first()
    if post:
        post.content = content
        session.commit()
    session.close()


def get_posts_needing_backfill():
    """Return SavedPosts that have no useful content — bare URLs or unprocessed Instagram/LinkedIn links."""
    session = Session()
    posts = session.query(SavedPost).all()
    session.close()
    needs_backfill = []
    for p in posts:
        if not p.url:
            continue
        content = (p.content or "").strip()
        # Bare URL — content is just the URL with nothing else
        if content == p.url.strip():
            needs_backfill.append(p)
        # Instagram or LinkedIn saved without a transcript or image analysis
        elif ("instagram.com" in p.url or "linkedin.com" in p.url) and not any(
            marker in content
            for marker in [
                "INSTAGRAM REEL TRANSCRIPT:",
                "IMAGE ANALYSIS:",
                "EXTRACTED_TEXT:",
            ]
        ):
            needs_backfill.append(p)
    return needs_backfill


def get_saves_by_day(days=14):
    """Return a dict of {date_str: count} for the last N days."""
    session = Session()
    cutoff = (datetime.now() - timedelta(days=days - 1)).strftime("%Y-%m-%d")
    posts = session.query(SavedPost).filter(SavedPost.date >= cutoff).all()
    session.close()
    counts = {}
    for p in posts:
        counts[p.date] = counts.get(p.date, 0) + 1
    # Fill in zeros for missing days
    result = {}
    for i in range(days):
        d = (datetime.now() - timedelta(days=days - 1 - i)).strftime("%Y-%m-%d")
        result[d] = counts.get(d, 0)
    return result


def get_saves_with_insights(days=14):
    """Return recent SavedPosts joined with their ItemInsight (if any)."""
    session = Session()
    cutoff = (datetime.now() - timedelta(days=days - 1)).strftime("%Y-%m-%d")
    posts = (
        session.query(SavedPost)
        .filter(SavedPost.date >= cutoff)
        .order_by(SavedPost.created_at.desc())
        .all()
    )
    insights_map = {i.save_id: i for i in session.query(ItemInsight).all() if i.save_id}
    acted_ids = {
        a.save_id
        for a in session.query(UserAction).filter_by(action_type="acted").all()
    }
    result = []
    for p in posts:
        insight = insights_map.get(p.id)
        result.append(
            {
                "id": p.id,
                "date": p.date,
                "content": p.content or "",
                "url": p.url or "",
                "acted": p.id in acted_ids,
                "title": insight.title if insight else "",
                "summary": insight.summary if insight else "",
                "why_interesting": insight.why_interesting if insight else "",
                "tags": json.loads(insight.tags_json or "[]") if insight else [],
                "signal_level": insight.signal_level if insight else "normal",
            }
        )
    session.close()
    return result


def get_todays_saves():
    session = Session()
    date_str = datetime.now().strftime("%Y-%m-%d")
    posts = session.query(SavedPost).filter_by(date=date_str).all()
    session.close()
    return posts


def get_recent_briefings(days=7):
    session = Session()
    briefings = (
        session.query(DailyBriefing)
        .order_by(DailyBriefing.created_at.desc())
        .limit(days)
        .all()
    )
    session.close()
    return briefings


def get_recent_insights(days=7):
    """Get item insights from the last N days for trend detection"""
    session = Session()
    cutoff = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
    insights = (
        session.query(ItemInsight)
        .filter(ItemInsight.date >= cutoff)
        .filter(ItemInsight.signal_level != "low")
        .order_by(ItemInsight.created_at.desc())
        .all()
    )
    session.close()
    return insights


def get_recent_digests(days=7):
    """Get recent daily digests for trend context"""
    session = Session()
    digests = (
        session.query(DailyDigest)
        .order_by(DailyDigest.created_at.desc())
        .limit(days)
        .all()
    )
    session.close()
    return digests


def get_recurring_tags(days=7, min_count=2):
    """Find tags that appear multiple times across recent insights"""
    insights = get_recent_insights(days)
    tag_counts = {}
    for insight in insights:
        try:
            tags = json.loads(insight.tags_json or "[]")
            for tag in tags:
                tag_counts[tag] = tag_counts.get(tag, 0) + 1
        except Exception:
            pass
    return {tag: count for tag, count in tag_counts.items() if count >= min_count}


def get_topic_velocity(days=7):
    """Compare tag frequency this week vs last week. Returns {tag: {current, previous, velocity}}."""
    now = datetime.now()
    this_week_cutoff = (now - timedelta(days=days)).strftime("%Y-%m-%d")
    last_week_cutoff = (now - timedelta(days=days * 2)).strftime("%Y-%m-%d")

    session = Session()
    this_week_insights = (
        session.query(ItemInsight).filter(ItemInsight.date >= this_week_cutoff).all()
    )
    last_week_insights = (
        session.query(ItemInsight)
        .filter(ItemInsight.date >= last_week_cutoff)
        .filter(ItemInsight.date < this_week_cutoff)
        .all()
    )
    session.close()

    def count_tags(insights):
        counts = {}
        for i in insights:
            try:
                tags = json.loads(i.tags_json or "[]")
                for t in tags:
                    counts[t] = counts.get(t, 0) + 1
            except Exception:
                pass
        return counts

    this_week_counts = count_tags(this_week_insights)
    last_week_counts = count_tags(last_week_insights)

    result = {}
    all_tags = set(this_week_counts.keys()) | set(last_week_counts.keys())
    for tag in all_tags:
        current = this_week_counts.get(tag, 0)
        previous = last_week_counts.get(tag, 0)
        if current > 0 or previous > 0:
            velocity = (
                "rising"
                if current > previous
                else "falling"
                if current < previous
                else "stable"
            )
            result[tag] = {
                "current": current,
                "previous": previous,
                "velocity": velocity,
            }

    return result


def get_topic_timeline(days=14):
    """Returns daily tag counts for the last N days, merging ItemInsight.tags_json and DailyBriefing.topics_json. {date: {tag: count}}."""
    session = Session()

    # Get all insights in date range
    cutoff = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
    insights = session.query(ItemInsight).filter(ItemInsight.date >= cutoff).all()
    briefings = session.query(DailyBriefing).filter(DailyBriefing.date >= cutoff).all()
    session.close()

    # Build timeline: {date: {tag: count}}
    timeline = {}
    for i in range(days):
        d = (datetime.now() - timedelta(days=days - 1 - i)).strftime("%Y-%m-%d")
        timeline[d] = {}

    # Add tags from ItemInsight.tags_json
    for insight in insights:
        try:
            tags = json.loads(insight.tags_json or "[]")
            for tag in tags:
                normalized_tag = (
                    tag.lower().strip()
                    if isinstance(tag, str)
                    else str(tag).lower().strip()
                )
                if insight.date in timeline:
                    timeline[insight.date][normalized_tag] = (
                        timeline[insight.date].get(normalized_tag, 0) + 1
                    )
        except Exception:
            pass

    # Add topics from DailyBriefing.topics_json
    for briefing in briefings:
        try:
            topics = json.loads(briefing.topics_json or "[]")
            for topic in topics:
                normalized_topic = (
                    topic.lower().strip()
                    if isinstance(topic, str)
                    else str(topic).lower().strip()
                )
                if briefing.date in timeline:
                    timeline[briefing.date][normalized_topic] = (
                        timeline[briefing.date].get(normalized_topic, 0) + 1
                    )
        except Exception:
            pass

    return timeline


def mark_acted(save_id: int, action_type: str = "acted", notes: str = None):
    """Record that the user acted on a saved post. No-op if already recorded."""
    session = Session()
    existing = (
        session.query(UserAction)
        .filter_by(save_id=save_id, action_type=action_type)
        .first()
    )
    if not existing:
        session.add(UserAction(save_id=save_id, action_type=action_type, notes=notes))
        session.commit()
    session.close()


def get_unacted_saves_count():
    """Count saves from the last 7 days with no user action recorded."""
    session = Session()
    cutoff = (datetime.now() - timedelta(days=7)).strftime("%Y-%m-%d")
    acted_ids = {a.save_id for a in session.query(UserAction).all()}
    count = (
        session.query(SavedPost)
        .filter(SavedPost.date >= cutoff)
        .filter(SavedPost.id.notin_(acted_ids) if acted_ids else True)
        .count()
    )
    session.close()
    return count


def get_action_stats(days=7):
    """Return action counts for the last N days. Counts distinct save_ids to avoid overcounting."""
    session = Session()
    cutoff = datetime.now() - timedelta(days=days)
    total_saves = (
        session.query(SavedPost).filter(SavedPost.created_at >= cutoff).count()
    )
    total_acted = (
        session.query(func.count(distinct(UserAction.save_id)))
        .filter(UserAction.acted_at >= cutoff)
        .filter(UserAction.action_type == "acted")
        .scalar()
        or 0
    )
    session.close()
    return {"saves": total_saves, "acted": total_acted, "days": days}


if __name__ == "__main__":
    init_db()
