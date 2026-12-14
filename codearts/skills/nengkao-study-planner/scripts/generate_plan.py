import json
import sys

sys.stdout.reconfigure(encoding="utf-8")

POINT_NAMES = {
    "read-coords": "读坐标",
    "slope": "求斜率",
    "intercept": "代入求截距",
    "two-point-form": "由两点求解析式",
}

PREREQ = {
    "slope": ["read-coords"],
    "intercept": ["read-coords"],
    "two-point-form": ["slope", "intercept"],
}

TASK_TEMPLATES = {
    ("slope", "needs_hint"): [
        {
            "title": "斜率公式纠错讲解（示例讲解）",
            "minutes": 5,
            "point": "slope",
            "basis": "求斜率错误模式为「分子和分母使用了不一致的取点顺序」，先纠正公式理解：k=(y2-y1)/(x2-x1)，分子分母必须使用一致的取点顺序",
        },
        {
            "title": "斜率顺序对比变式题×2",
            "minutes": 8,
            "point": "slope",
            "basis": "针对「分子分母取点顺序不一致」做正反顺序对比练习，同时验证「两者同时反向相减仍正确」",
        },
        {
            "title": "公式复述与自我检查",
            "minutes": 2,
            "point": "slope",
            "basis": "养成「分子分母取点顺序一致」的检查习惯，考前 30 秒可完成自检",
        },
    ],
    ("intercept", "needs_hint"): [
        {
            "title": "代入法求截距讲解（示例讲解）",
            "minutes": 4,
            "point": "intercept",
            "basis": "两次把已知点代入 y=kx+b 都算错，重讲 b=y0-k·x0 的代入书写步骤（先乘后减）",
        },
        {
            "title": "代入求截距变式题×2",
            "minutes": 8,
            "point": "intercept",
            "basis": "针对代入计算错误做专项变式，固定「先乘后减」的书写步骤",
        },
    ],
    ("two-point-form", "chain"): [
        {
            "title": "两点求解析式完整题×1",
            "minutes": 3,
            "point": "two-point-form",
            "basis": "斜率已独立掌握、截距本次已补弱，用完整题串联「求斜率→求截距→写解析式」全流程，直击三天后考点",
        },
    ],
}

DEFERRED_REASONS = {
    "intercept": "斜率算错时代入值无效，无法判断截距掌握情况（未测）；今晚预算已用于斜率专项，建议明天先用 1 道代入题补测",
}


def plan_for_student(student, budget, days_to_exam):
    points = student["points"]
    selected = []
    deferred = []
    exempted = []

    weak = [pid for pid, d in points.items() if d["status"] == "needs_hint"]
    untested = [pid for pid, d in points.items() if d["status"] == "untested"]
    mastered = [pid for pid, d in points.items() if d["status"] == "mastered"]

    for pid in weak:
        for task in TASK_TEMPLATES.get((pid, "needs_hint"), []):
            task = dict(task)
            task["point_name"] = POINT_NAMES[task["point"]]
            selected.append(task)

    tf_prereq = PREREQ["two-point-form"]
    tf_ready = all(
        points.get(p, {}).get("status") == "mastered" or p in weak for p in tf_prereq
    )
    if tf_ready and points.get("two-point-form", {}).get("status") != "mastered":
        for task in TASK_TEMPLATES[("two-point-form", "chain")]:
            task = dict(task)
            task["point_name"] = POINT_NAMES[task["point"]]
            selected.append(task)

    used = 0
    fitted = []
    for task in selected:
        if used + task["minutes"] <= budget:
            fitted.append(task)
            used += task["minutes"]
        else:
            deferred.append(
                {
                    "title": task["title"],
                    "point_name": task["point_name"],
                    "reason": f"超出今晚 {budget} 分钟预算（已排满 {used} 分钟）",
                }
            )

    covered = {t["point"] for t in fitted}
    for pid in untested:
        if pid in covered:
            continue
        if pid in DEFERRED_REASONS:
            deferred.append(
                {
                    "title": f"{POINT_NAMES[pid]}专项练习",
                    "point_name": POINT_NAMES[pid],
                    "reason": DEFERRED_REASONS[pid],
                }
            )
        else:
            prereq_weak = [
                POINT_NAMES[p]
                for p in PREREQ.get(pid, [])
                if points.get(p, {}).get("status") in ("needs_hint", "untested")
            ]
            reason = (
                f"先修「{'、'.join(prereq_weak)}」未稳固，先补先修；距考试还有 {days_to_exam} 天，建议最晚第 {days_to_exam - 1} 天补上"
                if prereq_weak
                else f"超出今晚 {budget} 分钟预算"
            )
            deferred.append(
                {
                    "title": f"{POINT_NAMES[pid]}专项练习",
                    "point_name": POINT_NAMES[pid],
                    "reason": reason,
                }
            )

    for pid in mastered:
        exempted.append(
            {
                "point_name": POINT_NAMES[pid],
                "reason": points[pid].get("evidence", "已独立做对"),
            }
        )

    return fitted, deferred, exempted


def render_student(name, fitted, deferred, exempted, budget):
    lines = [f"## {name} · 今晚复习计划（预算 {budget} 分钟）", ""]
    lines.append("| # | 任务 | 用时 | 对应知识点 | 推荐依据 |")
    lines.append("|---|------|------|-----------|---------|")
    total = 0
    for i, t in enumerate(fitted, 1):
        total += t["minutes"]
        lines.append(
            f"| {i} | {t['title']} | {t['minutes']} 分钟 | {t['point_name']} | {t['basis']} |"
        )
    lines.append(f"| | **合计** | **{total} / {budget} 分钟** | | 预算内完成 |")
    lines.append("")
    if deferred:
        lines.append("**顺延项**")
        lines.append("")
        for d in deferred:
            lines.append(f"- **{d['title']}**（{d['point_name']}）—— 顺延原因：{d['reason']}")
        lines.append("")
    else:
        lines.append("**顺延项**：无，全部任务已在预算内安排。")
        lines.append("")
    if exempted:
        lines.append("**免修说明**")
        lines.append("")
        for e in exempted:
            lines.append(f"- {e['point_name']}：{e['reason']}")
        lines.append("")
    return "\n".join(lines)


def main():
    if len(sys.argv) < 2:
        print("用法: python generate_plan.py <diagnosis.json>", file=sys.stderr)
        sys.exit(1)
    with open(sys.argv[1], encoding="utf-8") as f:
        data = json.load(f)

    budget = data["budgetMinutes"]
    days = data.get("daysToExam", 3)
    out = [f"# 今晚复习计划（{data['exam']}，预算 {budget} 分钟）", ""]
    for student in data["students"]:
        fitted, deferred, exempted = plan_for_student(student, budget, days)
        out.append(render_student(student["name"], fitted, deferred, exempted, budget))
    print("\n".join(out))


if __name__ == "__main__":
    main()
