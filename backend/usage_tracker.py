"""SQLite usage log. Token counts are stored ONLY when the SDK reports them."""
import sqlite3, time
from contextlib import closing
from . import config

SCHEMA = """CREATE TABLE IF NOT EXISTS events(
 id INTEGER PRIMARY KEY, ts REAL, day TEXT, user_id TEXT, kind TEXT, api_called INTEGER,
 in_tok INTEGER, out_tok INTEGER, tok_reported INTEGER, model TEXT)"""
KINDS = ("api", "cache", "quota", "error", "blocked", "noresult")

class UsageTracker:
    def __init__(self, path=None):
        self.path = str(path or config.DB_PATH)
        with closing(self._c()) as c:
            c.execute(SCHEMA); c.commit()

    def _c(self):
        return sqlite3.connect(self.path, timeout=10)

    def record(self, user_id, kind, api_called=False, in_tok=None, out_tok=None, model=""):
        assert kind in KINDS
        now = time.time()
        with closing(self._c()) as c:
            c.execute("INSERT INTO events(ts,day,user_id,kind,api_called,in_tok,out_tok,tok_reported,model) VALUES(?,?,?,?,?,?,?,?,?)",
                      (now, time.strftime("%Y-%m-%d", time.gmtime(now)), user_id, kind, int(api_called),
                       in_tok or 0, out_tok or 0, int(in_tok is not None), model))
            c.commit()

    def _count(self, where, args=()):
        with closing(self._c()) as c:
            return c.execute(f"SELECT COUNT(*) FROM events WHERE api_called=1 AND {where}", args).fetchone()[0]

    def user_last_hour(self, uid):
        return self._count("user_id=? AND ts>?", (uid, time.time() - 3600))

    def user_today(self, uid):
        return self._count("user_id=? AND day=?", (uid, time.strftime("%Y-%m-%d", time.gmtime())))

    def global_today(self):
        return self._count("day=?", (time.strftime("%Y-%m-%d", time.gmtime()),))

    def check_limits(self, uid, s):
        """Return None if allowed, else a friendly message."""
        if self.global_today() >= s["global_per_day"]:
            return "MotorCare AI has reached its daily question limit. Please try again tomorrow."
        if self.user_today(uid) >= s["per_user_per_day"]:
            return "You've reached today's question limit. Please come back tomorrow."
        if self.user_last_hour(uid) >= s["per_user_per_hour"]:
            return "You're asking quite fast. Please wait a little while before your next question."
        return None

    def summary(self, s):
        with closing(self._c()) as c:
            r = c.execute("""SELECT COUNT(*), SUM(api_called), SUM(in_tok), SUM(out_tok),
                SUM(kind='cache'), SUM(kind='error'), SUM(kind='quota'), SUM(kind='blocked'),
                SUM(kind='noresult'), SUM(tok_reported), SUM(api_called) FROM events""").fetchone()
        n = lambda x: x or 0
        in_t, out_t = n(r[2]), n(r[3])
        return {"questions": n(r[0]), "api_requests": n(r[1]), "input_tokens": in_t, "output_tokens": out_t,
                "cached": n(r[4]), "failed": n(r[5]) + n(r[6]), "quota_errors": n(r[6]),
                "blocked_by_limits": n(r[7]), "no_result": n(r[8]),
                "requests_with_reported_tokens": n(r[9]),
                "est_cost_usd": in_t / 1e6 * s["price_in_per_million_usd"] + out_t / 1e6 * s["price_out_per_million_usd"]}

    def by_date(self):
        with closing(self._c()) as c:
            return c.execute("""SELECT day, COUNT(*), SUM(api_called), SUM(kind='cache'), SUM(in_tok), SUM(out_tok),
                SUM(kind IN ('error','quota')) FROM events GROUP BY day ORDER BY day DESC LIMIT 30""").fetchall()
