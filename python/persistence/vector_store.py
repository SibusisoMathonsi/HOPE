"""
Vector Database - Layer 4 of Persistence
Sentence-BERT embeddings for trading lessons with semantic search
"""

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import List, Optional, Dict, Tuple
from collections import defaultdict
import math


@dataclass
class EmbeddedLesson:
    """Represents a trading lesson with semantic embedding"""

    lesson_id: str
    title: str
    content: str
    lesson_type: str
    source_agent: str
    created_at: datetime
    embedding: List[float]
    metadata: Dict[str, any] = field(default_factory=dict)


class VectorStore:
    """In-memory vector database for semantic search"""

    def __init__(self, embedding_dim: int = 384):
        """
        Initialize VectorStore

        Args:
            embedding_dim: Dimension of embeddings (default 384 for Sentence-BERT)
        """
        self.embedding_dim = embedding_dim
        self.lessons: Dict[str, EmbeddedLesson] = {}
        self.embeddings: Dict[str, List[float]] = {}
        self.lesson_index: Dict[str, str] = {}  # For fast lookups

    def add_lesson(self, lesson: EmbeddedLesson) -> None:
        """
        Add a lesson to the store

        Args:
            lesson: EmbeddedLesson to add
        """
        if len(lesson.embedding) != self.embedding_dim:
            raise ValueError(
                f"Embedding dimension mismatch: expected {self.embedding_dim}, "
                f"got {len(lesson.embedding)}"
            )

        self.lessons[lesson.lesson_id] = lesson
        self.embeddings[lesson.lesson_id] = lesson.embedding
        self.lesson_index[lesson.lesson_id] = lesson.lesson_id

    def get_lesson(self, lesson_id: str) -> Optional[EmbeddedLesson]:
        """
        Get a lesson by ID

        Args:
            lesson_id: ID of the lesson

        Returns:
            EmbeddedLesson if found, None otherwise
        """
        return self.lessons.get(lesson_id)

    def delete_lesson(self, lesson_id: str) -> bool:
        """
        Delete a lesson from the store

        Args:
            lesson_id: ID of the lesson to delete

        Returns:
            True if deleted, False if not found
        """
        if lesson_id in self.lessons:
            del self.lessons[lesson_id]
            del self.embeddings[lesson_id]
            del self.lesson_index[lesson_id]
            return True
        return False

    def count(self) -> int:
        """
        Get total number of lessons

        Returns:
            Number of lessons in store
        """
        return len(self.lessons)

    def _cosine_similarity(self, vec1: List[float], vec2: List[float]) -> Decimal:
        """
        Calculate cosine similarity between two vectors

        Args:
            vec1: First vector
            vec2: Second vector

        Returns:
            Cosine similarity as Decimal (0-1)
        """
        dot_product = sum(a * b for a, b in zip(vec1, vec2))

        norm1 = math.sqrt(sum(a * a for a in vec1))
        norm2 = math.sqrt(sum(b * b for b in vec2))

        if norm1 == 0 or norm2 == 0:
            return Decimal("0")

        similarity = dot_product / (norm1 * norm2)
        return Decimal(str(max(0, min(1, similarity))))

    def semantic_search(
        self,
        query_embedding: List[float],
        limit: int = 10,
        threshold: Optional[Decimal] = None,
        lesson_type: Optional[str] = None,
    ) -> List[EmbeddedLesson]:
        """
        Semantic search for similar lessons

        Args:
            query_embedding: Query embedding vector
            limit: Maximum number of results
            threshold: Minimum similarity threshold
            lesson_type: Filter by lesson type

        Returns:
            List of similar EmbeddedLessons sorted by similarity
        """
        results = []

        for lesson_id, embedding in self.embeddings.items():
            lesson = self.lessons[lesson_id]

            # Filter by type if specified
            if lesson_type and lesson.lesson_type != lesson_type:
                continue

            # Calculate similarity
            similarity = self._cosine_similarity(query_embedding, embedding)

            # Filter by threshold
            if threshold and similarity < threshold:
                continue

            results.append((lesson, similarity))

        # Sort by similarity descending
        results.sort(key=lambda x: x[1], reverse=True)

        # Return top results
        return [lesson for lesson, _ in results[:limit]]

    def find_duplicates(
        self, threshold: Decimal = Decimal("0.95")
    ) -> List[Tuple[str, str, Decimal]]:
        """
        Find duplicate or near-duplicate lessons

        Args:
            threshold: Similarity threshold for duplicates

        Returns:
            List of (lesson_id1, lesson_id2, similarity) tuples
        """
        duplicates = []
        lesson_ids = list(self.embeddings.keys())

        for i, lesson_id1 in enumerate(lesson_ids):
            for lesson_id2 in lesson_ids[i + 1 :]:
                embedding1 = self.embeddings[lesson_id1]
                embedding2 = self.embeddings[lesson_id2]

                similarity = self._cosine_similarity(embedding1, embedding2)

                if similarity >= threshold:
                    duplicates.append((lesson_id1, lesson_id2, similarity))

        return duplicates

    def cluster_lessons(
        self, num_clusters: Optional[int] = None
    ) -> List[List[EmbeddedLesson]]:
        """
        Cluster lessons by embedding similarity (K-means style)

        Args:
            num_clusters: Number of clusters (None for automatic detection)

        Returns:
            List of lesson clusters
        """
        if not self.lessons:
            return []

        # Automatic cluster detection
        if num_clusters is None:
            num_clusters = max(2, len(self.lessons) // 3)

        # Simple clustering: use first k lessons as centroids
        lesson_list = list(self.lessons.values())
        num_clusters = min(num_clusters, len(lesson_list))

        centroids = [lesson.embedding for lesson in lesson_list[:num_clusters]]
        clusters: List[List[EmbeddedLesson]] = [[] for _ in range(num_clusters)]

        # Assign each lesson to nearest centroid
        for lesson in lesson_list:
            min_distance = float("inf")
            best_cluster = 0

            for i, centroid in enumerate(centroids):
                similarity = self._cosine_similarity(lesson.embedding, centroid)
                distance = float(1 - similarity)

                if distance < min_distance:
                    min_distance = distance
                    best_cluster = i

            clusters[best_cluster].append(lesson)

        # Remove empty clusters
        return [c for c in clusters if c]

    def recommend_lessons(
        self,
        query_embedding: List[float],
        limit: int = 5,
        lesson_type: Optional[str] = None,
        exclude_ids: Optional[List[str]] = None,
    ) -> List[EmbeddedLesson]:
        """
        Get personalized lesson recommendations

        Args:
            query_embedding: User's query embedding
            limit: Number of recommendations
            lesson_type: Filter by lesson type
            exclude_ids: Lesson IDs to exclude

        Returns:
            List of recommended EmbeddedLessons
        """
        exclude_ids = exclude_ids or []
        results = []

        for lesson_id, embedding in self.embeddings.items():
            if lesson_id in exclude_ids:
                continue

            lesson = self.lessons[lesson_id]

            if lesson_type and lesson.lesson_type != lesson_type:
                continue

            similarity = self._cosine_similarity(query_embedding, embedding)
            results.append((lesson, similarity))

        # Sort by similarity descending
        results.sort(key=lambda x: x[1], reverse=True)

        return [lesson for lesson, _ in results[:limit]]

    def get_statistics(self) -> Dict[str, any]:
        """
        Get store statistics

        Returns:
            Dictionary with statistics
        """
        by_type = defaultdict(int)
        by_agent = defaultdict(int)

        for lesson in self.lessons.values():
            by_type[lesson.lesson_type] += 1
            by_agent[lesson.source_agent] += 1

        return {
            "total_lessons": len(self.lessons),
            "by_type": dict(by_type),
            "by_agent": dict(by_agent),
            "embedding_dim": self.embedding_dim,
        }

    def get_lessons_by_type(self, lesson_type: str) -> List[EmbeddedLesson]:
        """
        Get all lessons of a specific type

        Args:
            lesson_type: Type of lesson

        Returns:
            List of matching EmbeddedLessons
        """
        return [
            lesson
            for lesson in self.lessons.values()
            if lesson.lesson_type == lesson_type
        ]

    def get_lessons_by_source_agent(self, agent_id: str) -> List[EmbeddedLesson]:
        """
        Get all lessons from a specific agent

        Args:
            agent_id: Agent ID

        Returns:
            List of matching EmbeddedLessons
        """
        return [
            lesson
            for lesson in self.lessons.values()
            if lesson.source_agent == agent_id
        ]

    def get_all_lessons(self) -> List[EmbeddedLesson]:
        """
        Get all lessons

        Returns:
            List of all EmbeddedLessons
        """
        return list(self.lessons.values())

    def search_by_title(self, query: str) -> List[EmbeddedLesson]:
        """
        Search lessons by title (keyword search)

        Args:
            query: Search query

        Returns:
            List of matching EmbeddedLessons
        """
        query_lower = query.lower()
        return [
            lesson
            for lesson in self.lessons.values()
            if query_lower in lesson.title.lower()
        ]

    def search_by_content(self, query: str) -> List[EmbeddedLesson]:
        """
        Search lessons by content (keyword search)

        Args:
            query: Search query

        Returns:
            List of matching EmbeddedLessons
        """
        query_lower = query.lower()
        return [
            lesson
            for lesson in self.lessons.values()
            if query_lower in lesson.content.lower()
        ]
