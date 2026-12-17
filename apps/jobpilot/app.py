# -*- coding: utf-8 -*-
"""JobPilot · 智能岗位匹配系统 —— FastAPI 主应用"""
import os
import tempfile
import json
import time
import datetime
import shutil
import traceback

from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

import config
import db
from service import get_or_create_recommendations, build_recommendations
from crawler.runner import run_crawl, get_state
from crawler.sources import all_sources
from matcher.gap import analyze_gap
from resume.parser import file_to_text, parse_resume

app = FastAPI(title=config.APP_NAME, version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

STATIC_DIR = os.path.join(config.BASE_DIR, "static")
os.makedirs(STATIC_DIR, exist_ok=True)


@app.on_event("startup")
def on_startup():
    db.init_db()
    try:
        from scheduler import start_scheduler, run_now_async
        start_scheduler()
        # 库里没数据时，开机先自动抓一次，保证页面不空
        if config.ENABLE_CRAWL and db.count_jobs() == 0:
            print("[startup] 岗位库为空，后台自动执行首次抓取…")
            run_now_async()
        # 每次启动都重算一次最新简历的推荐，保证打开即是最新结果
        r = db.latest_resume()
        if r:
            import threading
            threading.Thread(target=get_or_create_recommendations,
                             args=(r["id"], True), daemon=True).start()
    except Exception:
        traceback.print_exc()


# ---------------- 基础 ----------------
@app.get("/")
def index():
    return FileResponse(os.path.join(STATIC_DIR, "index.html"))


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/api/status")
def api_status():
    st = get_state()
    return {
        "app": config.APP_NAME,
        "crawl_enabled": config.ENABLE_CRAWL,
        "job_count": db.count_jobs(),
        "last_crawl_at": db.get_meta("last_crawl_at"),
        "last_crawl_count": db.get_meta("last_crawl_count"),
        "crawl": st,
        "sources": [{"name": s.name, "label": s.label} for s in all_sources()],
        "schedule": f"每天 {config.CRAWL_HOUR:02d}:{config.CRAWL_MINUTE:02d} 自动更新",
        "server_time": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }


@app.get("/api/logs")
def api_logs():
    return {"items": db.recent_logs(20)}


# ---------------- 抓取 ----------------
@app.post("/api/crawl")
def api_crawl(background: bool = Query(True)):
    if not config.ENABLE_CRAWL:
        return {"ok": False, "message": "离线模式：岗位采集未启用，可手动添加岗位。"}
    st = get_state()
    if st["running"]:
        return {"ok": False, "message": "抓取任务正在运行中", "state": st}
    if background:
        import threading
        threading.Thread(target=run_crawl, daemon=True).start()
        return {"ok": True, "message": "已在后台启动抓取，稍后刷新查看结果"}
    return run_crawl()


@app.get("/api/crawl/state")
def api_crawl_state():
    return get_state()


# ---------------- 岗位 ----------------
@app.get("/api/jobs")
def api_jobs(category: str = "", keyword: str = "", limit: int = Query(60, le=500), offset: int = 0):
    allj = db.get_active_jobs(limit=8000, category=category, keyword=keyword)
    total = len(allj)
    page = allj[offset: offset + limit]
    items = [{
        "id": j["id"], "job_key": j["job_key"], "title": j["title"], "company": j["company"],
        "category": j["category"], "dept": j["dept"], "city": j["city"], "url": j["url"],
        "jd_excerpt": (j.get("jd_text") or "")[:200],
        "skills": _safe_skills(j.get("skills_json")),
    } for j in page]
    # 类别统计
    cats = {}
    for j in allj:
        cats[j["category"]] = cats.get(j["category"], 0) + 1
    return {"total": total, "items": items, "categories": cats}


def _safe_skills(s):
    try:
        import json
        return json.loads(s or "[]")
    except Exception:
        return []


@app.post("/api/job/manual")
async def api_add_manual_job(title: str = Form(...), company: str = Form(""),
                             city: str = Form(""), url: str = Form(""), jd: str = Form("")):
    """手动添加岗位：从任意平台复制 JD 粘贴进来，同样参与匹配与差距分析"""
    import hashlib
    from crawler.base import extract_skills, clean_text
    jd = clean_text(jd)
    if len(jd) < 15:
        raise HTTPException(400, "岗位描述太短，请粘贴完整的岗位职责与任职要求")
    key = "manual:" + hashlib.md5((title + company + jd[:200]).encode("utf-8")).hexdigest()[:16]
    job = {
        "job_key": key, "source": "manual", "company": company or "手动添加",
        "title": title, "category": "手动导入", "dept": "", "location": "中国",
        "city": city or "不限", "url": url or "",
        "responsibility": jd, "requirement": "", "jd_text": jd,
        "skills": extract_skills(jd), "posted_at": None,
    }
    db.upsert_job(job)
    return {"ok": True, "job_key": key, "skills": job["skills"], "title": title}


@app.get("/api/job/{job_key:path}")
def api_job(job_key: str):
    j = db.get_job_by_key(job_key)
    if not j:
        raise HTTPException(404, "岗位不存在")
    return {
        "job_key": j["job_key"], "title": j["title"], "company": j["company"],
        "category": j["category"], "dept": j["dept"], "city": j["city"], "url": j["url"],
        "responsibility": j["responsibility"], "requirement": j["requirement"],
        "skills": _safe_skills(j.get("skills_json")),
        "last_seen": j["last_seen"],
    }


# ---------------- 简历 ----------------
@app.post("/api/resume/upload")
async def api_upload(file: UploadFile = File(...), preview: bool = False, corrections: str = Form("")):
    ext = os.path.splitext(file.filename or "")[1].lower()
    if ext not in (".pdf", ".docx", ".doc", ".txt", ".md"):
        raise HTTPException(400, f"不支持的文件类型 {ext}，请上传 PDF / DOCX / TXT / MD")
    try:
        # A cancelled preview must not retain a copy of the document.
        with tempfile.TemporaryDirectory(dir=config.UPLOAD_DIR) as folder:
            dest = os.path.join(folder, "input" + ext)
            with open(dest, "wb") as f:
                shutil.copyfileobj(file.file, f)
            text = file_to_text(dest)
            if len(text.strip()) < 30:
                raise HTTPException(400, "未能从文件中提取到有效文字，请确认不是纯图片扫描件（扫描件请先用 OCR 转成文字）")
            parsed = parse_resume(text, file.filename)
            if preview:
                return _preview(parsed, text)
            _apply_corrections(parsed, corrections)
            # Archive only validated submissions, on the same volume as the temporary file.
            archive = os.path.join(config.UPLOAD_DIR, f"{time.time_ns()}_{os.path.basename(file.filename)}")
            os.rename(dest, archive)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(400, str(e))
    rid = db.save_resume(file.filename, text, parsed)
    # 立即生成今日推荐
    rec = get_or_create_recommendations(rid, force=True)
    return _resume_payload(rid, parsed, rec)


@app.post("/api/resume/text")
async def api_resume_text(text: str = Form(...), preview: bool = False, corrections: str = Form("")):
    if len(text.strip()) < 30:
        raise HTTPException(400, "简历内容太短，请粘贴完整简历文本")
    parsed = parse_resume(text, "手动输入")
    if preview:
        return _preview(parsed, text)
    _apply_corrections(parsed, corrections)
    rid = db.save_resume("手动输入.txt", text, parsed)
    rec = get_or_create_recommendations(rid, force=True)
    return _resume_payload(rid, parsed, rec)


def _preview(parsed, text):
    fields = _review_fields(parsed)
    lines = text.splitlines()
    sources = {}
    for key, value in fields.items():
        term = "".join(value.split()).casefold()
        sources[key] = [
            {"line": n, "quote": line.strip()}
            for n, line in enumerate(lines, 1)
            if term and term in "".join(line.split()).casefold()
        ][:5]
    return {**fields, "sources": sources}


def _review_fields(parsed):
    return {key: parsed.get(key, "") for key in ("name", "school", "major", "education")}


def _apply_corrections(parsed, raw):
    if not isinstance(raw, str) or not raw:
        return
    try:
        values = json.loads(raw)
        if not isinstance(values, dict):
            raise ValueError
        for key in _review_fields(parsed):
            if key in values:
                if not isinstance(values[key], str) or len(values[key]) > 120:
                    raise ValueError
                parsed[key] = values[key].strip()
    except ValueError:
        raise HTTPException(400, "请核对填写内容，每项最多 120 字")


def _resume_payload(rid, parsed, rec):
    return {
        "resume_id": rid,
        "profile": {
            "name": parsed.get("name"), "email": parsed.get("email"),
            "phone": parsed.get("phone"), "education": parsed.get("education"),
            "school": parsed.get("school"), "major": parsed.get("major"),
            "grad_year": parsed.get("grad_year"),
            "skills": parsed.get("skills", []),
            "text_length": parsed.get("text_length", 0),
        },
        "recommendations": rec.get("items", [])[:60],
        "day": rec.get("day"),
    }


@app.get("/api/resume/current")
def api_current():
    r = db.latest_resume()
    if not r:
        return {"has_resume": False}
    rec = get_or_create_recommendations(r["id"])
    p = r["parsed"]
    return {
        "has_resume": True,
        "resume_id": r["id"],
        "profile": {
            "name": p.get("name"), "email": p.get("email"), "phone": p.get("phone"),
            "education": p.get("education"), "school": p.get("school"), "major": p.get("major"),
            "grad_year": p.get("grad_year"), "skills": p.get("skills", []),
            "text_length": p.get("text_length", 0),
        },
        "recommendations": rec.get("items", [])[:60],
        "day": rec.get("day"),
    }


@app.get("/api/recommend")
def api_recommend(resume_id: int = 0, force: bool = False, top_n: int = 60):
    if not resume_id:
        r = db.latest_resume()
        if not r:
            raise HTTPException(400, "请先上传简历")
        resume_id = r["id"]
    rec = get_or_create_recommendations(resume_id, force=force, top_n=top_n)
    return {"resume_id": resume_id, "day": rec["day"], "cached": rec.get("cached"),
            "items": rec["items"]}


# ---------------- 目标岗位 & 差距分析 ----------------
@app.post("/api/target")
async def api_add_target(job_key: str = Form(...), resume_id: int = Form(0)):
    if not resume_id:
        r = db.latest_resume()
        if not r:
            raise HTTPException(400, "请先上传简历")
        resume_id = r["id"]
    job = db.get_job_by_key(job_key)
    if not job:
        raise HTTPException(404, "岗位不存在")
    db.add_target(resume_id, job_key)
    return {"ok": True, "resume_id": resume_id, "job_key": job_key}


@app.get("/api/targets")
def api_targets(resume_id: int = 0):
    if not resume_id:
        r = db.latest_resume()
        if not r:
            return {"items": []}
        resume_id = r["id"]
    keys = db.get_targets(resume_id)
    items = []
    for k in keys:
        j = db.get_job_by_key(k)
        if j:
            items.append({"job_key": j["job_key"], "title": j["title"], "company": j["company"],
                          "city": j["city"], "url": j["url"], "category": j["category"]})
    return {"items": items, "resume_id": resume_id}


@app.get("/api/gap/{job_key:path}")
def api_gap(job_key: str):
    r = db.latest_resume()
    if not r:
        raise HTTPException(400, "请先上传简历")
    job = db.get_job_by_key(job_key)
    if not job:
        raise HTTPException(404, "岗位不存在")
    try:
        result = analyze_gap(r["parsed"], job)
    except Exception:
        traceback.print_exc()
        raise HTTPException(500, "差距分析失败")
    result["resume_id"] = r["id"]
    return result


@app.exception_handler(Exception)
async def unhandled(request, exc):
    traceback.print_exc()
    return JSONResponse({"detail": str(exc)}, status_code=500)


if __name__ == "__main__":
    import uvicorn
    db.init_db()
    uvicorn.run(app, host=config.HOST, port=config.PORT, log_level="info")
