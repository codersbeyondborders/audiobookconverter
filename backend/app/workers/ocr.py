"""OCR Worker for processing PDF pages using Document AI."""

import io
from dataclasses import dataclass

from google.cloud import documentai_v1 as documentai
from google.cloud import storage

from app.config import settings


@dataclass
class OCRResult:
    """Result from OCR processing of a single page."""
    
    text: str
    confidence: float  # 0-1 range


class OCRWorker:
    """
    Stateless worker calling Document AI.
    Processes individual pages on demand.
    Returns text with confidence score.
    """
    
    def __init__(self):
        self._documentai_client: documentai.DocumentProcessorServiceClient | None = None
        self._gcs_client: storage.Client | None = None
    
    @property
    def documentai_client(self) -> documentai.DocumentProcessorServiceClient:
        """Get or initialize Document AI client."""
        if self._documentai_client is None:
            self._documentai_client = documentai.DocumentProcessorServiceClient()
        return self._documentai_client
    
    @property
    def gcs_client(self) -> storage.Client:
        """Get or initialize GCS client."""
        if self._gcs_client is None:
            self._gcs_client = storage.Client(project=settings.gcp_project_id)
        return self._gcs_client
    
    def _get_processor_name(self) -> str:
        """Get the full processor resource name."""
        return (
            f"projects/{settings.gcp_project_id}/"
            f"locations/{settings.document_ai_location}/"
            f"processors/{settings.document_ai_processor_id}"
        )
    
    async def process_page(self, page_image: bytes, mime_type: str = "image/png") -> OCRResult:
        """
        Process a single page image using Document AI OCR.
        
        Args:
            page_image: Raw image bytes of the page
            mime_type: MIME type of the image (default: image/png)
            
        Returns:
            OCRResult with extracted text and confidence score
        """
        # Create the document for processing
        raw_document = documentai.RawDocument(
            content=page_image,
            mime_type=mime_type,
        )
        
        # Configure the process request
        request = documentai.ProcessRequest(
            name=self._get_processor_name(),
            raw_document=raw_document,
        )
        
        # Process the document
        result = self.documentai_client.process_document(request=request)
        document = result.document
        
        # Extract text
        text = document.text if document.text else ""
        
        # Calculate average confidence from text segments
        confidence = self._calculate_confidence(document)
        
        return OCRResult(
            text=text,
            confidence=confidence,
        )
    
    async def process_pdf_page(
        self, 
        pdf_bytes: bytes, 
        page_number: int
    ) -> OCRResult:
        """
        Process a specific page from a PDF using Document AI OCR.
        
        Args:
            pdf_bytes: Raw PDF file bytes
            page_number: 1-indexed page number to process
            
        Returns:
            OCRResult with extracted text and confidence score
        """
        # Extract the specific page as an image
        page_image = self._extract_page_as_image(pdf_bytes, page_number)
        
        return await self.process_page(page_image, mime_type="image/png")
    
    async def process_pdf_page_from_gcs(
        self,
        gcs_path: str,
        page_number: int,
    ) -> OCRResult:
        """
        Process a specific page from a PDF stored in GCS.
        
        Args:
            gcs_path: GCS path (gs://bucket/path or just path)
            page_number: 1-indexed page number to process
            
        Returns:
            OCRResult with extracted text and confidence score
        """
        # Download PDF from GCS
        pdf_bytes = self._download_from_gcs(gcs_path)
        
        return await self.process_pdf_page(pdf_bytes, page_number)
    
    def _download_from_gcs(self, gcs_path: str) -> bytes:
        """Download file bytes from GCS."""
        if gcs_path.startswith("gs://"):
            path_without_prefix = gcs_path[5:]
            bucket_name, blob_path = path_without_prefix.split("/", 1)
        else:
            bucket_name = settings.gcs_bucket_pdf_input
            blob_path = gcs_path
        
        bucket = self.gcs_client.bucket(bucket_name)
        blob = bucket.blob(blob_path)
        return blob.download_as_bytes()
    
    def _extract_page_as_image(self, pdf_bytes: bytes, page_number: int) -> bytes:
        """
        Extract a specific page from PDF as a PNG image.
        
        Args:
            pdf_bytes: Raw PDF file bytes
            page_number: 1-indexed page number
            
        Returns:
            PNG image bytes of the page
        """
        import fitz  # PyMuPDF
        
        # Open PDF from bytes
        pdf_document = fitz.open(stream=pdf_bytes, filetype="pdf")
        
        try:
            # Get the page (0-indexed)
            page_index = page_number - 1
            if page_index < 0 or page_index >= len(pdf_document):
                raise ValueError(
                    f"Page {page_number} out of range. "
                    f"PDF has {len(pdf_document)} pages."
                )
            
            page = pdf_document[page_index]
            
            # Render page to image at 300 DPI for good OCR quality
            mat = fitz.Matrix(300 / 72, 300 / 72)  # 300 DPI
            pix = page.get_pixmap(matrix=mat)
            
            # Convert to PNG bytes
            return pix.tobytes("png")
        finally:
            pdf_document.close()
    
    def _calculate_confidence(self, document: documentai.Document) -> float:
        """
        Calculate average confidence score from Document AI response.
        
        Args:
            document: Document AI document response
            
        Returns:
            Average confidence score (0-1), defaults to 0.5 if no confidence data
        """
        confidences: list[float] = []
        
        # Extract confidence from pages
        for page in document.pages:
            # Get confidence from blocks
            for block in page.blocks:
                if block.layout and block.layout.confidence:
                    confidences.append(block.layout.confidence)
            
            # Get confidence from paragraphs
            for paragraph in page.paragraphs:
                if paragraph.layout and paragraph.layout.confidence:
                    confidences.append(paragraph.layout.confidence)
            
            # Get confidence from lines
            for line in page.lines:
                if line.layout and line.layout.confidence:
                    confidences.append(line.layout.confidence)
        
        if not confidences:
            # Default confidence if no data available
            return 0.5
        
        return sum(confidences) / len(confidences)


# Singleton instance
_ocr_worker: OCRWorker | None = None


def get_ocr_worker() -> OCRWorker:
    """Get or create the OCR worker singleton."""
    global _ocr_worker
    if _ocr_worker is None:
        _ocr_worker = OCRWorker()
    return _ocr_worker
