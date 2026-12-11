"""复习排期规则（与前端 src/logic/planEngine.ts 保持一致，含单题拆分）。"""

from .catalog import POINT_NAMES, POINT_ORDER
from .config import DAYS_TO_EXAM

PREREQ = {
    "read-coords": [],
    "slope": ["read-coords"],
    "intercept": ["read-coords"],
    "two-point-form": ["slope", "intercept"],
}

TEMPLATES = {
    "slope:needs_hint": [
        {"key": "slope-teach", "title": "斜率公式纠错讲解（示例讲解）", "minutes": 5, "pointId": "slope", "basis": "错误模式为「分子和分母使用了不一致的取点顺序」，先纠正公式理解：k=(y2-y1)/(x2-x1)，分子分母必须使用一致的取点顺序"},
        {"key": "slope-drill-1", "title": "斜率顺序对比变式题（第1题）", "minutes": 4, "pointId": "slope", "basis": "针对「分子分母取点顺序不一致」做正反顺序对比练习，第 1 题"},
        {"key": "slope-drill-2", "title": "斜率顺序对比变式题（第2题）", "minutes": 4, "pointId": "slope", "basis": "针对「分子分母取点顺序不一致」做正反顺序对比练习，第 2 题"},
        {"key": "slope-check", "title": "公式复述与自我检查", "minutes": 2, "pointId": "slope", "basis": "养成「分子分母取点顺序一致」的检查习惯，考前 30 秒可完成自检"},
    ],
    "intercept:needs_hint": [
        {"key": "intercept-teach", "title": "代入法求截距讲解（示例讲解）", "minutes": 4, "pointId": "intercept", "basis": "把已知点代入 y=kx+b 求截距时算错，重讲 b=y0-k·x0 的代入书写步骤（先乘后减）"},
        {"key": "intercept-drill-1", "title": "代入求截距变式题（第1题）", "minutes": 4, "pointId": "intercept", "basis": "针对代入计算错误做专项变式，第 1 题，固定「先乘后减」的书写步骤"},
        {"key": "intercept-drill-2", "title": "代入求截距变式题（第2题）", "minutes": 4, "pointId": "intercept", "basis": "针对代入计算错误做专项变式，第 2 题，固定「先乘后减」的书写步骤"},
    ],
    "two-point-form:chain": [
        {"key": "twopoint-chain", "title": "两点求解析式完整题×1", "minutes": 3, "pointId": "two-point-form", "basis": "斜率已独立掌握、截距本次已补弱，用完整题串联「求斜率→求截距→写解析式」全流程，直击三天后考点"},
    ],
}

DEFERRED_REASONS = {
    "intercept": "斜率算错时代入值无效，无法判断截距掌握情况（未测）；今晚预算已用于斜率专项，建议明天先用 1 道代入题补测",
}


def _task(tpl: dict) -> dict:
    return {
        "key": tpl["key"],
        "title": tpl["title"],
        "minutes": tpl["minutes"],
        "pointId": tpl["pointId"],
        "pointName": POINT_NAMES[tpl["pointId"]],
        "basis": tpl["basis"],
    }


def build_plan(nodes: dict, budget: int, days: int = DAYS_TO_EXAM) -> dict:
    weak = [p for p in POINT_ORDER if nodes[p]["status"] == "needs_hint"]
    untested = [p for p in POINT_ORDER if nodes[p]["status"] == "untested"]
    mastered = [p for p in POINT_ORDER if nodes[p]["status"] == "mastered"]

    selected = []
    for pid in weak:
        for tpl in TEMPLATES.get(f"{pid}:needs_hint", []):
            selected.append(_task(tpl))

    tf_prereq = PREREQ["two-point-form"]
    tf_ready = all(nodes[p]["status"] == "mastered" or p in weak for p in tf_prereq)
    if tf_ready and nodes["two-point-form"]["status"] != "mastered":
        for tpl in TEMPLATES["two-point-form:chain"]:
            selected.append(_task(tpl))

    used = 0
    fitted = []
    deferred = []
    blocked = set()
    for task in selected:
        if used + task["minutes"] <= budget:
            fitted.append(task)
            used += task["minutes"]
        else:
            blocked.add(task["pointId"])
            deferred.append({
                "key": task["key"],
                "title": task["title"],
                "pointName": task["pointName"],
                "reason": f"超出今晚 {budget} 分钟预算（已排满 {used} 分钟）",
            })

    covered = {t["pointId"] for t in fitted} | blocked
    for pid in untested:
        if pid in covered:
            continue
        if pid in DEFERRED_REASONS:
            deferred.append({"key": f"defer-{pid}", "title": f"{POINT_NAMES[pid]}专项练习", "pointName": POINT_NAMES[pid], "reason": DEFERRED_REASONS[pid]})
        else:
            prereq_weak = [POINT_NAMES[p] for p in PREREQ[pid] if nodes[p]["status"] in ("needs_hint", "untested")]
            if prereq_weak:
                reason = f"先修「{'、'.join(prereq_weak)}」未稳固，先补先修；距考试还有 {days} 天，建议最晚第 {days - 1} 天补上"
            else:
                reason = f"超出今晚 {budget} 分钟预算"
            deferred.append({"key": f"defer-{pid}", "title": f"{POINT_NAMES[pid]}专项练习", "pointName": POINT_NAMES[pid], "reason": reason})

    exempted = [{"pointName": POINT_NAMES[pid], "reason": nodes[pid].get("evidence", "已独立做对")} for pid in mastered]
    total = sum(t["minutes"] for t in fitted)
    return {"fitted": fitted, "deferred": deferred, "exempted": exempted, "total": total, "budget": budget}