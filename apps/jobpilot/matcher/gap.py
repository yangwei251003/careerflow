# -*- coding: utf-8 -*-
"""能力差距分析 + 简历补充建议 + 分阶段学习规划"""
import json
import re
from collections import Counter

from matcher.taxonomy import SKILLS, DOMAIN_TIPS
from matcher.engine import job_skills, score_pair, build_idf, tfidf_vector, tokenize, _resume_plain

PRIORITY_ORDER = {"硬核": 0, "核心": 1, "加分": 2}


def _tier(skill):
    w = SKILLS.get(skill, {}).get("w", 1.0)
    if w >= 2.0:
        return "核心"
    if w >= 1.8:
        return "硬核"
    return "加分"


def _jd_keyword_freq(jd_text, topk=18):
    """提取 JD 中的高频技术关键词（用于提示简历应包含的词）"""
    toks = tokenize(jd_text or "")
    cnt = Counter(toks)
    out = []
    for w, c in cnt.most_common(topk * 3):
        if len(w) < 2 or w.isdigit():
            continue
        if re.fullmatch(r"[a-zA-Z]+", w) and len(w) < 3:
            continue
        out.append(w)
        if len(out) >= topk:
            break
    return out


def analyze_gap(resume_parsed, job):
    """针对单个目标岗位，输出完整差距分析与提升方案"""
    r_skills = set(resume_parsed.get("skills", []))
    j_skills = job_skills(job)
    jd_text = job.get("jd_text") or ""

    score, bd = score_pair(resume_parsed, job)

    have = [s for s in j_skills if s in r_skills]
    missing = [s for s in j_skills if s not in r_skills]

    # 缺失技能按 (层级权重, JD中出现顺序) 排序
    missing_sorted = sorted(missing, key=lambda s: (
        PRIORITY_ORDER.get(_tier(s), 3),
        -(SKILLS.get(s, {}).get("w", 1.0)),
        j_skills.index(s),
    ))

    core_missing = [s for s in missing_sorted if SKILLS.get(s, {}).get("w", 1.0) >= 2.0]
    plus_missing = [s for s in missing_sorted if SKILLS.get(s, {}).get("w", 1.0) < 2.0]

    # 简历已有、但 JD 未要求的优势技能
    extra = [s for s in resume_parsed.get("skills", []) if s not in j_skills]

    return {
        "job": {
            "job_key": job["job_key"],
            "title": job["title"],
            "company": job["company"],
            "city": job["city"],
            "dept": job["dept"],
            "category": job["category"],
            "url": job["url"],
        },
        "score": score,
        "breakdown": bd,
        "have_skills": have,
        "missing_skills": missing_sorted,
        "core_missing": core_missing,
        "plus_missing": plus_missing,
        "extra_skills": extra[:12],
        "jd_skills": j_skills,
        "jd_keywords": _jd_keyword_freq(jd_text),
        "resume_advice": build_resume_advice(resume_parsed, job, have, missing_sorted, jd_text),
        "plan": build_plan(missing_sorted, j_skills),
        "summary": build_summary(score, have, core_missing, job),
    }


def build_summary(score, have, core_missing, job):
    if score >= 75:
        level = "高度匹配"
        tone = "你的背景与该岗位契合度很高，建议尽快投递，并在简历中强化以下关键词的呈现。"
    elif score >= 60:
        level = "较匹配"
        tone = "整体方向吻合，补齐少量核心短板后竞争力会显著提升。"
    elif score >= 45:
        level = "中等匹配"
        tone = "有一定关联但存在明显能力缺口，建议按下面的规划集中补强 1-2 个月再投递。"
    else:
        level = "匹配度较低"
        tone = "当前背景与该岗位要求差距较大，若坚持此方向需系统性补强；也可先考虑更相近的过渡岗位。"
    return {
        "level": level,
        "score": score,
        "text": f"{tone}岗位要求的核心能力共 {len(have) + len(core_missing)} 项，"
                f"你已具备 {len(have)} 项，待补齐 {len(core_missing)} 项核心能力。",
    }


def build_resume_advice(resume_parsed, job, have, missing, jd_text):
    """简历补充建议"""
    advices = []

    # 1) 针对缺失的核心技能，给出"怎么补到简历里"
    for s in missing[:6]:
        meta = SKILLS.get(s, {})
        dom = meta.get("d", "通用")
        w = meta.get("w", 1.0)
        if w >= 2.0:
            advices.append({
                "type": "补技能",
                "skill": s,
                "level": "必须补",
                "text": f"JD 明确要求「{s}」而你的简历中未体现。建议：{meta.get('r', '系统学习该技能并产出可展示的项目')}。"
                        f"补上后在简历中用「做了什么 + 用了 {s} + 量化结果」的句式呈现。",
            })
        else:
            advices.append({
                "type": "补技能",
                "skill": s,
                "level": "建议补",
                "text": f"「{s}」为加分项。若有相关接触（课程/实验/自学），哪怕不深也应写入简历技能栏，"
                        f"并注明掌握程度，避免被关键词筛选直接过滤。",
            })

    # 2) 已有技能但简历未突出
    if have:
        advices.append({
            "type": "强呈现",
            "skill": "、".join(have[:6]),
            "level": "高优先",
            "text": f"你已经具备 {len(have)} 项岗位要求的能力（{'、'.join(have[:6])}），"
                    f"但需要在简历中更显眼地呈现：把 JD 中的关键词原词写进技能栏和项目描述，"
                    f"避免只写「熟悉相关技术」这类模糊表述。",
        })

    # 3) 领域通用建议
    doms = Counter(SKILLS.get(s, {}).get("d", "通用") for s in (have + missing))
    for d, _ in doms.most_common(2):
        tip = DOMAIN_TIPS.get(d)
        if tip:
            advices.append({"type": "领域建议", "skill": d, "level": "建议",
                            "text": tip})

    # 4) 结构化与量化
    if resume_parsed.get("text_length", 0) < 800:
        advices.append({"type": "内容量", "skill": "简历篇幅", "level": "高优先",
                        "text": "当前简历解析出的内容偏少，很可能信息不完整。建议补充：項目背景、个人职责、"
                                "技术细节、量化成果（如「效率提升 30%」「支持 10 万级并发」）。"})
    advices.append({"type": "写法", "skill": "STAR 法则", "level": "建议",
                    "text": "项目经历统一用 STAR 结构写：情境(S)→任务(T)→行动(A)→结果(R)，结果必须有数字。"
                            "招聘方平均只看 15 秒，量化结果是最有效的抓手。"})
    if not resume_parsed.get("email"):
        advices.append({"type": "基本信息", "skill": "联系方式", "level": "必须补",
                        "text": "未从简历中解析到邮箱，请确保简历顶部有清晰的邮箱与手机号。"})
    return advices


def build_plan(missing, j_skills):
    """生成分阶段学习规划"""
    core = [s for s in missing if SKILLS.get(s, {}).get("w", 1.0) >= 2.0]
    plus = [s for s in missing if SKILLS.get(s, {}).get("w", 1.0) < 2.0]

    stages = []

    # 阶段一：地基补齐（只放加分项，避免与阶段二核心项重复）
    s1_skills = []
    for s in plus[:5]:
        meta = SKILLS.get(s, {})
        s1_skills.append({
            "name": s,
            "domain": meta.get("d", "通用"),
            "weeks": max(1, min(4, int(meta.get("h", 4) / 2) or 2)),
            "how": meta.get("r", "系统学习基础概念并完成入门练习"),
        })
    if s1_skills:
        stages.append({
            "stage": 1,
            "name": "第一阶段 · 地基补齐",
            "weeks": sum(x["weeks"] for x in s1_skills[:4]) or 4,
            "goal": "补齐岗位最基础的能力门槛，让简历能通过关键词初筛，同时建立整体认知框架。",
            "skills": s1_skills,
            "deliverable": "完成各技能入门练习，产出 1 份学习笔记/代码仓库，并把新技能写进简历技能栏。",
        })

    # 阶段二：核心能力突破（w>=2.0）
    s2_skills = []
    for s in core[:6]:
        meta = SKILLS.get(s, {})
        s2_skills.append({
            "name": s,
            "domain": meta.get("d", "通用"),
            "weeks": int(meta.get("h", 6)),
            "how": meta.get("r", "系统学习并做完整项目"),
        })
    if s2_skills:
        stages.append({
            "stage": 2,
            "name": "第二阶段 · 核心能力突破",
            "weeks": sum(x["weeks"] for x in s2_skills[:4]) or 8,
            "goal": "集中攻克岗位最看重的硬核技能，这是决定能否通过技术面的关键阶段。",
            "skills": s2_skills,
            "deliverable": "每个核心技能至少产出 1 个可演示、可讲清楚的实战项目（含代码/图纸/报告）。",
        })

    # 阶段三：项目实战与求职冲刺
    stages.append({
        "stage": 3,
        "name": "第三阶段 · 项目整合与求职冲刺",
        "weeks": 4,
        "goal": "把学到的技能整合成 1-2 个与目标岗位高度相关的主干项目，并完成简历定稿与模拟面试。",
        "skills": [{"name": "综合项目", "domain": "综合", "weeks": 3,
                    "how": "围绕目标岗位 JD 设计项目：功能尽量覆盖其核心职责，技术栈尽量覆盖其要求的核心技能，"
                           "写清楚 README、架构图与量化结果，部署/演示链接放进简历。"},
                   {"name": "面试准备", "domain": "求职", "weeks": 1,
                    "how": "针对 JD 逐条准备「你做过什么 / 遇到什么难点 / 怎么解决的」三类问题；"
                           "刷对应岗位的高频面试题。"}],
        "deliverable": "1 个主干项目 + 简历定稿 + 至少 2 轮模拟面试 + 开始投递。",
    })

    total_weeks = sum(s["weeks"] for s in stages)
    return {
        "total_weeks": total_weeks,
        "missing_count": len(missing),
        "core_count": len(core),
        "stages": stages,
    }
