# -*- coding: utf-8 -*-
"""抓取调度：跑所有源 × 所有关键词，去重入库"""
import time
import threading
import datetime

import db
from config import CRAWL_KEYWORDS, MAX_PAGES_PER_KEYWORD, PAGE_SIZE, FULL_PAGES, ENABLE_CRAWL
from crawler.sources import all_sources

_state = {
    "running": False,
    "progress": 0,
    "total": 0,
    "message": "从未运行",
    "last_run": None,
    "last_result": None,
}
_lock = threading.Lock()


def get_state():
    with _lock:
        return dict(_state)


def run_crawl(keywords=None, max_pages=None, sources=None):
    """执行一次完整抓取，返回统计结果"""
    if not ENABLE_CRAWL:
        return {"ok": False, "message": "离线模式：岗位采集未启用；可手动添加已获准使用的岗位。"}
    with _lock:
        if _state["running"]:
            return {"ok": False, "message": "抓取任务正在运行中，请稍候"}
        _state["running"] = True
        _state["progress"] = 0
        _state["message"] = "正在初始化…"

    kw_list = keywords if keywords is not None else CRAWL_KEYWORDS
    max_pages = max_pages or MAX_PAGES_PER_KEYWORD
    srcs = all_sources()

    started = time.time()
    all_jobs = {}
    per_source = []
    total_steps = max(1, len(srcs) * len(kw_list))
    step = 0

    try:
        for src in srcs:
            src_jobs = []
            for kw in kw_list:
                step += 1
                with _lock:
                    _state["progress"] = int(step * 100 / total_steps)
                    _state["message"] = f"{src.label} · 关键词「{kw or '全量'}」"
                pages = FULL_PAGES if kw == "" else max_pages
                try:
                    got = src.fetch(keyword=kw, max_pages=pages, page_size=PAGE_SIZE)
                except Exception as e:
                    got = []
                    print(f"[crawl] {src.label} kw={kw} error: {e}")
                src_jobs.extend(got)
                # 同一个源内按 job_key 去重
                for j in got:
                    all_jobs.setdefault(j["job_key"], j)

            per_source.append({"source": src.name, "label": src.label, "count": len(src_jobs)})
            db.log_crawl(started, src.name, len(src_jobs), 0, "ok")

        # 入库
        with _lock:
            _state["message"] = f"正在写入数据库（{len(all_jobs)} 条）…"
        new_count = 0
        for j in all_jobs.values():
            try:
                if db.upsert_job(j):
                    new_count += 1
            except Exception as e:
                print(f"[crawl] upsert fail {j.get('job_key')}: {e}")

        db.set_meta("last_crawl_at", time.time())
        db.set_meta("last_crawl_count", len(all_jobs))
        result = {
            "ok": True,
            "total": len(all_jobs),
            "new": new_count,
            "seconds": round(time.time() - started, 1),
            "sources": per_source,
            "finished_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }
        with _lock:
            _state["last_run"] = result["finished_at"]
            _state["last_result"] = result
            _state["progress"] = 100
            _state["message"] = (
                f"完成：共 {result['total']} 个在招岗位，新增 {result['new']} 个，"
                f"耗时 {result['seconds']}s"
            )
        return result
    except Exception as e:
        with _lock:
            _state["message"] = f"抓取失败：{e}"
        return {"ok": False, "message": str(e)}
    finally:
        with _lock:
            _state["running"] = False
