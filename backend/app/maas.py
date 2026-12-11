"""华为云 MaaS（OpenAI 兼容 Chat Completions）适配器。

密钥只从后端环境变量 / backend/.env 读取，绝不记录、回显或写入前端。
"""

import json
import re

import httpx

from .config import maas_config


class MaasError(Exception):
    """真实模型调用失败（配置缺失、网络、HTTP 错误、返回格式错误等）。"""


SYSTEM_PROMPT = """你是考试材料分析助手。用户会提供带页码的教材文本。请提取可用于复习与检测的候选考点，并给出考点之间的先修关系。
只输出一个 JSON 对象，不要输出解释，不要用代码块包裹。JSON 格式：
{"nodes":[{"title":"考点名称","ability_goal":"可检验的学习目标","page_no":1,"evidence_quote":"该页中的逐字原文"}],"edges":[{"from_title":"前序考点名称","to_title":"后继考点名称"}]}
要求：
1. page_no 必须是提供的页码（从 1 开始）。
2. evidence_quote 必须逐字摘自对应页原文，不能改写、不能拼接；长度不超过 80 个汉字。
3. ability_goal 要可检验，使用“能/理解/会/掌握”等表述。
4. 只提取材料中明确出现的内容，不要编造。
5. edges 只返回材料中确实存在先修关系的考点对；没有就返回空数组。"""

QUESTION_SYSTEM_PROMPT = """你是考试命题助手。用户会给出一个考点、对应页码、原文依据和该页原文。
请基于这些材料生成一道四选一单项选择题。只输出一个 JSON 对象，不要解释，不要用代码块包裹。格式：
{"stem":"题干","options":["选项A","选项B","选项C","选项D"],"correct_index":0,"explanation":"为什么正确、其他选项错在哪里"}
要求：
1. 题干和正确选项必须能由给定原文支持；不要引入材料之外的事实。
2. options 必须恰好 4 个、互不重复、均为完整短句。
3. correct_index 是 0-3 的整数，只有一个正确答案。
4. explanation 要引用原文依据，说明正确选项为什么对、易错选项为什么错。
5. 不要输出正确答案之外的额外字段。
6. 如果输入提供了“已生成题干”，必须改变实际考查角度或应用情境，避免重复；不得仅改措辞、数值或调换选项顺序。若无法换出新的有效角度，仍需输出题目但不得与原题完全重复。"""


ASSISTANT_SYSTEM_PROMPT = """你是基于给定考试材料的学习助手。用户会提供一个考点、对应页原文，以及按页码标注的材料全文。请只用材料中的信息回答用户问题。
只输出一个 JSON 对象，不要解释，不要用代码块包裹。格式：
{"answer":"给学生的简洁回答","supported":true,"citations":[{"page_no":1,"quote":"该页中的逐字原文"}]}
要求：
1. 如果材料能支持回答，supported 为 true，并给出至少一条 citations；quote 必须逐字摘自对应页原文，不能改写或拼接。
2. 如果材料没有足够信息回答，supported 为 false，answer 明确说明“材料中没有找到相关内容”，citations 返回空数组。
3. 不要引入材料之外的事实，不要编造页码或原文。"""


def _endpoint(base_url: str) -> str:
    base = base_url.strip().rstrip("/")
    if base.endswith("/chat/completions"):
        return base
    if re.search(r"/v\d+$", base):
        return base + "/chat/completions"
    return base + "/v1/chat/completions"


def _strip_json(content: str) -> str:
    text = content.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s*```$", "", text)
    if not text.startswith("{"):
        match = re.search(r"\{.*\}", text, flags=re.DOTALL)
        if match:
            text = match.group(0)
    return text


def _http_error(status_code: int) -> str:
    reasons = {
        400: "请求格式错误",
        401: "鉴权失败",
        403: "无权访问或模型未开通",
        404: "接口或模型不存在",
        429: "请求过于频繁或额度不足",
        500: "模型服务内部错误",
        502: "上游网关错误",
        503: "服务不可用",
        504: "上游超时",
    }
    return f"模型服务返回 HTTP {status_code}（{reasons.get(status_code, '请求失败')}）"


def _chat(system_prompt: str, user_prompt: str) -> str:
    cfg = maas_config()
    missing = [
        name
        for name, key in (
            ("MAAS_BASE_URL", "base_url"),
            ("MAAS_API_KEY", "api_key"),
            ("MAAS_MODEL", "model"),
        )
        if not cfg[key]
    ]
    if missing:
        raise MaasError("未配置模型参数：" + "、".join(missing))

    payload = {
        "model": cfg["model"],
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": 0.1,
        "stream": False,
        "max_tokens": cfg.get("max_tokens", 2000),
        "reasoning_effort": cfg.get("reasoning_effort", "low"),
    }

    try:
        resp = httpx.post(
            _endpoint(cfg["base_url"]),
            headers={
                "Authorization": f"Bearer {cfg['api_key']}",
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=cfg["timeout"],
            verify=True,
        )
    except httpx.TimeoutException:
        raise MaasError("模型服务请求超时")
    except httpx.HTTPError:
        raise MaasError("无法连接模型服务")

    if resp.status_code >= 400:
        raise MaasError(_http_error(resp.status_code))

    try:
        data = resp.json()
        return str(data["choices"][0]["message"]["content"])
    except Exception:
        raise MaasError("模型返回结构不符合 OpenAI 兼容格式")


def _parse_json(content: str) -> dict:
    try:
        obj = json.loads(_strip_json(content))
    except json.JSONDecodeError:
        raise MaasError("模型返回内容不是有效 JSON")
    if not isinstance(obj, dict):
        raise MaasError("模型返回的 JSON 不是对象")
    return obj


def call_maas(pages: list[str], page_numbers: list[int] | None = None) -> tuple[list[dict], list[dict]]:
    """把带页码的文本发给模型，返回原始候选节点/关系（尚未做页内校验）。"""
    numbers = page_numbers or list(range(1, len(pages) + 1))
    page_text = "\n\n".join(f"第 {no} 页：\n{text}" for no, text in zip(numbers, pages))
    obj = _parse_json(_chat(SYSTEM_PROMPT, page_text))
    nodes = obj.get("nodes")
    edges = obj.get("edges")
    return (nodes if isinstance(nodes, list) else []), (edges if isinstance(edges, list) else [])


def generate_question(
    node_title: str,
    ability_goal: str,
    page_no: int,
    evidence_quote: str,
    page_text: str,
    filename: str = "",
    previous_stems: list[str] | None = None,
) -> dict:
    """基于考点所在页生成一道四选一题；返回原始 JSON（由调用方校验并保存）。"""
    user = (
        f"材料：{filename or '考试材料'}\n"
        f"考点：{node_title}\n"
        f"学习目标：{ability_goal}\n"
        f"页码：第 {page_no} 页\n"
        f"原文依据：{evidence_quote}\n"
        f"该页原文：\n{page_text}"
    )
    if previous_stems:
        user += "\n已生成题干（请换一个提问角度，避免重复）：\n" + "\n".join(
            f"- {s}" for s in previous_stems[:5]
        )
    return _parse_json(_chat(QUESTION_SYSTEM_PROMPT, user))

def ask_material(
    question: str,
    node_title: str,
    page_no: int,
    evidence_quote: str,
    pages: list[str],
    filename: str = "",
    page_numbers: list[int] | None = None,
) -> dict:
    """基于整份材料回答考点问题；返回原始 JSON（由调用方核验引用）。"""
    numbers = page_numbers or list(range(1, len(pages) + 1))
    page_text = "\n\n".join(f"第 {no} 页：\n{text}" for no, text in zip(numbers, pages))
    user = (
        f"材料：{filename or '考试材料'}\n"
        f"当前考点：{node_title}\n"
        f"考点所在页：第 {page_no} 页\n"
        f"考点原文依据：{evidence_quote}\n\n"
        f"用户问题：{question}\n\n"
        f"材料全文：\n{page_text}"
    )
    return _parse_json(_chat(ASSISTANT_SYSTEM_PROMPT, user))

HINT_SYSTEM_PROMPT = """你是学习提示助手。只根据给定材料、考点与“当前题目”给出启发式学习提示；这不是正式答题解析。
只输出一个 JSON 对象，不要解释，不要用代码块包裹。格式：
{"hint":"给学生的提示","supported":true,"citations":[{"page_no":1,"quote":"该页中的逐字原文"}]}
要求：
1. 绝不给出正确选项、选项字母、完整答案或“正确答案是/应选/答案是”等表述；只针对当前题目的提问方向、关键概念、思考步骤或易错点提示。
2. 按级别递进：第 1 级只提示思考方向；第 2 级指出关键概念或步骤；第 3 级指出常见易错点，但仍不公布答案。
3. 如果材料能支持提示，supported 为 true，并给出至少一条 citations；quote 必须逐字摘自对应页原文，不能改写或拼接。
4. 材料不足时 supported 为 false，hint 明确说明材料依据不足，citations 返回空数组。
5. 不要输出分数、等级或能力测量。"""


def hint_material(
    node_title: str,
    ability_goal: str,
    page_no: int,
    evidence_quote: str,
    pages: list[str],
    filename: str = "",
    level: int = 1,
    previous_hints: list[str] | None = None,
    page_numbers: list[int] | None = None,
    question_stem: str = "",
    question_options: list[str] | None = None,
) -> dict:
    """基于考点、材料与当前题目生成分级学习提示；不含正确答案/解析。"""
    numbers = page_numbers or list(range(1, len(pages) + 1))
    page_text = "\n\n".join(f"第 {no} 页：\n{text}" for no, text in zip(numbers, pages))
    prev = ""
    if previous_hints:
        prev = "\n已有提示（请在此基础上更具体，不要重复原句）：\n" + "\n".join(
            f"- {h}" for h in previous_hints[-3:]
        )
    qline = ""
    if question_stem:
        opts = " / ".join(question_options or [])
        qline = f"当前题目：{question_stem}\n" + (f"选项：{opts}\n" if opts else "")
    user = (
        f"材料：{filename or '考试材料'}\n"
        f"考点：{node_title}\n"
        f"学习目标：{ability_goal}\n"
        f"考点所在页：第 {page_no} 页\n"
        f"考点原文依据：{evidence_quote}\n"
        f"{qline}"
        f"当前请求：第 {level} 级学习提示{prev}\n\n"
        f"材料全文：\n{page_text}"
    )
    return _parse_json(_chat(HINT_SYSTEM_PROMPT, user))


EXPLAIN_SYSTEM_PROMPT = """你是学习反馈助手。学生用自己的话讲解一个考点；请对照给定材料给出学习建议，而不是评分。
只输出一个 JSON 对象，不要解释，不要用代码块包裹。格式：
{"supported":true,"summary":"总体建议","correct_points":["讲对的地方"],"missing_points":["遗漏的地方"],"correction_points":["需要纠正的地方"],"out_of_scope":["无法根据材料判断的内容"],"citations":[{"page_no":1,"quote":"该页中的逐字原文"}]}
要求：
1. 分别指出正确之处、遗漏之处和需要纠正之处；如果学生表述明显错误，要在 correction_points 中直接说明。
2. 每条反馈尽量对应 citations；quote 必须逐字摘自对应页原文，不能改写或拼接。
3. 学生表述超出材料范围时，把相关内容放入 out_of_scope，并说明“材料中没有依据，无法据此判断”。
4. 不要输出分数、等级、能力测量或精确评价；只给学习建议。
5. 材料不足时 supported 为 false，summary 明确说明材料依据不足，citations 返回空数组。"""


def explain_material(
    user_text: str,
    node_title: str,
    page_no: int,
    evidence_quote: str,
    pages: list[str],
    filename: str = "",
    page_numbers: list[int] | None = None,
) -> dict:
    """对照材料评价学生自己的讲解；返回原始 JSON（由调用方核验引用与语义结构）。"""
    numbers = page_numbers or list(range(1, len(pages) + 1))
    page_text = "\n\n".join(f"第 {no} 页：\n{text}" for no, text in zip(numbers, pages))
    user = (
        f"材料：{filename or '考试材料'}\n"
        f"考点：{node_title}\n"
        f"考点所在页：第 {page_no} 页\n"
        f"考点原文依据：{evidence_quote}\n\n"
        f"学生自己的讲解：{user_text}\n\n"
        f"材料全文：\n{page_text}"
    )
    return _parse_json(_chat(EXPLAIN_SYSTEM_PROMPT, user))