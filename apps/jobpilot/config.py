# -*- coding: utf-8 -*-
"""全局配置"""
import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.environ.get("JOBPILOT_DATA_DIR", os.path.join(BASE_DIR, ".runtime", "data"))
ENABLE_CRAWL = os.environ.get("JOBPILOT_ENABLE_CRAWL") == "1"
UPLOAD_DIR = os.path.join(DATA_DIR, "uploads")
DB_PATH = os.path.join(DATA_DIR, "jobmatch.db")

os.makedirs(DATA_DIR, exist_ok=True)
os.makedirs(UPLOAD_DIR, exist_ok=True)

APP_NAME = "JobPilot · 智能岗位匹配系统"
HOST = "127.0.0.1"
PORT = int(os.environ.get("JOBPILOT_PORT", "8765"))

# 每日自动抓取时间（24小时制）
CRAWL_HOUR = 3
CRAWL_MINUTE = 30

# 抓取关键词。第一个空串 = 全量拉取（分页拉满），其余为定向补充
CRAWL_KEYWORDS = [
    "",            # 全量（不带关键词，抓全部在招岗位）
    "电气", "嵌入式", "硬件", "自动化", "单片机", "FPGA", "数据中心", "IDC", "机房",
    "基础设施", "配电", "暖通", "电源", "芯片", "半导体", "通信", "机器人", "自动驾驶",
    "算法", "机器学习", "人工智能", "大模型", "后端", "前端", "测试", "运维", "数据",
    "Android", "iOS", "产品经理", "运营", "设计", "市场", "销售", "人力", "财务",
    "机械", "结构", "音视频", "安全", "网络", "客户端", "游戏", "云原生",
]

# 全量（空关键词）拉的页数，务必拉满以保证岗位库完整
FULL_PAGES = 50
# 其余关键词每个最多翻多少页
MAX_PAGES_PER_KEYWORD = 2
PAGE_SIZE = 50

# 请求间隔（秒），避免过于频繁
REQUEST_INTERVAL = 0.6
REQUEST_TIMEOUT = 25

USER_AGENT = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36")
