# -*- coding: utf-8 -*-
"""SQLite 数据层"""
import os
import sqlite3
import json
import time
from contextlib import contextmanager

from config import DB_PATH

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    job_key       TEXT UNIQUE,
    source        TEXT,
    company       TEXT,
    title         TEXT,
    category      TEXT,
    dept          TEXT,
    location      TEXT,
    city          TEXT,
    url           TEXT,
    responsibility TEXT,
    requirement    TEXT,
    jd_text        TEXT,
    skills_json    TEXT,
    posted_at      TEXT,
    first_seen     REAL,
    last_seen      REAL,
    is_active      INTEGER DEFAULT 1
);

CREATE TABLE IF NOT EXISTS resumes (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    filename    TEXT,
    raw_text    TEXT,
    parsed_json TEXT,
    created_at  REAL
);

CREATE TABLE IF NOT EXISTS recommendations (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    resume_id  INTEGER,
    job_key    TEXT,
    score      REAL,
    detail_json TEXT,
    day        TEXT,
    created_at REAL
);

CREATE TABLE IF NOT EXISTS targets (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    resume_id  INTEGER,
    job_key    TEXT,
    created_at REAL
);

CREATE TABLE IF NOT EXISTS crawl_logs (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at REAL,
    finished_at REAL,
    source     TEXT,
    fetched    INTEGER,
    new_count  INTEGER,
    status     TEXT,
    message    TEXT
);

CREATE TABLE IF NOT EXISTS meta (
    k TEXT PRIMARY KEY,
    v TEXT
);

CREATE INDEX IF NOT EXISTS idx_jobs_active ON jobs(is_active);
CREATE INDEX IF NOT EXISTS idx_jobs_category ON jobs(category);
CREATE INDEX IF NOT EXISTS idx_rec_resume_day ON recommendations(resume_id, day);
"""


def _connect():
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


@contextmanager
def get_conn():
    conn = _connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    with get_conn() as c:
        c.executescript(SCHEMA)


def get_meta(key, default=None):
    with get_conn() as c:
        row = c.execute("SELECT v FROM meta WHERE k=?", (key,)).fetchone()
        return row["v"] if row else default


def set_meta(key, value):
    with get_conn() as c:
        c.execute("INSERT INTO meta(k,v) VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v",
                  (key, str(value)))


def upsert_job(job: dict) -> bool:
    """插入或更新岗位，返回是否为新岗位"""
    now = time.time()
    with get_conn() as c:
        row = c.execute("SELECT id FROM jobs WHERE job_key=?", (job["job_key"],)).fetchone()
        if row:
            c.execute("""UPDATE jobs SET title=?, company=?, category=?, dept=?, location=?, city=?,
                         url=?, responsibility=?, requirement=?, jd_text=?, skills_json=?,
                         posted_at=?, last_seen=?, is_active=1 WHERE job_key=?""",
                      (job.get("title"), job.get("company"), job.get("category"), job.get("dept"),
                       job.get("location"), job.get("city"), job.get("url"),
                       job.get("responsibility"), job.get("requirement"), job.get("jd_text"),
                       json.dumps(job.get("skills", []), ensure_ascii=False),
                       job.get("posted_at"), now, job["job_key"]))
            return False
        c.execute("""INSERT INTO jobs(job_key, source, company, title, category, dept, location, city,
                     url, responsibility, requirement, jd_text, skills_json, posted_at,
                     first_seen, last_seen, is_active)
                     VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,1)""",
                  (job["job_key"], job.get("source"), job.get("company"), job.get("title"),
                   job.get("category"), job.get("dept"), job.get("location"), job.get("city"),
                   job.get("url"), job.get("responsibility"), job.get("requirement"),
                   job.get("jd_text"), json.dumps(job.get("skills", []), ensure_ascii=False),
                   job.get("posted_at"), now, now))
        return True


def get_active_jobs(limit=5000, category=None, keyword=None):
    sql = "SELECT * FROM jobs WHERE is_active=1"
    args = []
    if category and category != "全部":
        sql += " AND category=?"
        args.append(category)
    if keyword:
        sql += " AND (title LIKE ? OR jd_text LIKE ? OR company LIKE ?)"
        args += [f"%{keyword}%"] * 3
    sql += " ORDER BY last_seen DESC LIMIT ?"
    args.append(limit)
    with get_conn() as c:
        return [dict(r) for r in c.execute(sql, args).fetchall()]


def get_job_by_key(job_key):
    with get_conn() as c:
        r = c.execute("SELECT * FROM jobs WHERE job_key=?", (job_key,)).fetchone()
        return dict(r) if r else None


def get_job_by_id(job_id):
    with get_conn() as c:
        r = c.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
        return dict(r) if r else None


def count_jobs():
    with get_conn() as c:
        return c.execute("SELECT COUNT(*) n FROM jobs WHERE is_active=1").fetchone()["n"]


def save_resume(filename, raw_text, parsed):
    with get_conn() as c:
        cur = c.execute("INSERT INTO resumes(filename, raw_text, parsed_json, created_at) VALUES(?,?,?,?)",
                        (filename, raw_text, json.dumps(parsed, ensure_ascii=False), time.time()))
        return cur.lastrowid


def get_resume(rid):
    with get_conn() as c:
        r = c.execute("SELECT * FROM resumes WHERE id=?", (rid,)).fetchone()
        if not r:
            return None
        d = dict(r)
        try:
            d["parsed"] = json.loads(d["parsed_json"] or "{}")
        except Exception:
            d["parsed"] = {}
        return d


def latest_resume():
    with get_conn() as c:
        r = c.execute("SELECT * FROM resumes ORDER BY created_at DESC LIMIT 1").fetchone()
        if not r:
            return None
        d = dict(r)
        try:
            d["parsed"] = json.loads(d["parsed_json"] or "{}")
        except Exception:
            d["parsed"] = {}
        return d


def replace_recommendations(resume_id, day, items):
    with get_conn() as c:
        c.execute("DELETE FROM recommendations WHERE resume_id=? AND day=?", (resume_id, day))
        for it in items:
            c.execute("""INSERT INTO recommendations(resume_id, job_key, score, detail_json, day, created_at)
                         VALUES(?,?,?,?,?,?)""",
                      (resume_id, it["job_key"], it["score"],
                       json.dumps(it, ensure_ascii=False), day, time.time()))


def get_recommendations(resume_id, day):
    with get_conn() as c:
        rows = c.execute("""SELECT * FROM recommendations WHERE resume_id=? AND day=?
                            ORDER BY score DESC""", (resume_id, day)).fetchall()
        out = []
        for r in rows:
            try:
                out.append(json.loads(r["detail_json"]))
            except Exception:
                pass
        return out


def add_target(resume_id, job_key):
    with get_conn() as c:
        c.execute("INSERT INTO targets(resume_id, job_key, created_at) VALUES(?,?,?)",
                  (resume_id, job_key, time.time()))


def get_targets(resume_id):
    with get_conn() as c:
        return [r["job_key"] for r in c.execute(
            "SELECT job_key FROM targets WHERE resume_id=? ORDER BY created_at DESC", (resume_id,)).fetchall()]


def log_crawl(started, source, fetched, new_count, status, message=""):
    with get_conn() as c:
        c.execute("""INSERT INTO crawl_logs(started_at, finished_at, source, fetched, new_count, status, message)
                     VALUES(?,?,?,?,?,?,?)""",
                  (started, time.time(), source, fetched, new_count, status, message[:500]))


def recent_logs(limit=20):
    with get_conn() as c:
        return [dict(r) for r in c.execute(
            "SELECT * FROM crawl_logs ORDER BY id DESC LIMIT ?", (limit,)).fetchall()]
