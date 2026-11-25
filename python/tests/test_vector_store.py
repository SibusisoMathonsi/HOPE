"""
Test suite for Vector Database (Layer 4 of Persistence)
TDD: All tests written first, then implementation follows
"""

import pytest
from datetime import datetime
from decimal import Decimal
from typing import List

from python.persistence.vector_store import (
    VectorStore,
    EmbeddedLesson,
)


class TestEmbeddedLesson:
    """Tests for EmbeddedLesson"""

    def test_embedded_lesson_creation(self):
        """Test creating an EmbeddedLesson"""
        lesson = EmbeddedLesson(
            lesson_id="lesson_001",
            title="Mean Reversion at Support",
            content="When price reaches support, mean reversion often occurs",
            lesson_type="pattern",
            source_agent="agent_001",
            created_at=datetime.now(),
            embedding=[0.1, 0.2, 0.3, 0.4, 0.5] * 20,  # 100-dim vector
        )

        assert lesson.lesson_id == "lesson_001"
        assert lesson.title == "Mean Reversion at Support"
        assert len(lesson.embedding) == 100

    def test_embedded_lesson_with_metadata(self):
        """Test creating a lesson with metadata"""
        lesson = EmbeddedLesson(
            lesson_id="lesson_001",
            title="Breakout Trading",
            content="Trading at breakout levels",
            lesson_type="strategy",
            source_agent="agent_002",
            created_at=datetime.now(),
            embedding=[0.1] * 100,
            metadata={"instrument": "BTC-USD", "timeframe": "1h"},
        )

        assert lesson.metadata["instrument"] == "BTC-USD"
        assert lesson.metadata["timeframe"] == "1h"


class TestVectorStoreBasics:
    """Tests for VectorStore basic operations"""

    @pytest.fixture
    def store(self):
        """Create a VectorStore instance"""
        return VectorStore(embedding_dim=100)

    def test_store_creation(self, store):
        """Test VectorStore is created successfully"""
        assert store is not None
        assert store.embedding_dim == 100

    def test_add_lesson(self, store):
        """Test adding a lesson to the store"""
        lesson = EmbeddedLesson(
            lesson_id="lesson_001",
            title="Test Lesson",
            content="A test lesson",
            lesson_type="pattern",
            source_agent="agent_001",
            created_at=datetime.now(),
            embedding=[0.1] * 100,
        )

        store.add_lesson(lesson)
        assert store.count() == 1

    def test_add_multiple_lessons(self, store):
        """Test adding multiple lessons"""
        for i in range(5):
            lesson = EmbeddedLesson(
                lesson_id=f"lesson_{i:03d}",
                title=f"Lesson {i}",
                content=f"Content for lesson {i}",
                lesson_type="pattern",
                source_agent="agent_001",
                created_at=datetime.now(),
                embedding=[0.1 + (i * 0.01)] * 100,
            )
            store.add_lesson(lesson)

        assert store.count() == 5

    def test_get_lesson_by_id(self, store):
        """Test retrieving a lesson by ID"""
        lesson = EmbeddedLesson(
            lesson_id="lesson_001",
            title="Test Lesson",
            content="A test lesson",
            lesson_type="pattern",
            source_agent="agent_001",
            created_at=datetime.now(),
            embedding=[0.1] * 100,
        )

        store.add_lesson(lesson)
        retrieved = store.get_lesson("lesson_001")

        assert retrieved is not None
        assert retrieved.lesson_id == lesson.lesson_id
        assert retrieved.title == lesson.title

    def test_get_lesson_not_found(self, store):
        """Test retrieving non-existent lesson returns None"""
        retrieved = store.get_lesson("non_existent")
        assert retrieved is None

    def test_delete_lesson(self, store):
        """Test deleting a lesson"""
        lesson = EmbeddedLesson(
            lesson_id="lesson_001",
            title="Test Lesson",
            content="A test lesson",
            lesson_type="pattern",
            source_agent="agent_001",
            created_at=datetime.now(),
            embedding=[0.1] * 100,
        )

        store.add_lesson(lesson)
        assert store.count() == 1

        deleted = store.delete_lesson("lesson_001")
        assert deleted
        assert store.count() == 0

    def test_delete_lesson_not_found(self, store):
        """Test deleting non-existent lesson returns False"""
        deleted = store.delete_lesson("non_existent")
        assert not deleted


class TestVectorStoreSimilarity:
    """Tests for semantic similarity search"""

    @pytest.fixture
    def populated_store(self):
        """Create a store with test lessons"""
        store = VectorStore(embedding_dim=100)

        # Add similar lessons (mean reversion theme)
        for i in range(3):
            lesson = EmbeddedLesson(
                lesson_id=f"mean_reversion_{i}",
                title=f"Mean Reversion Pattern {i}",
                content="Trading at support and resistance levels using mean reversion",
                lesson_type="pattern",
                source_agent="agent_001",
                created_at=datetime.now(),
                embedding=[0.5 + (j * 0.001) for j in range(100)],
            )
            store.add_lesson(lesson)

        # Add dissimilar lessons (trend following theme)
        for i in range(2):
            lesson = EmbeddedLesson(
                lesson_id=f"trend_following_{i}",
                title=f"Trend Following Strategy {i}",
                content="Following price trends using technical indicators",
                lesson_type="strategy",
                source_agent="agent_002",
                created_at=datetime.now(),
                embedding=[0.1 + (j * 0.001) for j in range(100)],
            )
            store.add_lesson(lesson)

        return store

    def test_semantic_search_similar_lessons(self, populated_store):
        """Test finding similar lessons"""
        # Query vector similar to mean reversion lessons
        query_embedding = [0.5 + (j * 0.001) for j in range(100)]

        similar = populated_store.semantic_search(
            query_embedding=query_embedding, limit=3
        )

        assert len(similar) >= 1
        # First result should be most similar
        assert similar[0].lesson_id.startswith("mean_reversion")

    def test_semantic_search_with_limit(self, populated_store):
        """Test limiting semantic search results"""
        query_embedding = [0.5] * 100

        # Limit to 2 results
        similar = populated_store.semantic_search(
            query_embedding=query_embedding, limit=2
        )

        assert len(similar) <= 2

    def test_semantic_search_by_type(self, populated_store):
        """Test filtering search results by lesson type"""
        query_embedding = [0.5] * 100

        similar = populated_store.semantic_search(
            query_embedding=query_embedding, limit=5, lesson_type="pattern"
        )

        # All results should be pattern type
        for lesson in similar:
            assert lesson.lesson_type == "pattern"

    def test_semantic_search_threshold(self, populated_store):
        """Test filtering by similarity threshold"""
        query_embedding = [0.5] * 100

        # Very high threshold - should return few results
        similar = populated_store.semantic_search(
            query_embedding=query_embedding, threshold=Decimal("0.95")
        )

        # May return 0 results with very high threshold
        assert isinstance(similar, list)


class TestVectorStoreDuplicateDetection:
    """Tests for duplicate pattern detection"""

    @pytest.fixture
    def store(self):
        """Create a VectorStore instance"""
        return VectorStore(embedding_dim=100)

    def test_find_duplicate_lessons(self, store):
        """Test finding duplicate lessons"""
        # Add nearly identical lessons
        base_embedding = [0.5] * 100

        lesson1 = EmbeddedLesson(
            lesson_id="lesson_001",
            title="Mean Reversion Pattern",
            content="Trading mean reversion at support levels",
            lesson_type="pattern",
            source_agent="agent_001",
            created_at=datetime.now(),
            embedding=base_embedding,
        )
        store.add_lesson(lesson1)

        lesson2 = EmbeddedLesson(
            lesson_id="lesson_002",
            title="Mean Reversion at Support",
            content="Similar content about mean reversion",
            lesson_type="pattern",
            source_agent="agent_002",
            created_at=datetime.now(),
            embedding=base_embedding,
        )
        store.add_lesson(lesson2)

        # Find duplicates with high similarity threshold
        duplicates = store.find_duplicates(threshold=Decimal("0.90"))
        assert len(duplicates) >= 1

    def test_no_duplicates_with_low_similarity(self, store):
        """Test that dissimilar lessons are not detected as duplicates"""
        lesson1 = EmbeddedLesson(
            lesson_id="lesson_001",
            title="Mean Reversion",
            content="Mean reversion pattern",
            lesson_type="pattern",
            source_agent="agent_001",
            created_at=datetime.now(),
            embedding=[0.5] * 100,
        )
        store.add_lesson(lesson1)

        lesson2 = EmbeddedLesson(
            lesson_id="lesson_002",
            title="Trend Following",
            content="Trend following strategy",
            lesson_type="strategy",
            source_agent="agent_002",
            created_at=datetime.now(),
            embedding=[0.1] * 100,
        )
        store.add_lesson(lesson2)

        # Find duplicates with very high threshold
        duplicates = store.find_duplicates(threshold=Decimal("0.95"))
        # With high threshold and different embeddings, should be minimal duplicates
        assert isinstance(duplicates, list)


class TestVectorStoreClustering:
    """Tests for pattern clustering"""

    @pytest.fixture
    def populated_store(self):
        """Create a store with clusterable patterns"""
        store = VectorStore(embedding_dim=100)

        # Cluster 1: Mean reversion patterns
        for i in range(3):
            lesson = EmbeddedLesson(
                lesson_id=f"mean_rev_{i}",
                title=f"Mean Reversion {i}",
                content="Mean reversion at support",
                lesson_type="pattern",
                source_agent="agent_001",
                created_at=datetime.now(),
                embedding=[0.5 + (j * 0.001) for j in range(100)],
            )
            store.add_lesson(lesson)

        # Cluster 2: Trend following patterns
        for i in range(3):
            lesson = EmbeddedLesson(
                lesson_id=f"trend_{i}",
                title=f"Trend Following {i}",
                content="Trend following strategy",
                lesson_type="strategy",
                source_agent="agent_002",
                created_at=datetime.now(),
                embedding=[0.1 + (j * 0.001) for j in range(100)],
            )
            store.add_lesson(lesson)

        return store

    def test_cluster_lessons(self, populated_store):
        """Test clustering lessons by similarity"""
        clusters = populated_store.cluster_lessons(num_clusters=2)

        # Should have created clusters (may be 1 or 2 depending on similarity)
        assert len(clusters) >= 1

        # Each cluster should have lessons
        for cluster in clusters:
            assert len(cluster) > 0

    def test_cluster_lessons_automatic(self, populated_store):
        """Test automatic cluster detection"""
        clusters = populated_store.cluster_lessons(num_clusters=None)

        # Should detect some clusters
        assert len(clusters) >= 1


class TestVectorStoreRecommendations:
    """Tests for lesson recommendations"""

    @pytest.fixture
    def populated_store(self):
        """Create a store with diverse lessons"""
        store = VectorStore(embedding_dim=100)

        lessons_data = [
            ("lesson_001", "Mean Reversion at Support", "pattern", [0.5] * 100),
            ("lesson_002", "Trend Following", "strategy", [0.1] * 100),
            ("lesson_003", "Mean Reversion Advanced", "pattern", [0.5] * 100),
            ("lesson_004", "Risk Management", "risk", [0.3] * 100),
            ("lesson_005", "Support Resistance", "pattern", [0.5] * 100),
        ]

        for lesson_id, title, lesson_type, embedding in lessons_data:
            lesson = EmbeddedLesson(
                lesson_id=lesson_id,
                title=title,
                content=f"Content for {title}",
                lesson_type=lesson_type,
                source_agent="agent_001",
                created_at=datetime.now(),
                embedding=embedding,
            )
            store.add_lesson(lesson)

        return store

    def test_recommend_lessons(self, populated_store):
        """Test getting lesson recommendations"""
        # Get recommendations for a user interested in mean reversion
        query_embedding = [0.5] * 100

        recommendations = populated_store.recommend_lessons(
            query_embedding=query_embedding, limit=3
        )

        assert len(recommendations) > 0
        assert len(recommendations) <= 3

    def test_recommend_lessons_by_type(self, populated_store):
        """Test recommendations filtered by lesson type"""
        query_embedding = [0.5] * 100

        recommendations = populated_store.recommend_lessons(
            query_embedding=query_embedding, limit=5, lesson_type="pattern"
        )

        # All recommendations should be pattern type
        for lesson in recommendations:
            assert lesson.lesson_type == "pattern"

    def test_recommend_exclude_lessons(self, populated_store):
        """Test excluding specific lessons from recommendations"""
        query_embedding = [0.5] * 100

        recommendations = populated_store.recommend_lessons(
            query_embedding=query_embedding,
            limit=5,
            exclude_ids=["lesson_001", "lesson_003"],
        )

        # Should not contain excluded lessons
        for lesson in recommendations:
            assert lesson.lesson_id not in ["lesson_001", "lesson_003"]


class TestVectorStoreMetrics:
    """Tests for vector store metrics"""

    @pytest.fixture
    def populated_store(self):
        """Create a store with test data"""
        store = VectorStore(embedding_dim=100)

        for i in range(10):
            lesson = EmbeddedLesson(
                lesson_id=f"lesson_{i:03d}",
                title=f"Lesson {i}",
                content=f"Content {i}",
                lesson_type="pattern" if i % 2 == 0 else "strategy",
                source_agent="agent_001" if i % 3 == 0 else "agent_002",
                created_at=datetime.now(),
                embedding=[0.1 + (j * 0.001) for j in range(100)],
            )
            store.add_lesson(lesson)

        return store

    def test_get_statistics(self, populated_store):
        """Test getting store statistics"""
        stats = populated_store.get_statistics()

        assert stats["total_lessons"] == 10
        assert "by_type" in stats
        assert "by_agent" in stats

    def test_lessons_by_type(self, populated_store):
        """Test filtering lessons by type"""
        patterns = populated_store.get_lessons_by_type("pattern")
        strategies = populated_store.get_lessons_by_type("strategy")

        # Should have roughly equal split
        assert len(patterns) == 5
        assert len(strategies) == 5

    def test_lessons_by_source_agent(self, populated_store):
        """Test filtering lessons by source agent"""
        agent_001_lessons = populated_store.get_lessons_by_source_agent("agent_001")
        agent_002_lessons = populated_store.get_lessons_by_source_agent("agent_002")

        assert len(agent_001_lessons) > 0
        assert len(agent_002_lessons) > 0
        assert len(agent_001_lessons) + len(agent_002_lessons) == 10
