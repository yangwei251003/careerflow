# -*- coding: utf-8 -*-
"""
重算岗位库中所有岗位的技能标签。
修改了 matcher/taxonomy.py 技能词典后，运行本脚本即可让新词典对已抓取的岗位生效：
    python refresh_skills.py
"""
import json

import db
from crawler.base import extract_skills


def main():
    db.init_db()
    with db.get_conn() as c:
        rows = [dict(r) for r in c.execute("SELECT id, jd_text FROM jobs").fetchall()]
    print(f"共 {len(rows)} 个岗位，开始重算技能标签…")
    changed = 0
    with db.get_conn() as c:
        for i, r in enumerate(rows, 1):
            new = json.dumps(extract_skills(r["jd_text"] or ""), ensure_ascii=False)
            c.execute("UPDATE jobs SET skills_json=? WHERE id=?", (new, r["id"]))
            changed += 1
            if i % 500 == 0:
                print(f"  …{i}/{len(rows)}")
    print(f"完成，已更新 {changed} 个岗位的技能标签。")
    print("提示：推荐结果需重新计算才会更新，可在网页点「重新计算」，或重启服务。")


if __name__ == "__main__":
    main()
