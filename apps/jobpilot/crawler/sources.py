# -*- coding: utf-8 -*-
"""
真实可用的数据源适配器。

【重要说明 / 合规边界】
- 本系统只采集各企业"官方公开招聘站点"对外公开、无需登录即可访问的职位数据，
  仅用于个人求职检索，采集频率已做限速（默认 0.6s/请求），不做高频并发。
- Boss直聘、拉勾、猎聘、智联等平台需要登录态且有反爬与协议限制，本系统**不提供**
  自动抓取；如需接入，请看 README 的"自定义数据源"章节（自备 Cookie，风险自担）。
- 每个源的结果都会原样保留官方投递链接，用户点击后回到官方站点投递。
"""
import time
import datetime

from crawler.base import JobSource, http_get, extract_skills, clean_text
from config import REQUEST_INTERVAL


class TencentSource(JobSource):
    """腾讯官方招聘（社招全量 + 关键词检索），公开 JSON 接口，已验证可用"""

    name = "tencent"
    label = "腾讯招聘（官方）"
    API = "https://careers.tencent.com/tencentcareer/api/post/Query"
    DETAIL_URL = "https://careers.tencent.com/jobdesc.html?postId={post_id}"

    def fetch(self, keyword="", max_pages=3, page_size=50):
        jobs = []
        for page in range(1, max_pages + 1):
            params = {
                "pageIndex": page,
                "pageSize": page_size,
                "language": "zh-cn",
                "area": "cn",
            }
            if keyword:
                params["keyword"] = keyword
            try:
                r = http_get(self.API, params=params)
                data = r.json()
            except Exception as e:
                print(f"[{self.label}] keyword={keyword!r} page={page} 失败: {e}")
                break
            if data.get("Code") != 200:
                break
            posts = (data.get("Data") or {}).get("Posts") or []
            if not posts:
                break
            for p in posts:
                job = self._normalize(p)
                if job:
                    jobs.append(job)
            time.sleep(REQUEST_INTERVAL)
            if len(posts) < page_size:
                break
        return jobs

    def _normalize(self, p):
        post_id = str(p.get("PostId") or "").strip()
        if not post_id:
            return None
        title = (p.get("RecruitPostName") or "").strip()
        if not title:
            return None
        resp = clean_text(p.get("Responsibility") or "")
        req = clean_text(p.get("Requirement") or "")
        jd_text = (resp + "\n" + req).strip()
        city = (p.get("LocationName") or "").strip()
        dept_parts = [x for x in [p.get("BGName"), p.get("ProductName")] if x]
        return {
            "job_key": f"tencent:{post_id}",
            "source": self.name,
            "company": "腾讯",
            "title": title,
            "category": (p.get("CategoryName") or "未分类").strip(),
            "dept": " / ".join(dept_parts),
            "location": (p.get("CountryName") or "中国").strip(),
            "city": city,
            "url": self.DETAIL_URL.format(post_id=post_id),
            "responsibility": resp,
            "requirement": req,
            "jd_text": jd_text,
            "skills": extract_skills(jd_text),
            "posted_at": (p.get("LastUpdateTime") or "")[:10] or None,
        }


# ===== 以下为预留适配器：官方站点需登录/有风控，默认禁用 =====
# 接入方式：自备 Cookie 后填入 config，或参考 base.JobSource 自行实现 fetch()
# 已验证当前不可直接匿名访问：阿里巴巴(403)、字节跳动(405)、京东(404)、
# 美团(401需登录)、华为(301)、大疆(SSL拒绝)、SHEIN(SSL拒绝)、Shopee(404)


class ManualSource(JobSource):
    """用户手动导入的岗位（非爬取）"""

    name = "manual"
    label = "手动导入"

    def fetch(self, keyword="", max_pages=1, page_size=50):
        return []


def all_sources(enabled_only=True):
    return [TencentSource(), ManualSource()]


SOURCE_LABELS = {s.name: s.label for s in all_sources()}

NOW = datetime.datetime.now
