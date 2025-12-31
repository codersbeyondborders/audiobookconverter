"""Extraction Router Agent for routing pages to appropriate extraction methods."""

import io
from dataclasses import dataclass

import pdfplumber
from google.cloud import storage

from app.config import settings
from app.models.schemas import ExtractionSource, PageModel, PdfClassification
from app.workers.ocr import get_ocr_worker, OCRResult


# Text density threshold for determining if OCR is needed (characters per page)
TEXT_DENSITY_THRESHOLD = 50


@dataclass
class PageExtractionResult:
    """Result from extracting a single page."""
    
    page_number: int
    text: str
    source: ExtractionSource
    confidence: float
    native_text_density: int  # Characters extracted via native method


class ExtractionRouterAgent:
    """
    Routes pages to appropriate extraction method.
    Native first, OCR only for low-density pages.
    
    Strategy:
    - DIGITAL PDFs: Use native extraction for all pages
    - SCANNED PDFs: Use OCR for all pages
    - HYBRID PDFs: Use native extraction first, OCR for low-density pages
    """
    
    def __init__(self):
        self._gcs_client: storage.Client | None = None
    
    @property
    def gcs_client(self) -> storage.Client:
        """Get or initialize GCS client."""
        if self._gcs_client is None:
            self._gcs_client = storage.Client(project=settings.gcp_project_id)
        return self._gcs_client
    
    async def extract(
        self, 
        pdf_path: str, 
        classification: PdfClassification
    ) -> list[PageModel]:
        """
        Extract text from all pages of a PDF.
        
        Routes pages to appropriate extraction method based on classification
        and text density.
        
        Args:
            pdf_path: GCS path to the PDF file
            classification: PDF classification (DIGITAL, SCANNED, HYBRID)
            
        Returns:
            List of PageModel with text, source, and confidence for each page
        """
        # Download PDF from GCS
        pdf_bytes = self._download_from_gcs(pdf_path)
        
        # Get page count
        page_count = self._get_page_count(pdf_bytes)
        
        # Extract based on classification
        if classification == "SCANNED":
            # Use OCR for all pages
            return await self._extract_all_ocr(pdf_bytes, page_count)
        elif classification == "DIGITAL":
            # Use native extraction for all pages
            return self._extract_all_native(pdf_bytes, page_count)
        else:
            # HYBRID: Use native first, OCR for low-density pages
            return await self._extract_hybrid(pdf_bytes, page_count)
    
    async def extract_page(
        self,
        pdf_path: str,
        page_number: int,
        force_ocr: bool = False,
    ) -> PageModel:
        """
        Extract text from a single page.
        
        Args:
            pdf_path: GCS path to the PDF file
            page_number: 1-indexed page number
            force_ocr: If True, use OCR regardless of text density
            
        Returns:
            PageModel with extracted text
        """
        pdf_bytes = self._download_from_gcs(pdf_path)
        
        if force_ocr:
            return await self._extract_page_ocr(pdf_bytes, page_number)
        
        # Try native extraction first
        native_result = self._extract_page_native(pdf_bytes, page_number)
        
        # Check if OCR is needed
        if native_result.native_text_density < TEXT_DENSITY_THRESHOLD:
            return await self._extract_page_ocr(pdf_bytes, page_number)
        
        return PageModel(
            page=native_result.page_number,
            text=native_result.text,
            source=native_result.source,
            confidence=native_result.confidence,
        )
    
    def _download_from_gcs(self, gcs_path: str) -> bytes:
        """Download PDF bytes from GCS."""
        if gcs_path.startswith("gs://"):
            path_without_prefix = gcs_path[5:]
            bucket_name, blob_path = path_without_prefix.split("/", 1)
        else:
            bucket_name = settings.gcs_bucket_pdf_input
            blob_path = gcs_path
        
        bucket = self.gcs_client.bucket(bucket_name)
        blob = bucket.blob(blob_path)
        return blob.download_as_bytes()
    
    def _get_page_count(self, pdf_bytes: bytes) -> int:
        """Get the number of pages in a PDF."""
        with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
            return len(pdf.pages)
    
    def _extract_all_native(
        self, 
        pdf_bytes: bytes, 
        page_count: int
    ) -> list[PageModel]:
        """Extract text from all pages using native extraction."""
        results: list[PageModel] = []
        
        with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
            for i, page in enumerate(pdf.pages):
                page_number = i + 1
                text = page.extract_text() or ""
                
                results.append(PageModel(
                    page=page_number,
                    text=text,
                    source="NATIVE",
                    confidence=1.0,  # Native extraction has high confidence
                ))
        
        return results
    
    async def _extract_all_ocr(
        self, 
        pdf_bytes: bytes, 
        page_count: int
    ) -> list[PageModel]:
        """Extract text from all pages using OCR."""
        results: list[PageModel] = []
        ocr_worker = get_ocr_worker()
        
        for page_number in range(1, page_count + 1):
            ocr_result = await ocr_worker.process_pdf_page(pdf_bytes, page_number)
            
            results.append(PageModel(
                page=page_number,
                text=ocr_result.text,
                source="OCR",
                confidence=ocr_result.confidence,
            ))
        
        return results
    
    async def _extract_hybrid(
        self, 
        pdf_bytes: bytes, 
        page_count: int
    ) -> list[PageModel]:
        """
        Extract text using hybrid approach.
        
        Uses native extraction first, then OCR for low-density pages.
        """
        results: list[PageModel] = []
        ocr_worker = get_ocr_worker()
        
        with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
            for i, page in enumerate(pdf.pages):
                page_number = i + 1
                
                # Try native extraction first
                native_text = page.extract_text() or ""
                text_density = len(native_text.strip())
                
                if text_density >= TEXT_DENSITY_THRESHOLD:
                    # Native extraction has sufficient text
                    results.append(PageModel(
                        page=page_number,
                        text=native_text,
                        source="NATIVE",
                        confidence=1.0,
                    ))
                else:
                    # Low density - use OCR
                    ocr_result = await ocr_worker.process_pdf_page(
                        pdf_bytes, page_number
                    )
                    results.append(PageModel(
                        page=page_number,
                        text=ocr_result.text,
                        source="OCR",
                        confidence=ocr_result.confidence,
                    ))
        
        return results
    
    def _extract_page_native(
        self, 
        pdf_bytes: bytes, 
        page_number: int
    ) -> PageExtractionResult:
        """Extract text from a single page using native extraction."""
        with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
            page_index = page_number - 1
            if page_index < 0 or page_index >= len(pdf.pages):
                raise ValueError(
                    f"Page {page_number} out of range. "
                    f"PDF has {len(pdf.pages)} pages."
                )
            
            page = pdf.pages[page_index]
            text = page.extract_text() or ""
            text_density = len(text.strip())
            
            return PageExtractionResult(
                page_number=page_number,
                text=text,
                source="NATIVE",
                confidence=1.0,
                native_text_density=text_density,
            )
    
    async def _extract_page_ocr(
        self, 
        pdf_bytes: bytes, 
        page_number: int
    ) -> PageModel:
        """Extract text from a single page using OCR."""
        ocr_worker = get_ocr_worker()
        ocr_result = await ocr_worker.process_pdf_page(pdf_bytes, page_number)
        
        return PageModel(
            page=page_number,
            text=ocr_result.text,
            source="OCR",
            confidence=ocr_result.confidence,
        )
    
    def calculate_text_density(self, pdf_bytes: bytes, page_number: int) -> int:
        """
        Calculate text density for a specific page.
        
        Args:
            pdf_bytes: Raw PDF bytes
            page_number: 1-indexed page number
            
        Returns:
            Number of characters extracted via native method
        """
        result = self._extract_page_native(pdf_bytes, page_number)
        return result.native_text_density
    
    def get_low_density_pages(
        self, 
        pdf_bytes: bytes,
        threshold: int = TEXT_DENSITY_THRESHOLD,
    ) -> list[int]:
        """
        Get list of page numbers with low text density.
        
        Args:
            pdf_bytes: Raw PDF bytes
            threshold: Minimum characters to consider high density
            
        Returns:
            List of 1-indexed page numbers with low density
        """
        low_density_pages: list[int] = []
        
        with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
            for i, page in enumerate(pdf.pages):
                page_number = i + 1
                text = page.extract_text() or ""
                text_density = len(text.strip())
                
                if text_density < threshold:
                    low_density_pages.append(page_number)
        
        return low_density_pages


# Singleton instance
_extraction_router_agent: ExtractionRouterAgent | None = None


def get_extraction_router_agent() -> ExtractionRouterAgent:
    """Get or create the extraction router agent singleton."""
    global _extraction_router_agent
    if _extraction_router_agent is None:
        _extraction_router_agent = ExtractionRouterAgent()
    return _extraction_router_agent
