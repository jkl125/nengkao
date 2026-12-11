"""从作答记录聚合学习状态（与前端 submit* 规则保持一致，服务端为准）。"""

from .catalog import POINT_ORDER
from .config import DAYS_TO_EXAM
from .planner import build_plan


def blank_nodes() -> dict:
    return {p: {"status": "untested", "evidence": "尚未作答相关题目"} for p in POINT_ORDER}


def apply_attempt(nodes: dict, a: dict) -> None:
    step = a["step"]
    point = a["point_id"]
    judgement = a.get("judgement") or {}
    verdict = judgement.get("verdict")
    correct = bool(a["correct"])
    used = bool(a["used_hint"])
    expr = a["raw_answer"]

    if step == "slope":
        if verdict == "correct":
            nodes["slope"] = (
                {"status": "needs_hint", "evidence": "借助提示后才写出正确的斜率算式"}
                if used
                else {"status": "mastered", "evidence": "独立写出正确的斜率算式并算得 k=2"}
            )
        elif verdict == "inconsistent_order":
            nodes["slope"] = {
                "status": "needs_hint",
                "errorPattern": "计算斜率时，分子和分母使用了不一致的取点顺序",
                "evidence": f"算式 {expr} 的分子与分母相减方向相反",
            }
        elif verdict == "other_error":
            nodes["slope"] = {
                "status": "needs_hint",
                "errorPattern": "斜率算式书写错误",
                "evidence": f"算式 {expr} 未正确使用两点坐标",
            }
        else:
            nodes["slope"] = {"status": "needs_hint", "evidence": "斜率算式无法识别"}
    elif step == "intercept":
        if correct:
            nodes["intercept"] = (
                {"status": "needs_hint", "evidence": "借助提示后才求出截距 b=1"}
                if used
                else {"status": "mastered", "evidence": "用 k=2 独立求出截距 b=1"}
            )
            if nodes["slope"]["status"] == "mastered":
                nodes["two-point-form"] = {"status": "mastered", "evidence": "诊断完整题：求斜率与求截距全流程正确"}
        else:
            nodes["intercept"] = {"status": "needs_hint", "errorPattern": "代入计算错误", "evidence": "用 k=2 求截距时算错"}
    elif step == "intercept_isolated":
        if correct:
            nodes["intercept"] = (
                {"status": "needs_hint", "evidence": "明确给出 k=2 且借助提示后才求出 b=1"}
                if used
                else {"status": "mastered", "evidence": "明确给出 k=2 后独立求出 b=1"}
            )
        else:
            nodes["intercept"] = {"status": "needs_hint", "errorPattern": "代入计算错误", "evidence": "明确给出 k=2 时求截距仍算错"}
    elif step == "exercise":
        if correct:
            nodes[point] = {"status": "mastered", "evidence": "节点练习做对"}
        else:
            nodes[point] = {"status": "needs_hint", "errorPattern": "练习作答错误", "evidence": "节点练习答错"}


def compute_nodes(attempts: list) -> dict:
    nodes = blank_nodes()
    for a in attempts:
        apply_attempt(nodes, a)
    return nodes


def recommendation(nodes: dict) -> str:
    s = nodes["slope"]["status"]
    i = nodes["intercept"]["status"]
    if s == "needs_hint":
        return "你在求斜率时分子和分母取点顺序不一致，优先练一道求斜率的变式题。"
    if s == "mastered" and i == "needs_hint":
        return "你能独立求斜率，但代入求截距总要算错，优先练一道代入求截距的题。"
    if s == "mastered" and i == "mastered":
        return "斜率与截距都能独立完成，安排一道完整题巩固即可。"
    if s == "untested":
        return "先完成上方诊断题，系统会按你的真实作答推荐下一道练习。"
    return "完成诊断后，系统会给出推荐。"


def build_state_payload(session, attempts: list) -> dict:
    nodes = compute_nodes(attempts)
    plan = build_plan(nodes, session.budget, DAYS_TO_EXAM)
    logs = []
    for idx, a in enumerate(attempts, 1):
        created = a.get("created_at")
        at = int(created.timestamp() * 1000) if created else idx
        logs.append({
            "id": idx,
            "step": a["step"],
            "pointId": a["point_id"],
            "expr": a["raw_answer"],
            "usedHint": bool(a["used_hint"]),
            "correct": bool(a["correct"]),
            "summary": (a.get("judgement") or {}).get("message", ""),
            "at": at,
        })
    return {
        "sessionId": session.id,
        "budget": session.budget,
        "nodes": nodes,
        "logs": logs,
        "plan": plan,
        "recommendation": recommendation(nodes),
    }