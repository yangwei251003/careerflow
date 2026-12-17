# -*- coding: utf-8 -*-
"""简历文件解析：PDF / DOCX / TXT / MD -> 结构化画像"""
import os
import re

from crawler.base import extract_skills, clean_text


# ---------- 文件 -> 文本 ----------
def read_pdf(path):
    import pdfplumber
    parts = []
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            t = page.extract_text() or ""
            parts.append(t)
    return "\n".join(parts)


def read_docx(path):
    import docx
    d = docx.Document(path)
    parts = [p.text for p in d.paragraphs]
    for t in d.tables:
        for row in t.rows:
            parts.append(" | ".join(c.text.strip() for c in row.cells))
    return "\n".join(parts)


def read_text(path):
    for enc in ("utf-8", "gbk", "utf-16", "latin-1"):
        try:
            with open(path, "r", encoding=enc) as f:
                return f.read()
        except (UnicodeDecodeError, UnicodeError):
            continue
    with open(path, "rb") as f:
        return f.read().decode("utf-8", "ignore")


def file_to_text(path):
    ext = os.path.splitext(path)[1].lower()
    if ext == ".pdf":
        return read_pdf(path)
    if ext in (".docx", ".doc"):
        try:
            return read_docx(path)
        except Exception as e:
            raise RuntimeError(f"无法读取 Word 文件（若为旧版 .doc，请先另存为 .docx）：{e}")
    if ext in (".txt", ".md", ".markdown"):
        return read_text(path)
    raise RuntimeError(f"暂不支持的文件类型：{ext}（支持 PDF / DOCX / TXT / MD）")


# ---------- 结构化抽取 ----------
EMAIL_RE = re.compile(r"[\w.\-+]+@[\w\-]+\.[\w.\-]+")
PHONE_RE = re.compile(r"(?<!\d)(1[3-9]\d{9})(?!\d)")
YEAR_RE = re.compile(r"(20\d{2})")
EDU_RE = re.compile(r"(博士|硕士|研究生|本科|学士|大专|专科|专升本)")
SCHOOL_RE = re.compile(r"([\u4e00-\u9fa5]{2,12}(?:大学|学院|学校|理工大学|工业大学|科技大学|师范大学))")
MAJOR_HINT = re.compile(r"(专业|主修)[:：\s]*([^\n，,;；]{2,20})")

SECTION_PAT = re.compile(
    r"^\s*(教育(背景|经历)?|工作经历?|实习经历?|项目经历?|专业技能|技能(特长|清单)?|"
    r"获奖(情况|经历)?|证书|自我评价|个人简介|校园经历|竞赛经历)\s*[:：]?\s*$", re.M)


def _split_sections(text):
    """按简历常见小标题切分段落"""
    marks = [(m.start(), m.group(1)) for m in SECTION_PAT.finditer(text)]
    if not marks:
        return {"全文": text}
    out = {}
    for i, (pos, name) in enumerate(marks):
        end = marks[i + 1][0] if i + 1 < len(marks) else len(text)
        body = text[pos:end].strip()
        if body:
            out[name] = body
    if marks[0][0] > 0:
        out.setdefault("基本信息", text[:marks[0][0]].strip())
    return out


def _guess_name(text, first_lines):
    CN_NAME = re.compile(r"^[\u4e00-\u9fa5]{2,4}(?![\u4e00-\u9fa5])")
    for line in first_lines[:6]:
        line = line.strip()
        if not line or len(line) > 20:
            continue
        if "@" in line or re.search(r"\d{6,}", line):
            continue
        if re.search(r"大学|学院|专业|技能|学历|工作|简历|经验|教育|本科|专科|硕士|博士", line):
            continue
        m = CN_NAME.match(line)
        if m and 2 <= len(m.group(0)) <= 4:
            return m.group(0)
        if re.match(r"^[A-Za-z][A-Za-z\s.]{2,30}$", line) and "简历" not in line:
            return line.title()
    return ""


def parse_resume(text: str, filename="") -> dict:
    text = clean_text(text)
    lines = [l.strip() for l in text.split("\n") if l.strip()]
    head = "\n".join(lines[:12])

    email = EMAIL_RE.search(text)
    phone = PHONE_RE.search(text)
    edu = EDU_RE.search(text)
    school = SCHOOL_RE.search(text)

    # 专业识别：优先用常见专业名精确匹配（长词优先），避免把"专业技能"识别成专业
    MAJORS = ["电气工程及其自动化", "机械设计制造及其自动化", "电气工程与智能控制", "计算机科学与技术",
              "测控技术与仪器", "通信工程", "电子信息工程", "电子信息科学与技术", "自动化", "电气工程",
              "软件工程", "机械工程", "机械设计", "人工智能", "数据科学", "数据科学与大数据技术",
              "大数据", "车辆工程", "材料科学", "土木工程", "机器人工程", "工业工程", "微电子",
              "集成电路", "光电信息", "信息安全", "网络工程", "物联网工程", "数学", "物理", "统计学",
              "工商管理", "市场营销", "会计学", "财务管理", "人力资源", "金融学", "经济学", "英语"]
    school_major = re.search(r"(?:大学|学院)[ \t]*([\u4e00-\u9fa5]{2,24}?)专业(?!技能|课程)", text)
    major = school_major.group(1) if school_major else ""
    for mj in sorted(MAJORS, key=len, reverse=True):
        if not major and mj in text:
            major = mj
            break
    if not major:
        m = MAJOR_HINT.search(text)
        if m:
            cand = m.group(2).strip()
            # 排除明显不是专业的词
            if not cand.startswith(("技能", "课程", "方向", "描述")) and len(cand) >= 2:
                major = cand

    years = [int(y) for y in YEAR_RE.findall(text)]
    years = [y for y in years if 1990 <= y <= 2035]
    grad_year = max(years) if years else None

    skills = extract_skills(text)
    sections = _split_sections(text)

    # 项目/实习经历摘要
    exp = []
    for key in ("项目经历", "实习经历", "工作经历", "校园经历", "竞赛经历", "工作经历?"):
        if key in sections:
            exp.append(sections[key])

    # 粗略估算"丰富度"
    richness = min(1.0, (len(text) / 2500))

    return {
        "name": _guess_name(text, lines),
        "email": email.group(0) if email else "",
        "phone": phone.group(0) if phone else "",
        "education": edu.group(1) if edu else "",
        "school": school.group(1) if school else "",
        "major": major,
        "grad_year": grad_year,
        "skills": skills,
        "sections": {k: v[:2000] for k, v in sections.items()},
        "experience": "\n".join(exp)[:3000],
        "richness": round(richness, 2),
        "text_length": len(text),
        "filename": filename,
    }
