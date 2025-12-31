"""Chapter Segmentation Agent for detecting chapter boundaries using Gemini."""

import io
import json
import re
from dataclasses import dataclass
from typing import Any

import google.generativeai as genai
import pdfplumber
from google.cloud import firestore, storage

from app.config import settings
from app.models.schemas import PageModel


# Maximum pages to sample for Gemini prompt
MAX_SAMPLE_PAGES = 5
# Maximum characters per sample page
MAX_CHARS_PER_SAMPLE = 500
# Common chapter heading patterns
CHAPTER_PATTERNS = [
    r"^chapter\s+\d+",
    r"^chapter\s+[ivxlcdm]+",
    r"^part\s+\d+",
    r"^part\s+[ivxlcdm]+",
    r"^section\s+\d+",
    r"^\d+\.\s+\w+",
    r"^[ivxlcdm]+\.\s+\w+",
]


@dataclass
class HeadingCandidate:
    """A potential chapter heading found in the document."""
    
    text: str
    page: int
    confidence: float  # 0-1 based on pattern matching


@dataclass
class ChapterBoundary:
    """Detected chapter boundary."""
    
    title: str
    start_page: int
    end_page: int
    order: int


@dataclass
class SegmentationResult:
    """Result from chapter segmentation."""
    
    chapters: list[ChapterBoundary]
    toc_found: bool
    method: str  # "TOC", "HEADINGS", "GEMINI", "SINGLE"


class ChapterSegmentationAgent:
    """
    Uses Gemini to detect chapter boundaries.
    Sends only TOC, headings, and samples - never full content.
    
    Strategy:
    1. Extract TOC if present
    2. Find heading candidates using pattern matching
    3. Send minimal data to Gemini for intelligent segmentation
    4. Store chapters in Firestore
    """
    
    def __init__(self):
        self._gcs_client: storage.Client | None = None
        self._firestore_client: firestore.Client | None = None
        self._gemini_configured = False
    
    @property
    def gcs_client(self) -> storage.Client:
        """Get or initialize GCS client."""
        if self._gcs_client is None:
            self._gcs_client = storage.Client(project=settings.gcp_project_id)
        return self._gcs_client
    
    @property
    def firestore_client(self) -> firestore.Client:
        """Get or initialize Firestore client."""
        if self._firestore_client is None:
            self._firestore_client = firestore.Client(
                project=settings.firebase_project_id
            )
        return self._firestore_client
    
    def _configure_gemini(self) -> None:
        """Configure Gemini API if not already configured."""
        if not self._gemini_configured and settings.gemini_api_key:
            genai.configure(api_key=settings.gemini_api_key)
            self._gemini_configured = True
    
    async def segment(
        self,
        pages: list[PageModel],
        book_id: str,
    ) -> SegmentationResult:
        """
        Detect chapter boundaries from extracted pages.
        
        Args:
            pages: List of PageModel with extracted text
            book_id: Book ID for storing chapters in Firestore
            
        Returns:
            SegmentationResult with detected chapters
        """
        if not pages:
            return SegmentationResult(
                chapters=[],
                toc_found=False,
                method="SINGLE",
            )
        
        # Step 1: Try to extract TOC
        toc_text = self._extract_toc(pages)
        
        # Step 2: Find heading candidates
        heading_candidates = self._find_heading_candidates(pages)
        
        # Step 3: Use Gemini for intelligent segmentation
        chapters = await self._segment_with_gemini(
            pages=pages,
            toc_text=toc_text,
            heading_candidates=heading_candidates,
        )
        
        # Step 4: Store chapters in Firestore
        await self._store_chapters(book_id, chapters)
        
        method = "TOC" if toc_text else ("HEADINGS" if heading_candidates else "GEMINI")
        if len(chapters) == 1:
            method = "SINGLE"
        
        return SegmentationResult(
            chapters=chapters,
            toc_found=bool(toc_text),
            method=method,
        )

    def _extract_toc(self, pages: list[PageModel]) -> str | None:
        """
        Extract Table of Contents from the first few pages.
        
        Looks for common TOC patterns in the first 10 pages.
        """
        toc_keywords = [
            "table of contents",
            "contents",
            "index",
            "chapters",
        ]
        
        # Search first 10 pages for TOC
        search_pages = pages[:10]
        
        for page in search_pages:
            text_lower = page.text.lower()
            
            # Check if this page contains TOC
            for keyword in toc_keywords:
                if keyword in text_lower:
                    # Found potential TOC page
                    # Extract the TOC content (limit to reasonable size)
                    toc_content = page.text[:2000]
                    return toc_content
        
        return None
    
    def _find_heading_candidates(
        self,
        pages: list[PageModel],
    ) -> list[HeadingCandidate]:
        """
        Find potential chapter headings using pattern matching.
        
        Looks for common chapter heading patterns at the start of pages
        or after significant whitespace.
        """
        candidates: list[HeadingCandidate] = []
        
        for page in pages:
            lines = page.text.split("\n")
            
            for line in lines[:10]:  # Check first 10 lines of each page
                line_stripped = line.strip()
                if not line_stripped:
                    continue
                
                # Check against chapter patterns
                for pattern in CHAPTER_PATTERNS:
                    if re.match(pattern, line_stripped.lower()):
                        # Calculate confidence based on pattern specificity
                        confidence = 0.8 if "chapter" in pattern else 0.6
                        
                        candidates.append(HeadingCandidate(
                            text=line_stripped[:100],  # Limit heading length
                            page=page.page,
                            confidence=confidence,
                        ))
                        break
                
                # Also check for all-caps lines (common for chapter titles)
                if (
                    line_stripped.isupper() 
                    and len(line_stripped) > 3 
                    and len(line_stripped) < 100
                ):
                    candidates.append(HeadingCandidate(
                        text=line_stripped,
                        page=page.page,
                        confidence=0.5,
                    ))
        
        # Remove duplicates and sort by page
        seen = set()
        unique_candidates = []
        for c in candidates:
            key = (c.text.lower(), c.page)
            if key not in seen:
                seen.add(key)
                unique_candidates.append(c)
        
        return sorted(unique_candidates, key=lambda x: x.page)
    
    def _get_sample_pages(
        self,
        pages: list[PageModel],
    ) -> list[dict[str, Any]]:
        """
        Get sample pages for Gemini prompt.
        
        Selects pages from beginning, middle, and end of document.
        Truncates text to avoid sending too much data.
        """
        if not pages:
            return []
        
        total_pages = len(pages)
        sample_indices = []
        
        # Always include first page
        sample_indices.append(0)
        
        if total_pages > 2:
            # Include a page from early in the document
            sample_indices.append(min(2, total_pages - 1))
        
        if total_pages > 5:
            # Include middle page
            sample_indices.append(total_pages // 2)
        
        if total_pages > 10:
            # Include page from later section
            sample_indices.append(int(total_pages * 0.75))
        
        if total_pages > 1:
            # Include last page
            sample_indices.append(total_pages - 1)
        
        # Remove duplicates and limit
        sample_indices = list(dict.fromkeys(sample_indices))[:MAX_SAMPLE_PAGES]
        
        samples = []
        for idx in sample_indices:
            page = pages[idx]
            samples.append({
                "page": page.page,
                "text_preview": page.text[:MAX_CHARS_PER_SAMPLE],
            })
        
        return samples

    def _build_gemini_prompt(
        self,
        toc_text: str | None,
        heading_candidates: list[HeadingCandidate],
        sample_pages: list[dict[str, Any]],
        total_pages: int,
    ) -> str:
        """
        Build minimal Gemini prompt with only necessary data.
        
        IMPORTANT: Never sends full page content, only:
        - TOC text (if found)
        - Heading candidates with page numbers
        - Sample page previews
        """
        prompt_parts = [
            "You are analyzing a book to detect chapter boundaries.",
            f"The book has {total_pages} pages total.",
            "",
            "Based on the following information, identify the chapter structure.",
            "Return a JSON array of chapters with: title, startPage, endPage.",
            "",
        ]
        
        # Add TOC if found
        if toc_text:
            prompt_parts.extend([
                "## Table of Contents Found:",
                "```",
                toc_text[:1500],  # Limit TOC size
                "```",
                "",
            ])
        
        # Add heading candidates
        if heading_candidates:
            prompt_parts.extend([
                "## Potential Chapter Headings Found:",
            ])
            for candidate in heading_candidates[:20]:  # Limit candidates
                prompt_parts.append(
                    f"- Page {candidate.page}: \"{candidate.text}\""
                )
            prompt_parts.append("")
        
        # Add sample pages
        if sample_pages:
            prompt_parts.extend([
                "## Sample Page Previews:",
            ])
            for sample in sample_pages:
                prompt_parts.extend([
                    f"### Page {sample['page']}:",
                    "```",
                    sample["text_preview"],
                    "```",
                    "",
                ])
        
        # Add response format instructions
        prompt_parts.extend([
            "## Response Format:",
            "Return ONLY a valid JSON array. Example:",
            '```json',
            '[',
            '  {"title": "Introduction", "startPage": 1, "endPage": 5},',
            '  {"title": "Chapter 1: Getting Started", "startPage": 6, "endPage": 25}',
            ']',
            '```',
            "",
            "Rules:",
            "- Each chapter must have title, startPage, and endPage",
            "- startPage must be <= endPage",
            "- Chapters must not overlap",
            "- Chapters must cover all pages from 1 to " + str(total_pages),
            "- If no clear chapters found, return single chapter covering all pages",
            "",
            "Return ONLY the JSON array, no other text.",
        ])
        
        return "\n".join(prompt_parts)
    
    async def _segment_with_gemini(
        self,
        pages: list[PageModel],
        toc_text: str | None,
        heading_candidates: list[HeadingCandidate],
    ) -> list[ChapterBoundary]:
        """
        Use Gemini to intelligently segment chapters.
        
        Falls back to single chapter if Gemini fails or is unavailable.
        """
        total_pages = len(pages)
        
        # If no API key, fall back to heuristic-based segmentation
        if not settings.gemini_api_key:
            return self._fallback_segmentation(
                pages, heading_candidates, total_pages
            )
        
        try:
            self._configure_gemini()
            
            # Get sample pages
            sample_pages = self._get_sample_pages(pages)
            
            # Build prompt
            prompt = self._build_gemini_prompt(
                toc_text=toc_text,
                heading_candidates=heading_candidates,
                sample_pages=sample_pages,
                total_pages=total_pages,
            )
            
            # Call Gemini
            model = genai.GenerativeModel("gemini-2.0-flash")
            response = await model.generate_content_async(prompt)
            
            # Parse response
            chapters = self._parse_gemini_response(response.text, total_pages)
            
            if chapters:
                return chapters
            
        except Exception as e:
            # Log error but don't fail - fall back to heuristics
            print(f"Gemini segmentation failed: {e}")
        
        # Fallback to heuristic-based segmentation
        return self._fallback_segmentation(pages, heading_candidates, total_pages)
    
    def _parse_gemini_response(
        self,
        response_text: str,
        total_pages: int,
    ) -> list[ChapterBoundary]:
        """
        Parse Gemini response into ChapterBoundary objects.
        
        Validates the response and ensures chapters cover all pages.
        """
        try:
            # Extract JSON from response (handle markdown code blocks)
            json_text = response_text.strip()
            
            # Remove markdown code block if present
            if json_text.startswith("```"):
                lines = json_text.split("\n")
                # Remove first and last lines (```json and ```)
                json_lines = []
                in_json = False
                for line in lines:
                    if line.startswith("```") and not in_json:
                        in_json = True
                        continue
                    elif line.startswith("```") and in_json:
                        break
                    elif in_json:
                        json_lines.append(line)
                json_text = "\n".join(json_lines)
            
            # Parse JSON
            chapters_data = json.loads(json_text)
            
            if not isinstance(chapters_data, list):
                return []
            
            chapters: list[ChapterBoundary] = []
            for i, chapter_data in enumerate(chapters_data):
                if not isinstance(chapter_data, dict):
                    continue
                
                title = chapter_data.get("title", f"Chapter {i + 1}")
                start_page = chapter_data.get("startPage", 1)
                end_page = chapter_data.get("endPage", total_pages)
                
                # Validate page numbers
                start_page = max(1, min(start_page, total_pages))
                end_page = max(start_page, min(end_page, total_pages))
                
                chapters.append(ChapterBoundary(
                    title=str(title),
                    start_page=int(start_page),
                    end_page=int(end_page),
                    order=i,
                ))
            
            # Validate chapters cover all pages without gaps
            if chapters:
                chapters = self._validate_and_fix_chapters(chapters, total_pages)
            
            return chapters
            
        except (json.JSONDecodeError, KeyError, TypeError) as e:
            print(f"Failed to parse Gemini response: {e}")
            return []

    def _validate_and_fix_chapters(
        self,
        chapters: list[ChapterBoundary],
        total_pages: int,
    ) -> list[ChapterBoundary]:
        """
        Validate and fix chapter boundaries to ensure no gaps or overlaps.
        """
        if not chapters:
            return []
        
        # Sort by start page
        chapters = sorted(chapters, key=lambda x: x.start_page)
        
        fixed_chapters: list[ChapterBoundary] = []
        
        for i, chapter in enumerate(chapters):
            if i == 0:
                # First chapter should start at page 1
                fixed_chapters.append(ChapterBoundary(
                    title=chapter.title,
                    start_page=1,
                    end_page=chapter.end_page,
                    order=i,
                ))
            else:
                # Each chapter should start right after the previous one ends
                prev_end = fixed_chapters[-1].end_page
                new_start = prev_end + 1
                
                if new_start <= total_pages:
                    fixed_chapters.append(ChapterBoundary(
                        title=chapter.title,
                        start_page=new_start,
                        end_page=max(new_start, chapter.end_page),
                        order=i,
                    ))
        
        # Ensure last chapter extends to the end
        if fixed_chapters:
            last = fixed_chapters[-1]
            if last.end_page < total_pages:
                fixed_chapters[-1] = ChapterBoundary(
                    title=last.title,
                    start_page=last.start_page,
                    end_page=total_pages,
                    order=last.order,
                )
        
        return fixed_chapters
    
    def _fallback_segmentation(
        self,
        pages: list[PageModel],
        heading_candidates: list[HeadingCandidate],
        total_pages: int,
    ) -> list[ChapterBoundary]:
        """
        Fallback segmentation using heading candidates.
        
        If no heading candidates, returns single chapter.
        """
        if not heading_candidates:
            # No chapters detected - treat as single chapter
            return [ChapterBoundary(
                title="Full Book",
                start_page=1,
                end_page=total_pages,
                order=0,
            )]
        
        # Filter to high-confidence candidates
        high_confidence = [
            c for c in heading_candidates 
            if c.confidence >= 0.6
        ]
        
        if not high_confidence:
            high_confidence = heading_candidates[:5]  # Take top 5
        
        # Create chapters from heading candidates
        chapters: list[ChapterBoundary] = []
        
        for i, candidate in enumerate(high_confidence):
            start_page = candidate.page
            
            # End page is the page before the next chapter, or last page
            if i + 1 < len(high_confidence):
                end_page = high_confidence[i + 1].page - 1
            else:
                end_page = total_pages
            
            # Ensure valid range
            end_page = max(start_page, end_page)
            
            chapters.append(ChapterBoundary(
                title=candidate.text,
                start_page=start_page,
                end_page=end_page,
                order=i,
            ))
        
        # Handle pages before first chapter
        if chapters and chapters[0].start_page > 1:
            # Insert a "Front Matter" chapter
            chapters.insert(0, ChapterBoundary(
                title="Front Matter",
                start_page=1,
                end_page=chapters[0].start_page - 1,
                order=0,
            ))
            # Re-number orders
            for i, chapter in enumerate(chapters):
                chapters[i] = ChapterBoundary(
                    title=chapter.title,
                    start_page=chapter.start_page,
                    end_page=chapter.end_page,
                    order=i,
                )
        
        return chapters
    
    async def _store_chapters(
        self,
        book_id: str,
        chapters: list[ChapterBoundary],
    ) -> list[str]:
        """
        Store chapters in Firestore.
        
        Creates chapter documents in books/{bookId}/chapters subcollection.
        
        Returns:
            List of created chapter IDs
        """
        from datetime import datetime, timezone
        import uuid
        
        chapter_ids: list[str] = []
        
        # Get reference to chapters subcollection
        chapters_ref = (
            self.firestore_client
            .collection("books")
            .document(book_id)
            .collection("chapters")
        )
        
        # Delete existing chapters first (in case of re-segmentation)
        existing_chapters = chapters_ref.stream()
        for doc in existing_chapters:
            doc.reference.delete()
        
        # Create new chapter documents
        for chapter in chapters:
            chapter_id = str(uuid.uuid4())
            
            chapter_data = {
                "id": chapter_id,
                "bookId": book_id,
                "title": chapter.title,
                "startPage": chapter.start_page,
                "endPage": chapter.end_page,
                "audioPath": None,
                "duration": None,
                "order": chapter.order,
                "createdAt": datetime.now(timezone.utc),
            }
            
            chapters_ref.document(chapter_id).set(chapter_data)
            chapter_ids.append(chapter_id)
        
        return chapter_ids
    
    async def get_chapters(self, book_id: str) -> list[dict[str, Any]]:
        """
        Get all chapters for a book from Firestore.
        
        Returns chapters sorted by order.
        """
        chapters_ref = (
            self.firestore_client
            .collection("books")
            .document(book_id)
            .collection("chapters")
        )
        
        docs = chapters_ref.order_by("order").stream()
        return [doc.to_dict() for doc in docs]


# Singleton instance
_chapter_segmentation_agent: ChapterSegmentationAgent | None = None


def get_chapter_segmentation_agent() -> ChapterSegmentationAgent:
    """Get or create the chapter segmentation agent singleton."""
    global _chapter_segmentation_agent
    if _chapter_segmentation_agent is None:
        _chapter_segmentation_agent = ChapterSegmentationAgent()
    return _chapter_segmentation_agent
