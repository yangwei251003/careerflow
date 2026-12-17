# -*- coding: utf-8 -*-
"""匹配引擎：技能覆盖度 + TF-IDF 语义相似度 + 领域/标题匹配"""
import json
import math
import re
from collections import Counter

import jieba

from matcher.taxonomy import SKILLS, EDU_LEVELS

# 停用词
STOP = set("""的 了 和 与 及 在 是 有 对 为 以 等 或 中 上 下 个 我们 你 他 她 它 这 那 其 之 而 但 并 
to the and or of in for with on at by is are be as a an we you he she it this that 
熟练 熟悉 掌握 了解 优先 具备 负责 参与 相关 以上 能力 经验 工作 岗位 职位 公司 团队 要求 职责 
学历 专业 本科 硕士 博士 加分 良好 优秀 具有 能够 进行 完成 使用 精通 优先考虑 者优先""".split())

TOKEN_RE = re.compile(r"[\u4e00-\u9fa5]{2,}|[a-zA-Z][a-zA-Z0-9+#.\-]{1,}")


def tokenize(text):
    if not text:
        return []
    text = text.lower()
    toks = []
    for m in TOKEN_RE.finditer(text):
        w = m.group(0)
        toks.append(w)
    # 对中文长串用 jieba 再切一次，提高召回
    try:
        cn = "".join(re.findall(r"[\u4e00-\u9fa5]+", text))
        if len(cn) > 20:
            for w in jieba.cut(cn):
                w = w.strip()
                if len(w) >= 2:
                    toks.append(w)
    except Exception:
        pass
    return [t for t in toks if t not in STOP and len(t) > 1]


def tfidf_vector(tokens, idf, topn=180):
    tf = Counter(tokens)
    if not tf:
        return {}
    vec = {}
    for t, c in tf.items():
        w = (1 + math.log(c)) * idf.get(t, math.log(1 + 1000))
        vec[t] = w
    # 保留权重最高的 topn 个词，控制计算量
    if len(vec) > topn:
        keep = sorted(vec.items(), key=lambda x: -x[1])[:topn]
        vec = dict(keep)
    norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
    return {t: v / norm for t, v in vec.items()}


def build_idf(doc_tokens_list):
    n = max(1, len(doc_tokens_list))
    df = Counter()
    for toks in doc_tokens_list:
        for t in set(toks):
            df[t] += 1
    return {t: math.log(1 + n / (1 + c)) for t, c in df.items()}


def cosine(a, b):
    if not a or not b:
        return 0.0
    if len(a) > len(b):
        a, b = b, a
    return sum(w * b.get(t, 0.0) for t, w in a.items())


_SOFT_DOMAINS = {"通用", "软技能"}


def skill_weight(name):
    """技能权重。软技能/通用项（英语、沟通能力、文档能力…）几乎人人都有，
    若与专业技能同权会让所有岗位都显得很匹配，因此大幅降权。"""
    meta = SKILLS.get(name, {})
    w = meta.get("w", 1.0)
    if meta.get("d") in _SOFT_DOMAINS:
        w *= 0.35
    return w


def job_skills(job):
    import json
    try:
        return json.loads(job.get("skills_json") or "[]")
    except Exception:
        return []


def compute_skill_score(resume_skills, jd_skills):
    """
    技能匹配分 = 加权覆盖率 + 命中数量饱和度。
    加入饱和度是为了修正偏差：JD 技能项很少的岗位（如部分产品岗）只要命中 2 项
    覆盖率就很高，而技术岗 JD 技能项多、覆盖率天然偏低。
    """
    if not jd_skills:
        return 0.0, [], []
    rset = set(resume_skills)
    hit, miss = [], []
    tot = sum(skill_weight(s) for s in jd_skills)
    got = 0.0
    for s in jd_skills:
        if s in rset:
            hit.append(s)
            got += skill_weight(s)
        else:
            miss.append(s)
    coverage = got / tot if tot else 0.0
    hit_sat = min(1.0, len(hit) / 6.0)
    return 0.62 * coverage + 0.38 * hit_sat, hit, miss


def _edu_level(s):
    for k, v in EDU_LEVELS.items():
        if k in (s or ""):
            return v
    return 0


def edu_score(resume_edu, jd_text):
    """JD 若明确要求学历，简历满足则满分，不满足按比例扣"""
    need = 0
    if re.search(r"(硕士|研究生)", jd_text or ""):
        need = 3
    elif re.search(r"本科", jd_text or ""):
        need = 2
    if need == 0:
        return 1.0
    have = _edu_level(resume_edu)
    if have == 0:
        return 0.75
    return 1.0 if have >= need else 0.55


def score_pair(resume_parsed, job, idf=None, job_vec=None):
    """计算单个 (简历, 岗位) 的匹配分，返回 (score, breakdown)"""
    r_skills = resume_parsed.get("skills", [])
    j_skills = job_skills(job)
    coverage, hit, miss = compute_skill_score(r_skills, j_skills)

    text_sim = 0.0
    if idf is not None and job_vec is not None:
        r_vec = tfidf_vector(tokenize(_resume_plain(resume_parsed)), idf)
        text_sim = cosine(r_vec, job_vec)
        # 余弦值天然偏低，做一次放大映射
        text_sim = min(1.0, (text_sim ** 0.55) * 2.1)

    # 标题匹配：岗位标题里的关键词是否出现在简历技能/专业中。
    # 标题是岗位最凝练的信息，命中说明方向对得上，因此权重给得比较高。
    title = (job.get("title") or "").lower()
    title_hit = 0.0
    if r_skills:
        for s in r_skills:
            if s.lower() in title or any(a.lower() in title for a in SKILLS.get(s, {}).get("a", [])[:6]):
                title_hit += 1
        title_hit = min(1.0, title_hit / 3.0)
    major = (resume_parsed.get("major") or "").strip()
    if major and len(major) >= 2 and major.lower() in title:
        title_hit = min(1.0, title_hit + 0.5)

    # 领域匹配：简历主领域 vs 岗位技能领域
    domain_score = _domain_match(r_skills, j_skills)

    # 反向覆盖：简历的硬核技能有多少被这个岗位用得上
    # 这一项很关键 —— 它能防止"学嵌入式的被推去做多模态算法"这类错配
    jset = set(j_skills)
    rcore = [s for s in r_skills if skill_weight(s) >= 2.0]
    core_hit = (len([s for s in rcore if s in jset]) / len(rcore)) if rcore else 0.0

    es = edu_score(resume_parsed.get("education"), job.get("jd_text"))

    # 技能信号置信度：有些 JD 只能抽出 2-3 个技能，此时技能指标噪声很大，
    # 应把权重让给文本相似度；JD 技能越丰富，越信任技能匹配结果。
    conf = min(1.0, len(j_skills) / 6.0)
    w_text = 0.16 + 0.60 * (1 - conf)

    score = (conf * (0.20 * coverage + 0.28 * core_hit + 0.12 * domain_score)
             + w_text * text_sim + 0.16 * title_hit + 0.08 * es)
    score = max(0.0, min(1.0, score))
    breakdown = {
        "skill": round(coverage * 100, 1),
        "core": round(core_hit * 100, 1),
        "text": round(text_sim * 100, 1),
        "title": round(title_hit * 100, 1),
        "domain": round(domain_score * 100, 1),
        "edu": round(es * 100, 1),
        "hit_skills": hit,
        "miss_skills": miss,
    }
    return round(score * 100, 1), breakdown


def _resume_plain(parsed):
    parts = [
        parsed.get("major", ""),
        " ".join(parsed.get("skills", [])),
        parsed.get("experience", ""),
    ]
    for v in (parsed.get("sections") or {}).values():
        parts.append(v)
    return "\n".join(parts)


# 通用/软技能领域几乎每个 JD 和每份简历都有，参与领域匹配会稀释专业信号
_EXCLUDE_DOMAINS = {"通用", "软技能"}


def _domain_match(r_skills, j_skills):
    """专业领域重合度（排除通用与软技能）"""
    if not r_skills or not j_skills:
        return 0.0
    rd = Counter(SKILLS.get(s, {}).get("d", "通用") for s in r_skills)
    jd = Counter(SKILLS.get(s, {}).get("d", "通用") for s in j_skills)
    rd = {k: v for k, v in rd.items() if k not in _EXCLUDE_DOMAINS}
    jd = {k: v for k, v in jd.items() if k not in _EXCLUDE_DOMAINS}
    if not rd or not jd:
        return 0.5  # 双方都没有专业领域信号时给中性分，不做惩罚
    tot = sum(jd.values())
    inter = sum(min(rd.get(d, 0), c) for d, c in jd.items())
    return min(1.0, inter / tot)


# Bound memory and cache only scores, never field values or source lines.
from hashlib import sha256
from collections import OrderedDict
from threading import Lock
from copy import deepcopy

_pair_cache = OrderedDict()
_pair_lock = Lock()


def _reuse_score(signature, parsed, job, idf, vector):
    level = edu_score(parsed.get("education"), job.get("jd_text"))
    key = (signature, job["job_key"], level)
    with _pair_lock:
        if key in _pair_cache:
            _pair_cache.move_to_end(key)
            return deepcopy(_pair_cache[key])
    result = score_pair(parsed, job, idf=idf, job_vec=vector)
    with _pair_lock:
        _pair_cache[key] = deepcopy(result)
        if len(_pair_cache) > 1260:
            _pair_cache.popitem(last=False)
    return result


def rank_jobs(resume_parsed, jobs, top_n=60, candidate_cap=420):
    """粗筛(技能覆盖) -> 精排(TF-IDF)"""
    if not jobs:
        return []

    # ---- 粗筛：只按技能覆盖度排序，取前 candidate_cap 个 ----
    prescored = []
    for j in jobs:
        jsk = job_skills(j)
        cov, hit, miss = compute_skill_score(resume_parsed.get("skills", []), jsk)
        # 完全没有技能信号时，给一个基于文本长度的兜底分，保证不会全 0
        prescored.append((cov, j))
    prescored.sort(key=lambda x: -x[0])
    cands = [j for _, j in prescored[:candidate_cap]]

    # ---- 精排：对候选集构建 IDF ----
    r_tokens = tokenize(_resume_plain(resume_parsed))
    doc_tokens = [tokenize((j.get("jd_text") or "")[:4000]) for j in cands]
    doc_tokens.append(r_tokens)
    idf = build_idf(doc_tokens)
    r_vec = tfidf_vector(r_tokens, idf)

    out = []
    # Text similarity uses the whole corpus. Changing the major or any
    # candidate text can affect every vector; education is pair-local.
    signature = sha256(json.dumps([
        _resume_plain(resume_parsed), resume_parsed.get("skills"),
        resume_parsed.get("major"),
        [(j["job_key"], j.get("title"), j.get("jd_text"), job_skills(j)) for j in cands]
    ], ensure_ascii=False).encode()).digest()
    for j, toks in zip(cands, doc_tokens):
        j_vec = tfidf_vector(toks, idf)
        score, bd = _reuse_score(signature, resume_parsed, j, idf, j_vec)
        out.append({
            "job_key": j["job_key"],
            "job_id": j["id"],
            "title": j["title"],
            "company": j["company"],
            "category": j["category"],
            "dept": j["dept"],
            "city": j["city"],
            "url": j["url"],
            "score": score,
            "breakdown": bd,
            "jd_skills": job_skills(j),
            "jd_excerpt": (j.get("jd_text") or "")[:220],
        })
    out.sort(key=lambda x: -x["score"])
    return out[:top_n]
