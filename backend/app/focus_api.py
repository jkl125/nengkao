"""D phase: focus categories/tasks/sessions/stats and exam countdowns."""
import datetime
import math

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .db import get_db
from .learning import exam_visible_to_session
from .models import (
    CompanionEvent,
    DemoSession,
    Exam,
    FocusCategory,
    FocusSegment,
    FocusSession,
    FocusTask,
    MapNode,
    Material,
    UserExam,
)
from .schemas import FocusActionIn, FocusCategoryIn, FocusCategoryUpdateIn, FocusStartIn, FocusTaskIn, FocusTaskUpdateIn

router = APIRouter()
BJ = datetime.timedelta(hours=8)


def _now() -> datetime.datetime:
    return datetime.datetime.utcnow()


def _sess(request: Request, db: Session) -> DemoSession:
    from .main import _auth_context

    sess = _auth_context(request, db)["session"]
    if not sess:
        raise HTTPException(status_code=401, detail="no valid session")
    return sess


def _bj_date(dt: datetime.datetime) -> datetime.date:
    return (dt + BJ).date()


def _day_bounds(day: datetime.date) -> tuple[datetime.datetime, datetime.datetime]:
    start_local = datetime.datetime.combine(day, datetime.time.min)
    start = start_local - BJ
    return start, start + datetime.timedelta(days=1)


def _elapsed(s: FocusSession, now: datetime.datetime) -> int:
    end = s.finished_at if s.finished_at else now
    paused = s.paused_seconds or 0
    if s.paused_started_at and not s.finished_at:
        paused += max(0, int((now - s.paused_started_at).total_seconds()))
    total = max(0, int((end - s.started_at).total_seconds()) - paused)
    if s.mode == "countdown" and s.target_seconds:
        total = min(total, s.target_seconds)
    return total


def _remaining(s: FocusSession, now: datetime.datetime) -> int:
    if s.mode != "countdown" or not s.ends_at:
        return 0
    if s.finished_at:
        return max(0, int((s.ends_at - s.finished_at).total_seconds()))
    if s.paused_started_at:
        base = s.paused_started_at
    else:
        base = now
    return max(0, math.ceil((s.ends_at - base).total_seconds()))


def _iso(dt: datetime.datetime | None) -> str | None:
    return dt.isoformat() + "Z" if dt else None


def _session_payload(s: FocusSession, now: datetime.datetime) -> dict:
    return {
        "id": s.id,
        "task_id": s.task_id,
        "task_title": s.task_title,
        "category_id": s.category_id,
        "category_name": s.category_name,
        "category_color": s.category_color,
        "mode": s.mode,
        "target_seconds": s.target_seconds,
        "started_at": _iso(s.started_at),
        "finished_at": _iso(s.finished_at),
        "status": s.status,
        "actual_seconds": s.actual_seconds if s.actual_seconds is not None else _elapsed(s, now),
        "remaining_seconds": _remaining(s, now),
        "paused": s.status == "paused",
        "server_now": _iso(now),
    }


def _category_payload(c: FocusCategory, task_count: int = 0) -> dict:
    return {"id": c.id, "name": c.name, "color": c.color, "sort": c.sort,
            "archived": c.archived, "task_count": task_count}


def _task_payload(t: FocusTask, category: FocusCategory | None, today_seconds: int = 0, total_seconds: int = 0) -> dict:
    return {
        "id": t.id, "title": t.title, "category_id": t.category_id,
        "category_name": category.name if category else "",
        "category_color": category.color if category else "blue",
        "target_minutes": t.target_minutes, "exam_id": t.exam_id,
        "material_id": t.material_id, "node_id": t.node_id, "status": t.status,
        "today_seconds": today_seconds, "total_seconds": total_seconds,
        "created_at": _iso(t.created_at),
    }


def _active(db: Session, sess: DemoSession, lock: bool = False) -> FocusSession | None:
    q = db.query(FocusSession).filter(
        FocusSession.session_id == sess.id, FocusSession.active_key == sess.id
    )
    if lock:
        q = q.with_for_update()
    return q.first()


MAX_STOPWATCH_SECONDS = 4 * 3600
MAX_PAUSE_SECONDS = 24 * 3600


def _deadline(s: FocusSession) -> datetime.datetime | None:
    if s.mode == "countdown" and s.ends_at:
        return s.ends_at
    if s.mode == "stopwatch" and s.started_at:
        return s.started_at + datetime.timedelta(seconds=MAX_STOPWATCH_SECONDS)
    return None


def _expired_end(s: FocusSession, now: datetime.datetime) -> datetime.datetime | None:
    """惰性结算时刻：倒计时到截止、正计时到上限、暂停过久；未到期返回 None。"""
    if s.status == "finished":
        return None
    if s.status == "paused" and s.paused_started_at:
        if now - s.paused_started_at >= datetime.timedelta(seconds=MAX_PAUSE_SECONDS):
            return s.paused_started_at
        return None
    deadline = _deadline(s)
    if deadline and now >= deadline:
        return deadline
    return None


def _intervals(db: Session, s: FocusSession, end: datetime.datetime | None = None) -> list[tuple[datetime.datetime, datetime.datetime]]:
    """从活动段还原真实专注区间；暂停与暂停后的空档不计入。"""
    segs = (
        db.query(FocusSegment)
        .filter(FocusSegment.focus_session_id == s.id)
        .order_by(FocusSegment.at.asc(), FocusSegment.id.asc())
        .all()
    )
    stop = end or s.finished_at or s.paused_started_at or s.updated_at or s.started_at
    intervals: list[tuple[datetime.datetime, datetime.datetime]] = []
    cursor: datetime.datetime | None = s.started_at
    for seg in segs:
        if seg.kind == "pause":
            if cursor and seg.at > cursor:
                intervals.append((cursor, seg.at))
            cursor = None
        elif seg.kind == "resume":
            cursor = seg.at
        elif seg.kind == "finish":
            if seg.at < stop:
                stop = seg.at
            break
    if cursor and stop > cursor:
        intervals.append((cursor, stop))
    if not intervals and s.actual_seconds:
        intervals.append((s.started_at, s.started_at + datetime.timedelta(seconds=s.actual_seconds)))
    return intervals


def _seconds_between(db: Session, s: FocusSession, start: datetime.datetime, end: datetime.datetime, end_cap: datetime.datetime | None = None) -> int:
    total = 0
    for a, b in _intervals(db, s, end_cap):
        lo = a if a > start else start
        hi = b if b < end else end
        if hi > lo:
            total += (hi - lo).total_seconds()
    return int(total)



def _stats_seconds_between(db: Session, s: FocusSession, start: datetime.datetime, end: datetime.datetime) -> int:
    """按累计有效整秒的边界差分分配统计；不改计时与已存 actual_seconds。

    单独截断各日期会丢掉跨午夜的余秒。先累计每个边界前的有效微秒，
    再取整相减，相邻日期自然相消，日/周/分类/明细就使用同一口径。
    若存在已保存的整次事实，以它为上限，不能因统计重建而虚增总时长。
    """
    if end <= start:
        return 0
    before_start = before_end = 0
    microsecond = datetime.timedelta(microseconds=1)
    for a, b in _intervals(db, s):
        if a < start:
            stop = min(b, start)
            if stop > a:
                before_start += (stop - a) // microsecond
        if a < end:
            stop = min(b, end)
            if stop > a:
                before_end += (stop - a) // microsecond
    start_seconds = before_start // 1_000_000
    end_seconds = before_end // 1_000_000
    if s.actual_seconds is not None:
        limit = max(0, int(s.actual_seconds))
        start_seconds = min(start_seconds, limit)
        end_seconds = min(end_seconds, limit)
    return max(0, end_seconds - start_seconds)


def _total_seconds(db: Session, s: FocusSession) -> int:
    return _seconds_between(db, s, s.started_at, s.finished_at or s.started_at)


def _segment(db: Session, sid: str, kind: str, at: datetime.datetime, meta: dict | None = None) -> None:
    db.add(FocusSegment(focus_session_id=sid, kind=kind, at=at, meta=meta or {}))


def _focus_milestone(db: Session, s: FocusSession) -> None:
    """完成一次真实专注后给小考一条纪念；以 session id 去重，不写成绩/掌握度。"""
    key = "focus:" + s.id
    existing = (
        db.query(CompanionEvent)
        .filter(CompanionEvent.session_id == s.session_id, CompanionEvent.dedupe_key == key)
        .first()
    )
    if existing:
        return
    db.add(CompanionEvent(
        session_id=s.session_id,
        type="focus_complete",
        dedupe_key=key,
        meta={"actual_seconds": s.actual_seconds or 0, "mode": s.mode, "category": s.category_name},
    ))


def _settle_session(db: Session, s: FocusSession, end: datetime.datetime, auto: bool = True) -> None:
    s.finished_at = end
    s.status = "finished"
    s.active_key = None
    s.paused_started_at = None
    s.actual_seconds = _seconds_between(db, s, s.started_at, end)
    if s.mode == "countdown" and s.target_seconds:
        s.actual_seconds = min(s.actual_seconds, s.target_seconds)
    s.updated_at = end
    _segment(db, s.id, "finish", end, {"actual_seconds": s.actual_seconds, "auto": auto})
    _focus_milestone(db, s)
    db.commit()
    db.refresh(s)


def _settle_active(db: Session, sess: DemoSession, now: datetime.datetime) -> FocusSession | None:
    # 行锁：并发 GET 到期只允许一个请求真正结算，其余在锁释放后重新检查 active_key 并返回空。
    s = _active(db, sess, lock=True)
    if not s:
        return None
    end = _expired_end(s, now)
    if end:
        _settle_session(db, s, end)
        return None
    return s


def _lock_session(db: Session, sess: DemoSession, sid: str) -> FocusSession:
    if not sid:
        raise HTTPException(status_code=422, detail="focus_session_id 必填")
    s = (
        db.query(FocusSession)
        .filter(FocusSession.id == sid, FocusSession.session_id == sess.id)
        .with_for_update()
        .first()
    )
    if not s:
        raise HTTPException(status_code=404, detail="focus session not found")
    return s


# ---- categories ----
@router.get("/api/focus/categories")
def list_categories(request: Request, db: Session = Depends(get_db)):
    sess = _sess(request, db)
    rows = db.query(FocusCategory).filter(FocusCategory.session_id == sess.id).order_by(FocusCategory.sort.asc(), FocusCategory.created_at.asc()).all()
    counts = {}
    for t in db.query(FocusTask).filter(FocusTask.session_id == sess.id, FocusTask.status == "active").all():
        if t.category_id:
            counts[t.category_id] = counts.get(t.category_id, 0) + 1
    return {"categories": [_category_payload(c, counts.get(c.id, 0)) for c in rows]}


@router.post("/api/focus/categories")
def create_category(body: FocusCategoryIn, request: Request, db: Session = Depends(get_db)):
    sess = _sess(request, db)
    name = body.name.strip()
    if not name:
        raise HTTPException(status_code=422, detail="分类名称不能为空")
    c = FocusCategory(session_id=sess.id, name=name[:40], color=body.color or "blue", sort=body.sort or 0)
    db.add(c)
    db.commit()
    db.refresh(c)
    return _category_payload(c)


@router.patch("/api/focus/categories/{cid}")
@router.put("/api/focus/categories/{cid}")
def update_category(cid: str, body: FocusCategoryUpdateIn, request: Request, db: Session = Depends(get_db)):
    sess = _sess(request, db)
    c = db.query(FocusCategory).filter(FocusCategory.id == cid, FocusCategory.session_id == sess.id).first()
    if not c:
        raise HTTPException(status_code=404, detail="category not found")
    if body.name is not None and body.name.strip():
        c.name = body.name.strip()[:40]
    if body.color is not None:
        c.color = body.color
    if body.sort is not None:
        c.sort = body.sort
    if body.archived is not None:
        c.archived = body.archived
    c.updated_at = _now()
    db.commit()
    return _category_payload(c)


# ---- tasks ----
def _validate_task_links(db: Session, sess: DemoSession, exam_id: str | None,
                         material_id: str | None, node_id: str | None) -> None:
    if exam_id:
        ex = db.query(Exam).filter(Exam.id == exam_id).first()
        if not ex or not exam_visible_to_session(db, sess, ex):
            raise HTTPException(status_code=404, detail="exam not found")
    if material_id:
        m = db.query(Material).filter(Material.id == material_id).first()
        if not m or (m.session_id != sess.id and m.share_status != "confirmed"):
            raise HTTPException(status_code=404, detail="material not found")
    if node_id:
        if not material_id:
            raise HTTPException(status_code=422, detail="node_id 需同时提供 material_id")
        n = db.query(MapNode).filter(MapNode.id == node_id, MapNode.material_id == material_id).first()
        if not n:
            raise HTTPException(status_code=422, detail="node not in material")


def _task_progress(db: Session, sess: DemoSession, task_ids: list[str],
                   today_start: datetime.datetime, today_end: datetime.datetime) -> dict[str, tuple[int, int]]:
    out: dict[str, tuple[int, int]] = {}
    if not task_ids:
        return out
    rows = (
        db.query(FocusSession)
        .filter(FocusSession.session_id == sess.id, FocusSession.status == "finished",
                FocusSession.task_id.in_(task_ids))
        .all()
    )
    for s in rows:
        if not s.task_id:
            continue
        today = out.get(s.task_id, (0, 0))[0] + _seconds_between(db, s, today_start, today_end)
        total = out.get(s.task_id, (0, 0))[1] + _total_seconds(db, s)
        out[s.task_id] = (today, total)
    return out


def _task_payload_with_progress(db: Session, sess: DemoSession, t: FocusTask,
                                category: FocusCategory | None, now: datetime.datetime | None = None) -> dict:
    now = now or _now()
    today = _bj_date(now)
    start, end = _day_bounds(today)
    progress = _task_progress(db, sess, [t.id], start, end)
    today_seconds, total_seconds = progress.get(t.id, (0, 0))
    return _task_payload(t, category, today_seconds, total_seconds)


@router.get("/api/focus/tasks")
def list_tasks(request: Request, status: str = "", db: Session = Depends(get_db)):
    sess = _sess(request, db)
    q = db.query(FocusTask).filter(FocusTask.session_id == sess.id)
    if status:
        q = q.filter(FocusTask.status == status)
    rows = q.order_by(FocusTask.updated_at.desc()).all()
    cats = {c.id: c for c in db.query(FocusCategory).filter(FocusCategory.session_id == sess.id).all()}
    now = _now()
    start, end = _day_bounds(_bj_date(now))
    progress = _task_progress(db, sess, [t.id for t in rows], start, end)
    return {
        "tasks": [
            _task_payload(t, cats.get(t.category_id), *progress.get(t.id, (0, 0)))
            for t in rows
        ]
    }


@router.post("/api/focus/tasks")
def create_task(body: FocusTaskIn, request: Request, db: Session = Depends(get_db)):
    sess = _sess(request, db)
    title = body.title.strip()
    if not title:
        raise HTTPException(status_code=422, detail="任务名称不能为空")
    if body.category_id:
        c = db.query(FocusCategory).filter(FocusCategory.id == body.category_id, FocusCategory.session_id == sess.id).first()
        if not c:
            raise HTTPException(status_code=404, detail="category not found")
        if c.archived:
            raise HTTPException(status_code=409, detail="分类已归档，不能新建任务")
    _validate_task_links(db, sess, body.exam_id, body.material_id, body.node_id)
    t = FocusTask(
        session_id=sess.id, category_id=body.category_id, title=title[:120],
        target_minutes=max(1, min(600, int(body.target_minutes or 25))),
        exam_id=body.exam_id, material_id=body.material_id, node_id=body.node_id,
    )
    db.add(t)
    db.commit()
    db.refresh(t)
    c = db.query(FocusCategory).filter(FocusCategory.id == t.category_id).first() if t.category_id else None
    return _task_payload_with_progress(db, sess, t, c)


@router.patch("/api/focus/tasks/{tid}")
@router.put("/api/focus/tasks/{tid}")
def update_task(tid: str, body: FocusTaskUpdateIn, request: Request, db: Session = Depends(get_db)):
    sess = _sess(request, db)
    t = db.query(FocusTask).filter(FocusTask.id == tid, FocusTask.session_id == sess.id).first()
    if not t:
        raise HTTPException(status_code=404, detail="task not found")
    if body.title is not None and body.title.strip():
        t.title = body.title.strip()[:120]
    if body.status is not None:
        if body.status not in ("active", "completed", "archived"):
            raise HTTPException(status_code=422, detail="status 只能是 active/completed/archived")
    if "category_id" in body.model_fields_set:
        if body.category_id:
            c = db.query(FocusCategory).filter(FocusCategory.id == body.category_id, FocusCategory.session_id == sess.id).first()
            if not c:
                raise HTTPException(status_code=404, detail="category not found")
            if c.archived:
                raise HTTPException(status_code=409, detail="分类已归档，不能挂到任务")
            t.category_id = c.id
        else:
            t.category_id = None
    if body.target_minutes is not None:
        t.target_minutes = max(1, min(600, int(body.target_minutes)))
    if "exam_id" in body.model_fields_set:
        _validate_task_links(db, sess, body.exam_id, None, None)
        t.exam_id = body.exam_id or None
    if "material_id" in body.model_fields_set:
        _validate_task_links(db, sess, None, body.material_id, None)
        t.material_id = body.material_id or None
    if "node_id" in body.model_fields_set:
        _validate_task_links(db, sess, None, t.material_id, body.node_id)
        t.node_id = body.node_id or None
    if body.status is not None:
        t.status = body.status
        t.archived_at = _now() if body.status == "archived" else None
    t.updated_at = _now()
    db.commit()
    c = db.query(FocusCategory).filter(FocusCategory.id == t.category_id).first() if t.category_id else None
    return _task_payload_with_progress(db, sess, t, c)


# ---- focus sessions ----
@router.get("/api/focus/current")
def current_focus(request: Request, db: Session = Depends(get_db)):
    sess = _sess(request, db)
    now = _now()
    _settle_active(db, sess, now)
    active = _active(db, sess)
    last = (
        db.query(FocusSession)
        .filter(FocusSession.session_id == sess.id, FocusSession.status == "finished")
        .order_by(FocusSession.finished_at.desc())
        .first()
    )
    return {
        "active": _session_payload(active, now) if active else None,
        "last_finished": _session_payload(last, now) if last else None,
        "server_now": _iso(now),
    }


@router.post("/api/focus/start")
def start_focus(body: FocusStartIn, request: Request, db: Session = Depends(get_db)):
    sess = _sess(request, db)
    now = _now()
    existing = _settle_active(db, sess, now)
    if existing:
        return {"created": False, "session": _session_payload(existing, now)}
    task = None
    cat = None
    if body.task_id:
        task = db.query(FocusTask).filter(FocusTask.id == body.task_id, FocusTask.session_id == sess.id).first()
        if not task:
            raise HTTPException(status_code=404, detail="task not found")
        if task.status != "active":
            raise HTTPException(status_code=409, detail="任务已完成或归档，不能开始新的专注")
        if task.category_id:
            cat = db.query(FocusCategory).filter(FocusCategory.id == task.category_id).first()
            if cat and cat.archived:
                raise HTTPException(status_code=409, detail="分类已归档，不能开始新的专注")
    elif body.category_id:
        cat = db.query(FocusCategory).filter(FocusCategory.id == body.category_id, FocusCategory.session_id == sess.id).first()
        if not cat or cat.archived:
            raise HTTPException(status_code=422, detail="分类不存在或已归档")
    mode = "countdown" if body.mode != "stopwatch" else "stopwatch"
    minutes = max(1, min(600, int(body.target_minutes or 25)))
    target = minutes * 60 if mode == "countdown" else 0
    s = FocusSession(
        session_id=sess.id, task_id=task.id if task else None,
        category_id=cat.id if cat else (task.category_id if task else None),
        task_title=(task.title if task else "专注"),
        category_name=(cat.name if cat else "默认"),
        category_color=(cat.color if cat else "blue"),
        mode=mode, target_seconds=target, started_at=now,
        ends_at=(now + datetime.timedelta(seconds=target)) if mode == "countdown" else None,
    )
    db.add(s)
    try:
        db.flush()
        s.active_key = sess.id
        _segment(db, s.id, "start", now, {"mode": mode, "target_seconds": target})
        db.commit()
        db.refresh(s)
    except IntegrityError:
        db.rollback()
        existing = _settle_active(db, sess, now)
        if existing:
            return {"created": False, "session": _session_payload(existing, now)}
        raise HTTPException(status_code=409, detail="已有进行中的专注会话，请先结束")
    return {"created": True, "session": _session_payload(s, now)}


@router.post("/api/focus/pause")
def pause_focus(body: FocusActionIn, request: Request, db: Session = Depends(get_db)):
    sess = _sess(request, db)
    now = _now()
    s = _lock_session(db, sess, body.focus_session_id)
    if s.status == "finished":
        raise HTTPException(status_code=409, detail="该专注已结束")
    end = _expired_end(s, now)
    if end:
        _settle_session(db, s, end)
        raise HTTPException(status_code=409, detail="该专注已到期结束")
    if s.status != "paused":
        s.paused_started_at = now
        s.status = "paused"
        s.updated_at = now
        _segment(db, s.id, "pause", now)
        db.commit()
        db.refresh(s)
    return {"session": _session_payload(s, now)}


@router.post("/api/focus/resume")
def resume_focus(body: FocusActionIn, request: Request, db: Session = Depends(get_db)):
    sess = _sess(request, db)
    now = _now()
    s = _lock_session(db, sess, body.focus_session_id)
    if s.status == "finished":
        raise HTTPException(status_code=409, detail="该专注已结束")
    end = _expired_end(s, now)
    if end:
        _settle_session(db, s, end)
        raise HTTPException(status_code=409, detail="该专注已到期结束")
    if s.status == "paused" and s.paused_started_at:
        pause_delta = max(datetime.timedelta(0), now - s.paused_started_at)
        duration = int(pause_delta.total_seconds())
        s.paused_seconds = (s.paused_seconds or 0) + duration
        if s.ends_at and s.mode == "countdown":
            s.ends_at = s.ends_at + pause_delta
        s.paused_started_at = None
        s.status = "running"
        s.updated_at = now
        _segment(db, s.id, "resume", now, {"paused_seconds": duration})
        db.commit()
        db.refresh(s)
    return {"session": _session_payload(s, now)}


@router.post("/api/focus/finish")
def finish_focus(body: FocusActionIn, request: Request, db: Session = Depends(get_db)):
    sess = _sess(request, db)
    s = _lock_session(db, sess, body.focus_session_id)
    now = _now()
    if s.status == "finished":
        return {"already_finished": True, "session": _session_payload(s, now)}
    end = _expired_end(s, now)
    if end:
        _settle_session(db, s, end)
        return {"already_finished": False, "session": _session_payload(s, now)}
    if s.status == "paused" and s.paused_started_at:
        s.paused_seconds = (s.paused_seconds or 0) + max(0, int((now - s.paused_started_at).total_seconds()))
        s.paused_started_at = None
    s.finished_at = now
    s.status = "finished"
    s.active_key = None
    s.actual_seconds = _seconds_between(db, s, s.started_at, now)
    if s.mode == "countdown" and s.target_seconds:
        s.actual_seconds = min(s.actual_seconds, s.target_seconds)
    s.updated_at = now
    _segment(db, s.id, "finish", now, {"actual_seconds": s.actual_seconds})
    _focus_milestone(db, s)
    db.commit()
    db.refresh(s)
    return {"already_finished": False, "session": _session_payload(s, now)}


# ---- stats and countdowns ----
def _finished_overlapping(db: Session, sess: DemoSession, start: datetime.datetime, end: datetime.datetime) -> list[FocusSession]:
    """与窗口有交集的已完成会话（跨日/跨周的会话不能整场只记到结束日）。"""
    return (
        db.query(FocusSession)
        .filter(FocusSession.session_id == sess.id, FocusSession.status == "finished",
                FocusSession.started_at < end, FocusSession.finished_at > start)
        .order_by(FocusSession.finished_at.asc())
        .all()
    )


@router.get("/api/focus/stats")
def focus_stats(request: Request, week_start: str = "", db: Session = Depends(get_db)):
    sess = _sess(request, db)
    now = _now()
    _settle_active(db, sess, now)
    today = _bj_date(now)
    if week_start:
        try:
            monday = datetime.date.fromisoformat(week_start)
        except ValueError:
            raise HTTPException(status_code=422, detail="week_start 格式无效")
        monday = monday - datetime.timedelta(days=monday.weekday())
    else:
        monday = today - datetime.timedelta(days=today.weekday())
    week_start_utc, _ = _day_bounds(monday)
    week_end = week_start_utc + datetime.timedelta(days=7)
    today_start, today_end = _day_bounds(today)
    week_sessions = [
        s for s in _finished_overlapping(db, sess, week_start_utc, week_end)
        if _stats_seconds_between(db, s, week_start_utc, week_end) > 0
    ]
    today_sessions = _finished_overlapping(db, sess, today_start, today_end)
    today_seconds = sum(_stats_seconds_between(db, s, today_start, today_end) for s in today_sessions)
    today_count = sum(1 for s in today_sessions if _stats_seconds_between(db, s, today_start, today_end) > 0)
    cats: dict[str, dict] = {}
    for s in week_sessions:
        seconds = _stats_seconds_between(db, s, week_start_utc, week_end)
        if seconds <= 0:
            continue
        key = s.category_name or "默认"
        item = cats.get(key) or {"name": key, "color": s.category_color or "blue", "seconds": 0, "sessions": 0}
        item["seconds"] += seconds
        item["sessions"] += 1
        cats[key] = item
    days = []
    for i in range(7):
        day = monday + datetime.timedelta(days=i)
        start, end = _day_bounds(day)
        dses = [s for s in week_sessions if _stats_seconds_between(db, s, start, end) > 0]
        days.append({
            "date": day.isoformat(),
            "seconds": sum(_stats_seconds_between(db, s, start, end) for s in dses),
            "sessions": len(dses),
        })
    planned_seconds = 0.0
    for s in week_sessions:
        total = _total_seconds(db, s)
        if total > 0 and s.target_seconds:
            overlap = _stats_seconds_between(db, s, week_start_utc, week_end)
            planned_seconds += s.target_seconds * overlap / total
    tasks = db.query(FocusTask).filter(FocusTask.session_id == sess.id).all()
    week_seconds = sum(_stats_seconds_between(db, s, week_start_utc, week_end) for s in week_sessions)
    return {
        "timezone": "Asia/Shanghai (UTC+8)",
        "today_date": today.isoformat(),
        "week_start": monday.isoformat(),
        "week_end": (monday + datetime.timedelta(days=6)).isoformat(),
        "as_of": _iso(now),
        "today_seconds": today_seconds,
        "week_seconds": week_seconds,
        "today_sessions": today_count,
        "week_sessions": sum(1 for s in week_sessions if _stats_seconds_between(db, s, week_start_utc, week_end) > 0),
        "planned_minutes": int(planned_seconds // 60),
        "categories": sorted(cats.values(), key=lambda x: -x["seconds"]),
        "days": days,
        "sessions": [
            {**_session_payload(s, now), "period_seconds": _stats_seconds_between(db, s, week_start_utc, week_end)}
            for s in reversed(week_sessions)
        ],
        "tasks": {
            "active": sum(1 for t in tasks if t.status == "active"),
            "completed": sum(1 for t in tasks if t.status == "completed"),
            "archived": sum(1 for t in tasks if t.status == "archived"),
        },
        "note": "只统计已结束的专注，暂停时间不计，进行中的专注结束后才计入；今日按北京时间，周数据按所选日期范围。会话明细只列所选周有计入秒数的会话；period_seconds按累计有效整秒边界差分分摊，日/周/分类/明细一致，actual_seconds为整次总计。目标预计分钟与作答题数分别统计，当前任务数量不代表本周完成数。",
    }


@router.get("/api/exams/countdowns")
def exam_countdowns(request: Request, db: Session = Depends(get_db)):
    sess = _sess(request, db)
    today = _bj_date(_now())
    exams = db.query(Exam).all()
    settings = {u.exam_id: u for u in db.query(UserExam).filter(UserExam.session_id == sess.id).all()}
    rows = []
    for e in exams:
        if not exam_visible_to_session(db, sess, e):
            continue
        ue = settings.get(e.id)
        date_text = ue.exam_date if ue else None
        if not date_text:
            rows.append({"id": e.id, "name": e.name, "exam_date": None, "days": None,
                         "status": "no_date", "current": sess.current_exam_id == e.id})
            continue
        try:
            target = datetime.date.fromisoformat(date_text)
        except ValueError:
            rows.append({"id": e.id, "name": e.name, "exam_date": date_text, "days": None,
                         "status": "invalid", "current": sess.current_exam_id == e.id})
            continue
        days = (target - today).days
        status = "ended" if days < 0 else ("today" if days == 0 else "upcoming")
        rows.append({"id": e.id, "name": e.name, "exam_date": date_text, "days": days,
                     "status": status, "current": sess.current_exam_id == e.id})
    rows.sort(key=lambda x: (0 if x["current"] else 1, x["days"] if x["days"] is not None else 99999))
    return {"today": today.isoformat(), "timezone": "Asia/Shanghai (UTC+8)", "exams": rows}