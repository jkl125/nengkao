"""以考试为单位的统一今日复习计划。

同一考试关联多门课程时，所有课程共享同一份每日预算；本模块只生成一次计划，
课程面板与材料面板从中取子集，避免各入口分别用满预算。
"""
import datetime

from .learning import build_node_status_map, exam_visible_to_session
from .mapgen import _parse_day, build_scope_plan
from .models import (
    Attempt,
    Course,
    ExamCourse,
    ExamMaterial,
    MapEdge,
    MapNode,
    Material,
    UserExam,
)


def _legacy_attempts(db, session_id: str) -> list:
    rows = (
        db.query(Attempt)
        .filter(Attempt.session_id == session_id)
        .order_by(Attempt.created_at.asc(), Attempt.id.asc())
        .all()
    )
    return [
        {
            "step": r.step,
            "point_id": r.point_id,
            "raw_answer": r.raw_answer,
            "used_hint": r.used_hint,
            "correct": r.correct,
            "judgement": r.judgement or {},
            "created_at": r.created_at,
        }
        for r in rows
    ]


def exam_budget_days(db, session, exam, today=None):
    ue = (
        db.query(UserExam)
        .filter(UserExam.session_id == session.id, UserExam.exam_id == exam.id)
        .first()
    )
    budget = ue.daily_minutes if ue else (session.budget or 15)
    today_date = _parse_day(today)
    if ue and ue.exam_date:
        try:
            target = datetime.date.fromisoformat(ue.exam_date)
            days = max(1, (target - today_date).days + 1)
        except ValueError:
            days = 3
    else:
        days = 3
    return budget, days, today_date, ue


def build_exam_plan(db, session, exam, today=None) -> dict | None:
    """返回该考试的全局计划（含按课程分组）；考试不可见时返回 None。"""
    if not exam_visible_to_session(db, session, exam):
        return None
    budget, days, today_date, ue = exam_budget_days(db, session, exam, today)

    courses = (
        db.query(Course)
        .join(ExamCourse, ExamCourse.course_id == Course.id)
        .filter(ExamCourse.exam_id == exam.id)
        .order_by(Course.name.asc())
        .all()
    )
    course_by_id = {c.id: c for c in courses}
    shared_materials = (
        db.query(Material)
        .filter(Material.course_id.in_(list(course_by_id)), Material.share_status == "confirmed")
        .order_by(Material.created_at.asc(), Material.id.asc())
        .all()
    ) if course_by_id else []
    personal_materials = (
        db.query(Material)
        .join(ExamMaterial, ExamMaterial.material_id == Material.id)
        .filter(ExamMaterial.exam_id == exam.id, Material.session_id == session.id)
        .order_by(Material.created_at.asc(), Material.id.asc())
        .all()
    )
    materials = []
    seen_materials = set()
    for m in list(shared_materials) + list(personal_materials):
        if m.id in seen_materials:
            continue
        seen_materials.add(m.id)
        materials.append(m)
    material_by_id = {m.id: m for m in materials}
    material_ids = [m.id for m in materials]
    nodes = (
        db.query(MapNode)
        .filter(MapNode.material_id.in_(material_ids))
        .order_by(MapNode.page_no.asc(), MapNode.title.asc(), MapNode.id.asc())
        .all()
    ) if material_ids else []
    deduped = []
    seen_nodes = set()
    for n in nodes:
        if n.id in seen_nodes:
            continue
        seen_nodes.add(n.id)
        deduped.append(n)
    nodes = deduped

    status_map = build_node_status_map(db, session, nodes, _legacy_attempts(db, session.id))
    scope = set(exam.scope_titles or [])
    node_rows = []
    for n in nodes:
        if scope and n.title not in scope:
            continue
        mat = material_by_id.get(n.material_id)
        course = course_by_id.get(mat.course_id) if mat and mat.course_id else None
        is_personal = bool(mat) and course is None and mat.session_id == session.id
        st = status_map.get(n.id, {
            "status": "untested",
            "evidence": "尚未作答该考点题目",
            "history": [],
        })
        node_rows.append({
            "id": n.id,
            "title": n.title,
            "status": st["status"],
            "ability_goal": n.ability_goal,
            "material_id": n.material_id,
            "material_filename": mat.filename if mat else "",
            "course_id": course.id if course else None,
            "course_name": course.name if course else ("个人材料" if is_personal else None),
            "legacy_point_id": n.legacy_point_id,
            "last_practiced_at": st.get("last_practiced_at"),
            "distinct_questions": st.get("distinct_questions"),
            "distinct_correct": st.get("distinct_correct"),
            "independent_questions": st.get("independent_questions"),
            "independent_correct": st.get("independent_correct"),
            "assisted_correct_questions": st.get("assisted_correct_questions"),
            "hint_attempts": st.get("hint_attempts"),
            "legacy_attempts": st.get("legacy_attempts"),
            "legacy_correct_questions": st.get("legacy_correct_questions"),
            "redo_attempts": st.get("redo_attempts"),
            "redo_correct": st.get("redo_correct"),
            "last_outcome": st.get("last_outcome"),
        })

    node_ids = {n["id"] for n in node_rows}
    edges = (
        db.query(MapEdge)
        .filter(MapEdge.material_id.in_(material_ids), MapEdge.confirmed.is_(True))
        .all()
    ) if material_ids else []
    plan_edges = [
        {"from": e.from_node_id, "to": e.to_node_id}
        for e in edges
        if e.from_node_id in node_ids and e.to_node_id in node_ids
    ]

    plan = build_scope_plan(node_rows, plan_edges, budget, days, today_date.isoformat())
    plan["scope"] = "exam"
    plan["exam_id"] = exam.id
    plan["exam_name"] = exam.name
    plan["today"] = today_date.isoformat()
    plan["course_ids"] = [c.id for c in courses]
    plan["course_names"] = {c.id: c.name for c in courses}
    group_defs = [(c.id, c.name) for c in courses]
    personal_count = sum(1 for m in materials if m.session_id == session.id and m.course_id not in course_by_id)
    if personal_count:
        group_defs.append((None, "个人材料"))
    plan["personal_material_count"] = personal_count
    plan["groups"] = _group_plan(plan, group_defs)
    plan["note"] = _plan_note(exam, budget, days, ue, courses, personal_count)
    return plan


def _group_plan(plan: dict, group_defs: list) -> list[dict]:
    groups = []
    for gid, gname in group_defs:
        fitted = [t for t in plan["fitted"] if t.get("courseId") == gid]
        deferred = [t for t in plan["deferred"] if t.get("courseId") == gid]
        scheduled = [t for t in plan["review_scheduled"] if t.get("courseId") == gid]
        groups.append({
            "course_id": gid,
            "course_name": gname,
            "fitted": fitted,
            "deferred": deferred,
            "review_scheduled": scheduled,
            "total": sum(t["minutes"] for t in fitted),
            "fitted_count": len(fitted),
            "deferred_count": len(deferred),
            "scheduled_count": len(scheduled),
            "scope_task_count": len(fitted) + len(deferred) + len(scheduled),
        })
    return groups


def _plan_note(exam, budget, days, ue, courses: list, personal_count: int = 0) -> str:
    kind = "公共考试" if (exam.visibility or "personal") == "public" else "我的考试"
    names = "、".join(c.name for c in courses) or "暂无关联课程"
    base = (
        f"{kind}「{exam.name}」统一计划：{names}共享每日 {budget} 分钟，距考试 {days} 天。"
    )
    if personal_count:
        base += f" 已纳入 {personal_count} 份本人材料（无需公开共享）。"
    if not ue or not ue.exam_date:
        base += " 尚未填写考试日期，暂按默认 3 天计算。"
    if exam.scope_titles:
        base += f" 考试范围：{'、'.join(exam.scope_titles)}。"
    else:
        base += " 考试范围：全部关联课程节点与已纳入的本人材料。"
    return base


def build_exam_map(db, session, exam) -> dict | None:
    """考试地图：课程已确认共享材料 + 当前用户纳入 exam_materials 的个人材料。"""
    if not exam_visible_to_session(db, session, exam):
        return None
    courses = (
        db.query(Course)
        .join(ExamCourse, ExamCourse.course_id == Course.id)
        .filter(ExamCourse.exam_id == exam.id)
        .order_by(Course.name.asc())
        .all()
    )
    course_by_id = {c.id: c for c in courses}
    shared = (
        db.query(Material)
        .filter(Material.course_id.in_(list(course_by_id)), Material.share_status == "confirmed")
        .order_by(Material.created_at.asc(), Material.id.asc())
        .all()
    ) if course_by_id else []
    personal = (
        db.query(Material)
        .join(ExamMaterial, ExamMaterial.material_id == Material.id)
        .filter(ExamMaterial.exam_id == exam.id, Material.session_id == session.id)
        .order_by(Material.created_at.asc(), Material.id.asc())
        .all()
    )
    materials = []
    seen_materials = set()
    for m in list(shared) + list(personal):
        if m.id in seen_materials:
            continue
        seen_materials.add(m.id)
        materials.append(m)
    material_by_id = {m.id: m for m in materials}
    material_ids = [m.id for m in materials]
    rows = (
        db.query(MapNode)
        .filter(MapNode.material_id.in_(material_ids))
        .order_by(MapNode.page_no.asc(), MapNode.title.asc(), MapNode.id.asc())
        .all()
    ) if material_ids else []
    nodes = []
    seen_nodes = set()
    for n in rows:
        if n.id in seen_nodes:
            continue
        seen_nodes.add(n.id)
        nodes.append(n)
    status_map = build_node_status_map(db, session, nodes, _legacy_attempts(db, session.id))
    scope = set(exam.scope_titles or [])
    nodes_out = []
    for n in nodes:
        mat = material_by_id.get(n.material_id)
        course = course_by_id.get(mat.course_id) if mat and mat.course_id in course_by_id else None
        is_personal = bool(mat) and mat.session_id == session.id and course is None
        st = status_map.get(n.id, {"status": "untested", "evidence": "尚未作答该考点题目"})
        nodes_out.append({
            "id": n.id,
            "title": n.title,
            "status": st.get("status", "untested"),
            "page_no": n.page_no,
            "evidence_quote": n.evidence_quote,
            "ability_goal": n.ability_goal,
            "material_id": n.material_id,
            "material_filename": mat.filename if mat else "",
            "course_id": course.id if course else None,
            "course_name": course.name if course else ("个人材料" if is_personal else None),
            "legacy_point_id": n.legacy_point_id,
            "in_scope": (not scope or n.title in scope),
            "last_practiced_at": st.get("last_practiced_at"),
            "evidence": st.get("evidence", ""),
        })
    node_title = {n["id"]: n["title"] for n in nodes_out}
    edges = (
        db.query(MapEdge)
        .filter(MapEdge.material_id.in_(material_ids))
        .all()
    ) if material_ids else []
    edges_out = [
        {
            "id": e.id,
            "from_node_id": e.from_node_id,
            "to_node_id": e.to_node_id,
            "fromTitle": node_title.get(e.from_node_id, ""),
            "toTitle": node_title.get(e.to_node_id, ""),
            "confirmed": bool(e.confirmed),
            "suggested": not bool(e.confirmed),
        }
        for e in edges
        if e.from_node_id in node_title and e.to_node_id in node_title
    ]
    return {
        "exam": {"id": exam.id, "name": exam.name, "scope_titles": list(exam.scope_titles or [])},
        "courses": [{"id": c.id, "name": c.name} for c in courses],
        "materials": [
            {
                "id": m.id,
                "filename": m.filename,
                "page_count": m.page_count,
                "course_id": m.course_id if m.course_id in course_by_id else None,
                "is_personal": m.session_id == session.id and m.course_id not in course_by_id,
            }
            for m in materials
        ],
        "nodes": nodes_out,
        "edges": edges_out,
    }


def filter_plan_for_course(plan: dict, course_id: str) -> dict:
    group = next((g for g in plan["groups"] if g["course_id"] == course_id), None)
    if not group:
        return _subset(plan, "exam_course", [], [], [])
    out = _subset(plan, "exam_course", group["fitted"], group["deferred"], group["review_scheduled"])
    out["budget"] = plan["budget"]
    out["exam_total"] = plan["total"]
    out["exam_budget"] = plan["budget"]
    return out


def filter_plan_for_material(plan: dict, material_id: str) -> dict:
    fitted = [t for t in plan["fitted"] if t.get("materialId") == material_id]
    deferred = [t for t in plan["deferred"] if t.get("materialId") == material_id]
    scheduled = [t for t in plan["review_scheduled"] if t.get("materialId") == material_id]
    out = _subset(plan, "exam_material", fitted, deferred, scheduled)
    out["budget"] = plan["budget"]
    out["exam_total"] = plan["total"]
    out["exam_budget"] = plan["budget"]
    return out


def _subset(plan: dict, scope: str, fitted: list, deferred: list, scheduled: list) -> dict:
    return {
        **{k: plan.get(k) for k in ("days", "today", "capacityNote", "statusRule", "urgency")},
        "fitted": fitted,
        "deferred": deferred,
        "review_scheduled": scheduled,
        "exempted": [],
        "total": sum(t["minutes"] for t in fitted),
        "fitted_count": len(fitted),
        "deferred_count": len(deferred),
        "scheduled_count": len(scheduled),
        "scope_task_count": len(fitted) + len(deferred) + len(scheduled),
        "scope": scope,
        "groups": plan.get("groups", []),
    }