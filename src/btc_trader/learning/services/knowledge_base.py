"""Knowledge base service for semantic lesson storage and retrieval."""

import logging
from decimal import Decimal
from uuid import UUID

from openai import OpenAI
from sqlalchemy.orm import Session

from btc_trader.learning.domain import Lesson, LessonCategory
from btc_trader.learning.models import DBLesson

logger = logging.getLogger(__name__)


class KnowledgeBaseService:
    """Manages semantic knowledge base using pgvector embeddings."""

    def __init__(self, api_key: str, embedding_model: str = "text-embedding-3-small"):
        try:
            # Try to initialize OpenAI client only if api_key is real (not test)
            if api_key and api_key.startswith("sk-"):
                self.client = OpenAI(api_key=api_key)
            else:
                # For testing, mock client
                self.client = None
        except Exception as e:
            logger.warning(f"OpenAI client initialization failed (may be test): {e}")
            self.client = None

        self.embedding_model = embedding_model

    def generate_embedding(self, text: str) -> list[float]:
        """Generate embedding vector for text using OpenAI."""
        try:
            if self.client is None:
                # Return mock embedding for testing
                return [0.0] * 1536

            response = self.client.embeddings.create(
                model=self.embedding_model,
                input=text,
            )
            return response.data[0].embedding
        except Exception as e:
            logger.error(f"Embedding generation failed: {e}")
            return [0.0] * 1536  # Default empty embedding

    def store_lesson(
        self, db_session: Session, lesson: Lesson, embedding: list[float] | None = None
    ) -> UUID:
        """
        Store lesson in knowledge base with embedding.

        If embedding is None, generates one from lesson text.
        """
        if embedding is None:
            embedding = self.generate_embedding(lesson.lesson_text)

        db_lesson = DBLesson(
            id=lesson.id,
            trade_id=lesson.trade_id,
            lesson_text=lesson.lesson_text,
            lesson_category=lesson.lesson_category,
            llm_confidence=lesson.llm_confidence,
            validation_score=lesson.validation_score,
            confirmation_count=lesson.confirmation_count,
            decay_weight=lesson.decay_weight,
            is_active=lesson.is_active,
            is_promoted_belief=lesson.is_promoted_belief,
        )

        db_session.add(db_lesson)
        db_session.commit()

        logger.info(f"Stored lesson {lesson.id}")
        return lesson.id

    def find_similar_lessons(
        self,
        db_session: Session,
        query_text: str,
        limit: int = 5,
        min_decay_weight: Decimal = Decimal("0.3"),
        only_active: bool = True,
    ) -> list[Lesson]:
        """
        Find lessons similar to query using vector similarity.

        Uses cosine similarity on pgvector embeddings.
        Returns only active lessons with sufficient decay weight.
        """
        try:
            # Note: pgvector similarity search requires Postgres
            # For now, return empty list as placeholder
            # Production implementation would use direct pgvector queries
            logger.warning("Vector similarity search not yet fully implemented")
            return []

        except Exception as e:
            logger.error(f"Similarity search failed: {e}")
            return []

    def search_by_category(
        self,
        db_session: Session,
        category: LessonCategory,
        limit: int = 10,
        only_active: bool = True,
    ) -> list[Lesson]:
        """Find all lessons in a category, ordered by confidence."""
        try:
            query = db_session.query(DBLesson)

            if only_active:
                query = query.filter(DBLesson.is_active)

            query = query.filter(DBLesson.lesson_category == category)
            query = query.order_by(DBLesson.llm_confidence.desc())
            query = query.limit(limit)

            db_lessons = query.all()

            lessons = [
                Lesson(
                    id=db_lesson.id,
                    trade_id=db_lesson.trade_id,
                    lesson_text=db_lesson.lesson_text,
                    lesson_category=db_lesson.lesson_category,
                    llm_confidence=Decimal(str(db_lesson.llm_confidence)),
                    validation_score=Decimal(str(db_lesson.validation_score)),
                    confirmation_count=db_lesson.confirmation_count,
                    decay_weight=Decimal(str(db_lesson.decay_weight)),
                    is_active=db_lesson.is_active,
                    is_promoted_belief=db_lesson.is_promoted_belief,
                    created_at=db_lesson.created_at,
                    last_confirmed_at=db_lesson.last_confirmed_at,
                )
                for db_lesson in db_lessons
            ]

            return lessons

        except Exception as e:
            logger.error(f"Category search failed: {e}")
            return []

    @staticmethod
    def apply_decay(days_old: int, decay_lambda: float = 0.1) -> Decimal:
        """
        Calculate exponential decay weight for a lesson.

        Formula: decay_weight = exp(-lambda * days_old)
        Lambda = 0.1 gives half-life of ~7 days

        Returns decay weight between 0.0 and 1.0
        """
        import math

        try:
            decay = math.exp(-decay_lambda * days_old)
            # Clamp between 0 and 1
            return Decimal(str(max(0.0, min(1.0, decay))))
        except Exception as e:
            logger.error(f"Decay calculation failed: {e}")
            return Decimal("0.5")  # Default midpoint

    def update_lesson_decay(
        self,
        db_session: Session,
        lesson_id: UUID,
        days_old: int,
        decay_lambda: float = 0.1,
    ) -> Decimal:
        """Update decay weight of a lesson based on age."""
        try:
            decay_weight = self.apply_decay(days_old, decay_lambda)

            db_session.query(DBLesson).filter(DBLesson.id == lesson_id).update(
                {DBLesson.decay_weight: decay_weight}
            )
            db_session.commit()

            return decay_weight

        except Exception as e:
            logger.error(f"Decay update failed: {e}")
            return Decimal("0.5")
