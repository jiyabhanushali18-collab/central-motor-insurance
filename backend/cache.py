"""Small JSON answer cache (thread-safe, TTL). Only standalone questions are cached."""
import hashlib, json, threading, time
from . import config

_lock = threading.Lock()

def make_key(question: str, model: str, chunk_ids, language: str = "Auto") -> str:
    norm = " ".join(question.lower().split())
    raw = f"{model}|{language}|{norm}|{','.join(sorted(chunk_ids))}"
    return hashlib.sha256(raw.encode()).hexdigest()[:32]

def _load(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return {}

def get(key, path=None, ttl_hours=None):
    path = path or config.CACHE_PATH
    with _lock:
        e = _load(path).get(key)
    if e and time.time() - e["ts"] < (ttl_hours or config.CACHE_TTL_HOURS) * 3600:
        return e["value"]
    return None

def put(key, value, path=None, max_entries=2000):
    path = path or config.CACHE_PATH
    with _lock:
        d = _load(path)
        d[key] = {"ts": time.time(), "value": value}
        if len(d) > max_entries:
            for k, _ in sorted(d.items(), key=lambda kv: kv[1]["ts"])[: len(d) - max_entries]:
                del d[k]
        path.write_text(json.dumps(d), encoding="utf-8")
