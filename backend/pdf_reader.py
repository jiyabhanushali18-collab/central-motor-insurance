"""PDF extraction with pypdf. Keeps physical PDF page numbers."""
from pathlib import Path
from pypdf import PdfReader
from . import config

class PDFError(Exception):
    """User-presentable extraction problem."""

def extract_pages(path=None):
    path = Path(path or config.PDF_PATH)
    if not path.exists():
        raise PDFError(f"The PDF was not found at {path}. Place it in the data folder.")
    if path.suffix.lower() != ".pdf":
        raise PDFError("Only .pdf files are supported.")
    if path.stat().st_size > config.MAX_PDF_MB * 1024 * 1024:
        raise PDFError(f"PDF is larger than {config.MAX_PDF_MB} MB.")
    try:
        reader = PdfReader(str(path))
        if reader.is_encrypted:
            raise PDFError("The PDF is password protected.")
        pages = []
        for i, p in enumerate(reader.pages, start=1):
            try:
                text = p.extract_text() or ""
                err = None
            except Exception as e:  # one bad page must not kill the run
                text, err = "", f"{type(e).__name__}"
            pages.append({"page": i, "text": text, "error": err})
    except PDFError:
        raise
    except Exception as e:
        raise PDFError(f"Could not read the PDF ({type(e).__name__}).") from e
    if not any(p["text"].strip() for p in pages):
        raise PDFError("No text could be extracted (the PDF may be a scan).")
    return pages

def write_raw_text(pages, out=None):
    out = Path(out or config.RAW_TEXT_PATH)
    out.write_text("\n".join(f"[[PAGE {p['page']}]]\n{p['text']}" for p in pages), encoding="utf-8")

def problem_pages(pages, min_chars=20):
    return [p["page"] for p in pages if p["error"] or len(p["text"].strip()) < min_chars]
