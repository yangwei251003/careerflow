"""Seed one original fictional job into an empty local demonstration database."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import db
db.init_db()
if db.count_jobs() or db.latest_resume():raise SystemExit('Database is not empty; demonstration seed refused.')
db.upsert_job({'job_key':'demo:python-backend','source':'original-synthetic','company':'示例组织（虚构）','title':'示例Python后端开发（虚构）','category':'演示岗位','dept':'','location':'示例地区','city':'示例地区','url':'https://example.com/demo-job','responsibility':'使用Python与SQL开发本地接口，熟悉Git、数据库与测试。此为原创虚构岗位，不是真实招聘。','requirement':'Python、SQL、Git，本科学历。','jd_text':'使用Python与SQL开发本地接口，熟悉Git、数据库与测试。Python、SQL、Git，本科学历。此为原创虚构岗位，不是真实招聘。','skills':['Python','SQL','Git'],'posted_at':None})
print('Created one fictional job; no network was used.')
