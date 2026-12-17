# -*- coding: utf-8 -*-
"""数据源基类与工具方法"""
import re
import time
from abc import ABC, abstractmethod

import requests

from config import USER_AGENT, REQUEST_TIMEOUT, REQUEST_INTERVAL
from matcher.taxonomy import ALIAS_INDEX


def http_get(url, params=None, headers=None, timeout=REQUEST_TIMEOUT, retries=2):
    h = {"User-Agent": USER_AGENT, "Accept": "application/json, text/plain, */*",
         "Accept-Language": "zh-CN,zh;q=0.9"}
    if headers:
        h.update(headers)
    last = None
    for i in range(retries + 1):
        try:
            r = requests.get(url, params=params, headers=h, timeout=timeout)
            if r.status_code == 200:
                return r
            last = RuntimeError(f"HTTP {r.status_code}")
        except Exception as e:
            last = e
        time.sleep(1.0 + i)
    raise last


_HAS_CN = re.compile(r"[\u4e00-\u9fa5]")


def _make_matcher(alias: str):
    """中文别名用子串匹配；纯 ASCII 别名用词边界匹配，避免 pr/ae/can 一类误命中"""
    if _HAS_CN.search(alias):
        return None
    if len(alias) < 2:
        return None
    return re.compile(r"(?<![a-z0-9])" + re.escape(alias) + r"(?![a-z0-9])", re.I)


_MATCHERS = [(alias, std, _make_matcher(alias)) for alias, std in ALIAS_INDEX]

# 协作语境：技术岗 JD 常写「与产品经理/设计师协作」，此时被提到的技能
# 属于协作对象而非岗位要求，不应计入要求技能，否则会得出「内核工程师要学产品经理」的荒谬结论
_COLLAB_WORDS = ("协作", "配合", "对接", "协同", "联动", "沟通", "一起", "共同")


def extract_skills(text: str):
    """从文本中识别技能，返回标准技能名列表（按首次出现位置排序，越靠前越可能是核心要求）"""
    if not text:
        return []
    low = text.lower()
    found = {}
    for alias, std, rx in _MATCHERS:
        if std in found:
            continue
        if rx is None:
            idx = low.find(alias)
        else:
            m = rx.search(low)
            idx = m.start() if m else -1
        if idx < 0:
            continue
        ctx = low[max(0, idx - 12): idx + len(alias) + 12]
        if any(w in ctx for w in _COLLAB_WORDS):
            continue
        found[std] = idx
    return sorted(found.keys(), key=lambda s: found[s])


def clean_text(s):
    if not s:
        return ""
    s = s.replace("\r\n", "\n").replace("\r", "\n")
    s = re.sub(r"[ \t]+", " ", s)
    s = re.sub(r"\n{3,}", "\n\n", s)
    return s.strip()


class JobSource(ABC):
    name = "base"
    label = "基础源"

    @abstractmethod
    def fetch(self, keyword="", max_pages=3, page_size=50):
        """返回 job dict 列表"""
        raise NotImplementedError
