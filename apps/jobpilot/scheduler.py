# -*- coding: utf-8 -*-
"""每日定时任务：自动抓取岗位 + 刷新推荐"""
import threading
import datetime
import traceback

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

import db
from config import CRAWL_HOUR, CRAWL_MINUTE, ENABLE_CRAWL
from crawler.runner import run_crawl
from service import refresh_recommendations

_scheduler = None


def daily_job():
    print(f"[scheduler] 每日任务启动 {datetime.datetime.now():%Y-%m-%d %H:%M:%S}")
    try:
        res = run_crawl()
        print(f"[scheduler] 抓取完成: {res}")
    except Exception:
        traceback.print_exc()
    try:
        n = refresh_recommendations()
        print(f"[scheduler] 推荐刷新: {n} 位用户")
    except Exception:
        traceback.print_exc()


def start_scheduler():
    global _scheduler
    if not ENABLE_CRAWL:
        return None
    if _scheduler:
        return _scheduler
    _scheduler = BackgroundScheduler(timezone="Asia/Shanghai")
    _scheduler.add_job(daily_job, CronTrigger(hour=CRAWL_HOUR, minute=CRAWL_MINUTE),
                       id="daily_crawl", replace_existing=True,
                       name=f"每日 {CRAWL_HOUR:02d}:{CRAWL_MINUTE:02d} 抓取岗位并刷新推荐")
    _scheduler.start()
    print(f"[scheduler] 已启动，每天 {CRAWL_HOUR:02d}:{CRAWL_MINUTE:02d} 自动执行")
    return _scheduler


def run_now_async():
    t = threading.Thread(target=daily_job, daemon=True)
    t.start()
    return t
