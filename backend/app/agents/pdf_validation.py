"""PDF Validation Agent for validating and classifying PDF files."""

import io
from dataclasses import dataclass
from typing import Literal

import PyPDF2
import pdfplumber
from google.cloud import storage

from app.config import settings
from app.models.schemas import PdfClassification, PdfValidationResult


# Text density threshold for determining if OCR is needed
TEXT_DENSITY_THRESHOLD = 50  # characters per page minimum


@dataclass
class PageAnalysis:
    """Analysis result for a single page."""
    
    page_number: int
    text_length: int
    has_images: bool
    text_density: float  # characters per page


class PdfValidationAgent:
    """
    Validates PDF files for security and processability.
    Classifies as DIGITAL, SCANNED, or HYBRID.
    
    Validation checks:
    - MIME type validation
    - PDF structure validation
    - Encryption detection
    - Embedded JavaScript detection
    - Classification based on text density
    """
    
    def __init__(self):
        self._gcs_client: storage.Client | None = None
    
    @property
    def gcs_client(self) -> storage.Client:
        """Get or initialize GCS client."""
        if self._gcs_client is None:
            self._gcs_client = storage.Client(project=settings.gcp_project_id)
        return self._gcs_client
    
    async def validate(self, gcs_path: str) -> PdfValidationResult:
        """
        Validate a PDF file from GCS.
        
        Args:
            gcs_path: Full GCS path (gs://bucket/path) or just the blob path
            
        Returns:
            PdfValidationResult with classification, warnings, and errors
        """
        warnings: list[str] = []
        errors: list[str] = []
        
        # Download PDF from GCS
        try:
            pdf_bytes = self._download_from_gcs(gcs_path)
        except Exception as e:
            return PdfValidationResult(
                type="DIGITAL",  # Default, won't be used due to errors
                requires_ocr=False,
                page_count=0,
                warnings=[],
                errors=[f"Failed to download PDF: {str(e)}"],
            )
        
        # Validate MIME type (basic check via magic bytes)
        if not self._validate_mime_type(pdf_bytes):
            errors.append("Invalid file: Not a valid PDF file")
            return PdfValidationResult(
                type="DIGITAL",
                requires_ocr=False,
                page_count=0,
                warnings=warnings,
                errors=errors,
            )
        
        # Parse PDF and perform validation checks
        try:
            pdf_reader = PyPDF2.PdfReader(io.BytesIO(pdf_bytes))
        except Exception as e:
            errors.append(f"Failed to parse PDF structure: {str(e)}")
            return PdfValidationResult(
                type="DIGITAL",
                requires_ocr=False,
                page_count=0,
                warnings=warnings,
                errors=errors,
            )
        
        # Check for encryption
        if pdf_reader.is_encrypted:
            errors.append("PDF is encrypted. Please provide an unencrypted PDF.")
            return PdfValidationResult(
                type="DIGITAL",
                requires_ocr=False,
                page_count=len(pdf_reader.pages),
                warnings=warnings,
                errors=errors,
            )
        
        # Check for embedded JavaScript
        js_warnings = self._check_javascript(pdf_reader)
        warnings.extend(js_warnings)
        
        # Analyze pages for classification
        page_count = len(pdf_reader.pages)
        page_analyses = self._analyze_pages(pdf_bytes, page_count)
        
        # Classify PDF based on text density
        classification, requires_ocr = self._classify_pdf(page_analyses)
        
        # Add classification-specific warnings
        if classification == "SCANNED":
            warnings.append(
                "PDF appears to be scanned. OCR will be used for text extraction."
            )
        elif classification == "HYBRID":
            warnings.append(
                "PDF contains both digital text and scanned pages. "
                "OCR will be used for low-density pages."
            )
        
        return PdfValidationResult(
            type=classification,
            requires_ocr=requires_ocr,
            page_count=page_count,
            warnings=warnings,
            errors=errors,
        )
    
    def _download_from_gcs(self, gcs_path: str) -> bytes:
        """Download PDF bytes from GCS."""
        # Handle both gs:// URLs and plain paths
        if gcs_path.startswith("gs://"):
            # Parse gs://bucket/path format
            path_without_prefix = gcs_path[5:]
            bucket_name, blob_path = path_without_prefix.split("/", 1)
        else:
            # Assume it's in the pdf-input bucket
            bucket_name = settings.gcs_bucket_pdf_input
            blob_path = gcs_path
        
        bucket = self.gcs_client.bucket(bucket_name)
        blob = bucket.blob(blob_path)
        return blob.download_as_bytes()
    
    def _validate_mime_type(self, pdf_bytes: bytes) -> bool:
        """Validate that the file is a PDF by checking magic bytes."""
        # PDF files start with %PDF-
        return pdf_bytes[:5] == b"%PDF-"
    
    def _check_javascript(self, pdf_reader: PyPDF2.PdfReader) -> list[str]:
        """Check for embedded JavaScript in the PDF."""
        warnings: list[str] = []
        
        try:
            # Check for JavaScript in the document catalog
            if "/Names" in pdf_reader.trailer.get("/Root", {}):
                root = pdf_reader.trailer["/Root"]
                if hasattr(root, "get_object"):
                    root_obj = root.get_object()
                    if "/Names" in root_obj:
                        names = root_obj["/Names"]
                        if hasattr(names, "get_object"):
                            names_obj = names.get_object()
                            if "/JavaScript" in names_obj:
                                warnings.append(
                                    "PDF contains embedded JavaScript. "
                                    "JavaScript will be ignored during processing."
                                )
            
            # Check for JavaScript actions in pages
            for page in pdf_reader.pages:
                if "/AA" in page or "/A" in page:
                    # Additional actions or actions might contain JavaScript
                    warnings.append(
                        "PDF contains page actions that may include JavaScript. "
                        "These will be ignored during processing."
                    )
                    break
        except Exception:
            # If we can't check for JavaScript, continue without warning
            pass
        
        return warnings
    
    def _analyze_pages(
        self, pdf_bytes: bytes, page_count: int
    ) -> list[PageAnalysis]:
        """Analyze each page for text density and images."""
        analyses: list[PageAnalysis] = []
        
        try:
            with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
                for i, page in enumerate(pdf.pages):
                    text = page.extract_text() or ""
                    text_length = len(text.strip())
                    
                    # Check for images
                    has_images = len(page.images) > 0 if hasattr(page, "images") else False
                    
                    # Calculate text density (characters per page)
                    text_density = text_length
                    
                    analyses.append(
                        PageAnalysis(
                            page_number=i + 1,
                            text_length=text_length,
                            has_images=has_images,
                            text_density=text_density,
                        )
                    )
        except Exception:
            # If pdfplumber fails, create empty analyses
            for i in range(page_count):
                analyses.append(
                    PageAnalysis(
                        page_number=i + 1,
                        text_length=0,
                        has_images=True,  # Assume images if we can't analyze
                        text_density=0,
                    )
                )
        
        return analyses
    
    def _classify_pdf(
        self, page_analyses: list[PageAnalysis]
    ) -> tuple[PdfClassification, bool]:
        """
        Classify PDF based on page analyses.
        
        Returns:
            Tuple of (classification, requires_ocr)
        """
        if not page_analyses:
            return "DIGITAL", False
        
        low_density_pages = 0
        high_density_pages = 0
        
        for analysis in page_analyses:
            if analysis.text_density < TEXT_DENSITY_THRESHOLD:
                low_density_pages += 1
            else:
                high_density_pages += 1
        
        total_pages = len(page_analyses)
        low_density_ratio = low_density_pages / total_pages
        
        if low_density_ratio >= 0.9:
            # 90%+ pages have low text density -> SCANNED
            return "SCANNED", True
        elif low_density_ratio <= 0.1:
            # 10% or less pages have low text density -> DIGITAL
            return "DIGITAL", False
        else:
            # Mix of high and low density pages -> HYBRID
            return "HYBRID", True


# Singleton instance
_pdf_validation_agent: PdfValidationAgent | None = None


def get_pdf_validation_agent() -> PdfValidationAgent:
    """Get or create the PDF validation agent singleton."""
    global _pdf_validation_agent
    if _pdf_validation_agent is None:
        _pdf_validation_agent = PdfValidationAgent()
    return _pdf_validation_agent
