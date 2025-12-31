"""Tests for ChunkPlanningAgent."""

import hashlib
import sys
import os

# Add backend to path for direct import
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest


class TestChunkPlanningAgent:
    """Tests for ChunkPlanningAgent."""

    @pytest.fixture(autouse=True)
    def setup(self):
        """Set up test fixtures."""
        # Import here to avoid conftest issues
        from app.agents.chunk_planning import ChunkPlanningAgent
        self.ChunkPlanningAgent = ChunkPlanningAgent

    def test_empty_text_returns_empty_chunks(self):
        """Empty text should return empty chunk list."""
        agent = self.ChunkPlanningAgent(max_chunk_size=100)
        result = agent.plan("", "chapter-1", "job-1")
        
        assert result.chunks == []
        assert result.total_characters == 0

    def test_whitespace_only_returns_empty_chunks(self):
        """Whitespace-only text should return empty chunk list."""
        agent = self.ChunkPlanningAgent(max_chunk_size=100)
        result = agent.plan("   \n\n   ", "chapter-1", "job-1")
        
        assert result.chunks == []
        assert result.total_characters == 0

    def test_short_text_single_chunk(self):
        """Short text should result in a single chunk."""
        agent = self.ChunkPlanningAgent(max_chunk_size=100)
        text = "This is a short sentence."
        result = agent.plan(text, "chapter-1", "job-1")
        
        assert len(result.chunks) == 1
        assert result.chunks[0].text == text
        assert result.chunks[0].order == 0

    def test_chunk_respects_size_limit(self):
        """All chunks should respect the size limit."""
        agent = self.ChunkPlanningAgent(max_chunk_size=50)
        text = "This is sentence one. This is sentence two. This is sentence three. This is sentence four."
        result = agent.plan(text, "chapter-1", "job-1")
        
        for chunk in result.chunks:
            assert len(chunk.text) <= 50

    def test_chunk_ends_at_sentence_boundary(self):
        """Chunks should end at sentence boundaries when possible."""
        agent = self.ChunkPlanningAgent(max_chunk_size=60)
        text = "First sentence here. Second sentence here. Third sentence here."
        result = agent.plan(text, "chapter-1", "job-1")
        
        # Each chunk should end with sentence-ending punctuation
        for chunk in result.chunks:
            stripped = chunk.text.rstrip()
            assert stripped[-1] in '.!?', f"Chunk doesn't end at sentence: {chunk.text}"

    def test_chunk_hash_generated(self):
        """Each chunk should have a hash generated."""
        agent = self.ChunkPlanningAgent(max_chunk_size=100)
        text = "This is a test sentence."
        result = agent.plan(text, "chapter-1", "job-1")
        
        assert len(result.chunks) == 1
        assert result.chunks[0].text_hash
        assert len(result.chunks[0].text_hash) == 16  # SHA256 truncated to 16 chars

    def test_same_text_same_hash(self):
        """Same text should produce same hash."""
        agent = self.ChunkPlanningAgent(max_chunk_size=100)
        text = "This is a test sentence."
        
        result1 = agent.plan(text, "chapter-1", "job-1")
        result2 = agent.plan(text, "chapter-2", "job-2")
        
        assert result1.chunks[0].text_hash == result2.chunks[0].text_hash

    def test_different_text_different_hash(self):
        """Different text should produce different hash."""
        agent = self.ChunkPlanningAgent(max_chunk_size=100)
        
        result1 = agent.plan("First text.", "chapter-1", "job-1")
        result2 = agent.plan("Second text.", "chapter-1", "job-1")
        
        assert result1.chunks[0].text_hash != result2.chunks[0].text_hash

    def test_chunk_order_sequential(self):
        """Chunk orders should be sequential starting from 0."""
        agent = self.ChunkPlanningAgent(max_chunk_size=30)
        text = "One. Two. Three. Four. Five. Six."
        result = agent.plan(text, "chapter-1", "job-1")
        
        orders = [chunk.order for chunk in result.chunks]
        assert orders == list(range(len(result.chunks)))

    def test_total_characters_correct(self):
        """Total characters should match sum of chunk texts."""
        agent = self.ChunkPlanningAgent(max_chunk_size=50)
        text = "This is sentence one. This is sentence two. This is sentence three."
        result = agent.plan(text, "chapter-1", "job-1")
        
        expected_total = sum(len(chunk.text) for chunk in result.chunks)
        assert result.total_characters == expected_total

    def test_long_sentence_split(self):
        """Very long sentences should be split at fallback points."""
        agent = self.ChunkPlanningAgent(max_chunk_size=50)
        # A sentence longer than the limit
        text = "This is a very long sentence that definitely exceeds the maximum chunk size limit."
        result = agent.plan(text, "chapter-1", "job-1")
        
        assert len(result.chunks) > 1
        for chunk in result.chunks:
            assert len(chunk.text) <= 50

    def test_preserves_paragraph_structure(self):
        """Multiple paragraphs should be handled correctly."""
        agent = self.ChunkPlanningAgent(max_chunk_size=200)
        text = "First paragraph sentence.\n\nSecond paragraph sentence."
        result = agent.plan(text, "chapter-1", "job-1")
        
        # Should have at least one chunk
        assert len(result.chunks) >= 1
        # Combined text should contain both sentences
        combined = ' '.join(chunk.text for chunk in result.chunks)
        assert "First paragraph" in combined
        assert "Second paragraph" in combined

    def test_chunk_id_format(self):
        """Chunk IDs should follow expected format."""
        agent = self.ChunkPlanningAgent(max_chunk_size=100)
        text = "Test sentence."
        result = agent.plan(text, "chapter-123", "job-456")
        
        assert result.chunks[0].id == "job-456_chapter-123_0"

    def test_abbreviations_not_split(self):
        """Common abbreviations should not cause sentence splits."""
        agent = self.ChunkPlanningAgent(max_chunk_size=200)
        text = "Dr. Smith went to see Mr. Jones at 5 p.m. today."
        result = agent.plan(text, "chapter-1", "job-1")
        
        # Should be a single chunk since it's one sentence
        assert len(result.chunks) == 1
        assert "Dr. Smith" in result.chunks[0].text
        assert "Mr. Jones" in result.chunks[0].text
