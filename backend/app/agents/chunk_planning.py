"""Chunk Planning Agent for splitting text into TTS-ready chunks."""

import hashlib
import re
from dataclasses import dataclass

from app.config import settings
from app.models.schemas import PageModel


# Sentence ending patterns
SENTENCE_ENDINGS = re.compile(r'([.!?])\s+')
# Fallback split patterns (for very long sentences)
FALLBACK_SPLIT = re.compile(r'([,;:])\s+')


@dataclass
class Chunk:
    """A text chunk ready for TTS processing."""
    
    id: str
    chapter_id: str
    text: str
    text_hash: str
    order: int
    
    def __post_init__(self):
        """Validate chunk after initialization."""
        if not self.text.strip():
            raise ValueError("Chunk text cannot be empty")


@dataclass
class ChunkPlanResult:
    """Result from chunk planning."""
    
    chunks: list[Chunk]
    total_characters: int
    chapter_id: str


class ChunkPlanningAgent:
    """
    Splits text into TTS-ready chunks.
    Respects sentence boundaries and character limits.
    
    Strategy:
    1. Split text into sentences
    2. Group sentences into chunks respecting character limit
    3. Generate hash for each chunk for incremental rebuilds
    """
    
    def __init__(self, max_chunk_size: int | None = None):
        """
        Initialize the chunk planning agent.
        
        Args:
            max_chunk_size: Maximum characters per chunk. 
                           Defaults to settings.tts_chunk_char_limit.
        """
        self.max_chunk_size = max_chunk_size or settings.tts_chunk_char_limit
    
    def plan(
        self,
        text: str,
        chapter_id: str,
        job_id: str,
    ) -> ChunkPlanResult:
        """
        Split text into TTS-ready chunks.
        
        Args:
            text: The text to split into chunks
            chapter_id: ID of the chapter this text belongs to
            job_id: ID of the job for generating chunk IDs
            
        Returns:
            ChunkPlanResult with list of chunks
        """
        if not text or not text.strip():
            return ChunkPlanResult(
                chunks=[],
                total_characters=0,
                chapter_id=chapter_id,
            )
        
        # Normalize whitespace
        text = self._normalize_text(text)
        
        # Split into sentences
        sentences = self._split_into_sentences(text)
        
        # Group sentences into chunks
        chunks = self._group_into_chunks(
            sentences=sentences,
            chapter_id=chapter_id,
            job_id=job_id,
        )
        
        total_chars = sum(len(chunk.text) for chunk in chunks)
        
        return ChunkPlanResult(
            chunks=chunks,
            total_characters=total_chars,
            chapter_id=chapter_id,
        )
    
    def plan_from_pages(
        self,
        pages: list[PageModel],
        chapter_id: str,
        job_id: str,
        start_page: int,
        end_page: int,
    ) -> ChunkPlanResult:
        """
        Plan chunks from a range of pages.
        
        Args:
            pages: List of all pages
            chapter_id: ID of the chapter
            job_id: ID of the job
            start_page: Starting page number (1-indexed)
            end_page: Ending page number (1-indexed, inclusive)
            
        Returns:
            ChunkPlanResult with list of chunks
        """
        # Filter pages for this chapter
        chapter_pages = [
            p for p in pages 
            if start_page <= p.page <= end_page
        ]
        
        # Combine text from all pages
        combined_text = "\n\n".join(p.text for p in chapter_pages)
        
        return self.plan(
            text=combined_text,
            chapter_id=chapter_id,
            job_id=job_id,
        )
    
    def _normalize_text(self, text: str) -> str:
        """
        Normalize text for consistent processing.
        
        - Collapse multiple whitespace to single space
        - Preserve paragraph breaks (double newlines)
        - Strip leading/trailing whitespace
        """
        # Preserve paragraph breaks
        text = re.sub(r'\n\s*\n', '\n\n', text)
        
        # Collapse other whitespace
        text = re.sub(r'[ \t]+', ' ', text)
        
        # Clean up around paragraph breaks
        text = re.sub(r' *\n\n *', '\n\n', text)
        
        return text.strip()
    
    def _split_into_sentences(self, text: str) -> list[str]:
        """
        Split text into sentences.
        
        Handles:
        - Standard sentence endings (. ! ?)
        - Abbreviations (Mr., Dr., etc.)
        - Paragraph breaks
        """
        sentences: list[str] = []
        
        # Split by paragraph first
        paragraphs = text.split('\n\n')
        
        for paragraph in paragraphs:
            if not paragraph.strip():
                continue
            
            # Split paragraph into sentences
            para_sentences = self._split_paragraph_into_sentences(paragraph)
            sentences.extend(para_sentences)
        
        return sentences
    
    def _split_paragraph_into_sentences(self, paragraph: str) -> list[str]:
        """Split a single paragraph into sentences."""
        # Common abbreviations that shouldn't end sentences
        abbreviations = {
            'mr', 'mrs', 'ms', 'dr', 'prof', 'sr', 'jr',
            'vs', 'etc', 'inc', 'ltd', 'co', 'corp',
            'st', 'ave', 'blvd', 'rd',
            'jan', 'feb', 'mar', 'apr', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec',
            'fig', 'no', 'vol', 'pp', 'ed', 'rev',
        }
        
        sentences: list[str] = []
        current = []
        
        # Split by whitespace while preserving structure
        words = paragraph.split()
        
        for i, word in enumerate(words):
            current.append(word)
            
            # Check if this word ends a sentence
            if self._is_sentence_end(word, abbreviations):
                # Check if next word starts with uppercase (new sentence)
                if i + 1 < len(words):
                    next_word = words[i + 1]
                    if next_word and next_word[0].isupper():
                        sentence = ' '.join(current)
                        sentences.append(sentence)
                        current = []
                else:
                    # Last word in paragraph
                    sentence = ' '.join(current)
                    sentences.append(sentence)
                    current = []
        
        # Add remaining words as final sentence
        if current:
            sentence = ' '.join(current)
            sentences.append(sentence)
        
        return sentences
    
    def _is_sentence_end(self, word: str, abbreviations: set[str]) -> bool:
        """Check if a word ends a sentence."""
        if not word:
            return False
        
        # Must end with sentence-ending punctuation
        if not word.rstrip('"\'').endswith(('.', '!', '?')):
            return False
        
        # Check for abbreviations
        word_lower = word.lower().rstrip('.!?"\'')
        if word_lower in abbreviations:
            return False
        
        # Single letter followed by period (likely initial)
        if len(word_lower) == 1:
            return False
        
        return True
    
    def _group_into_chunks(
        self,
        sentences: list[str],
        chapter_id: str,
        job_id: str,
    ) -> list[Chunk]:
        """
        Group sentences into chunks respecting size limits.
        
        Strategy:
        1. Add sentences to current chunk until limit reached
        2. If single sentence exceeds limit, split at fallback points
        3. Generate hash for each chunk
        """
        chunks: list[Chunk] = []
        current_chunk_text: list[str] = []
        current_size = 0
        chunk_order = 0
        
        for sentence in sentences:
            sentence = sentence.strip()
            if not sentence:
                continue
            
            sentence_len = len(sentence)
            
            # Check if adding this sentence would exceed limit
            # Account for space between sentences
            space_needed = 1 if current_chunk_text else 0
            
            if current_size + space_needed + sentence_len <= self.max_chunk_size:
                # Add sentence to current chunk
                current_chunk_text.append(sentence)
                current_size += space_needed + sentence_len
            else:
                # Need to start a new chunk
                
                # First, save current chunk if not empty
                if current_chunk_text:
                    chunk = self._create_chunk(
                        text=' '.join(current_chunk_text),
                        chapter_id=chapter_id,
                        job_id=job_id,
                        order=chunk_order,
                    )
                    chunks.append(chunk)
                    chunk_order += 1
                    current_chunk_text = []
                    current_size = 0
                
                # Handle the new sentence
                if sentence_len <= self.max_chunk_size:
                    # Sentence fits in a new chunk
                    current_chunk_text = [sentence]
                    current_size = sentence_len
                else:
                    # Sentence is too long, need to split it
                    sub_chunks = self._split_long_sentence(
                        sentence=sentence,
                        chapter_id=chapter_id,
                        job_id=job_id,
                        start_order=chunk_order,
                    )
                    chunks.extend(sub_chunks)
                    chunk_order += len(sub_chunks)
        
        # Don't forget the last chunk
        if current_chunk_text:
            chunk = self._create_chunk(
                text=' '.join(current_chunk_text),
                chapter_id=chapter_id,
                job_id=job_id,
                order=chunk_order,
            )
            chunks.append(chunk)
        
        return chunks
    
    def _split_long_sentence(
        self,
        sentence: str,
        chapter_id: str,
        job_id: str,
        start_order: int,
    ) -> list[Chunk]:
        """
        Split a sentence that exceeds the chunk size limit.
        
        Uses fallback split points (commas, semicolons, colons).
        If still too long, splits at word boundaries.
        """
        chunks: list[Chunk] = []
        remaining = sentence
        order = start_order
        
        while remaining:
            if len(remaining) <= self.max_chunk_size:
                # Remaining text fits
                chunk = self._create_chunk(
                    text=remaining,
                    chapter_id=chapter_id,
                    job_id=job_id,
                    order=order,
                )
                chunks.append(chunk)
                break
            
            # Find best split point
            split_point = self._find_split_point(remaining)
            
            chunk_text = remaining[:split_point].strip()
            remaining = remaining[split_point:].strip()
            
            if chunk_text:
                chunk = self._create_chunk(
                    text=chunk_text,
                    chapter_id=chapter_id,
                    job_id=job_id,
                    order=order,
                )
                chunks.append(chunk)
                order += 1
        
        return chunks
    
    def _find_split_point(self, text: str) -> int:
        """
        Find the best point to split text.
        
        Priority:
        1. Sentence ending (. ! ?) within limit
        2. Clause boundary (, ; :) within limit
        3. Word boundary within limit
        4. Hard cut at limit (last resort)
        """
        limit = self.max_chunk_size
        
        # Look for sentence endings
        for match in SENTENCE_ENDINGS.finditer(text[:limit]):
            split_pos = match.end()
            if split_pos <= limit:
                last_good = split_pos
        else:
            last_good = None
        
        if last_good and last_good > limit // 2:
            return last_good
        
        # Look for clause boundaries
        for match in FALLBACK_SPLIT.finditer(text[:limit]):
            split_pos = match.end()
            if split_pos <= limit:
                last_good = split_pos
        
        if last_good and last_good > limit // 2:
            return last_good
        
        # Find last word boundary
        last_space = text[:limit].rfind(' ')
        if last_space > limit // 2:
            return last_space + 1
        
        # Hard cut at limit
        return limit
    
    def _create_chunk(
        self,
        text: str,
        chapter_id: str,
        job_id: str,
        order: int,
    ) -> Chunk:
        """Create a chunk with generated ID and hash."""
        text_hash = self._generate_hash(text)
        chunk_id = f"{job_id}_{chapter_id}_{order}"
        
        return Chunk(
            id=chunk_id,
            chapter_id=chapter_id,
            text=text,
            text_hash=text_hash,
            order=order,
        )
    
    def _generate_hash(self, text: str) -> str:
        """
        Generate a hash for the text content.
        
        Used for incremental rebuilds - if hash matches,
        the chunk doesn't need to be regenerated.
        """
        return hashlib.sha256(text.encode('utf-8')).hexdigest()[:16]


# Singleton instance
_chunk_planning_agent: ChunkPlanningAgent | None = None


def get_chunk_planning_agent() -> ChunkPlanningAgent:
    """Get or create the chunk planning agent singleton."""
    global _chunk_planning_agent
    if _chunk_planning_agent is None:
        _chunk_planning_agent = ChunkPlanningAgent()
    return _chunk_planning_agent
