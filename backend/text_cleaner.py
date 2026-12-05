"""Cleaning that keeps legal wording intact.
Removed: bottom-of-page amendment footnotes (G.S.R. notices), bare page numbers,
superscript footnote markers such as '1[' . Everything else is only re-flowed."""
import re

_FOOT_SEP = re.compile(r"^\s*_{8,}\s*$")
_FOOT_START = re.compile(
    r"^\s*(?:\d{1,2}\.?\s*(?:Subs|Ins|Omitted|Inserted|Substituted|Added|Renumbered|Amended)\b"
    r"|\*\s|.*(?:G\.S\.R|S\.O\.\s*\d|w\.e\.f))",
    re.I,
)
_NEW_BLOCK = re.compile(
    r"^(?:\[\s*)?(?:(?:Section|Rule)\s+)?(\d{1,3}[A-Z]{0,2}\.\s+\S|\(\w{1,4}\)\s|Chapter\s+[IVXLC]+|Provided|Explanation|Note|Illustration|"
    r"FORM\b|Form\s|ANNEXURE|Annexure|Sl\.|\[?\s*Omitted)", re.I)
_HEADING = re.compile(r"^(?:\[\s*)?(?:Section\s+)?\d{1,3}[A-Z]{0,2}\.\s+\[?[A-Z].*?(?<![.;:])$")
_FOOTNOTE_LINE = re.compile(r"^\d{1,2}\.\s.*(G\.S\.R|S\.O\.\s*\d|w\.e\.f)", re.I)
_END_SENT = re.compile(r"[.;:—\]\)]\s*$")

def clean_page(text: str) -> str:
    lines = text.replace("\r", "").split("\n")
    for i, l in enumerate(lines):          # drop footnote block only when followed by footnote text
        if _FOOT_SEP.match(l):
            nxt = next((x.strip() for x in lines[i + 1:] if x.strip()), "")
            if _FOOT_START.match(nxt):
                lines = lines[:i]
                break
    while lines and re.fullmatch(r"\s*\d{1,3}\s*", lines[-1] or " "):
        lines.pop()                        # bare printed page number
    out, hard = [], set()   # 'hard' = indexes of lines that must not absorb the next line
    for l in lines:
        l = re.sub(r"(?<![\w.])\d{1,2}\[", "[", l)        # '1[(s)' -> '[(s)'
        l = re.sub(r"\s+", " ", l).strip()
        l = re.sub(r"(\w)- (\w)", r"\1-\2", l)               # 'sub- section'
        l = re.sub(r"\s+([,.;:])", r"\1", l)
        if not l or _FOOTNOTE_LINE.match(l):
            continue
        if out and not _END_SENT.search(out[-1]) and not _NEW_BLOCK.match(l) and (len(out) - 1) not in hard:
            out[-1] += " " + l             # re-flow broken line
        else:
            out.append(l)
            prev_is_chapter = len(out) > 1 and re.match(r"Chapter\s+[IVXLC]+\s*$", out[-2], re.I)
            if (_HEADING.match(l) and len(l) < 110) or re.match(r"Chapter\s+[IVXLC]+\s*$", l, re.I) or prev_is_chapter:
                hard.add(len(out) - 1)
    return "\n".join(out)

def clean_pages(pages):
    return [{"page": p["page"], "text": clean_page(p["text"])} for p in pages]
