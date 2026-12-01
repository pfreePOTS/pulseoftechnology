"""PULSE-046: daily refresh of topic newsletter briefings from current coverage."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from unittest.mock import patch

from backend.models.article import Article, ArticleStatus
from backend.models.source import Source, SourceType
from backend.models.topic import AdoptionState, TopicStatus
from backend.services import topic_briefings
from backend.services.ai_service import SUMMARY_FAILED_TEXT
from backend.tests.domain_fixtures import make_topic


def _source(db) -> Source:
    src = db.query(Source).first()
    if src is None:
        src = Source(name="Test", url="https://example.com/rss", type=SourceType.rss)
        db.add(src)
        db.flush()
    return src


def _article(db, topic_id: int, title: str, ingested_at: datetime) -> Article:
    a = Article(
        source_id=_source(db).id,
        topic_id=topic_id,
        title=title,
        url=f"https://example.com/{topic_id}/{title.replace(' ', '-')}",
        content=f"Body of {title}",
        published_at=ingested_at,
        ingested_at=ingested_at,
        status=ArticleStatus.processed,
    )
    db.add(a)
    db.flush()
    return a


def _topic(db, name: str, status: TopicStatus):
    return make_topic(
        db,
        name=name,
        domain_slug="ai",
        status=status,
        urgency_score=8.0,
        adoption_state=AdoptionState.learn_about,
    )


def test_refresh_uses_only_recent_articles_on_pipeline_topics(db_session):
    now = datetime.now(UTC)
    fresh = _topic(db_session, "AI Policy & Regulation", TopicStatus.watched)
    stale = _topic(db_session, "Cooling theme", TopicStatus.selected)
    pending = _topic(db_session, "Not on radar", TopicStatus.pending)
    recent = _article(db_session, fresh.id, "EU delays AI Act rules", now - timedelta(days=1))
    _article(db_session, fresh.id, "Old policy story", now - timedelta(days=20))
    _article(db_session, stale.id, "Stale story", now - timedelta(days=10))
    _article(db_session, pending.id, "Pending story", now - timedelta(hours=2))
    db_session.commit()

    calls: list[tuple[int, list[int]]] = []

    def fake_generate(topic, articles, db):
        calls.append((topic.id, [a.id for a in articles]))
        topic.summary = "EU pushed back AI Act deadlines."
        topic.newsletter_briefing = {"what_is_it": "Fresh", "what_changed": "New delay"}
        return topic.summary

    with (
        patch.object(topic_briefings, "is_llm_configured", return_value=True),
        patch.object(topic_briefings, "generate_topic_summary", side_effect=fake_generate),
    ):
        refreshed = topic_briefings.refresh_topic_briefings(db_session, now=now)

    assert refreshed == 1
    assert calls == [(fresh.id, [recent.id])]
    db_session.refresh(fresh)
    assert fresh.newsletter_briefing["what_changed"] == "New delay"


def test_refresh_keeps_previous_briefing_when_generation_fails(db_session):
    now = datetime.now(UTC)
    topic = _topic(db_session, "AI Policy & Regulation", TopicStatus.watched)
    topic.summary = "Earlier good summary."
    topic.newsletter_briefing = {"what_is_it": "Earlier briefing"}
    _article(db_session, topic.id, "EU delays AI Act rules", now - timedelta(hours=5))
    db_session.commit()

    def failing_generate(t, articles, db):
        t.summary = SUMMARY_FAILED_TEXT
        return SUMMARY_FAILED_TEXT

    with (
        patch.object(topic_briefings, "is_llm_configured", return_value=True),
        patch.object(topic_briefings, "generate_topic_summary", side_effect=failing_generate),
    ):
        refreshed = topic_briefings.refresh_topic_briefings(db_session, now=now)

    assert refreshed == 0
    db_session.refresh(topic)
    assert topic.summary == "Earlier good summary."
    assert topic.newsletter_briefing == {"what_is_it": "Earlier briefing"}


def test_briefing_refresh_runs_before_newsletter_send():
    from backend.scheduler import briefing_refresh_time

    assert briefing_refresh_time(7, 0) == (6, 30)
    assert briefing_refresh_time(0, 10) == (23, 40)


def test_refresh_skips_without_llm(db_session):
    topic = _topic(db_session, "AI Policy & Regulation", TopicStatus.watched)
    _article(db_session, topic.id, "EU delays AI Act rules", datetime.now(UTC))
    db_session.commit()

    with (
        patch.object(topic_briefings, "is_llm_configured", return_value=False),
        patch.object(topic_briefings, "generate_topic_summary") as gen,
    ):
        assert topic_briefings.refresh_topic_briefings(db_session) == 0
    gen.assert_not_called()
