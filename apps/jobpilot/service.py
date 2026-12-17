# -*- coding: utf-8 -*-
"""业务服务层：推荐生成 / 刷新"""
import datetime
import json

import db
from matcher.engine import rank_jobs


def build_recommendations(resume_row, top_n=60):
    parsed = resume_row.get("parsed") or {}
    jobs = db.get_active_jobs(limit=8000)
    items = rank_jobs(parsed, jobs, top_n=top_n)
    return items


def get_or_create_recommendations(resume_id, force=False, top_n=60):
    day = datetime.date.today().isoformat()
    if not force:
        cached = db.get_recommendations(resume_id, day)
        if cached:
            return {"day": day, "items": cached, "cached": True}
    resume_row = db.get_resume(resume_id)
    if not resume_row:
        return {"day": day, "items": [], "cached": False}
    items = build_recommendations(resume_row, top_n=top_n)
    db.replace_recommendations(resume_id, day, items)
    return {"day": day, "items": items, "cached": False}


def refresh_recommendations():
    """为所有简历刷新今日推荐"""
    with db.get_conn() as c:
        rows = [dict(r) for r in c.execute("SELECT id FROM resumes").fetchall()]
    n = 0
    for r in rows:
        try:
            get_or_create_recommendations(r["id"], force=True)
            n += 1
        except Exception as e:
            print(f"[service] refresh fail resume={r['id']}: {e}")
    return n
