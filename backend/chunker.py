"""Rule-aware chunking. The CMVR is organised in numbered Rules (not Sections), so a
heading looks like '51. Size of letters ...'. Rule numbers must increase, which
filters out numbered list items and table rows."""
import json, re
from . import config

_RULE = re.compile(r"^(?:\[\s*)?(?:Section\s+)?(\d{1,3})([A-Z]{0,2})\.\s+(.+)$")
_CHAPTER = re.compile(r"^Chapter\s+([IVXLC]+)\s*(?:[–—-]\s*(.+))?$", re.I)
_FORM = re.compile(r"^(FORM|Form)\s+(\d+[A-Z]?(?:-[A-Z])?)\b|^ANNEXURE\s*[-–]?\s*([IVXLC\d]+)", re.I)
_SUB = re.compile(r"^(\(\d+[A-Z]?\)|\([a-z]{1,3}\)|Provided|Explanation)")
_INLINE_BODY = re.compile(r"(?:\.?—\s*|(?=\[?\(1\)\s*))")

def _split_rule_line(rest: str):
    """Separate a Rule's title from any inline body text on the same line."""
    m = _INLINE_BODY.search(rest)
    if m and m.start() >= 4:
        return rest[: m.start()].strip(" .—"), rest[m.end():].strip()
    if len(rest) > 125:
        m2 = re.search(r"\s+(?=(?:The|Every|No|One|Any|Where|When|In|Construction)\s+[a-z])", rest[20:])
        if m2:
            cut = 20 + m2.start()
            return rest[:cut].strip(" .—"), rest[cut:].strip()
    return rest.strip(" .—"), ""

def _body_start(pages):
    for p in pages:  # first page after the contents with the real Rule 1 heading + body
        t = p["text"]
        if re.search(r"^1\. Short title and commencement\n", t, re.M) and "These rules may be called" in t:
            return p["page"]
    return pages[0]["page"]

def _valid_headings(pages, start):
    """Candidates are numbered lines; keep the longest chain with strictly increasing
    (number, suffix). A stray '5. Passport' inside Rule 2 is dropped because keeping it
    would force Rules 3 and 4 out of the chain."""
    cands = []
    for p in pages:
        if p["page"] < start:
            continue
        for line in p["text"].split("\n"):
            m = _RULE.match(line)
            if not m:
                continue
            title, _ = _split_rule_line(m.group(3))
            if (3 <= len(title) < 130 and not title.rstrip().endswith((";", ","))
                    and "G.S.R" not in title and "w.e.f" not in title
                    and re.match(r"^\[?[A-Z*]", title)):
                cands.append(((int(m.group(1)), m.group(2)), p["page"], line))
    best, prev = [1] * len(cands), [-1] * len(cands)
    for i in range(len(cands)):
        for j in range(max(0, i - 400), i):   # window keeps this fast
            if cands[j][0] < cands[i][0] and cands[i][0][0] - cands[j][0][0] <= 20 and best[j] + 1 > best[i]:
                best[i], prev[i] = best[j] + 1, j
    if not cands:
        return set()
    i = max(range(len(cands)), key=lambda k: best[k])
    keep = set()
    while i != -1:
        keep.add((cands[i][1], cands[i][2])); i = prev[i]
    return keep

def _split_units(pages):
    """Yield dicts {rule, title, chapter, lines:[(text,page)]}."""
    start = _body_start(pages)
    valid = _valid_headings(pages, start)
    units, cur, chapter, in_forms = [], None, "", False
    def new(rule, title):
        nonlocal cur
        cur = {"rule": rule, "title": title, "chapter": chapter, "lines": []}
        units.append(cur)
    new(None, "Preliminary")
    pending_chapter = False
    for p in pages:
        if p["page"] < start:
            continue
        for line in p["text"].split("\n"):
            m = _RULE.match(line)
            cm = _CHAPTER.match(line)
            if cm:
                chapter = f"Chapter {cm.group(1).upper()}"
                if cm.group(2):
                    chapter += f" - {cm.group(2).strip()[:60]}"
                else:
                    pending_chapter = True
                continue
            if pending_chapter:                      # line after 'Chapter X' is its title
                chapter += f" - {line.strip()[:60]}"
                pending_chapter = False
                continue
            if m and (p["page"], line) in valid:
                title, inline_body = _split_rule_line(m.group(3))
                new(f"{m.group(1)}{m.group(2)}", title)
                if inline_body:
                    cur["lines"].append((inline_body, p["page"]))
                continue
            fm = _FORM.match(line)
            if fm and len(line) < 90 and "," not in line and (in_forms or p["page"] > start + 150):
                in_forms = True
                label = line.strip()[:90]
                if cur["title"] != label and (cur["rule"] is not None or len(cur["lines"]) > 3):
                    new(None, label)
            cur["lines"].append((line, p["page"]))
    return units

def _pack(lines, size, overlap):
    """Greedy pack lines into <=size chars, preferring sub-rule starts; add overlap."""
    parts, buf, n = [], [], 0
    for text, page in lines:
        if buf and (n + len(text) > size or (n > size * 0.6 and _SUB.match(text))):
            parts.append(buf)
            tail, tn = [], 0
            for t in reversed(buf):
                if tn + len(t[0]) > overlap: break
                tail.insert(0, t); tn += len(t[0])
            buf, n = list(tail), tn
        # a single oversized line: hard-split on spaces
        while len(text) > size:
            cut = text.rfind(" ", 0, size) or size
            buf.append((text[:cut], page)); parts.append(buf); buf, n = [], 0
            text = text[cut:].strip()
        buf.append((text, page)); n += len(text) + 1
    if buf: parts.append(buf)
    return parts

def build_chunks(pages, size=None, overlap=None):
    size, overlap = size or config.CHUNK_SIZE, overlap or config.CHUNK_OVERLAP
    chunks = []
    for u in _split_units(pages):
        if not u["lines"]:
            continue
        label = f"Rule {u['rule']}" if u["rule"] else u["title"]
        head = f"Rule {u['rule']}. {u['title']}" if u["rule"] else u["title"]
        parts = _pack(u["lines"], size - len(head) - 1, overlap)
        for i, part in enumerate(parts, 1):
            body = "\n".join(t for t, _ in part).strip()
            if len(body) < 15:
                continue
            pgs = sorted({pg for _, pg in part})
            cid = f"R{u['rule']}-{i}" if u["rule"] else f"X{len(chunks)+1:04d}"
            chunks.append({
                "id": cid, "rule": u["rule"], "label": label, "title": u["title"],
                "chapter": u["chapter"], "page_start": pgs[0], "page_end": pgs[-1],
                "text": f"{head}\n{body}",
            })
    ids = [c["id"] for c in chunks]
    assert len(ids) == len(set(ids)), "duplicate chunk ids"
    return chunks

def save_chunks(chunks, path=None):
    (path or config.CHUNKS_PATH).write_text(json.dumps(chunks, ensure_ascii=False, indent=1), encoding="utf-8")

def load_chunks(path=None):
    p = path or config.CHUNKS_PATH
    if not p.exists():
        raise FileNotFoundError("Chunks file missing. Run: python build_knowledge.py")
    return json.loads(p.read_text(encoding="utf-8"))
