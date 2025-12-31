"""Pronunciation Policy Agent for applying user dictionaries and suggesting terms.

This agent handles:
- Applying user pronunciation dictionaries to text before TTS
- Identifying potential new terms for suggestion
- Tracking affected chunks for incremental regeneration

Requirements: 12.2, 12.3, 12.4
"""

import hashlib
import logging
import re
from dataclasses import dataclass, field
from typing import Optional

from app.services import firestore


logger = logging.getLogger(__name__)


# Patterns for identifying potential terms to suggest
PROPER_NOUN_PATTERN = re.compile(r'\b[A-Z][a-z]+(?:\s+[A-Z][a-z]+)*\b')
ACRONYM_PATTERN = re.compile(r'\b[A-Z]{2,}\b')
TECHNICAL_TERM_PATTERN = re.compile(r'\b[a-z]+(?:[A-Z][a-z]+)+\b')  # camelCase
HYPHENATED_TERM_PATTERN = re.compile(r'\b[a-zA-Z]+-[a-zA-Z]+(?:-[a-zA-Z]+)*\b')


@dataclass
class PronunciationRule:
    """A single pronunciation rule."""
    
    term: str
    pronunciation: str
    
    def __post_init__(self):
        """Validate rule after initialization."""
        if not self.term or not self.term.strip():
            raise ValueError("Term cannot be empty")
        if not self.pronunciation or not self.pronunciation.strip():
            raise ValueError("Pronunciation cannot be empty")


@dataclass
class ApplyResult:
    """Result from applying pronunciation dictionary to text."""
    
    original_text: str
    modified_text: str
    applied_rules: list[PronunciationRule]
    text_changed: bool
    
    @property
    def original_hash(self) -> str:
        """Hash of original text."""
        return hashlib.sha256(self.original_text.encode('utf-8')).hexdigest()[:16]
    
    @property
    def modified_hash(self) -> str:
        """Hash of modified text."""
        return hashlib.sha256(self.modified_text.encode('utf-8')).hexdigest()[:16]


@dataclass
class TermSuggestion:
    """A suggested term for pronunciation customization."""
    
    term: str
    category: str  # 'proper_noun', 'acronym', 'technical', 'hyphenated'
    occurrences: int
    context_sample: str  # Sample of surrounding text


@dataclass
class SuggestionResult:
    """Result from identifying potential terms for suggestion."""
    
    suggestions: list[TermSuggestion]
    total_terms_found: int
    terms_already_in_dictionary: int


@dataclass
class AffectedChunk:
    """A chunk affected by a pronunciation rule change."""
    
    chunk_id: str
    chapter_id: str
    term: str
    original_hash: str


@dataclass
class AffectedChunksResult:
    """Result from finding chunks affected by rule changes."""
    
    affected_chunks: list[AffectedChunk]
    total_affected: int
    terms_checked: list[str]


class PronunciationPolicyAgent:
    """
    Applies user pronunciation dictionaries and suggests new terms.
    
    Key responsibilities:
    1. Apply dictionary rules to text before TTS processing
    2. Identify potential new terms (proper nouns, acronyms, technical terms)
    3. Track which chunks are affected by rule changes for incremental regeneration
    """
    
    def __init__(
        self,
        max_suggestions: int = 50,
        min_term_occurrences: int = 2,
        context_chars: int = 50,
    ):
        """
        Initialize the pronunciation policy agent.
        
        Args:
            max_suggestions: Maximum number of term suggestions to return
            min_term_occurrences: Minimum occurrences for a term to be suggested
            context_chars: Number of characters of context to include in suggestions
        """
        self.max_suggestions = max_suggestions
        self.min_term_occurrences = min_term_occurrences
        self.context_chars = context_chars
    
    async def get_user_dictionary(self, user_id: str) -> dict[str, str]:
        """
        Get user's pronunciation dictionary from Firestore.
        
        Args:
            user_id: User ID
            
        Returns:
            Dictionary mapping terms to pronunciations
        """
        return await firestore.get_user_pronunciation_dictionary(user_id)
    
    def apply_dictionary(
        self,
        text: str,
        dictionary: dict[str, str],
    ) -> ApplyResult:
        """
        Apply pronunciation dictionary to text.
        
        Replaces terms with their phonetic equivalents for TTS processing.
        Uses word boundary matching to avoid partial replacements.
        
        Args:
            text: Original text to process
            dictionary: Dictionary mapping terms to pronunciations
            
        Returns:
            ApplyResult with modified text and applied rules
        """
        if not text or not dictionary:
            return ApplyResult(
                original_text=text,
                modified_text=text,
                applied_rules=[],
                text_changed=False,
            )
        
        modified_text = text
        applied_rules: list[PronunciationRule] = []
        
        # Sort terms by length (longest first) to handle overlapping terms
        sorted_terms = sorted(dictionary.keys(), key=len, reverse=True)
        
        for term in sorted_terms:
            pronunciation = dictionary[term]
            
            # Create pattern with word boundaries for case-insensitive matching
            # Escape special regex characters in the term
            escaped_term = re.escape(term)
            pattern = re.compile(rf'\b{escaped_term}\b', re.IGNORECASE)
            
            # Check if term exists in text
            if pattern.search(modified_text):
                # Replace all occurrences
                modified_text = pattern.sub(pronunciation, modified_text)
                applied_rules.append(PronunciationRule(
                    term=term,
                    pronunciation=pronunciation,
                ))
        
        return ApplyResult(
            original_text=text,
            modified_text=modified_text,
            applied_rules=applied_rules,
            text_changed=text != modified_text,
        )
    
    async def apply_user_dictionary(
        self,
        text: str,
        user_id: str,
    ) -> ApplyResult:
        """
        Apply user's pronunciation dictionary to text.
        
        Convenience method that fetches the dictionary and applies it.
        
        Args:
            text: Original text to process
            user_id: User ID to get dictionary for
            
        Returns:
            ApplyResult with modified text and applied rules
        """
        dictionary = await self.get_user_dictionary(user_id)
        return self.apply_dictionary(text, dictionary)
    
    def identify_potential_terms(
        self,
        text: str,
        existing_dictionary: dict[str, str] | None = None,
    ) -> SuggestionResult:
        """
        Identify potential new terms for pronunciation customization.
        
        Looks for:
        - Proper nouns (capitalized words)
        - Acronyms (all caps)
        - Technical terms (camelCase)
        - Hyphenated terms
        
        Args:
            text: Text to analyze
            existing_dictionary: User's existing dictionary to exclude known terms
            
        Returns:
            SuggestionResult with suggested terms
        """
        if not text:
            return SuggestionResult(
                suggestions=[],
                total_terms_found=0,
                terms_already_in_dictionary=0,
            )
        
        existing_dictionary = existing_dictionary or {}
        existing_terms_lower = {t.lower() for t in existing_dictionary.keys()}
        
        # Common words to exclude from suggestions
        common_words = {
            'the', 'a', 'an', 'and', 'or', 'but', 'in', 'on', 'at', 'to', 'for',
            'of', 'with', 'by', 'from', 'as', 'is', 'was', 'are', 'were', 'been',
            'be', 'have', 'has', 'had', 'do', 'does', 'did', 'will', 'would',
            'could', 'should', 'may', 'might', 'must', 'shall', 'can', 'need',
            'this', 'that', 'these', 'those', 'i', 'you', 'he', 'she', 'it',
            'we', 'they', 'what', 'which', 'who', 'when', 'where', 'why', 'how',
            'all', 'each', 'every', 'both', 'few', 'more', 'most', 'other',
            'some', 'such', 'no', 'nor', 'not', 'only', 'own', 'same', 'so',
            'than', 'too', 'very', 'just', 'also', 'now', 'here', 'there',
            'chapter', 'section', 'part', 'page', 'figure', 'table',
        }
        
        term_counts: dict[str, dict] = {}
        
        # Find proper nouns
        for match in PROPER_NOUN_PATTERN.finditer(text):
            term = match.group()
            if term.lower() not in common_words and len(term) > 1:
                self._add_term_occurrence(
                    term_counts, term, 'proper_noun', text, match.start()
                )
        
        # Find acronyms
        for match in ACRONYM_PATTERN.finditer(text):
            term = match.group()
            if term.lower() not in common_words:
                self._add_term_occurrence(
                    term_counts, term, 'acronym', text, match.start()
                )
        
        # Find technical terms (camelCase)
        for match in TECHNICAL_TERM_PATTERN.finditer(text):
            term = match.group()
            self._add_term_occurrence(
                term_counts, term, 'technical', text, match.start()
            )
        
        # Find hyphenated terms
        for match in HYPHENATED_TERM_PATTERN.finditer(text):
            term = match.group()
            if term.lower() not in common_words:
                self._add_term_occurrence(
                    term_counts, term, 'hyphenated', text, match.start()
                )
        
        # Filter and sort suggestions
        suggestions: list[TermSuggestion] = []
        terms_in_dict = 0
        
        for term, data in term_counts.items():
            # Skip terms already in dictionary
            if term.lower() in existing_terms_lower:
                terms_in_dict += 1
                continue
            
            # Skip terms with too few occurrences
            if data['count'] < self.min_term_occurrences:
                continue
            
            suggestions.append(TermSuggestion(
                term=term,
                category=data['category'],
                occurrences=data['count'],
                context_sample=data['context'],
            ))
        
        # Sort by occurrences (most frequent first) and limit
        suggestions.sort(key=lambda s: s.occurrences, reverse=True)
        suggestions = suggestions[:self.max_suggestions]
        
        return SuggestionResult(
            suggestions=suggestions,
            total_terms_found=len(term_counts),
            terms_already_in_dictionary=terms_in_dict,
        )
    
    def _add_term_occurrence(
        self,
        term_counts: dict[str, dict],
        term: str,
        category: str,
        text: str,
        position: int,
    ) -> None:
        """Add a term occurrence to the counts dictionary."""
        if term not in term_counts:
            # Get context around the term
            start = max(0, position - self.context_chars)
            end = min(len(text), position + len(term) + self.context_chars)
            context = text[start:end].strip()
            if start > 0:
                context = '...' + context
            if end < len(text):
                context = context + '...'
            
            term_counts[term] = {
                'category': category,
                'count': 0,
                'context': context,
            }
        
        term_counts[term]['count'] += 1

    
    async def find_affected_chunks(
        self,
        job_id: str,
        changed_terms: list[str],
    ) -> AffectedChunksResult:
        """
        Find chunks affected by pronunciation rule changes.
        
        Used for incremental regeneration when rules change.
        
        Args:
            job_id: Job ID to check chunks for
            changed_terms: List of terms that have changed
            
        Returns:
            AffectedChunksResult with list of affected chunks
        """
        from google.cloud import firestore as fs
        from app.config import settings
        
        if not changed_terms:
            return AffectedChunksResult(
                affected_chunks=[],
                total_affected=0,
                terms_checked=[],
            )
        
        # Get Firestore client
        client = fs.Client(project=settings.firebase_project_id)
        
        # Get all chunks for the job
        chunks_ref = (
            client
            .collection("jobs")
            .document(job_id)
            .collection("chunks")
        )
        
        affected_chunks: list[AffectedChunk] = []
        
        # Check each chunk for the changed terms
        for chunk_doc in chunks_ref.stream():
            chunk_data = chunk_doc.to_dict()
            chunk_text = chunk_data.get("text", "").lower()
            
            for term in changed_terms:
                # Check if term exists in chunk (case-insensitive)
                if term.lower() in chunk_text:
                    affected_chunks.append(AffectedChunk(
                        chunk_id=chunk_data["id"],
                        chapter_id=chunk_data["chapterId"],
                        term=term,
                        original_hash=chunk_data.get("textHash", ""),
                    ))
                    break  # Only add chunk once even if multiple terms match
        
        return AffectedChunksResult(
            affected_chunks=affected_chunks,
            total_affected=len(affected_chunks),
            terms_checked=changed_terms,
        )
    
    async def mark_chunks_for_regeneration(
        self,
        job_id: str,
        chunk_ids: list[str],
    ) -> int:
        """
        Mark chunks for regeneration after pronunciation changes.
        
        Args:
            job_id: Job ID
            chunk_ids: List of chunk IDs to mark
            
        Returns:
            Number of chunks marked
        """
        from google.cloud import firestore as fs
        from datetime import datetime, timezone
        from app.config import settings
        
        if not chunk_ids:
            return 0
        
        client = fs.Client(project=settings.firebase_project_id)
        chunks_ref = (
            client
            .collection("jobs")
            .document(job_id)
            .collection("chunks")
        )
        
        marked_count = 0
        now = datetime.now(timezone.utc)
        
        for chunk_id in chunk_ids:
            try:
                chunks_ref.document(chunk_id).update({
                    "status": "PENDING",
                    "needsRegeneration": True,
                    "regenerationReason": "pronunciation_change",
                    "updatedAt": now,
                })
                marked_count += 1
            except Exception as e:
                logger.warning(f"Failed to mark chunk {chunk_id} for regeneration: {e}")
        
        logger.info(f"Marked {marked_count} chunks for regeneration in job {job_id}")
        return marked_count
    
    def text_contains_term(self, text: str, term: str) -> bool:
        """
        Check if text contains a term (case-insensitive, word boundary).
        
        Args:
            text: Text to search
            term: Term to find
            
        Returns:
            True if term is found
        """
        if not text or not term:
            return False
        
        escaped_term = re.escape(term)
        pattern = re.compile(rf'\b{escaped_term}\b', re.IGNORECASE)
        return bool(pattern.search(text))
    
    def get_terms_in_text(
        self,
        text: str,
        dictionary: dict[str, str],
    ) -> list[str]:
        """
        Get list of dictionary terms that appear in text.
        
        Args:
            text: Text to search
            dictionary: Dictionary of terms
            
        Returns:
            List of terms found in text
        """
        if not text or not dictionary:
            return []
        
        found_terms = []
        for term in dictionary.keys():
            if self.text_contains_term(text, term):
                found_terms.append(term)
        
        return found_terms


# Singleton instance
_pronunciation_policy_agent: Optional[PronunciationPolicyAgent] = None


def get_pronunciation_policy_agent() -> PronunciationPolicyAgent:
    """Get or create the pronunciation policy agent singleton."""
    global _pronunciation_policy_agent
    if _pronunciation_policy_agent is None:
        _pronunciation_policy_agent = PronunciationPolicyAgent()
    return _pronunciation_policy_agent
