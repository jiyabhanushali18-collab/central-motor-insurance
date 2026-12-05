"""Hybrid BM25 + TF-IDF cosine retrieval over rule-aware chunks (pure Python, no extra deps)."""
import math, re
from collections import Counter, defaultdict
from . import config
from .chunker import load_chunks

STOP = set("""a an the of to in on at for from by with and or is are was were be been being it its this that these those
what which who whom how when where why do does did can could should would may might shall will under about as if
into than then so such any all each per me my i you your we our they them their there here tell explain please
give list state describe mean means meant rule rules section sections""".split())
# 'shall', 'may' removed above on purpose: they carry little retrieval value in legal text.
_QUERY_STOP = set("""process step steps requirement requirements required require need needed
simple language say says according provision provisions""".split())
_DOC_BOILERPLATE = re.compile(r"\b(?:the\s+)?central\s+motor\s+vehicles?\s+rules?,?\s*(?:1989)?\b|\bcmvr\s*(?:1989)?\b", re.I)

_SYN = {
    "license": "licenc", "licenses": "licenc", "licensed": "licenc", "licence": "licenc", "licences": "licenc",
    "driver": "driv", "drivers": "driv", "driving": "driv", "drive": "driv",
    "apply": "applic", "applying": "applic", "applied": "applic", "application": "applic", "applications": "applic",
    "applicant": "applic", "applicants": "applic",
    "vehicles": "vehicle", "cars": "car", "bikes": "motorcycl", "bike": "motorcycl", "motorcycle": "motorcycl",
    "held": "hold", "holding": "hold", "hold": "hold",
    "issuing": "issu", "issue": "issu", "issued": "issu",
    "granting": "grant", "grant": "grant", "granted": "grant",
    "renewing": "renew", "renew": "renew", "renewal": "renew",
    "competence": "compet", "competent": "compet",
}

_EXPAND = {
    "format": ["form"],
    "address": ["resid"],
    "obtain": ["grant", "applic", "learner", "test"],
    "procedur": ["applic", "grant", "learner", "test"],
    "issu": ["grant", "form", "applic"],
    "grant": ["issu", "applic"],
    "day": ["period"],
    "document": ["accompan", "certif", "proof"],
    "plate": ["registrat", "mark"],
    "number": ["numeral"],
    "big": ["size", "dimension"],
    "size": ["dimension"],
    "dimension": ["size"],
    "charact": ["letter", "numeral"],
    "car": ["other", "motor", "vehicle"],
}

def stem(w: str) -> str:
    if w in _SYN:
        return _SYN[w]
    for suf, rep in (("ies", "y"), ("ing", ""), ("ed", ""), ("es", ""), ("s", ""), ("ly", ""), ("ion", ""), ("ment", "")):
        if w.endswith(suf) and len(w) - len(suf) >= 3:
            w = w[: len(w) - len(suf)] + rep
            break
    return _SYN.get(w, w)

def tokenize(text: str, keep_stop=False):
    toks = re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)*", text.lower().replace("’", "'"))
    out = []
    for t in toks:
        for part in t.split("-"):
            if not part or (len(part) == 1 and not part.isdigit()):
                continue
            if keep_stop or part not in STOP:
                out.append(stem(part))
    return out

def _char_ngrams(text: str, n=4):
    s = re.sub(r"\s+", " ", text.lower())
    return [s[i:i + n] for i in range(max(0, len(s) - n + 1))]

def _extract_rule_refs(query: str):
    """Extract explicit rule numbers, including 'Rule 14', 'Rules 10-16', 'Rules 10, 11, 12 and 13'."""
    rids = []
    for m in re.finditer(r"\brules?\s+(\d{1,3})\s*(?:[-–]|to)\s*(\d{1,3})\b", query, re.I):
        a, b = int(m.group(1)), int(m.group(2))
        if 1 <= a <= b <= 200 and b - a <= 15:
            rids.extend(str(n) for n in range(a, b + 1))
    for m in re.finditer(r"\brules?\s+((?:\d{1,3}(?:-[A-Za-z]{1,2}|[A-Za-z]{1,2})?(?:\s*,\s*(?:and\s+)?|\s+and\s+)?)+)", query, re.I):
        for num in re.findall(r"\b(\d{1,3}(?:-[A-Za-z]{1,2}|[A-Za-z]{1,2})?)\b", m.group(1)):
            rid = re.sub(r"[\s-]", "", num).upper()
            if rid not in rids:
                rids.append(rid)
    return rids

class KnowledgeBase:
    def __init__(self, chunks=None, k1=1.5, b=0.75):
        self.chunks = chunks if chunks is not None else load_chunks()
        if not self.chunks:
            raise ValueError("Knowledge base is empty.")
        self.by_id = {c["id"]: c for c in self.chunks}
        self.k1, self.b = k1, b
        self.tf, self.len, self.post = [], [], defaultdict(list)
        self.title_toks = []
        for i, c in enumerate(self.chunks):
            tt = set(tokenize(c["title"]))
            self.title_toks.append(tt)
            toks = tokenize(c["title"]) * 3 + tokenize(c["text"])   # title boost
            tf = Counter(toks)
            self.tf.append(tf); self.len.append(len(toks))
            for t in tf:
                self.post[t].append(i)
        self.avg = sum(self.len) / len(self.len)
        self.N = len(self.chunks)

        # Lightweight char-4gram TF-IDF index for morphological/semantic similarity
        df_ng = Counter()
        raw_ng = []
        for c in self.chunks:
            cnt = Counter(_char_ngrams(c["title"] + " " + c["text"]))
            raw_ng.append(cnt)
            for g in cnt:
                df_ng[g] += 1
        self.ng_idf = {g: math.log(1 + self.N / (1 + df)) for g, df in df_ng.items()}
        self.ng_vecs = []
        for cnt in raw_ng:
            vec = {g: (1 + math.log(f)) * self.ng_idf[g] for g, f in cnt.items() if g in self.ng_idf}
            norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
            self.ng_vecs.append({g: v / norm for g, v in vec.items()})

    def _idf(self, t):
        n = len(self.post.get(t, ()))
        return math.log(1 + (self.N - n + 0.5) / (n + 0.5))

    def _cosine_scores(self, query: str):
        cnt = Counter(_char_ngrams(query))
        qvec = {g: (1 + math.log(f)) * self.ng_idf[g] for g, f in cnt.items() if g in self.ng_idf}
        norm = math.sqrt(sum(v * v for v in qvec.values()))
        if not norm:
            return {}
        qvec = {g: v / norm for g, v in qvec.items()}
        scores = {}
        for i, dvec in enumerate(self.ng_vecs):
            s = sum(w * dvec.get(g, 0.0) for g, w in qvec.items())
            if s > 0:
                scores[i] = s
        return scores

    def search(self, query: str, top_k=None, min_coverage=0.25):
        top_k = top_k or config.TOP_K
        out, seen = [], set()
        rids = _extract_rule_refs(query)
        pin_cap = max(top_k, 16)
        for rid in rids:
            for c in self.chunks:
                if c["rule"] == rid and c["id"] not in seen and len(out) < pin_cap:
                    out.append({**c, "score": 99.0, "coverage": 1.0}); seen.add(c["id"])
        # Rules 10, 14, and 18 cross-reference Rule 6 and/or Form 1-A (governed by Rule 5)
        if any(r in ("10", "14", "18") for r in rids):
            for xrid in ("5", "6"):
                if xrid not in rids:
                    for c in self.chunks:
                        if c["rule"] == xrid and c["id"] not in seen and len(out) < pin_cap:
                            out.append({**c, "score": 90.0, "coverage": 1.0}); seen.add(c["id"])
        if len(out) >= top_k or (rids and len(rids) >= 2):
            return out
        if rids and not out:
            return []

        clean_q = _DOC_BOILERPLATE.sub(" ", query)
        clean_q = re.sub(r"\brules?\s+\d{1,3}(?:-[A-Za-z]{1,2}|[A-Za-z]{1,2})?(?:\s*(?:[-–]|to|,|and)\s*\d{1,3}(?:-[A-Za-z]{1,2}|[A-Za-z]{1,2})?)*", " ", clean_q, flags=re.I)
        raw_q = [t for t in tokenize(clean_q) if t not in _QUERY_STOP]
        if not raw_q and not out:
            raw_q = tokenize(clean_q)
        if not raw_q or (out and len(raw_q) <= 1):
            return out

        uniq_raw = set(raw_q)
        expanded = list(uniq_raw)
        for t in uniq_raw:
            for ex in _EXPAND.get(t, ()):
                if ex not in expanded:
                    expanded.append(ex)

        bm25 = defaultdict(float)
        for t in expanded:
            weight = 1.0 if t in uniq_raw else 0.65
            idf = self._idf(t)
            for i in self.post.get(t, ()):
                f = self.tf[i][t]
                bm25[i] += weight * idf * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * self.len[i] / self.avg))

        if not bm25:
            return out

        cos = self._cosine_scores(clean_q)
        asking_form = bool(re.search(r"\bform\s+\d", query, re.I))
        max_bm25 = max(bm25.values()) or 1.0

        scored = []
        for i, b_score in bm25.items():
            c = self.chunks[i]
            cov = sum(
                1.0 if t in self.tf[i] else (0.5 if any(ex in self.tf[i] for ex in _EXPAND.get(t, ())) else 0.0)
                for t in uniq_raw
            ) / len(uniq_raw)
            title_hits = sum(1 for t in expanded if t in self.title_toks[i])
            hybrid = (b_score / max_bm25) * 0.72 + cos.get(i, 0.0) * 0.28
            hybrid *= (0.55 + 0.45 * cov)
            hybrid *= (1.0 + 0.38 * min(title_hits, 4))
            if c["id"].startswith("X") and not asking_form:
                hybrid *= 0.55
            scored.append((i, hybrid, b_score, cov))

        scored.sort(key=lambda x: -x[1])
        top_hybrid, top_bm25, top_cov = scored[0][1], scored[0][2], scored[0][3]
        # Out-of-scope guard: if even the best match has very weak BM25 and low term coverage
        if top_bm25 < 4.0 and top_cov < 0.5 and not out:
            return []
        if len(uniq_raw) <= 3 and top_cov < 0.65 and any(not self.post.get(t) for t in uniq_raw) and not out:
            return []
        if len(uniq_raw) <= 3 and top_cov < 0.5 and top_bm25 < 6.0 and not out:
            return []

        eff_min_cov = min_coverage if len(uniq_raw) > 3 else max(min_coverage, 0.34)
        for i, h_score, b_score, cov in scored:
            c = self.chunks[i]
            if c["id"] in seen or cov < eff_min_cov or h_score < 0.35 * top_hybrid:
                continue
            out.append({**c, "score": round(b_score, 3), "coverage": round(cov, 2)}); seen.add(c["id"])
            if len(out) >= top_k:
                break
        return out

def best_excerpt(text: str, query: str, width=450) -> str:
    """Window of the chunk with the most query-term hits (for the View Sources panel)."""
    body = text.split("\n", 1)[1] if "\n" in text else text
    q = set(tokenize(query))
    if len(body) <= width or not q:
        return body[:width]
    best, best_s = 0, -1
    for start in range(0, len(body) - width + 1, 75):
        s = sum(1 for w in tokenize(body[start:start + width]) if w in q)
        if s > best_s:
            best, best_s = start, s
    ex = body[best:best + width].strip()
    return ("…" if best else "") + ex + ("…" if best + width < len(body) else "")
