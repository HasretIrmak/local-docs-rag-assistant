"""OCR for PDF pages that carry no text layer (scans, or text saved as drawings).

Windows uses the engine built into the system; other platforms use Tesseract
(installed in the Docker image).
"""
import logging
import shutil

from config import OCR_LANGUAGE

logger = logging.getLogger("rag.ocr")

try:
    import winocr
except ImportError:
    winocr = None

try:
    import pytesseract
except ImportError:
    pytesseract = None

# PDF pages are 72 dpi at scale 1; OCR needs roughly 150-200 dpi to be reliable.
RENDER_SCALE = 2
TESSERACT_LANGUAGES = {"tr": "tur", "en": "eng", "de": "deu", "fr": "fra", "es": "spa", "it": "ita"}


def _tesseract_available() -> bool:
    return pytesseract is not None and shutil.which("tesseract") is not None


def ocr_available() -> bool:
    return winocr is not None or _tesseract_available()


def ocr_pdf_page(page) -> str:
    """Return the text recognised on a pypdfium2 page, or "" if recognition fails."""
    if not ocr_available():
        return ""
    try:
        image = page.render(scale=RENDER_SCALE).to_pil().convert("RGB")
        if winocr is not None:
            result = winocr.recognize_pil_sync(image, OCR_LANGUAGE)
            return "\n".join(line["text"] for line in result["lines"])
        return pytesseract.image_to_string(image, lang=TESSERACT_LANGUAGES.get(OCR_LANGUAGE, OCR_LANGUAGE))
    except Exception as e:
        # Typically: the language data for OCR_LANGUAGE is not installed.
        logger.warning("OCR failed (%s): %s: %s", OCR_LANGUAGE, type(e).__name__, e)
        return ""
