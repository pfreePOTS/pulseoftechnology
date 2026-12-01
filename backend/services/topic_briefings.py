"""Daily refresh of topic summaries and newsletter briefings from current coverage (PULSE-046)."""

from __future__ import annotations

import logging
from datetime import datetime

from sqlalchemy.orm import Session

from ..models.article import Article
from ..models.topic import Topic, TopicStatus
from .ai_service import SUMMARY_FAILED_TEXT, generate_topic_summary
from .article_language import title_contains_hangul
from .email_service import newsletter_article_ingest_cutoffs
from .llm_client import is_llm_configured
from .pipeline_settings import merge_pipeline_settings

logger = logging.getLogger(__name__)

BRIEFING_ARTICLE_LIMIT = 10


def refresh_topic_briefings(db: Session, *, now: datetime | None = None) -> int:
    """
    Regenerate ``summary`` and ``newsletter_briefing`` for watched/selected topics that have
    articles inside the newsletter deep-dive window. Returns how many topics were refreshed.

    Topics without recent coverage keep their previous text; a failed generation never
    overwrites a good briefing.
    """
    if not is_llm_configured():
        logger.info("[job] topic_briefings skipped reason=no_llm")
        return 0

    cutoff = newsletter_article_ingest_cutoffs(merge_pipeline_settings(db), now=now).legacy_fallback
    topics = (
        db.query(Topic)
        .filter(Topic.status.in_([TopicStatus.watched, TopicStatus.selected]))
        .order_by(Topic.urgency_score.desc())
        .all()
    )

    refreshed = 0
    for topic in topics:
        topic_id = topic.id
        rows = (
            db.query(Article)
            .filter(
                Article.topic_id == topic_id,
                Article.archived_at.is_(None),
                Article.ingested_at >= cutoff,
            )
            .order_by(Article.ingested_at.desc())
            .limit(BRIEFING_ARTICLE_LIMIT * 2)
            .all()
        )
        articles = [a for a in rows if not title_contains_hangul(a.title)][:BRIEFING_ARTICLE_LIMIT]
        if not articles:
            continue

        prev_summary = topic.summary
        prev_briefing = topic.newsletter_briefing
        try:
            result = generate_topic_summary(topic, articles, db)
        except Exception:
            logger.exception("[job] topic_briefings failed topic_id=%s", topic_id)
            db.rollback()
            continue
        if result == SUMMARY_FAILED_TEXT:
            topic.summary = prev_summary
            topic.newsletter_briefing = prev_briefing
            db.commit()
            continue
        db.commit()
        refreshed += 1

    logger.info("[job] topic_briefings finished refreshed=%d candidates=%d", refreshed, len(topics))
    return refreshed
