"""Central configuration. All tunables live here or in .env / data/settings.json."""
import json, os
from pathlib import Path
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")
DATA = ROOT / "data"

PDF_PATH = Path(os.getenv("PDF_PATH", DATA / "CMVR_1989.pdf"))
RAW_TEXT_PATH = DATA / "policy_text.txt"
CLEAN_TEXT_PATH = DATA / "cleaned_policy.txt"
CHUNKS_PATH = DATA / "policy_chunks.json"
DB_PATH = DATA / "usage.db"
CACHE_PATH = DATA / "answer_cache.json"
SETTINGS_PATH = DATA / "settings.json"

DOC_TITLE = "The Central Motor Vehicles Rules, 1989"
DOC_SHORT = "CMVR 1989"

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash-lite").strip()
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "").strip()  # empty = admin disabled

CHUNK_SIZE, CHUNK_OVERLAP = 1800, 250
TOP_K = int(os.getenv("TOP_K", "6"))
MAX_QUESTION_CHARS = 2000
HISTORY_TURNS = 2            # previous user/assistant pairs sent to Gemini
MAX_OUTPUT_TOKENS = 2048
CACHE_TTL_HOURS = 24 * 7
MAX_PDF_MB = 25

# Admin-editable limits (defaults; overridden by data/settings.json).
DEFAULT_SETTINGS = {
    "per_user_per_hour": int(os.getenv("PER_USER_PER_HOUR", "15")),
    "per_user_per_day": int(os.getenv("PER_USER_PER_DAY", "40")),
    "global_per_day": int(os.getenv("GLOBAL_PER_DAY", "500")),
    # ESTIMATE ONLY. Check Google's current pricing page and update.
    "price_in_per_million_usd": float(os.getenv("PRICE_IN_PER_M", "0.10")),
    "price_out_per_million_usd": float(os.getenv("PRICE_OUT_PER_M", "0.40")),
}

def load_settings() -> dict:
    s = dict(DEFAULT_SETTINGS)
    try:
        s.update(json.loads(SETTINGS_PATH.read_text()))
    except (FileNotFoundError, ValueError):
        pass
    return s

def save_settings(new: dict) -> None:
    s = load_settings()
    for k in DEFAULT_SETTINGS:
        if k in new:
            s[k] = type(DEFAULT_SETTINGS[k])(new[k])
    SETTINGS_PATH.write_text(json.dumps(s, indent=2))
