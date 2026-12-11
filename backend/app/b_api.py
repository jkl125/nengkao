"""Prompt B APIs: learning records/end summary, notes/favorites, companion."""
import datetime
import threading

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .db import get_db
from .learning import exam_visible_to_session
from .models import (
    CompanionEvent,
    CompanionProfile,
    DemoSession,
    Exam,
    ExamCourse,
    ExamMaterial,
    GeneratedQuestion,
    LearningNote,
    MapNode,
    Material,
    NodeAttempt,
    StudyWindow,
)
from .schemas import CompanionEventIn, CompanionFeedIn, CompanionIn, NoteIn, NoteUpdateIn

router = APIRouter()
B_TZ_OFFSET = datetime.timedelta(hours=8)
ALLOWED_EVENT_TYPES = {"first_note", "first_answer", "learning_event", "rest", "comeback"}
FEED_EVENT = "feed"
FEED_HISTORY_LIMIT = 20
PLACEMENTS = ("global", "ocean", "hidden")
MOTIONS = ("standard", "reduce", "off")
_window_lock = threading.Lock()


def _sess(request: Request, db: Session) -> DemoSession:
    # 复用主应用身份解析：支持访客 DemoSession 与 AccountLogin（含过期/撤销规则）
    from .main import _auth_context

    sess = _auth_context(request, db)["session"]
    if not sess:
        raise HTTPException(status_code=401, detail="no valid session")
    return sess


def _viewable(db: Session, sess: DemoSession, mid: str) -> Material:
    m = db.query(Material).filter(Material.id == mid).first()
    if not m or (m.session_id != sess.id and m.share_status != "confirmed"):
        raise HTTPException(status_code=404, detail="material not found")
    return m


def _norm(text: str) -> str:
    return "".join(str(text or "").split()).lower()


def _stem_map(db: Session, qids: set[str]) -> dict[str, str]:
    if not qids:
        return {}
    rows = db.query(GeneratedQuestion.id, GeneratedQuestion.stem).filter(GeneratedQuestion.id.in_(qids)).all()
    return {qid: (_norm(stem) or qid) for qid, stem in rows}


def _kind(a: NodeAttempt) -> str:
    flags = (a.hint_used, a.explanation_seen, a.is_redo)
    if all(f is None for f in flags):
        return "legacy"
    if a.hint_used:
        return "hint"
    if a.is_redo or a.explanation_seen:
        return "redo"
    return "independent"


def _question_key(a: NodeAttempt, stems: dict[str, str]) -> str:
    # Same generic stem in different knowledge points is not the same question.
    return str(a.node_id) + "|" + stems.get(a.question_id, a.question_id)


def _resolved_keys(db: Session, session_id: str, start_utc: datetime.datetime, end_utc: datetime.datetime) -> set[str]:
    rows = (
        db.query(NodeAttempt)
        .filter(NodeAttempt.session_id == session_id, NodeAttempt.created_at < end_utc)
        .order_by(NodeAttempt.created_at.asc(), NodeAttempt.id.asc())
        .all()
    )
    stems = _stem_map(db, {a.question_id for a in rows})
    latest: dict[str, NodeAttempt] = {}
    corrected_at: dict[str, datetime.datetime] = {}
    for a in rows:
        key = _question_key(a, stems)
        previous = latest.get(key)
        if a.correct and previous is not None and not previous.correct:
            corrected_at[key] = a.created_at
        latest[key] = a
    # A later correct redo is not another correction. If wrong again, the item is unresolved.
    return {
        key for key, last in latest.items()
        if last.correct and key in corrected_at and start_utc <= corrected_at[key] < end_utc
    }


def _stats(db: Session, session_id: str, start_utc: datetime.datetime, end_utc: datetime.datetime) -> dict:
    rows = (
        db.query(NodeAttempt)
        .filter(NodeAttempt.session_id == session_id, NodeAttempt.created_at >= start_utc, NodeAttempt.created_at < end_utc)
        .order_by(NodeAttempt.created_at.asc(), NodeAttempt.id.asc())
        .all()
    )
    stems = _stem_map(db, {a.question_id for a in rows})
    qkeys, indep_q, indep_correct = set(), set(), set()
    hint_attempts = hint_correct = redo_attempts = redo_correct = 0
    legacy_attempts = legacy_correct = wrong = independent_attempts = 0
    node_ids = set()
    for a in rows:
        key = _question_key(a, stems)
        qkeys.add(key)
        node_ids.add(a.node_id)
        if not a.correct:
            wrong += 1
        k = _kind(a)
        if k == "independent":
            independent_attempts += 1
            indep_q.add(key)
            if a.correct:
                indep_correct.add(key)
        elif k == "hint":
            hint_attempts += 1
            hint_correct += 1 if a.correct else 0
        elif k == "redo":
            redo_attempts += 1
            redo_correct += 1 if a.correct else 0
        else:
            legacy_attempts += 1
            legacy_correct += 1 if a.correct else 0
    nodes = []
    if node_ids:
        nrows = db.query(MapNode).filter(MapNode.id.in_(node_ids)).all()
        nmap = {n.id: n for n in nrows}
        mids = {n.material_id for n in nrows}
        mmap = {m.id: m for m in db.query(Material).filter(Material.id.in_(mids)).all()} if mids else {}
        for nid in sorted(node_ids, key=lambda x: (nmap[x].page_no if x in nmap else 0, nmap[x].title if x in nmap else "")):
            n = nmap.get(nid)
            if not n:
                continue
            m = mmap.get(n.material_id)
            nodes.append({
                "node_id": n.id, "node_title": n.title, "material_id": n.material_id,
                "material_filename": m.filename if m else "", "page_no": n.page_no,
            })
    return {
        "attempts": len(rows),
        "questions": len(qkeys),
        "independent_attempts": independent_attempts,
        "independent_questions": len(indep_q),
        "independent_correct": len(indep_correct),
        "hint_attempts": hint_attempts,
        "hint_correct": hint_correct,
        "redo_attempts": redo_attempts,
        "redo_correct": redo_correct,
        "legacy_attempts": legacy_attempts,
        "legacy_correct": legacy_correct,
        "wrong": wrong,
        "resolved": len(_resolved_keys(db, session_id, start_utc, end_utc)),
        "nodes": nodes,
    }


def _day_start(now_utc: datetime.datetime) -> datetime.datetime:
    local = now_utc + B_TZ_OFFSET
    start_local = datetime.datetime(local.year, local.month, local.day)
    return start_local - B_TZ_OFFSET


def _iso_utc(value: datetime.datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is not None:
        value = value.astimezone(datetime.timezone.utc).replace(tzinfo=None)
    return value.isoformat() + "Z"


def _latest_window(db: Session, session_id: str) -> StudyWindow | None:
    return (
        db.query(StudyWindow)
        .filter(StudyWindow.session_id == session_id)
        .order_by(StudyWindow.started_at.desc(), StudyWindow.id.desc())
        .first()
    )


@router.get("/api/learning/records")
def learning_records(request: Request, days: int = 7, db: Session = Depends(get_db)):
    sess = _sess(request, db)
    days = max(1, min(31, int(days or 7)))
    now = datetime.datetime.utcnow()
    today_start = _day_start(now)
    range_start = today_start - datetime.timedelta(days=days - 1)
    today = _stats(db, sess.id, today_start, now)
    series = []
    for i in range(days - 1, -1, -1):
        start = today_start - datetime.timedelta(days=i)
        series.append({"date": (start + B_TZ_OFFSET).date().isoformat(),
                       **_stats(db, sess.id, start, min(start + datetime.timedelta(days=1), now))})
    w = _latest_window(db, sess.id)
    return {
        "timezone": "Asia/Shanghai (UTC+8)", "today": today, "days": series,
        "today_date": (today_start + B_TZ_OFFSET).date().isoformat(),
        "range_start": (range_start + B_TZ_OFFSET).date().isoformat(),
        "range_end": (today_start + B_TZ_OFFSET).date().isoformat(),
        "as_of": _iso_utc(now),
        "period": _stats(db, sess.id, range_start, now),
        "summary_state": "ended" if w and w.ended_at else ("open" if w else "none"),
        "latest_summary": _summary_payload(db, sess, w, w.started_at, w.ended_at, as_of=now) if w else None,
        "note": "全部学习记录按北京时间和作答时间统计；同考点内规范化题干去重，不能把每日去重题数相加当作整段题量。独立/提示/重做/历史未区分为互斥作答分类；订正可含辅助，不代表独立掌握。预计分钟为计划估算，不是实际学习时长。",
    }


def _current_summary_plan(db: Session, sess: DemoSession) -> tuple[list, int]:
    next_tasks, planned = [], 0
    exam = db.query(Exam).filter(Exam.id == sess.current_exam_id).first() if sess.current_exam_id else None
    if exam:
        from .planning import build_exam_plan

        plan = build_exam_plan(db, sess, exam)
        if plan:
            planned = plan.get("total", 0)
            for task in plan.get("fitted", [])[:3]:
                next_tasks.append({
                    "pointName": task.get("pointName") or task.get("title"),
                    "minutes": task.get("minutes"), "reason": task.get("reason") or task.get("basis"),
                    "nodeId": task.get("nodeId"), "materialId": task.get("materialId"),
                })
    return next_tasks, planned


def _summary_payload(db: Session, sess: DemoSession, w: StudyWindow | None,
                     start_utc: datetime.datetime, end_utc: datetime.datetime | None,
                     *, creating_snapshot: bool = False,
                     as_of: datetime.datetime | None = None) -> dict:
    end = end_utc or as_of or datetime.datetime.utcnow()
    closed = w is not None and w.ended_at is not None
    saved = w.meta if w and isinstance(w.meta, dict) else {}
    has_snapshot = (
        closed
        and isinstance(saved.get("period"), dict)
        and isinstance(saved.get("next_tasks"), list)
        and isinstance(saved.get("planned_minutes"), (int, float))
    )
    if has_snapshot and not creating_snapshot:
        period = saved["period"]
        next_tasks = saved["next_tasks"]
        planned = saved["planned_minutes"]
    else:
        period = _stats(db, sess.id, start_utc, end)
        if closed and not creating_snapshot:
            # Old closed windows cannot reconstruct the plan that existed when they ended.
            next_tasks, planned = [], 0
        else:
            next_tasks, planned = _current_summary_plan(db, sess)
    note = "本次小结仅统计本次学习窗口内的真实作答；计划分钟为预计值，不是实际学习时长。"
    if closed:
        note += (
            " 已结束小结按结束时快照展示，后续练习和计划变更不会改写。"
            if has_snapshot or creating_snapshot
            else " 这条历史记录没有保存当时的计划快照，不能还原计划分钟与下一步建议；显示0不代表当时没有计划。"
        )
    return {
        "window_id": w.id if w else None,
        "started_at": _iso_utc(w.started_at) if w and w.started_at else None,
        "ended_at": _iso_utc(w.ended_at) if w and w.ended_at else None,
        "summary_state": "ended" if closed else "open",
        "snapshot_available": bool(has_snapshot or (closed and creating_snapshot)),
        "period": period,
        "today": period,  # Compatibility alias; this is the study window, not a calendar day.
        "planned_minutes": planned,
        "next_tasks": next_tasks,
        "note": note,
    }


@router.post("/api/learning/session/start")
def start_session(request: Request, db: Session = Depends(get_db)):
    sess = _sess(request, db)
    with _window_lock:
        return _start_session_impl(db, sess)


def _start_session_impl(db: Session, sess: DemoSession) -> dict:
    now = datetime.datetime.utcnow()
    open_w = (
        db.query(StudyWindow)
        .filter(StudyWindow.session_id == sess.id, StudyWindow.ended_at.is_(None))
        .order_by(StudyWindow.started_at.desc())
        .first()
    )
    if open_w:
        if now - open_w.started_at > datetime.timedelta(hours=12):
            open_w.ended_at = now
            payload = _summary_payload(db, sess, open_w, open_w.started_at, now, creating_snapshot=True)
            open_w.meta = {k: payload[k] for k in ("period", "planned_minutes", "next_tasks")}
            db.commit()
        else:
            return {"window": {"id": open_w.id, "started_at": open_w.started_at.isoformat()}, "created": False}
    w = StudyWindow(session_id=sess.id, started_at=now)
    db.add(w)
    db.commit()
    db.refresh(w)
    return {"window": {"id": w.id, "started_at": w.started_at.isoformat()}, "created": True}


@router.post("/api/learning/session/end")
def end_session(request: Request, db: Session = Depends(get_db)):
    sess = _sess(request, db)
    with _window_lock:
        return _end_session_impl(db, sess)


def _end_session_impl(db: Session, sess: DemoSession) -> dict:
    open_w = (
        db.query(StudyWindow)
        .filter(StudyWindow.session_id == sess.id, StudyWindow.ended_at.is_(None))
        .order_by(StudyWindow.started_at.desc())
        .first()
    )
    if not open_w:
        last = (
            db.query(StudyWindow)
            .filter(StudyWindow.session_id == sess.id, StudyWindow.ended_at.is_not(None))
            .order_by(StudyWindow.ended_at.desc())
            .first()
        )
        if last:
            return {"already_ended": True, **_summary_payload(db, sess, last, last.started_at, last.ended_at)}
        raise HTTPException(status_code=409, detail="当前没有进行中的学习，本次没有可结束的记录。")
    now = datetime.datetime.utcnow()
    open_w.ended_at = now
    payload = _summary_payload(db, sess, open_w, open_w.started_at, now, creating_snapshot=True)
    open_w.meta = {k: payload[k] for k in ("period", "planned_minutes", "next_tasks")}
    db.commit()
    return {"already_ended": False, **payload}


@router.get("/api/learning/end-summary")
def end_summary(request: Request, since: str | None = None, db: Session = Depends(get_db)):
    sess = _sess(request, db)
    w = _latest_window(db, sess.id)
    if w:
        return _summary_payload(db, sess, w, w.started_at, w.ended_at)
    if since:
        try:
            start = datetime.datetime.fromisoformat(since.replace("Z", "+00:00")).astimezone(datetime.timezone.utc).replace(tzinfo=None)
        except ValueError:
            raise HTTPException(status_code=422, detail="since 时间格式无效")
        return _summary_payload(db, sess, None, start, None)
    raise HTTPException(status_code=409, detail="还没有学习窗口；请先在知识点页开始学习。")


def _shared_pages(m: Material) -> list[int]:
    try:
        return sorted({int(x) for x in (m.shared_pages or [])})
    except Exception:
        return []


def _note_permission(db: Session, sess: DemoSession, m: Material, page_no: int) -> bool:
    if m.session_id == sess.id:
        return 1 <= page_no <= max(1, m.page_count)
    if m.share_status != "confirmed":
        return False
    pages = _shared_pages(m)
    return bool(pages) and page_no in pages


def _note_payload(db: Session, sess: DemoSession, n: LearningNote) -> dict:
    m = db.query(Material).filter(Material.id == n.material_id).first()
    node = db.query(MapNode).filter(MapNode.id == n.node_id).first()
    available = bool(m) and _note_permission(db, sess, m, n.page_no)
    return {
        "id": n.id, "material_id": n.material_id, "node_id": n.node_id,
        "material_filename": (m.filename if m and available else ""),
        "node_title": (node.title if node and available else ""),
        "page_no": n.page_no if available else 0,
        "quote": n.quote if available else "",
        "body": n.body,
        "kind": n.kind, "ref_type": n.ref_type,
        "source_available": available,
        "source_warning": "" if available else "来源已撤回或页码不再共享，暂时无法打开原页或查看引用",
        "created_at": n.created_at.isoformat() if n.created_at else None,
        "updated_at": n.updated_at.isoformat() if n.updated_at else None,
    }


@router.get("/api/notes")
def list_notes(request: Request, q: str = "", kind: str = "", db: Session = Depends(get_db)):
    sess = _sess(request, db)
    query = db.query(LearningNote).filter(LearningNote.session_id == sess.id)
    if kind in ("note", "favorite"):
        query = query.filter(LearningNote.kind == kind)
    rows = query.order_by(LearningNote.updated_at.desc()).limit(200).all()
    payloads = [_note_payload(db, sess, n) for n in rows]
    needle = q.strip().lower()
    if needle:
        def hit(p: dict) -> bool:
            fields = [p["body"]]
            if p["source_available"]:
                fields += [p["quote"], p["node_title"], p["material_filename"]]
            return any(needle in str(x or "").lower() for x in fields)
        payloads = [p for p in payloads if hit(p)]
    return {"notes": payloads, "count": len(payloads)}


@router.get("/api/notes/context")
def notes_context(request: Request, materialId: str, nodeId: str, db: Session = Depends(get_db)):
    sess = _sess(request, db)
    rows = (
        db.query(LearningNote)
        .filter(LearningNote.session_id == sess.id, LearningNote.material_id == materialId, LearningNote.node_id == nodeId)
        .order_by(LearningNote.updated_at.desc())
        .all()
    )
    return {"notes": [_note_payload(db, sess, n) for n in rows]}


@router.post("/api/notes")
def create_note(body: NoteIn, request: Request, db: Session = Depends(get_db)):
    sess = _sess(request, db)
    m = _viewable(db, sess, body.material_id)
    node = db.query(MapNode).filter(MapNode.id == body.node_id, MapNode.material_id == m.id).first()
    if not node:
        raise HTTPException(status_code=404, detail="知识点不存在或不属于该材料")
    kind = body.kind if body.kind in ("note", "favorite") else "note"
    if kind == "note" and not body.body.strip():
        raise HTTPException(status_code=422, detail="笔记内容不能为空")
    if not _note_permission(db, sess, m, int(body.page_no or 1)):
        if m.session_id != sess.id and m.share_status == "confirmed" and not _shared_pages(m):
            raise HTTPException(status_code=409, detail="共享范围尚未确认，不能在此页记笔记或收藏")
        raise HTTPException(status_code=403, detail="该页码不在可访问的共享范围内")
    if kind == "favorite":
        existing = (
            db.query(LearningNote)
            .filter(
                LearningNote.session_id == sess.id, LearningNote.kind == "favorite",
                LearningNote.material_id == m.id, LearningNote.node_id == node.id,
                LearningNote.page_no == body.page_no, LearningNote.quote == body.quote,
                LearningNote.ref_type == (body.ref_type or "node"),
                LearningNote.body == body.body.strip(),
            )
            .first()
        )
        if existing:
            return {"created": False, "note": _note_payload(db, sess, existing)}
    note = LearningNote(
        session_id=sess.id, material_id=m.id, node_id=node.id, page_no=int(body.page_no or 1),
        quote=body.quote.strip(), body=body.body.strip(), kind=kind, ref_type=body.ref_type or "node",
    )
    db.add(note)
    db.commit()
    db.refresh(note)
    return {"created": True, "note": _note_payload(db, sess, note)}


@router.patch("/api/notes/{note_id}")
@router.put("/api/notes/{note_id}")
def update_note(note_id: str, body: NoteUpdateIn, request: Request, db: Session = Depends(get_db)):
    sess = _sess(request, db)
    note = db.query(LearningNote).filter(LearningNote.id == note_id, LearningNote.session_id == sess.id).first()
    if not note:
        raise HTTPException(status_code=404, detail="note not found")
    m = db.query(Material).filter(Material.id == note.material_id).first()
    page = int(body.page_no) if body.page_no is not None else note.page_no
    if not m or not _note_permission(db, sess, m, page):
        raise HTTPException(status_code=403, detail="来源已撤回或页码不可访问，暂不能修改这条笔记")
    if body.body is not None:
        note.body = body.body.strip()
    if body.quote is not None:
        note.quote = body.quote.strip()
    if body.page_no is not None:
        note.page_no = page
    note.updated_at = datetime.datetime.utcnow()
    db.commit()
    db.refresh(note)
    return {"note": _note_payload(db, sess, note)}


@router.delete("/api/notes/{note_id}")
def delete_note(note_id: str, request: Request, db: Session = Depends(get_db)):
    sess = _sess(request, db)
    note = db.query(LearningNote).filter(LearningNote.id == note_id, LearningNote.session_id == sess.id).first()
    if not note:
        raise HTTPException(status_code=404, detail="note not found")
    db.delete(note)
    db.commit()
    return {"deleted": True}


def _bj_today() -> str:
    return (datetime.datetime.utcnow() + B_TZ_OFFSET).date().isoformat()


def _exam_or_404(db: Session, sess: DemoSession, exam_id: str) -> Exam:
    exam = db.query(Exam).filter(Exam.id == exam_id).first()
    if not exam or not exam_visible_to_session(db, sess, exam):
        raise HTTPException(status_code=404, detail="考试不存在或不可见")
    return exam


def _exam_materials(db: Session, sess: DemoSession, exam: Exam) -> dict[str, Material]:
    """考试可见材料：课程内 confirmed 共享 + 本人明确纳入该考试的个人材料。"""
    course_ids = [row.course_id for row in db.query(ExamCourse).filter(ExamCourse.exam_id == exam.id).all()]
    shared = (
        db.query(Material)
        .filter(Material.course_id.in_(course_ids), Material.share_status == "confirmed")
        .all()
        if course_ids
        else []
    )
    personal = (
        db.query(Material)
        .join(ExamMaterial, ExamMaterial.material_id == Material.id)
        .filter(ExamMaterial.exam_id == exam.id, Material.session_id == sess.id)
        .all()
    )
    return {m.id: m for m in list(shared) + list(personal)}


def _knowledge_pool(db: Session, sess: DemoSession, exam: Exam) -> dict[str, tuple[MapNode, Material]]:
    """可投喂的真实知识点：材料可见、物理页可读、引文已验证、且在考试范围内。"""
    materials = _exam_materials(db, sess, exam)
    if not materials:
        return {}
    rows = (
        db.query(MapNode)
        .filter(MapNode.material_id.in_(list(materials)))
        .order_by(MapNode.page_no.asc(), MapNode.title.asc(), MapNode.id.asc())
        .all()
    )
    scope = set(exam.scope_titles or [])
    pool: dict[str, tuple[MapNode, Material]] = {}
    for node in rows:
        mat = materials[node.material_id]
        if scope and node.title not in scope:
            continue
        if not node.evidence_verified or not str(node.evidence_quote or "").strip():
            continue
        if not _note_permission(db, sess, mat, node.page_no):
            continue
        pool[node.id] = (node, mat)
    return pool


def _knowledge_item(node: MapNode, mat: Material, fed_today: bool) -> dict:
    return {
        "node_id": node.id,
        "material_id": node.material_id,
        "title": node.title,
        "page_no": node.page_no,
        "evidence_quote": node.evidence_quote,
        "material_filename": mat.filename,
        "evidence_verified": bool(node.evidence_verified),
        "fed_today": bool(fed_today),
    }


def _fed_node_ids(db: Session, sess: DemoSession, day: str) -> set[str]:
    rows = (
        db.query(CompanionEvent)
        .filter(CompanionEvent.session_id == sess.id, CompanionEvent.type == FEED_EVENT)
        .all()
    )
    suffix = ":" + day
    out: set[str] = set()
    for ev in rows:
        if not ev.dedupe_key.endswith(suffix):
            continue
        node_id = str((ev.meta or {}).get("node_id") or ev.dedupe_key[len(FEED_EVENT) + 1: -len(suffix)])
        if node_id:
            out.add(node_id)
    return out


def _feed_history(db: Session, sess: DemoSession) -> list[dict]:
    """最近投喂记录；来源被撤回或权限变化后只留事件壳，不再回放标题与原文。"""
    events = (
        db.query(CompanionEvent)
        .filter(CompanionEvent.session_id == sess.id, CompanionEvent.type == FEED_EVENT)
        .order_by(CompanionEvent.created_at.desc())
        .limit(FEED_HISTORY_LIMIT)
        .all()
    )
    out = []
    for ev in events:
        meta = ev.meta or {}
        node = db.query(MapNode).filter(MapNode.id == meta.get("node_id")).first() if meta.get("node_id") else None
        mat = db.query(Material).filter(Material.id == meta.get("material_id")).first() if meta.get("material_id") else None
        available = bool(node and mat) and _note_permission(db, sess, mat, node.page_no)
        exam_id = str(meta.get("exam_id") or "")
        if available and exam_id:
            exam = db.query(Exam).filter(Exam.id == exam_id).first()
            if not exam or not exam_visible_to_session(db, sess, exam):
                available = False
            elif exam.scope_titles and node.title not in set(exam.scope_titles):
                available = False
        out.append({
            "node_id": str(meta.get("node_id") or ""),
            "material_id": str(meta.get("material_id") or ""),
            "exam_id": exam_id,
            "title": node.title if available else "",
            "material_filename": mat.filename if available else "",
            "page_no": node.page_no if available else 0,
            "evidence_quote": node.evidence_quote if available else "",
            "fed_at": ev.created_at.isoformat() if ev.created_at else None,
            "fed_date": (ev.created_at + B_TZ_OFFSET).date().isoformat() if ev.created_at else "",
            "source_available": available,
        })
    return out


def _merge_prefs(old: dict, incoming: dict) -> dict:
    merged = dict(old or {})
    for key, value in (incoming or {}).items():
        if key == "placement":
            if value not in PLACEMENTS:
                raise HTTPException(status_code=422, detail="陪伴范围只能是 global、ocean 或 hidden")
            merged["placement"] = value
        elif key == "motion":
            if value not in MOTIONS:
                raise HTTPException(status_code=422, detail="动效偏好只能是 standard、reduce 或 off")
            merged["motion"] = value
        elif key in ("tone", "theme"):
            merged[key] = value
    return merged


def _companion(db: Session, session_id: str) -> dict:
    profile = db.query(CompanionProfile).filter(CompanionProfile.session_id == session_id).first()
    events = (
        db.query(CompanionEvent)
        .filter(CompanionEvent.session_id == session_id, CompanionEvent.type != FEED_EVENT)
        .order_by(CompanionEvent.created_at.desc())
        .limit(50)
        .all()
    )
    sess = db.get(DemoSession, session_id)
    prefs = dict(profile.prefs or {}) if profile else {}
    prefs.setdefault("motion", "standard")
    prefs.setdefault("placement", "hidden" if (profile and profile.hidden) else "global")
    feeds = _feed_history(db, sess) if sess else []
    fed_today = len(_fed_node_ids(db, sess, _bj_today())) if sess else 0
    return {
        "nickname": profile.nickname if profile else "小考",
        "appearance": profile.appearance if profile and profile.appearance else {"theme": "whale", "tone": "calm"},
        "prefs": prefs,
        "quiet": bool(profile.quiet) if profile else False,
        "hidden": bool(profile.hidden) if profile else False,
        "milestones": [
            {"type": e.type, "dedupe_key": e.dedupe_key, "meta": e.meta or {},
             "created_at": e.created_at.isoformat() if e.created_at else None}
            for e in events
        ],
        "feeds": feeds,
        "fed_today_count": fed_today,
        "note": "陪伴成长与学科掌握度分开存储；投喂只记录陪伴互动，不写入成绩或掌握度。",
    }


@router.get("/api/companion")
def get_companion(request: Request, db: Session = Depends(get_db)):
    sess = _sess(request, db)
    return _companion(db, sess.id)


@router.put("/api/companion")
def update_companion(body: CompanionIn, request: Request, db: Session = Depends(get_db)):
    sess = _sess(request, db)
    profile = db.query(CompanionProfile).filter(CompanionProfile.session_id == sess.id).first()
    if not profile:
        profile = CompanionProfile(session_id=sess.id, nickname="小考",
                                   appearance={"theme": "whale", "tone": "calm"},
                                   prefs={"motion": "standard"}, quiet=False, hidden=False)
        db.add(profile)
        db.flush()
    if body.nickname is not None:
        profile.nickname = (body.nickname.strip() or "小考")[:32]
    if body.appearance is not None:
        profile.appearance = body.appearance
    if body.prefs is not None:
        merged = _merge_prefs(profile.prefs or {}, body.prefs)
        profile.prefs = merged
        if "placement" in (body.prefs or {}) and body.hidden is None:
            # 范围与旧 hidden 开关保持一致；显式 hidden 仍可单独生效。
            profile.hidden = merged.get("placement") == "hidden"
    if body.quiet is not None:
        profile.quiet = bool(body.quiet)
    if body.hidden is not None:
        profile.hidden = bool(body.hidden)
    profile.updated_at = datetime.datetime.utcnow()
    db.commit()
    return _companion(db, sess.id)


@router.get("/api/companion/knowledge")
def companion_knowledge(request: Request, exam_id: str = "", db: Session = Depends(get_db)):
    sess = _sess(request, db)
    exam = _exam_or_404(db, sess, exam_id)
    pool = _knowledge_pool(db, sess, exam)
    fed = _fed_node_ids(db, sess, _bj_today())
    items = [
        _knowledge_item(node, mat, node.id in fed)
        for node, mat in sorted(pool.values(), key=lambda pair: (pair[0].page_no, pair[0].title, pair[0].id))
    ]
    note = (
        "这个考试暂无已验证引文且范围明确的知识点，投喂不会凭空生成。"
        if not items
        else "只投喂当前考试范围内、引文已核对、且你有权阅读的页面；投喂不改变掌握度。"
    )
    return {
        "exam_id": exam.id,
        "items": items,
        "fed_today_count": len(fed),
        "note": note,
    }


def _record_feed(db: Session, sess: DemoSession, exam: Exam, node: MapNode, mat: Material) -> bool:
    day = _bj_today()
    key = f"{FEED_EVENT}:{node.id}:{day}"
    db.add(CompanionEvent(session_id=sess.id, type=FEED_EVENT, dedupe_key=key,
                          meta={"exam_id": exam.id, "node_id": node.id, "material_id": mat.id,
                                "page_no": node.page_no}))
    try:
        db.commit()
        return True
    except IntegrityError:
        db.rollback()
        existing = (
            db.query(CompanionEvent)
            .filter(CompanionEvent.session_id == sess.id, CompanionEvent.dedupe_key == key)
            .first()
        )
        if existing:
            return False
        raise HTTPException(status_code=500, detail="投喂记录写入失败，请重试")


@router.post("/api/companion/feed")
def companion_feed(body: CompanionFeedIn, request: Request, db: Session = Depends(get_db)):
    sess = _sess(request, db)
    exam = _exam_or_404(db, sess, body.exam_id)
    node_id = (body.node_id or "").strip()
    if not node_id:
        raise HTTPException(status_code=422, detail="缺少 knowledge point")
    pool = _knowledge_pool(db, sess, exam)
    if node_id not in pool:
        raise HTTPException(status_code=404, detail="知识点不存在或无权投喂")
    node, mat = pool[node_id]
    created = _record_feed(db, sess, exam, node, mat)
    fed = _fed_node_ids(db, sess, _bj_today())
    return {
        "created": created,
        "item": _knowledge_item(node, mat, True),
        "fed_today_count": len(fed),
        "note": "只记录陪伴互动；掌握度、错题与计划不受影响。",
    }


def _event_evidence(db: Session, sess: DemoSession, etype: str) -> bool:
    if etype == "first_note":
        return db.query(LearningNote).filter(LearningNote.session_id == sess.id).count() > 0
    if etype in ("first_answer", "learning_event", "comeback"):
        return db.query(NodeAttempt).filter(NodeAttempt.session_id == sess.id).count() > 0
    if etype == "rest":
        return True
    return False


def _server_event_key(etype: str, now: datetime.datetime) -> str:
    day = (now + B_TZ_OFFSET).date().isoformat()
    if etype in ("first_note", "first_answer"):
        return etype
    return f"{etype}:{day}"


@router.post("/api/companion/events")
def add_event(body: CompanionEventIn, request: Request, db: Session = Depends(get_db)):
    sess = _sess(request, db)
    etype = (body.type or "").strip()
    if etype not in ALLOWED_EVENT_TYPES:
        raise HTTPException(status_code=422, detail="不支持的陪伴事件类型")
    if not _event_evidence(db, sess, etype):
        raise HTTPException(status_code=409, detail="服务端未找到与该事件对应的真实学习记录")
    now = datetime.datetime.utcnow()
    key = _server_event_key(etype, now)  # 服务端生成稳定去重键，忽略客户端任意 dedupe_key
    existing = db.query(CompanionEvent).filter(
        CompanionEvent.session_id == sess.id, CompanionEvent.dedupe_key == key
    ).first()
    if existing:
        return {"created": False, "event": {"type": existing.type, "dedupe_key": existing.dedupe_key}}
    ev = CompanionEvent(session_id=sess.id, type=etype, dedupe_key=key, meta=body.meta or {})
    db.add(ev)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = db.query(CompanionEvent).filter(
            CompanionEvent.session_id == sess.id, CompanionEvent.dedupe_key == key
        ).first()
        if not existing:
            raise HTTPException(status_code=500, detail="陪伴事件写入失败，请重试")
        return {"created": False, "event": {"type": existing.type, "dedupe_key": existing.dedupe_key}}
    except Exception:
        db.rollback()
        raise HTTPException(status_code=500, detail="陪伴事件写入失败，请重试")
    return {"created": True, "event": {"type": ev.type, "dedupe_key": ev.dedupe_key}}