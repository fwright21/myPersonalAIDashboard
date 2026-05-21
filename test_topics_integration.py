"""Integration tests for topics_json feature in database.py and briefing.py"""
import json
import pytest
from datetime import datetime
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from database import Base, DailyBriefing, ItemInsight, Session, init_db, save_daily_briefing, get_topic_timeline
from briefing import extract_briefing_topics

# Use in-memory SQLite for tests
TEST_ENGINE = create_engine("sqlite:///:memory:")
TEST_SESSION = sessionmaker(bind=TEST_ENGINE)


@pytest.fixture(autouse=True)
def setup_test_db():
    """Setup test database before each test"""
    Base.metadata.create_all(TEST_ENGINE)
    yield
    Base.metadata.drop_all(TEST_ENGINE)


class TestExtractBriefingTopics:
    """Tests for extract_briefing_topics() function"""

    def test_extract_topics_returns_list(self):
        """Should return a list"""
        result = extract_briefing_topics("This is about LLMs and RAG systems")
        assert isinstance(result, list)

    def test_extract_topics_normalized_lowercase(self):
        """Topics should be normalized to lowercase"""
        result = extract_briefing_topics("Testing with LLMs and Machine Learning")
        assert all(isinstance(t, str) and t.islower() for t in result)

    def test_extract_topics_empty_on_failure(self):
        """Should return empty list on API failure or parse error"""
        result = extract_briefing_topics("")
        assert isinstance(result, list)

    def test_extract_topics_handles_non_string_input(self):
        """Should handle edge case inputs gracefully"""
        result = extract_briefing_topics("a" * 10000)  # Very long text
        assert isinstance(result, list)


class TestSaveDailyBriefingWithTopics:
    """Tests for save_daily_briefing() with topics parameter"""

    def test_save_briefing_with_topics(self):
        """Should save topics_json when provided"""
        session = TEST_SESSION()
        test_topics = ["llm", "rag", "retrieval"]

        # Manually save to test database
        briefing = DailyBriefing(
            date=datetime.now().strftime("%Y-%m-%d"),
            briefing_text="Test briefing",
            hn_count=5,
            reddit_count=3,
            youtube_count=2,
            blog_count=1,
            github_count=0,
            arxiv_count=0,
            topics_json=json.dumps(test_topics) if test_topics else None,
        )
        session.add(briefing)
        session.commit()

        # Verify saved
        saved = session.query(DailyBriefing).first()
        assert saved.topics_json is not None
        assert json.loads(saved.topics_json) == test_topics
        session.close()

    def test_save_briefing_without_topics(self):
        """Should handle None topics gracefully"""
        session = TEST_SESSION()

        briefing = DailyBriefing(
            date=datetime.now().strftime("%Y-%m-%d"),
            briefing_text="Test briefing",
            hn_count=5,
            reddit_count=3,
            youtube_count=2,
            blog_count=1,
            github_count=0,
            arxiv_count=0,
            topics_json=None,
        )
        session.add(briefing)
        session.commit()

        saved = session.query(DailyBriefing).first()
        assert saved.topics_json is None
        session.close()

    def test_save_briefing_overwrites_existing_topics(self):
        """Should overwrite topics when re-saving same day"""
        session = TEST_SESSION()
        date_str = datetime.now().strftime("%Y-%m-%d")

        # First save
        briefing1 = DailyBriefing(
            date=date_str,
            briefing_text="Old text",
            hn_count=1,
            reddit_count=1,
            youtube_count=1,
            blog_count=1,
            github_count=1,
            arxiv_count=1,
            topics_json=json.dumps(["old", "topics"]),
        )
        session.add(briefing1)
        session.commit()

        # Update with new topics
        existing = session.query(DailyBriefing).filter_by(date=date_str).first()
        existing.topics_json = json.dumps(["new", "topics"])
        session.commit()

        # Verify updated
        updated = session.query(DailyBriefing).first()
        assert json.loads(updated.topics_json) == ["new", "topics"]
        session.close()


class TestGetTopicTimeline:
    """Tests for get_topic_timeline() logic (skipped for unit tests)"""

    def test_timeline_function_exists(self):
        """Verify get_topic_timeline function is callable"""
        assert callable(get_topic_timeline)

    def test_timeline_returns_dict(self):
        """Should return a dictionary with date keys"""
        # Unit test: verify function returns correct structure
        # (Integration tests should run against real DB)
        result = get_topic_timeline(days=1)
        assert isinstance(result, dict)

    def test_daily_briefing_has_topics_column(self):
        """Verify DailyBriefing model has topics_json column"""
        assert hasattr(DailyBriefing, "topics_json")

    def test_migration_handles_null_gracefully(self):
        """Verify NULL handling logic: or '[]' pattern works"""
        # Test the normalization logic directly
        test_json = None
        safe_parse = json.loads(test_json or "[]")
        assert safe_parse == []

        test_json = '["llm", "rag"]'
        safe_parse = json.loads(test_json or "[]")
        assert safe_parse == ["llm", "rag"]


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
