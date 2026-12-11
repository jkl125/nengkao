"""学习状态、考试设置上下文与 AI 题目校验。"""

import datetime

from .config import DAYS_TO_EXAM
from .models import (
    Course,
    Exam,
    ExamCourse,
    UserExam,
    NodeAttempt,
    GeneratedQuestion,
)
from .state import compute_nodes


def days_until(exam_date: str | None) -> int:
    if not exam_date:
        return DAYS_TO_EXAM
    try:
        target = datetime.date.fromisoformat(exam_date)
    except ValueError:
        return DAYS_TO_EXAM
    return max(1, (target - datetime.date.today()).days + 1)


def exam_visible_to_session(db, session, exam) -> bool:
    """公共考试所有人可见；个人考试仅本人/历史归属不明的原会话可见。"""
    visibility = (exam.visibility or "personal")
    if visibility == "public":
        return True
    if exam.owner_session_id == session.id:
        return True
    if exam.owner_session_id is None:
        # 0004 迁移前的用户考试没有 owner 字段；有 UserExam 的原会话仍可见，不公开。
        return (
            db.query(UserExam)
            .filter(UserExam.session_id == session.id, UserExam.exam_id == exam.id)
            .first()
            is not None
        )
    return False


def session_exam_context(db, session, course_id: str | None = None) -> dict:
    """返回当前访客的考试设置、每日预算与距考试天数；未设置时明确说明。"""
    exam = None
    user_exam = None
    courses = []
    hidden_exam = False
    if session.current_exam_id:
        exam = db.query(Exam).filter(Exam.id == session.current_exam_id).first()
        if exam and not exam_visible_to_session(db, session, exam):
            hidden_exam = True
            exam = None
    if exam:
        courses = (
            db.query(Course)
            .join(ExamCourse, ExamCourse.course_id == Course.id)
            .filter(ExamCourse.exam_id == exam.id)
            .order_by(Course.name.asc())
            .all()
        )
        user_exam = (
            db.query(UserExam)
            .filter(UserExam.session_id == session.id, UserExam.exam_id == exam.id)
            .first()
        )

    budget = user_exam.daily_minutes if user_exam else (session.budget or 15)
    days = days_until(user_exam.exam_date if user_exam else None)
    scope_titles = list(exam.scope_titles or []) if exam else []
    course_ids = [c.id for c in courses]
    in_exam = course_id is None or course_id in course_ids

    if hidden_exam:
        plan_note = "当前选择的考试属于其他用户或已不可见，已按未选择考试处理；请重新选择一个可见考试。"
    elif not exam:
        plan_note = "未选择考试，使用默认 15 分钟 / 3 天；可在课程/考试面板选择考试并填写日期与每日时间。"
    elif not user_exam or not user_exam.exam_date:
        plan_note = (
            f"已选择考试「{exam.name}」，但尚未填写考试日期/每日时间；"
            f"当前使用默认 {budget} 分钟 / {days} 天。"
        )
    else:
        exam_kind = "公共考试" if (exam.visibility or "personal") == "public" else "我的考试"
        plan_note = (
            f"已使用{exam_kind}「{exam.name}」：每日 {budget} 分钟，距考试 {days} 天。"
        )
        if scope_titles:
            plan_note += f" 考试范围：{'、'.join(scope_titles)}。"
        else:
            plan_note += " 考试范围：全部关联课程节点。"
        if not in_exam:
            plan_note += " 当前材料/课程不在该考试关联课程内，仅使用日期与每日时间设置。"

    exam_payload = None
    if exam:
        exam_payload = {
            "id": exam.id,
            "name": exam.name,
            "description": exam.description or "",
            "scope_titles": scope_titles,
            "courses": [{"id": c.id, "name": c.name} for c in courses],
            "visibility": exam.visibility or "personal",
            "is_public": (exam.visibility or "personal") == "public",
            "settings": (
                {
                    "exam_date": user_exam.exam_date,
                    "daily_minutes": user_exam.daily_minutes,
                }
                if user_exam
                else None
            ),
            "in_exam": in_exam,
            "days_left": days,
            "budget": budget,
        }

    return {
        "exam": exam_payload,
        "budget": budget,
        "days": days,
        "scope_titles": scope_titles,
        "course_ids": course_ids,
        "in_exam": in_exam,
        "applied": bool(exam and user_exam and user_exam.exam_date),
        "plan_note": plan_note,
    }


def _attempt_kind(attempt) -> str:
    """independent / hint / redo / unknown（历史记录未区分）。"""
    hint = getattr(attempt, "hint_used", None)
    seen = getattr(attempt, "explanation_seen", None)
    redo = getattr(attempt, "is_redo", None)
    if hint is None and seen is None and redo is None:
        return "unknown"
    if bool(hint):
        return "hint"
    if bool(redo) or bool(seen):
        return "redo"
    return "independent"


def _history_entry(attempt) -> dict:
    created = getattr(attempt, "created_at", None)
    return {
        "selectedIndex": int(attempt.selected_index),
        "correct": bool(attempt.correct),
        "kind": _attempt_kind(attempt),
        "at": int(created.timestamp() * 1000) if created else None,
    }


def _norm_stem(text: str) -> str:
    return "".join(str(text or "").split()).lower()


def derive_node_status(attempts: list, stem_map: dict | None = None) -> dict:
    """按不同题目的真实作答积累证据，兼容旧 NodeAttempt 数据。

    规则：
    - 不同题目“独立答对”≥3 道→较熟练；1–2 道→正在掌握；
    - 提示辅助、解析后原题重做不增加独立答对数量；
    - 最近一次答错→待加强；错误后必须在“此前未作答的新不同题目”上独立答对，才恢复；
    - 仅有辅助/重做/历史未区分正确时→待独立验证（unverified）；
    - 旧记录缺少提示/解析/重做标记时标为“历史记录未区分”，不伪造独立证据，也不删除历史。
    这只是可解释的学习依据汇总，不是精确能力测量。
    """
    if not attempts:
        return {
            "status": "untested",
            "evidence": "尚未作答该考点题目",
            "history": [],
            "statusRule": "无作答→未测",
            "last_practiced_at": None,
            "distinct_questions": 0,
            "distinct_correct": 0,
            "independent_questions": 0,
            "independent_correct": 0,
            "assisted_correct_questions": 0,
            "hint_attempts": 0,
            "hint_correct": 0,
            "redo_attempts": 0,
            "redo_correct": 0,
            "legacy_attempts": 0,
            "legacy_correct_questions": 0,
            "last_outcome": None,
        }
    stem_map = stem_map or {}
    attempts = sorted(attempts, key=lambda a: (getattr(a, "created_at", None) or datetime.datetime.min))
    latest = attempts[-1]
    last_practiced_at = (
        latest.created_at.date().isoformat() if getattr(latest, "created_at", None) else None
    )

    def key_of(attempt) -> str:
        stem = stem_map.get(getattr(attempt, "question_id", ""))
        norm = _norm_stem(stem)
        return norm or getattr(attempt, "question_id", "")

    groups: dict[str, list] = {}
    for a in attempts:
        groups.setdefault(key_of(a), []).append(a)

    distinct_questions = len(groups)
    independent_questions = 0
    independent_correct = 0
    assisted_correct_questions = 0
    hint_attempts = 0
    hint_correct = 0
    redo_attempts = 0
    redo_correct = 0
    legacy_attempts = 0
    legacy_correct_questions = 0
    for group in groups.values():
        kinds = [_attempt_kind(a) for a in group]
        has_independent = "independent" in kinds
        has_independent_correct = any(
            _attempt_kind(a) == "independent" and a.correct for a in group
        )
        if has_independent:
            independent_questions += 1
        if has_independent_correct:
            independent_correct += 1
        if not has_independent_correct and any(
            _attempt_kind(a) in ("hint", "redo") and a.correct for a in group
        ):
            assisted_correct_questions += 1
        for a in group:
            kind = _attempt_kind(a)
            if kind == "hint":
                hint_attempts += 1
                if a.correct:
                    hint_correct += 1
            elif kind == "redo":
                redo_attempts += 1
                if a.correct:
                    redo_correct += 1
            elif kind == "unknown":
                legacy_attempts += 1
        if any(_attempt_kind(a) == "unknown" and a.correct for a in group):
            legacy_correct_questions += 1

    last_wrong_at = max(
        (getattr(a, "created_at", None) for a in attempts if not a.correct and getattr(a, "created_at", None)),
        default=None,
    )
    prior_keys: set[str] = set()
    new_independent_after_wrong: set[str] = set()
    if last_wrong_at is not None:
        prior_keys = {
            key_of(a)
            for a in attempts
            if getattr(a, "created_at", None) and getattr(a, "created_at") < last_wrong_at
        }
        for a in attempts:
            created = getattr(a, "created_at", None)
            if not created or created <= last_wrong_at:
                continue
            if _attempt_kind(a) == "independent" and a.correct:
                key = key_of(a)
                if key not in prior_keys:
                    new_independent_after_wrong.add(key)

    streak = 0
    for a in reversed(attempts):
        if a.correct:
            streak += 1
        else:
            break
    recent = attempts[-5:]
    recent_correct = sum(1 for a in recent if a.correct)
    history = [_history_entry(a) for a in recent]
    last_outcome = "correct" if latest.correct else "wrong"
    parts = [
        f"独立答对 {independent_correct}/{distinct_questions} 道不同题目"
        f"（独立作答 {independent_questions} 道）"
    ]
    if hint_attempts:
        parts.append(f"提示辅助 {hint_attempts} 次（答对 {hint_correct} 次）")
    if redo_attempts:
        parts.append(f"原题重做 {redo_attempts} 次（答对 {redo_correct} 次）")
    if assisted_correct_questions:
        parts.append(f"辅助作答答对 {assisted_correct_questions} 道，未计入独立掌握")
    if legacy_attempts:
        parts.append(
            f"历史记录未区分 {legacy_attempts} 条（{legacy_correct_questions} 道曾答对，未计入独立掌握）"
        )
    evidence_base = "；".join(parts)
    common = {
        "history": history,
        "streak": streak,
        "recent_correct": recent_correct,
        "recent_total": len(recent),
        "last_practiced_at": last_practiced_at,
        "distinct_questions": distinct_questions,
        "distinct_correct": independent_correct,
        "independent_questions": independent_questions,
        "independent_correct": independent_correct,
        "assisted_correct_questions": assisted_correct_questions,
        "hint_attempts": hint_attempts,
        "hint_correct": hint_correct,
        "redo_attempts": redo_attempts,
        "redo_correct": redo_correct,
        "legacy_attempts": legacy_attempts,
        "legacy_correct_questions": legacy_correct_questions,
        "last_outcome": last_outcome,
        "recovered_after_error": bool(new_independent_after_wrong),
    }
    if not latest.correct:
        return {
            **common,
            "status": "needs_improvement",
            "evidence": f"最近一次答错；{evidence_base}；待加强",
            "errorPattern": "选择题作答错误",
            "statusRule": "最近一次答错→待加强；需在此前未作答的新不同题目上独立答对才恢复",
        }
    if last_wrong_at is not None and not new_independent_after_wrong:
        return {
            **common,
            "status": "needs_improvement",
            "evidence": (
                f"此前有答错尚未被新的独立证据覆盖；{evidence_base}；"
                "只答对旧题/辅助作答不会立即恢复较熟练"
            ),
            "errorPattern": "近期错误待独立验证",
            "statusRule": "错误后需在新的不同题目上独立答对才恢复；旧题重做/提示辅助不算",
        }
    if independent_correct >= 3:
        return {
            **common,
            "status": "proficient",
            "evidence": f"{evidence_base}；不同题目独立答对 3 道以上，较熟练",
            "statusRule": "不同题目独立答对≥3道→较熟练（提示/重做不计入独立）",
        }
    if independent_correct >= 1:
        return {
            **common,
            "status": "mastering",
            "evidence": f"{evidence_base}；再做对 {3 - independent_correct} 道不同题目（独立作答）可升为较熟练",
            "statusRule": "不同题目独立答对1–2道→正在掌握；≥3道→较熟练",
        }
    if assisted_correct_questions or legacy_correct_questions:
        return {
            **common,
            "status": "unverified",
            "evidence": f"{evidence_base}；仅有提示/重做或历史未区分正确，待独立验证",
            "statusRule": "辅助/重做/历史未区分正确→待独立验证；不计入独立掌握",
        }
    return {
        **common,
        "status": "untested",
        "evidence": f"{evidence_base}；尚未独立答对任何不同题目",
        "statusRule": "尚无不同题目独立答对→未测",
    }


def build_node_status_map(db, session, nodes: list, legacy_attempts: list) -> dict:
    """把新考点（NodeAttempt）与旧一次函数考点（Attempt）统一成节点状态。"""
    legacy_base = compute_nodes(legacy_attempts)
    material_ids = {n.material_id for n in nodes}
    node_ids = {n.id for n in nodes}
    attempts_by_node: dict[str, list] = {}
    counts_by_node: dict[str, int] = {}
    stem_map: dict[str, str] = {}
    if material_ids and node_ids:
        rows = (
            db.query(NodeAttempt)
            .filter(
                NodeAttempt.session_id == session.id,
                NodeAttempt.material_id.in_(list(material_ids)),
                NodeAttempt.node_id.in_(list(node_ids)),
            )
            .order_by(NodeAttempt.created_at.asc(), NodeAttempt.id.asc())
            .all()
        )
        for a in rows:
            attempts_by_node.setdefault(a.node_id, []).append(a)
        qrows = (
            db.query(
                GeneratedQuestion.id,
                GeneratedQuestion.node_id,
                GeneratedQuestion.stem,
            )
            .filter(
                GeneratedQuestion.session_id == session.id,
                GeneratedQuestion.node_id.in_(list(node_ids)),
            )
            .all()
        )
        for qid, node_id, stem in qrows:
            counts_by_node[node_id] = counts_by_node.get(node_id, 0) + 1
            stem_map[qid] = stem

    out = {}
    for n in nodes:
        if n.legacy_point_id:
            st = legacy_base.get(
                n.legacy_point_id,
                {"status": "untested", "evidence": "尚未作答相关题目"},
            )
            hist = [
                {
                    "step": a["step"],
                    "correct": bool(a["correct"]),
                    "at": int(a["created_at"].timestamp() * 1000) if a.get("created_at") else None,
                }
                for a in legacy_attempts
                if a["point_id"] == n.legacy_point_id
            ]
            legacy_created = [
                a.get("created_at")
                for a in legacy_attempts
                if a["point_id"] == n.legacy_point_id and a.get("created_at")
            ]
            last_legacy = max(legacy_created) if legacy_created else None
            out[n.id] = {
                "status": st["status"],
                "evidence": st.get("evidence", ""),
                "errorPattern": st.get("errorPattern"),
                "history": hist,
                "questions_count": 0,
                "last_practiced_at": last_legacy.date().isoformat() if last_legacy else None,
            }
        else:
            st = derive_node_status(attempts_by_node.get(n.id, []), stem_map)
            out[n.id] = {
                **st,
                "questions_count": counts_by_node.get(n.id, 0),
            }
    return out


def normalize_question(raw: dict) -> dict:
    if not isinstance(raw, dict):
        raise ValueError("模型返回的题目不是对象")
    stem = str(raw.get("stem") or "").strip()
    if not stem:
        raise ValueError("模型返回的题目缺少题干")
    options = raw.get("options")
    if not isinstance(options, list) or len(options) != 4:
        raise ValueError("模型返回的题目必须恰好包含 4 个选项")
    clean_options = [str(o).strip() for o in options]
    if any(not o for o in clean_options):
        raise ValueError("模型返回的题目存在空选项")
    if len(set(clean_options)) != 4:
        raise ValueError("模型返回的题目选项重复")
    try:
        correct_index = int(raw.get("correct_index"))
    except (TypeError, ValueError):
        raise ValueError("模型返回的题目缺少有效正确答案")
    if not 0 <= correct_index <= 3:
        raise ValueError("模型返回的题目正确答案下标越界")
    explanation = str(raw.get("explanation") or "").strip()
    if not explanation:
        raise ValueError("模型返回的题目缺少解析")
    return {
        "stem": stem,
        "options": clean_options,
        "correct_index": correct_index,
        "explanation": explanation,
    }

def _normalize_text(text: str) -> str:
    return "".join(str(text or "").split())


def _valid_citations(raw_citations, pages: list[str], page_numbers: list[int] | None = None) -> list[dict]:
    """只保留能在对应页逐字找到的引用（支持原 PDF 物理页码）。"""
    numbers = page_numbers or list(range(1, len(pages) + 1))
    index = {no: i for i, no in enumerate(numbers)}
    citations = []
    seen = set()
    for c in raw_citations or []:
        if not isinstance(c, dict):
            continue
        try:
            page_no = int(c.get("page_no"))
        except (TypeError, ValueError):
            continue
        quote = str(c.get("quote") or "").strip()
        if page_no not in index or not quote:
            continue
        if _normalize_text(quote) not in _normalize_text(pages[index[page_no]]):
            continue
        key = (page_no, _normalize_text(quote))
        if key in seen:
            continue
        seen.add(key)
        citations.append({"page_no": page_no, "quote": quote})
    return citations


def normalize_assistant(raw: dict, pages: list[str], page_numbers: list[int] | None = None) -> dict:
    """校验材料助手返回：只保留能在对应页逐字找到的引用。"""
    if not isinstance(raw, dict):
        raise ValueError("模型返回的助手回答不是对象")
    answer = str(raw.get("answer") or "").strip()
    if not answer:
        raise ValueError("模型返回的助手回答为空")
    supported = bool(raw.get("supported", False))
    citations = _valid_citations(raw.get("citations"), pages, page_numbers)
    if supported and not citations:
        return {
            "answer": "材料中没有找到能支持该回答的原文依据。可以换个更贴近材料的问题继续提问。",
            "supported": False,
            "citations": [],
        }
    if not supported:
        return {"answer": answer, "supported": False, "citations": []}
    return {"answer": answer, "supported": True, "citations": citations}


_HINT_FORBIDDEN = (
    "正确答案",
    "答案是",
    "正确选项",
    "应选",
    "答案：",
    "选A",
    "选B",
    "选C",
    "选D",
    "选 A",
    "选 B",
    "选 C",
    "选 D",
)
_SCORE_FORBIDDEN = ("得分", "评分", "能力分数", "掌握度分数", "能力值")


def normalize_hint(raw: dict, pages: list[str], level: int, page_numbers: list[int] | None = None) -> dict:
    """校验学习提示：逐字引用、材料不足明确说明、禁止泄露答案。"""
    if not isinstance(raw, dict):
        raise ValueError("模型返回的提示不是对象")
    hint = str(raw.get("hint") or raw.get("answer") or "").strip()
    if not hint:
        raise ValueError("模型返回的提示为空")
    if any(term in hint for term in _HINT_FORBIDDEN):
        raise ValueError("提示包含答案泄露，未保存，可重试。")
    supported = bool(raw.get("supported", True))
    citations = _valid_citations(raw.get("citations"), pages, page_numbers)
    if supported and not citations:
        supported = False
        hint = "材料中没有找到能逐字支持该提示的原文依据，暂不给出具体提示。可换一个考点或补充材料后重试。"
    if not supported:
        citations = []
    return {"hint": hint, "supported": supported, "citations": citations, "level": level}


def _clean_points(value, limit: int = 6) -> list[str]:
    points = []
    for item in value or []:
        text = str(item or "").strip()
        if text:
            points.append(text[:200])
    return points[:limit]


def normalize_explain(raw: dict, pages: list[str], page_numbers: list[int] | None = None) -> dict:
    """校验“我来讲一遍”反馈：引用逐字校验，无引文时不输出确定结论。"""
    if not isinstance(raw, dict):
        raise ValueError("模型返回的反馈不是对象")
    summary = str(raw.get("summary") or "").strip()
    correct = _clean_points(raw.get("correct_points"))
    missing = _clean_points(raw.get("missing_points"))
    correction = _clean_points(raw.get("correction_points"))
    out_of_scope = _clean_points(raw.get("out_of_scope"))
    supported = bool(raw.get("supported", False))
    citations = _valid_citations(raw.get("citations"), pages, page_numbers)
    joined = " ".join([summary, *correct, *missing, *correction])
    if any(term in joined for term in _SCORE_FORBIDDEN):
        raise ValueError("反馈不应包含分数或能力测量，未保存，可重试。")
    if supported and not citations:
        supported = False
        correct = []
        missing = []
        correction = []
        summary = "材料中没有找到能逐字支持该反馈的原文依据，暂不据此判断你的表述。可换用更贴近材料的说法后重试。"
    if not supported:
        citations = []
        if not out_of_scope:
            out_of_scope = ["材料中没有找到能支持该判断的原文依据，无法据此判断。"]
    if not any([summary, correct, missing, correction, out_of_scope]):
        raise ValueError("模型返回的反馈为空")
    return {
        "summary": summary,
        "correct_points": correct,
        "missing_points": missing,
        "correction_points": correction,
        "out_of_scope": out_of_scope,
        "citations": citations,
        "supported": supported,
    }