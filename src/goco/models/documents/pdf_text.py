"""Bounded text extraction shared by Windows and macOS. Image-only PDFs need review."""
from io import BytesIO
import logging
from threading import RLock
from pypdf import PdfReader
from pypdf.errors import PyPdfError

MAX_PAGES = 30
MAX_TEXT = 200_000
_LOG_LOCK = RLock()

def extract_pdf_text(content):
    if not content.startswith(b'%PDF-'):
        return ''
    # Descendant loggers propagate to the pypdf parent even when that parent
    # is disabled. A scoped handler stops internal repair diagnostics there.
    with _LOG_LOCK:
        logger = logging.getLogger('pypdf')
        handlers, propagate = logger.handlers, logger.propagate
        logger.handlers = [logging.NullHandler()]
        logger.propagate = False
        try:
            reader = PdfReader(BytesIO(content), strict=False)
            if reader.is_encrypted:
                return ''
            chunks = []
            length = 0
            for page in reader.pages[:MAX_PAGES]:
                stream = page.get_contents()
                if stream is not None and len(stream.get_data()) > 2_000_000:
                    return ''
                chunk = page.extract_text() or ''
                chunks.append(chunk[:MAX_TEXT - length])
                length += len(chunks[-1])
                if length >= MAX_TEXT:
                    break
            return chr(10).join(chunks)
        except (PyPdfError, ValueError, TypeError, KeyError, RecursionError, OSError):
            return ''
        finally:
            logger.handlers = handlers
            logger.propagate = propagate
