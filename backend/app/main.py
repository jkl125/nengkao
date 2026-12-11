import datetime
import hashlib
import json
import os
import secrets
import threading
from contextlib import asynccontextmanager
from urllib.parse import quote

from fastapi import Depends, FastAPI, Request, Response, HTTPException, UploadFile, File, Form
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .config import (
    COOKIE_NAME,
    COOKIE_MAX_AGE,
    COOKIE_SECURE,
    IS_SQLITE,
    PDF_STORAGE_DIR,
    maas_config,
    maas_config_status,
    maas_configured,
)
from .catalog import QUESTIONS
from .db import Base, SessionLocal, engine, get_db
from .models import (
    DemoSession,
    Question,
    Attempt,
    Material,
    MaterialPage,
    MapNode,
    MapEdge,
    Course,
    Exam,
    ExamCourse,
    ExamMaterial,
    UserExam,
    GeneratedQuestion,
    NodeAttempt,
    AssistantMessage,
    UserAccount,
    AccountLogin,
    SimulationPaper,
    SimulationItem,
    SimulationCreateRequest,
)
from .schemas import (
    AttemptIn,
    BudgetIn,
    ConfirmIn,
    QuestionAnswerIn,
    ShareIn,
    ExamIn,
    ExamSettingsIn,
    ExamUpdateIn,
    AssistantAskIn,
    AuthIn,
    SimulationIn,
    SimulationAnswerIn,
    SimulationFillIn,
    MaterialExamIn,
)
from .scoring import score
from .state import build_state_payload
from .mapgen import extract_pdf_pages, extract_candidates, extract_candidates_real, extraction_mode, build_material_state, build_scope_plan
from .learning import (
    build_node_status_map,
    normalize_question,
    normalize_assistant,
    normalize_hint,
    normalize_explain,
    session_exam_context,
    exam_visible_to_session,
)
from . import maas
from .maas import MaasError
from .auth import (
    hash_password,
    normalize_username,
    session_data_counts,
    user_for_session,
    validate_password,
    validate_username,
    verify_password,
)


def seed_questions(db: Session) -> None:
    for q in QUESTIONS:
        existing = db.query(Question).filter(Question.id == q["id"]).first()
        if existing:
            existing.point_id = q["point_id"]
            existing.kind = q["kind"]
            existing.stem = q["stem"]
            existing.answer_value = q["answer_value"]
        else:
            db.add(Question(id=q["id"], point_id=q["point_id"], kind=q["kind"], stem=q["stem"], answer_value=q["answer_value"]))
    db.commit()


def seed_courses(db: Session) -> None:
    courses = {c.name: c for c in db.query(Course).all()}
    for name, desc in (
        ("高等数学", "演示课程：极限、导数、微分与积分"),
        ("线性代数", "演示课程：矩阵、行列式与线性方程组"),
        ("生物", "演示课程：植物蒸腾、细胞与生态"),
        ("演示·高等数学", "参赛演示专用：自编高等数学示例材料"),
        ("演示·生物", "参赛演示专用：自编生物示例材料"),
    ):
        if name not in courses:
            course = Course(name=name, description=desc)
            db.add(course)
            db.flush()
            courses[name] = course

    def ensure_exam(name: str, desc: str, course_names: list[str]) -> None:
        exam = db.query(Exam).filter(Exam.name == name).first()
        if not exam:
            exam = Exam(
                name=name,
                description=desc,
                scope_titles=[],
                visibility="public",
                owner_session_id=None,
            )
            db.add(exam)
            db.flush()
        else:
            exam.visibility = "public"
            exam.owner_session_id = None
        for course_name in course_names:
            course = courses[course_name]
            link = (
                db.query(ExamCourse)
                .filter(ExamCourse.exam_id == exam.id, ExamCourse.course_id == course.id)
                .first()
            )
            if not link:
                db.add(ExamCourse(exam_id=exam.id, course_id=course.id))

    ensure_exam("考研数学", "考研数学（演示）：高等数学 + 线性代数", ["高等数学", "线性代数"])
    ensure_exam("高等数学", "高等数学课程考试（演示）", ["高等数学"])
    ensure_exam("生物", "生物课程考试（演示）", ["生物"])
    ensure_exam("演示·高等数学", "参赛演示专用：高等数学", ["演示·高等数学"])
    ensure_exam("演示·生物", "参赛演示专用：生物", ["演示·生物"])
    db.commit()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # SQLite 仅用于本机开发/测试；PostgreSQL 的表结构以 Alembic 迁移为准。
    if IS_SQLITE:
        Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_questions(db)
        seed_courses(db)
    finally:
        db.close()
    yield


app = FastAPI(title="能考后端", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _set_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        max_age=COOKIE_MAX_AGE,
        httponly=True,
        secure=COOKIE_SECURE,
        samesite="lax",
        path="/",
    )


def _attempt_dicts(db: Session, session_id: str) -> list:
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


def _require_session(request: Request, db: Session) -> DemoSession:
    sess = _optional_session(request, db)
    if not sess:
        raise HTTPException(status_code=401, detail="no valid session")
    return sess


def _own_material(db: Session, sess: DemoSession, mid: str) -> Material:
    m = db.query(Material).filter(Material.id == mid, Material.session_id == sess.id).first()
    if not m:
        raise HTTPException(status_code=404, detail="material not found")
    return m


def _viewable_material(db: Session, sess: DemoSession, mid: str) -> Material:
    m = db.query(Material).filter(Material.id == mid).first()
    if not m or (m.session_id != sess.id and m.share_status != "confirmed"):
        raise HTTPException(status_code=404, detail="material not found")
    return m


def _ensure_seeded(db: Session) -> None:
    if db.query(Question).count() == 0:
        seed_questions(db)
    seed_courses(db)


def _clean_filename(name: str | None) -> str:
    if not name:
        return "material.pdf"
    try:
        return name.encode("latin-1").decode("utf-8")
    except Exception:
        return name


@app.get("/api/health")
def health():
    return {"ok": True}


@app.get("/api/config")
def config_status():
    return {"maas": maas_config_status(), "mode": extraction_mode()[0]}


@app.post("/api/session")
def create_or_restore(request: Request, response: Response, db: Session = Depends(get_db)):
    _ensure_seeded(db)
    sess = _optional_session(request, db)
    if not sess:
        sess = _new_guest_session(db)
        db.commit()
        db.refresh(sess)
        _set_cookie(response, sess.token)
    return build_state_payload(sess, _attempt_dicts(db, sess.id))


ACCOUNT_LOGIN_DAYS = 30


def _auth_context(request: Request, db: Session) -> dict:
    token = request.cookies.get(COOKIE_NAME)
    if not token:
        return {"account": None, "login": None, "session": None}
    now = datetime.datetime.utcnow()
    login = (
        db.query(AccountLogin)
        .filter(
            AccountLogin.token == token,
            AccountLogin.revoked_at.is_(None),
            AccountLogin.expires_at > now,
        )
        .first()
    )
    if login:
        account = db.get(UserAccount, login.account_id)
        session = db.get(DemoSession, account.session_id) if account else None
        return {"account": account, "login": login, "session": session}
    session = db.query(DemoSession).filter(DemoSession.token == token).first()
    if session and user_for_session(db, session.id):
        # 0005 旧账号曾把数据会话 token 当登录凭据；0006 后拒绝这类旧凭据。
        return {"account": None, "login": None, "session": None}
    return {"account": None, "login": None, "session": session}


def _optional_session(request: Request, db: Session) -> DemoSession | None:
    return _auth_context(request, db)["session"]


def _new_guest_session(db: Session) -> DemoSession:
    sess = DemoSession(token=secrets.token_hex(24))
    db.add(sess)
    db.flush()
    return sess


def _new_account_login(db: Session, account: UserAccount) -> AccountLogin:
    login = AccountLogin(
        account_id=account.id,
        token=secrets.token_hex(32),
        expires_at=datetime.datetime.utcnow() + datetime.timedelta(days=ACCOUNT_LOGIN_DAYS),
    )
    db.add(login)
    db.flush()
    return login


def _rotate_guest_credential(sess: DemoSession) -> None:
    sess.token = secrets.token_hex(24)


def _auth_payload(
    db: Session,
    sess: DemoSession,
    user: UserAccount | None = None,
    migrated: bool = False,
    message: str = "",
) -> dict:
    counts = session_data_counts(db, sess.id)
    return {
        "authenticated": user is not None,
        "username": user.username if user else None,
        "data_counts": counts,
        "can_migrate": user is None and counts["total"] > 0,
        "migrated": migrated,
        "message": message,
    }


@app.get("/api/auth/status")
def auth_status(request: Request, db: Session = Depends(get_db)):
    ctx = _auth_context(request, db)
    if not ctx["session"]:
        return {
            "authenticated": False,
            "username": None,
            "data_counts": {
                "materials": 0,
                "exams": 0,
                "user_exams": 0,
                "attempts": 0,
                "generated_questions": 0,
                "node_attempts": 0,
                "assistant_messages": 0,
                "learning_notes": 0,
                "companion_events": 0,
                "companion_profiles": 0,
                "study_windows": 0,
                "focus_categories": 0,
                "focus_tasks": 0,
                "focus_sessions": 0,
                "focus_segments": 0,
                "total": 0,
            },
            "can_migrate": False,
            "migrated": False,
            "message": "",
        }
    return _auth_payload(db, ctx["session"], ctx["account"])


@app.post("/api/auth/register")
def register(body: AuthIn, request: Request, response: Response, db: Session = Depends(get_db)):
    try:
        username = validate_username(body.username)
        validate_password(body.password)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    if db.query(UserAccount).filter(UserAccount.username == username).first():
        raise HTTPException(status_code=409, detail="用户名已存在，请直接登录或换一个用户名。")

    ctx = _auth_context(request, db)
    if ctx["account"]:
        raise HTTPException(status_code=400, detail="当前已登录账号，请先退出登录再注册新账号。")
    guest = ctx["session"]
    use_guest = bool(body.migrate_guest and guest)
    if use_guest:
        target = guest
        migrated = session_data_counts(db, guest.id)["total"] > 0
        _rotate_guest_credential(target)
    else:
        target = _new_guest_session(db)
        migrated = False

    account = UserAccount(
        username=username,
        password_hash=hash_password(body.password),
        session_id=target.id,
    )
    db.add(account)
    try:
        db.flush()
        login = _new_account_login(db, account)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="用户名已存在，请直接登录或换一个用户名。")
    _set_cookie(response, login.token)
    return _auth_payload(db, target, account, migrated=migrated, message="注册成功。")


@app.post("/api/auth/login")
def login(body: AuthIn, request: Request, response: Response, db: Session = Depends(get_db)):
    username = normalize_username(body.username)
    query = db.query(UserAccount).filter(UserAccount.username == username)
    account = query.with_for_update().first() if body.migrate_guest else query.first()
    if not account or not verify_password(body.password, account.password_hash):
        raise HTTPException(status_code=401, detail="用户名或密码错误。")

    target = db.get(DemoSession, account.session_id)
    if not target:
        raise HTTPException(status_code=409, detail="账号数据会话不存在，请联系管理员。")

    migrated = False
    ctx = _auth_context(request, db)
    guest = ctx["session"] if ctx["account"] is None else None
    if body.migrate_guest and guest and guest.id != target.id:
        if user_for_session(db, guest.id):
            raise HTTPException(status_code=409, detail="当前会话已属于其他账号，不能迁移。")
        guest_counts = session_data_counts(db, guest.id)
        target_counts = session_data_counts(db, target.id)
        if guest_counts["total"] > 0:
            if target_counts["total"] > 0:
                raise HTTPException(
                    status_code=409,
                    detail="目标账号已有个人数据，未自动覆盖或合并。请取消“迁移访客数据”后登录。",
                )
            _rotate_guest_credential(guest)
            account.session_id = guest.id
            target = guest
            migrated = True

    try:
        db.flush()
        login_session = _new_account_login(db, account)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="账号会话冲突，迁移未完成；可重试或取消迁移后登录。")
    _set_cookie(response, login_session.token)
    return _auth_payload(db, target, account, migrated=migrated, message="登录成功。")


@app.post("/api/auth/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    ctx = _auth_context(request, db)
    if ctx["login"]:
        ctx["login"].revoked_at = datetime.datetime.utcnow()
        db.flush()
    guest = _new_guest_session(db)
    db.commit()
    db.refresh(guest)
    _set_cookie(response, guest.token)
    return _auth_payload(db, guest, message="已退出账号，当前为访客。")


_SIMULATION_FILL_LOCKS: dict[str, threading.Lock] = {}
_SIMULATION_FILL_GUARD = threading.Lock()


def _sim_fill_lock(pid: str) -> threading.Lock:
    with _SIMULATION_FILL_GUARD:
        lock = _SIMULATION_FILL_LOCKS.get(pid)
        if lock is None:
            lock = threading.Lock()
            _SIMULATION_FILL_LOCKS[pid] = lock
        return lock


def _norm_stem(text: str) -> str:
    return "".join(str(text or "").split()).lower()


def _norm_options(options) -> tuple:
    return tuple(sorted("".join(str(o).split()).lower() for o in (options or [])))


def _is_dup_question(stem, options, existing_stems: set, existing_option_keys: set) -> bool:
    """规范题干完全相同即判重复（含仅调换选项顺序的情形）。

    只在题干规范化后相同才拦截；题干不同但选项相同不判重，避免误杀正常题。
    语义相似（改措辞/换数值但步骤相同）无法可靠自动判定，交由提示约束与人工复核。
    """
    ns = _norm_stem(stem)
    return bool(ns and ns in existing_stems)


def _resolve_simulation_scope(db: Session, sess: DemoSession, body: SimulationIn):
    """解析组卷来源：可访问材料、范围内考点、当前用户已有题目（按题干去重）。

    只做权限与存在性校验，不因题量不足抛错；题量统计由调用方处理。
    """
    personal_materials = []
    if body.exam_id:
        exam = db.query(Exam).filter(Exam.id == body.exam_id).first()
        if not exam or not exam_visible_to_session(db, sess, exam):
            raise HTTPException(status_code=404, detail="考试不存在或不可见")
        course_ids = [
            row.course_id
            for row in db.query(ExamCourse).filter(ExamCourse.exam_id == exam.id).all()
        ]
        personal_materials = (db.query(Material)
            .join(ExamMaterial, ExamMaterial.material_id == Material.id)
            .filter(ExamMaterial.exam_id == exam.id, Material.session_id == sess.id).all())
        scope = [t for t in (body.scope_titles or exam.scope_titles or []) if t]
        source_name = exam.name
    elif body.course_id:
        course = db.query(Course).filter(Course.id == body.course_id).first()
        if not course:
            raise HTTPException(status_code=404, detail="课程不存在")
        course_ids = [course.id]
        scope = [t for t in (body.scope_titles or []) if t]
        source_name = course.name
    else:
        raise HTTPException(status_code=422, detail="请选择考试或课程。")

    if not course_ids and not personal_materials:
        raise HTTPException(status_code=422, detail="所选考试没有关联课程或已纳入的个人材料。")
    course_materials = [
        m
        for m in db.query(Material).filter(Material.course_id.in_(course_ids)).all()
        if m.session_id == sess.id or m.share_status == "confirmed"
    ]
    # Match the exam plan: personal enrollment does not require public sharing.
    materials = list({m.id: m for m in course_materials + personal_materials}.values())
    if not materials:
        raise HTTPException(status_code=422, detail="所选范围没有当前用户可访问的材料。")
    material_ids = [m.id for m in materials]
    material_map = {m.id: m for m in materials}
    nodes = (
        db.query(MapNode)
        .filter(MapNode.material_id.in_(material_ids))
        .order_by(MapNode.page_no.asc(), MapNode.title.asc())
        .all()
    )
    real_nodes = [n for n in nodes if n.legacy_point_id is None]
    if real_nodes:
        nodes = real_nodes
    scope_set = set(scope)
    if scope_set:
        nodes = [n for n in nodes if n.title in scope_set]
    if not nodes:
        raise HTTPException(status_code=422, detail="考试范围没有可用考点。")
    node_ids = [n.id for n in nodes]
    node_map = {n.id: n for n in nodes}
    raw_questions = (
        db.query(GeneratedQuestion)
        .filter(
            GeneratedQuestion.session_id == sess.id,
            GeneratedQuestion.node_id.in_(node_ids),
            GeneratedQuestion.quality_status == "ok",
        )
        .all()
    )
    raw_questions.sort(
        key=lambda q: (
            node_map[q.node_id].page_no if q.node_id in node_map else 0,
            node_map[q.node_id].title if q.node_id in node_map else "",
            q.created_at or datetime.datetime.min,
        )
    )
    seen_stem: set[str] = set()
    seen_opt: set[tuple] = set()
    questions: list[GeneratedQuestion] = []
    for q in raw_questions:
        ns = _norm_stem(q.stem)
        no = _norm_options(q.options)
        if (ns and ns in seen_stem) or (no and no in seen_opt):
            continue
        if ns:
            seen_stem.add(ns)
        if no:
            seen_opt.add(no)
        questions.append(q)
    return materials, material_map, nodes, node_map, questions, source_name


def _add_simulation_item(
    db: Session, paper: SimulationPaper, position: int, question: GeneratedQuestion,
    node_map: dict, material_map: dict,
) -> bool:
    node = node_map.get(question.node_id)
    material = material_map.get(question.material_id)
    if not node or not material:
        return False
    db.add(SimulationItem(
        paper_id=paper.id,
        position=position,
        question_id=question.id,
        material_id=question.material_id,
        node_id=question.node_id,
        node_title=node.title,
        material_filename=material.filename,
        page_no=question.page_no,
        evidence_quote=question.evidence_quote,
        stem=question.stem,
        options=question.options or [],
        correct_index=question.correct_index,
        explanation=question.explanation,
    ))
    return True


def _simulation_preview(db: Session, sess: DemoSession, body: SimulationIn) -> dict:
    materials, material_map, nodes, node_map, questions, source_name = _resolve_simulation_scope(db, sess, body)
    per_node: dict[str, int] = {}
    for q in questions:
        per_node[q.node_id] = per_node.get(q.node_id, 0) + 1
    node_rows = []
    for node in nodes:
        material = material_map.get(node.material_id)
        node_rows.append({
            "node_id": node.id,
            "node_title": node.title,
            "material_id": node.material_id,
            "material_filename": material.filename if material else "",
            "page_no": node.page_no,
            "available_questions": per_node.get(node.id, 0),
        })
    available = len(questions)
    return {
        "source_name": source_name,
        "target_count": body.question_count,
        "available_count": available,
        "missing_count": max(0, body.question_count - available),
        "scope_titles": [t for t in (body.scope_titles or []) if t],
        "materials_count": len(materials),
        "nodes": node_rows,
    }


def _simulation_payload(db: Session, paper: SimulationPaper) -> dict:
    items = (
        db.query(SimulationItem)
        .filter(SimulationItem.paper_id == paper.id)
        .order_by(SimulationItem.position.asc())
        .all()
    )
    now = datetime.datetime.utcnow()
    status = paper.status
    submitted = status == "submitted"
    target = paper.target_count or paper.question_count or 0
    if status == "draft":
        remaining = max(0, int((paper.deadline_at - now).total_seconds()))
    elif submitted:
        remaining = 0
    else:
        remaining = paper.duration_minutes * 60
    data_items = []
    for item in items:
        row = {
            "id": item.id,
            "position": item.position,
            "question_id": item.question_id,
            "stem": item.stem,
            "options": item.options or [],
            "material_id": item.material_id,
            "node_id": item.node_id,
            "node_title": item.node_title,
            "material_filename": item.material_filename,
            "page_no": item.page_no,
            "evidence_quote": item.evidence_quote,
            "selected_index": item.selected_index,
            "answered": item.selected_index is not None,
        }
        if submitted:
            row.update({
                "correct_index": item.correct_index,
                "correct": item.correct,
                "explanation": item.explanation,
            })
        data_items.append(row)
    payload = {
        "id": paper.id,
        "title": paper.title,
        "status": status,
        "exam_id": paper.exam_id,
        "course_id": paper.course_id,
        "scope_titles": paper.scope_titles or [],
        "question_count": len(items),
        "target_count": target,
        "missing_count": max(0, target - len(items)),
        "duration_minutes": paper.duration_minutes,
        "created_at": paper.created_at.isoformat() if paper.created_at else None,
        "started_at": paper.started_at.isoformat() if paper.started_at else None,
        "deadline_at": paper.deadline_at.isoformat() if status in ("draft", "submitted") and paper.deadline_at else None,
        "submitted_at": paper.submitted_at.isoformat() if paper.submitted_at else None,
        "remaining_seconds": remaining,
        "server_now": now.isoformat(),
        "can_answer": status == "draft" and remaining > 0,
        "can_start": status == "ready",
        "items": data_items,
    }
    if submitted:
        payload.update({
            "score": paper.score,
            "correct_count": paper.correct_count,
            "wrong_count": paper.wrong_count,
            "unanswered_count": paper.unanswered_count,
        })
    return payload


def _simulation_summary(paper: SimulationPaper) -> dict:
    target = paper.target_count or paper.question_count or 0
    return {
        "id": paper.id,
        "title": paper.title,
        "status": paper.status,
        "exam_id": paper.exam_id,
        "course_id": paper.course_id,
        "target_count": target,
        "question_count": paper.question_count,
        "missing_count": max(0, target - paper.question_count),
        "duration_minutes": paper.duration_minutes,
        "created_at": paper.created_at.isoformat() if paper.created_at else None,
        "deadline_at": paper.deadline_at.isoformat() if paper.status in ("draft", "submitted") and paper.deadline_at else None,
        "score": paper.score if paper.status == "submitted" else None,
    }


def _owned_simulation(db: Session, sess: DemoSession, pid: str, lock: bool = False):
    query = db.query(SimulationPaper).filter(
        SimulationPaper.id == pid,
        SimulationPaper.session_id == sess.id,
    )
    paper = query.with_for_update().first() if lock else query.first()
    if not paper:
        raise HTTPException(status_code=404, detail="模拟考试不存在")
    return paper


def _finalize_simulation(db: Session, paper: SimulationPaper) -> None:
    if paper.status != "draft":
        return
    now = datetime.datetime.utcnow()
    items = (
        db.query(SimulationItem)
        .filter(SimulationItem.paper_id == paper.id)
        .order_by(SimulationItem.position.asc())
        .all()
    )
    correct_count = wrong_count = unanswered_count = 0
    for item in items:
        if item.selected_index is None:
            unanswered_count += 1
            item.correct = None
            continue
        is_correct = item.selected_index == item.correct_index
        item.correct = is_correct
        if is_correct:
            correct_count += 1
        else:
            wrong_count += 1
        sim_hint = (
            db.query(AssistantMessage.id)
            .filter(
                AssistantMessage.session_id == paper.session_id,
                AssistantMessage.question_id == item.question_id,
                AssistantMessage.mode == "hint",
                AssistantMessage.role == "assistant",
            )
            .first()
        )
        sim_prior = (
            db.query(NodeAttempt.id)
            .filter(
                NodeAttempt.session_id == paper.session_id,
                NodeAttempt.question_id == item.question_id,
            )
            .first()
        )
        db.add(NodeAttempt(
            session_id=paper.session_id,
            material_id=item.material_id,
            node_id=item.node_id,
            question_id=item.question_id,
            selected_index=item.selected_index,
            correct=is_correct,
            submission_id=f"sim-{paper.id}-{item.position}",
            hint_used=bool(sim_hint),
            explanation_seen=bool(sim_prior),
            is_redo=bool(sim_prior),
            created_at=now + datetime.timedelta(microseconds=item.position),
        ))
    total = len(items)
    paper.status = "submitted"
    paper.score = round(correct_count * 100 / total) if total else 0
    paper.correct_count = correct_count
    paper.wrong_count = wrong_count
    paper.unanswered_count = unanswered_count
    paper.submitted_at = now


@app.get("/api/simulations")
def list_simulations(request: Request, db: Session = Depends(get_db)):
    sess = _require_session(request, db)
    papers = (
        db.query(SimulationPaper)
        .filter(SimulationPaper.session_id == sess.id)
        .order_by(SimulationPaper.created_at.desc())
        .all()
    )
    for paper in papers:
        if paper.status == "draft" and datetime.datetime.utcnow() >= paper.deadline_at:
            _finalize_simulation(db, paper)
    db.commit()
    return {"simulations": [_simulation_summary(p) for p in papers]}


@app.post("/api/simulations/preview")
def preview_simulation(body: SimulationIn, request: Request, db: Session = Depends(get_db)):
    sess = _require_session(request, db)
    if not 1 <= body.question_count <= 20:
        raise HTTPException(status_code=422, detail="题目数量需在 1–20 道之间。")
    if not 5 <= body.duration_minutes <= 180:
        raise HTTPException(status_code=422, detail="答题时长需在 5–180 分钟之间。")
    return _simulation_preview(db, sess, body)


def _simulation_request_hash(body: SimulationIn) -> str:
    # Canonicalize equivalent scope ordering; never include credentials or mutable server state.
    config = body.model_dump(exclude={"request_id"})
    config["scope_titles"] = sorted(set(t for t in body.scope_titles if t))
    config["title"] = (body.title or "").strip()[:128]
    raw = json.dumps(config, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _replay_simulation_create(db: Session, receipt: SimulationCreateRequest, fingerprint: str):
    if receipt.request_hash != fingerprint:
        raise HTTPException(status_code=409, detail="本次创建标识已用于不同的试卷配置，请重新发起创建。")
    if not receipt.paper_id:
        raise HTTPException(status_code=410, detail="本次创建的试卷已移除；如需新试卷，请重新发起创建。")
    paper = (db.query(SimulationPaper)
             .filter(SimulationPaper.id == receipt.paper_id, SimulationPaper.session_id == receipt.session_id)
             .with_for_update().first())
    if not paper:
        raise HTTPException(status_code=410, detail="本次创建的试卷已移除；如需新试卷，请重新发起创建。")
    if paper.status == "draft" and datetime.datetime.utcnow() >= paper.deadline_at:
        _finalize_simulation(db, paper)
    db.commit()
    # Return current state, not a stale cached ready/draft response.
    return _simulation_payload(db, paper)


@app.post("/api/simulations")
def create_simulation(body: SimulationIn, request: Request, db: Session = Depends(get_db)):
    sess = _require_session(request, db)
    session_id = sess.id
    if not 1 <= body.question_count <= 20:
        raise HTTPException(status_code=422, detail="题目数量需在 1–20 道之间。")
    if not 5 <= body.duration_minutes <= 180:
        raise HTTPException(status_code=422, detail="答题时长需在 5–180 分钟之间。")
    fingerprint = _simulation_request_hash(body)
    receipt = None
    if body.request_id:
        receipt = db.query(SimulationCreateRequest).filter_by(session_id=session_id, request_id=body.request_id).first()
        if receipt:
            return _replay_simulation_create(db, receipt, fingerprint)
    materials, material_map, nodes, node_map, questions, source_name = _resolve_simulation_scope(db, sess, body)
    if body.request_id:
        receipt = SimulationCreateRequest(session_id=session_id, request_id=body.request_id, request_hash=fingerprint)
        db.add(receipt)
        try:
            # Unique constraint arbitrates concurrent requests across processes/instances.
            # Receipt and paper commit together, so failures leave no half-created receipt.
            db.flush()
        except IntegrityError:
            db.rollback()
            winner = db.query(SimulationCreateRequest).filter_by(session_id=session_id, request_id=body.request_id).first()
            if not winner:
                raise
            return _replay_simulation_create(db, winner, fingerprint)
    now = datetime.datetime.utcnow()
    target = body.question_count
    chosen = questions[:target]
    status = "ready" if len(chosen) >= target else "preparing"
    paper = SimulationPaper(
        session_id=session_id,
        exam_id=body.exam_id,
        course_id=body.course_id,
        title=((body.title or source_name or "模拟考试").strip()[:128] or "模拟考试"),
        scope_titles=list(dict.fromkeys([t for t in (body.scope_titles or []) if t])),
        question_count=0,
        target_count=target,
        duration_minutes=body.duration_minutes,
        status=status,
        created_at=now,
        started_at=None,
        deadline_at=now + datetime.timedelta(minutes=body.duration_minutes),
    )
    db.add(paper)
    db.flush()
    if receipt:
        receipt.paper_id = paper.id
    added = 0
    for question in chosen:
        if _add_simulation_item(db, paper, added + 1, question, node_map, material_map):
            added += 1
    paper.question_count = added
    if added < target:
        paper.status = "preparing"
    db.commit()
    db.refresh(paper)
    return _simulation_payload(db, paper)

@app.get("/api/simulations/{pid}")
def get_simulation(pid: str, request: Request, db: Session = Depends(get_db)):
    sess = _require_session(request, db)
    paper = _owned_simulation(db, sess, pid, lock=True)
    if paper.status == "draft" and datetime.datetime.utcnow() >= paper.deadline_at:
        _finalize_simulation(db, paper)
        db.commit()
        db.refresh(paper)
    return _simulation_payload(db, paper)


@app.post("/api/simulations/{pid}/fill")
def fill_simulation(pid: str, body: SimulationFillIn, request: Request, db: Session = Depends(get_db)):
    sess = _require_session(request, db)
    lock = _sim_fill_lock(pid)
    if not lock.acquire(blocking=False):
        paper = _owned_simulation(db, sess, pid)
        return {"generating": True, "added": 0, "failed": [], "paper": _simulation_payload(db, paper)}
    try:
        paper = _owned_simulation(db, sess, pid, lock=True)
        if paper.status not in ("preparing", "ready"):
            return {"generating": False, "added": 0, "failed": [], "paper": _simulation_payload(db, paper)}
        target = paper.target_count or paper.question_count or 0
        items = (
            db.query(SimulationItem)
            .filter(SimulationItem.paper_id == paper.id)
            .order_by(SimulationItem.position.asc())
            .all()
        )
        current_total = len(items)
        need = max(0, target - current_total)
        if need == 0:
            if paper.status != "ready":
                paper.status = "ready"
                db.commit()
                db.refresh(paper)
            return {"generating": False, "added": 0, "failed": [], "paper": _simulation_payload(db, paper)}
        if not maas_configured():
            return {
                "generating": False,
                "added": 0,
                "failed": [{"node_id": "", "node_title": "", "reason": "真实 AI 出题不可用：未配置 MaaS，未生成题目，可稍后重试。"}],
                "paper": _simulation_payload(db, paper),
            }
        scope_body = SimulationIn(
            exam_id=paper.exam_id,
            course_id=paper.course_id,
            scope_titles=paper.scope_titles or [],
            question_count=target,
            duration_minutes=paper.duration_minutes,
        )
        materials, material_map, nodes, node_map, questions, source_name = _resolve_simulation_scope(db, sess, scope_body)
        existing_stems = {_norm_stem(it.stem) for it in items}
        recent_stems = [it.stem for it in items]
        node_use: dict[str, int] = {}
        for it in items:
            node_use[it.node_id] = node_use.get(it.node_id, 0) + 1
        generated_by_node: dict[str, int] = {}
        for q in questions:
            generated_by_node[q.node_id] = generated_by_node.get(q.node_id, 0) + 1

        def _own_rank(n) -> int:
            m = material_map.get(n.material_id)
            return 0 if (m and m.session_id == sess.id) else 1

        candidates = sorted(
            nodes,
            key=lambda n: (_own_rank(n), node_use.get(n.id, 0), generated_by_node.get(n.id, 0), n.page_no, n.title),
        )
        max_new = body.max_new if 1 <= body.max_new <= 5 else 1
        added = 0
        failed: list[dict] = []
        attempts = 0
        max_attempts = min(need, max_new) + len(candidates) * 2
        cursor = 0
        while added < max_new and added < need and candidates and attempts < max_attempts:
            node = candidates[cursor % len(candidates)]
            cursor += 1
            attempts += 1
            material = material_map.get(node.material_id)
            if not material:
                continue
            page_text = _page_text(db, material.id, node.page_no)
            if not page_text.strip():
                failed.append({"node_id": node.id, "node_title": node.title, "reason": "该考点所在页缺少原文，已跳过"})
                continue
            try:
                raw = maas.generate_question(
                    node.title,
                    node.ability_goal,
                    node.page_no,
                    node.evidence_quote,
                    page_text,
                    material.filename,
                    previous_stems=recent_stems[-5:],
                )
                payload = normalize_question(raw)
            except MaasError as exc:
                failed.append({"node_id": node.id, "node_title": node.title, "reason": f"真实 AI 出题失败：{exc}"})
                continue
            except ValueError as exc:
                failed.append({"node_id": node.id, "node_title": node.title, "reason": f"题目格式无效：{exc}"})
                continue
            norm = _norm_stem(payload["stem"])
            if norm in existing_stems:
                failed.append({"node_id": node.id, "node_title": node.title, "reason": "生成的题干与卷内已有题目重复，已跳过"})
                continue
            q = GeneratedQuestion(
                session_id=sess.id,
                material_id=material.id,
                node_id=node.id,
                stem=payload["stem"],
                options=payload["options"],
                correct_index=payload["correct_index"],
                explanation=payload["explanation"],
                page_no=node.page_no,
                evidence_quote=node.evidence_quote,
                source="maas",
                model=maas_config().get("model") or None,
            )
            db.add(q)
            db.flush()
            db.add(SimulationItem(
                paper_id=paper.id,
                position=current_total + 1,
                question_id=q.id,
                material_id=material.id,
                node_id=node.id,
                node_title=node.title,
                material_filename=material.filename,
                page_no=node.page_no,
                evidence_quote=node.evidence_quote,
                stem=payload["stem"],
                options=payload["options"],
                correct_index=payload["correct_index"],
                explanation=payload["explanation"],
            ))
            db.commit()
            current_total += 1
            added += 1
            existing_stems.add(norm)
            recent_stems.append(payload["stem"])
            node_use[node.id] = node_use.get(node.id, 0) + 1
        paper = db.query(SimulationPaper).filter(SimulationPaper.id == pid).with_for_update().first()
        total = db.query(SimulationItem).filter(SimulationItem.paper_id == pid).count()
        paper.question_count = total
        paper.status = "ready" if total >= target else "preparing"
        db.commit()
        db.refresh(paper)
        shortfall = max(0, target - total)
        return {
            "generating": False,
            "added": added,
            "failed": failed,
            "shortfall": shortfall,
            "shortfall_note": (
                f"当前范围内可生成的有效题目不足：目标 {target} 题，现有 {total} 题，缺少 {shortfall} 题；"
                "未越出考试范围补题。可先在各考点练习出题或调整范围。"
                if shortfall
                else ""
            ),
            "paper": _simulation_payload(db, paper),
        }
    finally:
        lock.release()


@app.post("/api/simulations/{pid}/start")
def start_simulation(pid: str, request: Request, db: Session = Depends(get_db)):
    sess = _require_session(request, db)
    paper = _owned_simulation(db, sess, pid, lock=True)
    if paper.status == "submitted":
        raise HTTPException(status_code=409, detail="该试卷已交卷")
    if paper.status == "draft":
        return _simulation_payload(db, paper)
    target = paper.target_count or paper.question_count or 0
    if paper.status == "preparing" or paper.question_count < target:
        raise HTTPException(
            status_code=409,
            detail=f"题目尚未准备完成：已有 {paper.question_count} 道，还需准备 {max(0, target - paper.question_count)} 道。",
        )
    now = datetime.datetime.utcnow()
    paper.status = "draft"
    paper.started_at = now
    paper.deadline_at = now + datetime.timedelta(minutes=paper.duration_minutes)
    db.commit()
    db.refresh(paper)
    return _simulation_payload(db, paper)


@app.delete("/api/simulations/{pid}")
def delete_simulation(pid: str, request: Request, db: Session = Depends(get_db)):
    sess = _require_session(request, db)
    paper = _owned_simulation(db, sess, pid, lock=True)
    if paper.status not in ("preparing", "ready"):
        raise HTTPException(status_code=409, detail="仅可放弃尚未开始的模拟卷")
    db.query(SimulationItem).filter(SimulationItem.paper_id == paper.id).delete()
    db.delete(paper)
    db.commit()
    return {"deleted": True}


@app.post("/api/simulations/{pid}/answers")
def save_simulation_answer(pid: str, body: SimulationAnswerIn, request: Request, db: Session = Depends(get_db)):
    sess = _require_session(request, db)
    paper = _owned_simulation(db, sess, pid, lock=True)
    if paper.status in ("preparing", "ready"):
        raise HTTPException(status_code=409, detail="考试尚未开始，请先开始考试")
    if paper.status == "draft" and datetime.datetime.utcnow() >= paper.deadline_at:
        _finalize_simulation(db, paper)
        db.commit()
        db.refresh(paper)
        return {"saved": False, "submitted": True, "paper": _simulation_payload(db, paper)}
    if paper.status == "submitted":
        return {"saved": False, "submitted": True, "paper": _simulation_payload(db, paper)}
    item = (
        db.query(SimulationItem)
        .filter(SimulationItem.paper_id == paper.id, SimulationItem.id == body.item_id)
        .first()
    )
    if not item:
        raise HTTPException(status_code=404, detail="题目不属于本试卷")
    if not 0 <= body.selected_index < len(item.options or []):
        raise HTTPException(status_code=422, detail="选项不存在")
    item.selected_index = body.selected_index
    item.answered_at = datetime.datetime.utcnow()
    db.commit()
    return {"saved": True, "submitted": False, "paper": _simulation_payload(db, paper)}


@app.post("/api/simulations/{pid}/submit")
def submit_simulation(pid: str, request: Request, db: Session = Depends(get_db)):
    sess = _require_session(request, db)
    paper = _owned_simulation(db, sess, pid, lock=True)
    if paper.status in ("preparing", "ready"):
        raise HTTPException(status_code=409, detail="考试尚未开始，无法交卷")
    if paper.status != "submitted":
        _finalize_simulation(db, paper)
        db.commit()
        db.refresh(paper)
    return _simulation_payload(db, paper)


@app.get("/api/state")
def get_state(request: Request, db: Session = Depends(get_db)):
    sess = _require_session(request, db)
    return build_state_payload(sess, _attempt_dicts(db, sess.id))


@app.post("/api/attempts")
def submit_attempt(body: AttemptIn, request: Request, db: Session = Depends(get_db)):
    sess = _require_session(request, db)
    _ensure_seeded(db)

    existing = (
        db.query(Attempt)
        .filter(Attempt.session_id == sess.id, Attempt.submission_id == body.submissionId)
        .first()
    )
    if existing:
        return {
            "saved": True,
            "duplicate": True,
            "judgement": existing.judgement,
            "state": build_state_payload(sess, _attempt_dicts(db, sess.id)),
        }

    q = db.query(Question).filter(Question.id == body.questionId).first()
    if not q:
        raise HTTPException(status_code=404, detail="question not found")

    judge = score({"kind": q.kind, "answer_value": q.answer_value}, body.rawAnswer)
    correct = bool(judge.get("correct", judge.get("verdict") == "correct"))

    attempt = Attempt(
        session_id=sess.id,
        question_id=q.id,
        step=body.step,
        point_id=q.point_id,
        raw_answer=body.rawAnswer,
        used_hint=body.usedHint,
        correct=correct,
        judgement=judge,
        submission_id=body.submissionId,
    )
    db.add(attempt)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = (
            db.query(Attempt)
            .filter(Attempt.session_id == sess.id, Attempt.submission_id == body.submissionId)
            .first()
        )
        return {
            "saved": True,
            "duplicate": True,
            "judgement": existing.judgement if existing else judge,
            "state": build_state_payload(sess, _attempt_dicts(db, sess.id)),
        }

    return {
        "saved": True,
        "duplicate": False,
        "judgement": judge,
        "state": build_state_payload(sess, _attempt_dicts(db, sess.id)),
    }


@app.post("/api/session/reset")
def reset_session(request: Request, db: Session = Depends(get_db)):
    sess = _require_session(request, db)
    db.query(Attempt).filter(Attempt.session_id == sess.id).delete()
    sess.budget = 15
    db.commit()
    return build_state_payload(sess, _attempt_dicts(db, sess.id))


@app.post("/api/session/budget")
def set_budget(body: BudgetIn, request: Request, db: Session = Depends(get_db)):
    sess = _require_session(request, db)
    if body.budget in (10, 15):
        sess.budget = body.budget
        db.commit()
    return build_state_payload(sess, _attempt_dicts(db, sess.id))


# ---------------- 材料导入 / 知识地图 ----------------

def _pdf_dir() -> str:
    os.makedirs(PDF_STORAGE_DIR, exist_ok=True)
    return PDF_STORAGE_DIR


def _material_source_path(material: Material) -> str | None:
    if not material.source_key:
        return None
    return os.path.join(PDF_STORAGE_DIR, os.path.basename(material.source_key))


def _save_material_source(material: Material, data: bytes) -> None:
    directory = _pdf_dir()
    key = f"{material.id}.pdf"
    path = os.path.join(directory, key)
    tmp = path + ".tmp"
    with open(tmp, "wb") as fh:
        fh.write(data)
    os.replace(tmp, path)
    material.source_key = key
    material.source_size = len(data)
    material.source_saved_at = datetime.datetime.utcnow()


def _material_imported_pages(db: Session, material: Material) -> list[int]:
    rows = (
        db.query(MaterialPage.page_no)
        .filter(MaterialPage.material_id == material.id)
        .order_by(MaterialPage.page_no.asc())
        .all()
    )
    return sorted({int(row[0]) for row in rows})


def _normalized_shared_pages(material: Material) -> list[int] | None:
    raw = getattr(material, "shared_pages", None)
    if not raw:
        return None
    pages: set[int] = set()
    for value in raw:
        try:
            pages.add(int(value))
        except (TypeError, ValueError):
            continue
    return sorted(pages) or None


def _source_access(db: Session, sess: DemoSession, mid: str, page_no: int | None = None):
    """原件入口权限：所有者全量；共享者仅允许已确认的共享页；旧材料范围未知则拒绝。"""
    material = db.query(Material).filter(Material.id == mid).first()
    if not material:
        raise HTTPException(status_code=404, detail="material not found")
    if material.session_id == sess.id:
        return material, None
    if material.share_status != "confirmed":
        raise HTTPException(status_code=404, detail="material not found")
    shared = _normalized_shared_pages(material)
    if not shared:
        raise HTTPException(
            status_code=409,
            detail="共享范围未确认：该材料为旧共享记录，所有者需先确认共享页码，其他用户暂不能读取原件。",
        )
    if page_no is not None and page_no not in shared:
        raise HTTPException(status_code=403, detail="该页不在共享范围内。")
    return material, shared


@app.post("/api/materials/upload")
async def upload_material(
    request: Request,
    file: UploadFile = File(...),
    mode: str = Form("auto"),
    start_page: int | None = Form(None),
    end_page: int | None = Form(None),
    db: Session = Depends(get_db),
):
    sess = _require_session(request, db)
    if mode not in ("auto", "maas", "sample"):
        raise HTTPException(status_code=422, detail="未知提取模式。")

    data = await file.read()
    if not data:
        raise HTTPException(status_code=422, detail="未提取到文字：文件为空，未生成考点。")
    try:
        pages, total_pages, page_start, page_end = extract_pdf_pages(
            data, start_page or 1, end_page
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except Exception:
        raise HTTPException(status_code=422, detail="未提取到文字：无法解析该 PDF（可能不是有效的 PDF）。")
    _ctrl = {c: None for c in range(0x20) if chr(c) not in "\t\n\r"}
    texts = [(p or "").translate(_ctrl) for p in pages]
    if not any(t.strip() for t in texts):
        raise HTTPException(
            status_code=422,
            detail="未提取到文字（可能是扫描版 PDF、缺少文字层），未生成考点。",
        )

    if mode == "sample":
        method, is_real = "sample", False
    elif mode == "maas":
        from .config import maas_configured

        if not maas_configured():
            raise HTTPException(
                status_code=503,
                detail="真实 AI 模式不可用：未配置 MAAS_BASE_URL / MAAS_API_KEY / MAAS_MODEL。未生成考点，未回退样例。",
            )
        method, is_real = "maas", True
    else:
        method, is_real = extraction_mode()

    max_pages = 20
    if method == "maas" and len(texts) > max_pages:
        raise HTTPException(
            status_code=422,
            detail=(
                f"真实 AI 单次最多处理 {max_pages} 页（该 PDF 共 {total_pages} 页）。"
                "请填写起始页/结束页，例如 1–20，再上传；原 PDF 页码会保留。"
            ),
        )

    page_numbers = list(range(page_start, page_end + 1))
    sha = hashlib.sha256(data).hexdigest()
    existing = None
    if page_start == 1 and page_end == total_pages:
        existing = (
            db.query(Material)
            .filter(
                Material.session_id == sess.id,
                Material.sha256 == sha,
                Material.status == "ok",
                Material.extraction_method == method,
                Material.page_count == total_pages,
            )
            .order_by(Material.created_at.desc())
            .first()
        )
    if existing:
        if not existing.source_key or not os.path.exists(_material_source_path(existing) or ""):
            _save_material_source(existing, data)
        sess.current_material_id = existing.id
        db.commit()
        payload = build_material_state(db, existing, sess, _attempt_dicts(db, sess.id))
        payload["reused"] = True
        payload["extraction_stats"] = None
        return payload

    stats = None
    if method == "maas":
        try:
            nodes_c, edges_c, stats = extract_candidates_real(texts, page_numbers)
        except MaasError as exc:
            raise HTTPException(
                status_code=502,
                detail=f"真实 AI 提取失败：{exc}。未生成考点，未回退样例。",
            )
        except ValueError as exc:
            raise HTTPException(
                status_code=502,
                detail=f"真实 AI 提取失败：{exc}。未生成考点，未回退样例。",
            )
        except Exception:
            raise HTTPException(
                status_code=502,
                detail="真实 AI 提取失败：模型或网络异常，未生成考点。可缩小页码范围或稍后重试。",
            )
        if not nodes_c:
            raise HTTPException(
                status_code=422,
                detail="真实 AI 返回的考点均未通过页内引文核验（页码不存在或引文与原文不一致），未生成地图。可重试。",
            )
    else:
        nodes_c, edges_c = extract_candidates(texts, page_numbers)

    material = Material(
        session_id=sess.id,
        filename=_clean_filename(file.filename),
        page_count=total_pages,
        sha256=sha,
        extraction_method=method,
        is_real_ai=is_real,
        status="ok",
    )
    db.add(material)
    db.flush()
    _save_material_source(material, data)

    for page_no, t in zip(page_numbers, texts):
        db.add(MaterialPage(material_id=material.id, page_no=page_no, text=t))

    key_to_id: dict[str, str] = {}
    for n in nodes_c:
        mn = MapNode(
            material_id=material.id,
            key=n["key"],
            title=n["title"],
            ability_goal=n["ability_goal"],
            page_no=n["page_no"],
            evidence_quote=n["evidence_quote"],
            evidence_verified=n["evidence_verified"],
            legacy_point_id=n["legacy_point_id"],
            is_new=n["is_new"],
        )
        db.add(mn)
        db.flush()
        key_to_id[n["key"]] = mn.id

    for e in edges_c:
        db.add(MapEdge(
            material_id=material.id,
            from_node_id=key_to_id[e["from_key"]],
            to_node_id=key_to_id[e["to_key"]],
            suggested=True,
            confirmed=False,
        ))

    sess.current_material_id = material.id
    db.commit()
    db.refresh(material)
    payload = build_material_state(db, material, sess, _attempt_dicts(db, sess.id))
    payload["reused"] = False
    payload["extraction_stats"] = stats
    return payload


def _render_pdf_page_png(path: str, page_no: int) -> bytes:
    import pymupdf

    doc = pymupdf.open(path)
    try:
        if page_no < 1 or page_no > doc.page_count:
            raise ValueError("page out of range")
        pix = doc[page_no - 1].get_pixmap(matrix=pymupdf.Matrix(2, 2), alpha=False)
        return pix.tobytes("png")
    finally:
        doc.close()


def _shared_pdf_bytes(path: str, total_pages: int, shared_pages: list[int]) -> bytes:
    """生成共享范围 PDF：保留原 PDF 物理页数；未共享页留空并标注，不泄露内容。"""
    import pymupdf

    src = pymupdf.open(path)
    out = pymupdf.open()
    allowed = set(shared_pages)
    try:
        if total_pages <= 0:
            raise ValueError("empty pdf")
        width = src[0].rect.width
        height = src[0].rect.height
        for page_no in range(1, total_pages + 1):
            if page_no in allowed and page_no <= src.page_count:
                out.insert_pdf(src, from_page=page_no - 1, to_page=page_no - 1)
            else:
                page = out.new_page(width=width, height=height)
                page.insert_text(
                    (36, 36),
                    f"Not shared / original PDF page {page_no}",
                    fontsize=10,
                )
        out.set_metadata({"title": "能考共享范围 PDF", "subject": "仅含共享页码"})
        return out.tobytes()
    finally:
        src.close()
        out.close()


@app.get("/api/materials/{mid}/source")
def get_material_source(mid: str, request: Request, db: Session = Depends(get_db)):
    sess = _require_session(request, db)
    material, shared_pages = _source_access(db, sess, mid)
    path = _material_source_path(material)
    if not path or not os.path.exists(path):
        raise HTTPException(
            status_code=404,
            detail="原件不可用：该材料未保存原始 PDF。材料所有者可重新上传原文件。",
        )
    if shared_pages is not None:
        try:
            limited = _shared_pdf_bytes(path, material.page_count, shared_pages)
        except ImportError:
            raise HTTPException(status_code=503, detail="原件下载不可用：服务端缺少 PyMuPDF。")
        except Exception:
            raise HTTPException(status_code=500, detail="共享范围 PDF 生成失败，请重试。")
        return Response(
            content=limited,
            media_type="application/pdf",
            headers={
                "Content-Disposition": f"inline; filename*=UTF-8''{quote(material.filename)}",
                "Cache-Control": "private, max-age=60",
            },
        )
    return FileResponse(
        path,
        media_type="application/pdf",
        filename=material.filename,
        content_disposition_type="inline",
    )


@app.get("/api/materials/{mid}/pages/{page_no}/preview.png")
def preview_material_page(mid: str, page_no: int, request: Request, db: Session = Depends(get_db)):
    sess = _require_session(request, db)
    material, _shared_pages = _source_access(db, sess, mid, page_no)
    if not 1 <= page_no <= material.page_count:
        raise HTTPException(status_code=422, detail=f"页码应在 1–{material.page_count} 之间。")
    path = _material_source_path(material)
    if not path or not os.path.exists(path):
        raise HTTPException(
            status_code=404,
            detail="原件不可用：该材料未保存原始 PDF。材料所有者可重新上传原文件。",
        )
    try:
        png = _render_pdf_page_png(path, page_no)
    except ImportError:
        raise HTTPException(status_code=503, detail="原件预览不可用：服务端缺少 PyMuPDF。")
    except Exception:
        raise HTTPException(status_code=500, detail="原件预览渲染失败，请重试。")
    return Response(
        content=png,
        media_type="image/png",
        headers={"Cache-Control": "private, max-age=300"},
    )


@app.post("/api/materials/{mid}/source")
async def upload_material_source(
    mid: str,
    request: Request,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    sess = _require_session(request, db)
    material = _own_material(db, sess, mid)
    data = await file.read()
    if not data:
        raise HTTPException(status_code=422, detail="文件为空。")
    sha = hashlib.sha256(data).hexdigest()
    if not material.sha256 or sha != material.sha256:
        raise HTTPException(
            status_code=409,
            detail="文件摘要与材料记录不一致，未绑定；请上传与该材料相同的原始 PDF。",
        )
    try:
        import pymupdf

        doc = pymupdf.open(stream=data, filetype="pdf")
        total = doc.page_count
        doc.close()
    except Exception:
        raise HTTPException(status_code=422, detail="无法解析该 PDF。")
    if total != material.page_count:
        raise HTTPException(
            status_code=409,
            detail=f"页数与材料记录不一致（应为 {material.page_count} 页，当前 {total} 页），未绑定。",
        )
    _save_material_source(material, data)
    db.commit()
    db.refresh(material)
    return {
        "saved": True,
        "material_id": material.id,
        "source_available": True,
        "source_saved_at": material.source_saved_at.isoformat() if material.source_saved_at else None,
        "state": build_material_state(db, material, sess, _attempt_dicts(db, sess.id)),
    }


@app.get("/api/materials")
def list_materials(request: Request, db: Session = Depends(get_db)):
    sess = _require_session(request, db)
    rows = (
        db.query(Material)
        .filter(Material.session_id == sess.id)
        .order_by(Material.created_at.asc(), Material.id.asc())
        .all()
    )
    out = []
    for m in rows:
        cnt = db.query(MapNode).filter(MapNode.material_id == m.id).count()
        course = db.query(Course).filter(Course.id == m.course_id).first() if m.course_id else None
        exam_ids = [row.exam_id for row in db.query(ExamMaterial).filter(ExamMaterial.material_id == m.id).all()]
        out.append({
            "id": m.id,
            "filename": m.filename,
            "page_count": m.page_count,
            "extraction_method": m.extraction_method,
            "is_real_ai": m.is_real_ai,
            "node_count": cnt,
            "is_current": m.id == sess.current_material_id,
            "is_owner": m.session_id == sess.id,
            "share_status": m.share_status,
            "course_id": m.course_id,
            "course_name": course.name if course else "",
            "exam_ids": exam_ids,
        })
    return {"materials": out}


@app.get("/api/materials/{mid}/state")
def material_state(mid: str, request: Request, db: Session = Depends(get_db)):
    sess = _require_session(request, db)
    m = _viewable_material(db, sess, mid)
    return build_material_state(db, m, sess, _attempt_dicts(db, sess.id))


@app.post("/api/materials/{mid}/activate")
def activate_material(mid: str, request: Request, db: Session = Depends(get_db)):
    sess = _require_session(request, db)
    m = _own_material(db, sess, mid)
    sess.current_material_id = m.id
    db.commit()
    return build_material_state(db, m, sess, _attempt_dicts(db, sess.id))


@app.post("/api/map-edges/{eid}/confirm")
def confirm_edge(eid: str, body: ConfirmIn, request: Request, db: Session = Depends(get_db)):
    sess = _require_session(request, db)
    edge = db.query(MapEdge).filter(MapEdge.id == eid).first()
    if not edge:
        raise HTTPException(status_code=404, detail="edge not found")
    m = _own_material(db, sess, edge.material_id)
    edge.confirmed = body.confirmed
    db.commit()
    return build_material_state(db, m, sess, _attempt_dicts(db, sess.id))


@app.delete("/api/map-edges/{eid}")
def delete_edge(eid: str, request: Request, db: Session = Depends(get_db)):
    sess = _require_session(request, db)
    edge = db.query(MapEdge).filter(MapEdge.id == eid).first()
    if not edge:
        raise HTTPException(status_code=404, detail="edge not found")
    m = _own_material(db, sess, edge.material_id)
    db.delete(edge)
    db.commit()
    return build_material_state(db, m, sess, _attempt_dicts(db, sess.id))

# ---------------- AI 出题 / 作答 ----------------

def _page_text(db: Session, material_id: str, page_no: int) -> str:
    page = (
        db.query(MaterialPage)
        .filter(MaterialPage.material_id == material_id, MaterialPage.page_no == page_no)
        .first()
    )
    return page.text if page else ""


def _question_public(q: GeneratedQuestion, attempt: NodeAttempt | None = None, page_text: str | None = None) -> dict:
    data = {
        "id": q.id,
        "stem": q.stem,
        "options": q.options or [],
        "page_no": q.page_no,
        "evidence_quote": q.evidence_quote,
        "node_id": q.node_id,
        "material_id": q.material_id,
        "source": q.source,
        "model": q.model,
        "quality_status": q.quality_status or "ok",
        "quality_note": {
            "ok": "仅通过结构与引用检查，不代表学科正确性已审核",
            "needs_review": "待复核：不进入正式演示的新试卷，历史保留",
            "rejected": "已标记不推荐：不进入新练习/新试卷，历史保留",
        }.get(q.quality_status or "ok", ""),
        "created_at": q.created_at.isoformat() if q.created_at else None,
        "page_text": page_text,
        "answered": bool(attempt),
    }
    if attempt:
        data.update({
            "selected_index": attempt.selected_index,
            "correct": bool(attempt.correct),
            "correct_index": q.correct_index,
            "explanation": q.explanation,
            "answered_at": attempt.created_at.isoformat() if attempt.created_at else None,
        })
    return data


def _attempt_for_question(db: Session, session_id: str, question_id: str) -> NodeAttempt | None:
    return (
        db.query(NodeAttempt)
        .filter(NodeAttempt.session_id == session_id, NodeAttempt.question_id == question_id)
        .order_by(NodeAttempt.created_at.asc(), NodeAttempt.id.asc())
        .first()
    )


@app.post("/api/materials/{mid}/nodes/{nid}/questions")
def generate_node_question(mid: str, nid: str, request: Request, db: Session = Depends(get_db)):
    sess = _require_session(request, db)
    m = _viewable_material(db, sess, mid)
    node = (
        db.query(MapNode)
        .filter(MapNode.id == nid, MapNode.material_id == m.id)
        .first()
    )
    if not node:
        raise HTTPException(status_code=404, detail="node not found")
    page_text = _page_text(db, m.id, node.page_no)
    if not page_text.strip():
        raise HTTPException(status_code=422, detail="该考点所在页缺少原文，无法出题。")
    if not maas_configured():
        raise HTTPException(
            status_code=503,
            detail="真实 AI 出题不可用：未配置 MAAS_BASE_URL / MAAS_API_KEY / MAAS_MODEL。未生成题目，可重试。",
        )
    previous_stems = [
        row[0]
        for row in db.query(GeneratedQuestion.stem)
        .filter(
            GeneratedQuestion.session_id == sess.id,
            GeneratedQuestion.node_id == node.id,
        )
        .order_by(GeneratedQuestion.created_at.desc(), GeneratedQuestion.id.desc())
        .limit(5)
        .all()
    ]
    recent_rows = (
        db.query(GeneratedQuestion.stem, GeneratedQuestion.options)
        .filter(
            GeneratedQuestion.session_id == sess.id,
            GeneratedQuestion.node_id == node.id,

        )
        .order_by(GeneratedQuestion.created_at.desc(), GeneratedQuestion.id.desc())
        .limit(20)
        .all()
    )
    existing_stems = {_norm_stem(r[0]) for r in recent_rows}
    existing_option_keys = {_norm_options(r[1]) for r in recent_rows}
    payload = None
    max_tries = 3
    for _attempt in range(max_tries):
        try:
            raw = maas.generate_question(
                node.title,
                node.ability_goal,
                node.page_no,
                node.evidence_quote,
                page_text,
                m.filename,
                previous_stems=previous_stems,
            )
            candidate = normalize_question(raw)
        except MaasError as exc:
            raise HTTPException(status_code=502, detail=f"真实 AI 出题失败：{exc}。未生成题目，可重试。")
        except ValueError as exc:
            raise HTTPException(status_code=502, detail=f"真实 AI 出题失败：{exc}。未生成题目，可重试。")
        if _is_dup_question(candidate["stem"], candidate["options"], existing_stems, existing_option_keys):
            previous_stems = previous_stems + [candidate["stem"]]
            continue
        payload = candidate
        break
    if payload is None:
        raise HTTPException(
            status_code=422,
            detail="本次生成与已有题目重复（规范化后完全重复或仅选项重排），已阻止保存；请重试或换一个考点。",
        )

    q = GeneratedQuestion(
        session_id=sess.id,
        material_id=m.id,
        node_id=node.id,
        stem=payload["stem"],
        options=payload["options"],
        correct_index=payload["correct_index"],
        explanation=payload["explanation"],
        page_no=node.page_no,
        evidence_quote=node.evidence_quote,
        source="maas",
        model=maas_config().get("model") or None,
        quality_status="ok",
    )
    db.add(q)
    db.commit()
    db.refresh(q)
    return {
        "saved": True,
        "question": _question_public(q, None, page_text),
        "state": build_material_state(db, m, sess, _attempt_dicts(db, sess.id)),
    }


@app.get("/api/materials/{mid}/nodes/{nid}/questions")
def list_node_questions(mid: str, nid: str, request: Request, db: Session = Depends(get_db)):
    sess = _require_session(request, db)
    m = _viewable_material(db, sess, mid)
    node = db.query(MapNode).filter(MapNode.id == nid, MapNode.material_id == m.id).first()
    if not node:
        raise HTTPException(status_code=404, detail="node not found")
    page_text = _page_text(db, m.id, node.page_no)
    rows = (
        db.query(GeneratedQuestion)
        .filter(
            GeneratedQuestion.session_id == sess.id,
            GeneratedQuestion.material_id == m.id,
            GeneratedQuestion.node_id == node.id,
        )
        .order_by(GeneratedQuestion.created_at.desc(), GeneratedQuestion.id.desc())
        .all()
    )
    questions = [
        _question_public(q, _attempt_for_question(db, sess.id, q.id), page_text)
        for q in rows
    ]
    return {"node_id": node.id, "node_title": node.title, "page_no": node.page_no, "questions": questions}


@app.post("/api/questions/{qid}/answer")
def answer_node_question(qid: str, body: QuestionAnswerIn, request: Request, db: Session = Depends(get_db)):
    sess = _require_session(request, db)
    q = db.query(GeneratedQuestion).filter(GeneratedQuestion.id == qid).first()
    if not q or q.session_id != sess.id:
        raise HTTPException(status_code=404, detail="question not found")
    m = db.query(Material).filter(Material.id == q.material_id).first()
    if not m or (m.session_id != sess.id and m.share_status != "confirmed"):
        raise HTTPException(status_code=404, detail="material not found")
    if not 0 <= body.selectedIndex <= 3:
        raise HTTPException(status_code=422, detail="选项下标无效。")

    submission_id = body.submissionId or secrets.token_hex(16)
    existing = (
        db.query(NodeAttempt)
        .filter(NodeAttempt.session_id == sess.id, NodeAttempt.submission_id == submission_id)
        .first()
    )
    page_text = _page_text(db, m.id, q.page_no)
    if existing:
        return {
            "saved": True,
            "duplicate": True,
            "correct": bool(existing.correct),
            "correct_index": q.correct_index,
            "explanation": q.explanation,
            "page_no": q.page_no,
            "evidence_quote": q.evidence_quote,
            "page_text": page_text,
            "node_id": q.node_id,
            "material_id": q.material_id,
            "state": build_material_state(db, m, sess, _attempt_dicts(db, sess.id)),
        }

    prior_attempts = (
        db.query(NodeAttempt.id)
        .filter(NodeAttempt.session_id == sess.id, NodeAttempt.question_id == q.id)
        .count()
    )
    hint_history = (
        db.query(AssistantMessage.id)
        .filter(
            AssistantMessage.session_id == sess.id,
            AssistantMessage.question_id == q.id,
            AssistantMessage.mode == "hint",
            AssistantMessage.role == "assistant",
        )
        .count()
    )
    server_hint = hint_history > 0
    server_seen_explanation = prior_attempts > 0

    attempt = NodeAttempt(
        session_id=sess.id,
        material_id=m.id,
        node_id=q.node_id,
        question_id=q.id,
        selected_index=body.selectedIndex,
        correct=body.selectedIndex == q.correct_index,
        submission_id=submission_id,
        hint_used=bool(server_hint or body.hint_used),
        explanation_seen=bool(server_seen_explanation or body.explanation_seen),
        is_redo=bool(server_seen_explanation or body.is_redo),
    )
    db.add(attempt)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = (
            db.query(NodeAttempt)
            .filter(NodeAttempt.session_id == sess.id, NodeAttempt.submission_id == submission_id)
            .first()
        )
        return {
            "saved": True,
            "duplicate": True,
            "correct": bool(existing.correct) if existing else body.selectedIndex == q.correct_index,
            "correct_index": q.correct_index,
            "explanation": q.explanation,
            "page_no": q.page_no,
            "evidence_quote": q.evidence_quote,
            "page_text": page_text,
            "node_id": q.node_id,
            "material_id": q.material_id,
            "state": build_material_state(db, m, sess, _attempt_dicts(db, sess.id)),
        }

    return {
        "saved": True,
        "duplicate": False,
        "correct": body.selectedIndex == q.correct_index,
        "correct_index": q.correct_index,
        "explanation": q.explanation,
        "page_no": q.page_no,
        "evidence_quote": q.evidence_quote,
        "page_text": page_text,
        "node_id": q.node_id,
        "material_id": q.material_id,
        "state": build_material_state(db, m, sess, _attempt_dicts(db, sess.id)),
    }


# ---------------- 材料共享 / 课程 / 考试 ----------------

@app.post("/api/materials/{mid}/share")
def share_material(mid: str, body: ShareIn, request: Request, db: Session = Depends(get_db)):
    sess = _require_session(request, db)
    m = _own_material(db, sess, mid)
    action = body.action
    if action == "submit":
        if not body.course_id:
            raise HTTPException(status_code=422, detail="请选择要共享到的课程。")
        course = db.query(Course).filter(Course.id == body.course_id).first()
        if not course:
            raise HTTPException(status_code=404, detail="course not found")
        m.course_id = course.id
        m.share_status = "submitted"
        m.submitted_by_session_id = sess.id
        m.submitted_at = datetime.datetime.utcnow()
        m.confirmed_at = None
        m.shared_pages = _material_imported_pages(db, m) or None
    elif action == "confirm":
        if m.share_status != "submitted" or not m.course_id:
            raise HTTPException(status_code=422, detail="请先提交共享，再确认。")
        m.share_status = "confirmed"
        if not _normalized_shared_pages(m):
            imported = _material_imported_pages(db, m)
            if not imported:
                raise HTTPException(
                    status_code=422,
                    detail="该材料缺少已导入页码，无法确定共享范围；请重新上传原件后再共享。",
                )
            m.shared_pages = imported
        m.confirmed_at = datetime.datetime.utcnow()
    elif action == "retract":
        m.share_status = "personal"
        m.course_id = None
        m.submitted_by_session_id = None
        m.submitted_at = None
        m.confirmed_at = None
        m.shared_pages = None
    else:
        raise HTTPException(status_code=422, detail="未知共享操作。")
    db.commit()
    return build_material_state(db, m, sess, _attempt_dicts(db, sess.id))


@app.post("/api/materials/{mid}/exam")
def enroll_material_in_exam(
    mid: str, body: MaterialExamIn, request: Request, db: Session = Depends(get_db)
):
    """把本人材料明确纳入某个考试，无需先公开共享。"""
    sess = _require_session(request, db)
    m = _own_material(db, sess, mid)
    exam = db.query(Exam).filter(Exam.id == body.exam_id).first()
    if not exam or not exam_visible_to_session(db, sess, exam):
        raise HTTPException(status_code=404, detail="exam not found")
    exists = (
        db.query(ExamMaterial)
        .filter(ExamMaterial.exam_id == exam.id, ExamMaterial.material_id == m.id)
        .first()
    )
    if not exists:
        db.add(ExamMaterial(exam_id=exam.id, material_id=m.id))
        db.commit()
    return build_material_state(db, m, sess, _attempt_dicts(db, sess.id))


@app.delete("/api/materials/{mid}/exam/{eid}")
def unenroll_material_from_exam(
    mid: str, eid: str, request: Request, db: Session = Depends(get_db)
):
    sess = _require_session(request, db)
    m = _own_material(db, sess, mid)
    db.query(ExamMaterial).filter(
        ExamMaterial.exam_id == eid, ExamMaterial.material_id == m.id
    ).delete()
    db.commit()
    return build_material_state(db, m, sess, _attempt_dicts(db, sess.id))


def _exam_payload(db: Session, session: DemoSession, exam: Exam) -> dict:
    courses = (
        db.query(Course)
        .join(ExamCourse, ExamCourse.course_id == Course.id)
        .filter(ExamCourse.exam_id == exam.id)
        .order_by(Course.name.asc())
        .all()
    )
    ue = (
        db.query(UserExam)
        .filter(UserExam.session_id == session.id, UserExam.exam_id == exam.id)
        .first()
    )
    return {
        "id": exam.id,
        "name": exam.name,
        "description": exam.description or "",
        "scope_titles": list(exam.scope_titles or []),
        "courses": [{"id": c.id, "name": c.name} for c in courses],
        "visibility": exam.visibility or "personal",
        "is_public": (exam.visibility or "personal") == "public",
        "is_owner": exam.owner_session_id == session.id,
        "editable": (exam.visibility or "personal") == "personal"
        and (
            exam.owner_session_id == session.id
            or (
                exam.owner_session_id is None
                and db.query(UserExam)
                .filter(UserExam.session_id == session.id, UserExam.exam_id == exam.id)
                .first()
                is not None
            )
        ),
        "is_current": session.current_exam_id == exam.id,
        "settings": (
            {"exam_date": ue.exam_date, "daily_minutes": ue.daily_minutes}
            if ue
            else None
        ),
    }


def _exams_payload(db: Session, session: DemoSession) -> dict:
    exams = [
        e
        for e in db.query(Exam).order_by(Exam.name.asc()).all()
        if exam_visible_to_session(db, session, e)
    ]
    visible_ids = {e.id for e in exams}
    user_settings = (
        db.query(UserExam)
        .filter(UserExam.session_id == session.id, UserExam.exam_id.in_(visible_ids))
        .order_by(UserExam.created_at.asc())
        .all()
    )
    return {
        "exams": [_exam_payload(db, session, e) for e in exams],
        "current_exam_id": session.current_exam_id,
        "user_settings": [
            {
                "exam_id": u.exam_id,
                "exam_date": u.exam_date,
                "daily_minutes": u.daily_minutes,
            }
            for u in user_settings
        ],
    }


def _course_payload(
    db: Session,
    session: DemoSession,
    course: Course,
    exam: Exam | None = None,
    today: str | None = None,
) -> dict:
    materials = (
        db.query(Material)
        .filter(Material.course_id == course.id, Material.share_status == "confirmed")
        .order_by(Material.created_at.asc(), Material.id.asc())
        .all()
    )
    material_ids = [m.id for m in materials]
    material_by_id = {m.id: m for m in materials}
    page_text_by = {}
    if material_ids:
        page_text_by = {
            (row.material_id, row.page_no): row.text
            for row in db.query(MaterialPage)
            .filter(MaterialPage.material_id.in_(material_ids))
            .all()
        }
    nodes = []
    if material_ids:
        nodes = (
            db.query(MapNode)
            .filter(MapNode.material_id.in_(material_ids))
            .order_by(MapNode.page_no.asc(), MapNode.title.asc(), MapNode.id.asc())
            .all()
        )
    legacy_attempts = _attempt_dicts(db, session.id)
    status_map = build_node_status_map(db, session, nodes, legacy_attempts)
    exam_ctx = session_exam_context(db, session, course_id=course.id)

    exam_for_plan = exam
    if exam_for_plan is None and session.current_exam_id:
        exam_for_plan = db.query(Exam).filter(Exam.id == session.current_exam_id).first()
    exam_plan = None
    if exam_for_plan is not None:
        from .planning import build_exam_plan

        exam_plan = build_exam_plan(db, session, exam_for_plan, today=today)
    uses_exam_plan = bool(exam_plan and course.id in exam_plan["course_ids"])
    scope_titles = (
        set(exam_for_plan.scope_titles or []) if uses_exam_plan else set(exam_ctx["scope_titles"])
    )
    plan_budget = exam_plan["budget"] if uses_exam_plan else exam_ctx["budget"]
    plan_days = exam_plan["days"] if uses_exam_plan else exam_ctx["days"]

    def owner_label(material: Material) -> str:
        return "我" if material.session_id == session.id else f"访客 {material.session_id[:6]}"

    nodes_out = []
    in_scope_nodes = []
    for n in nodes:
        mat = material_by_id.get(n.material_id)
        st = status_map.get(n.id, {
            "status": "untested",
            "evidence": "尚未作答该考点题目",
            "history": [],
            "questions_count": 0,
        })
        in_scope = not scope_titles or n.title in scope_titles
        item = {
            "id": n.id,
            "material_id": n.material_id,
            "material_filename": mat.filename if mat else "",
            "submitter_label": owner_label(mat) if mat else "",
            "title": n.title,
            "ability_goal": n.ability_goal,
            "page_no": n.page_no,
            "evidence_quote": n.evidence_quote,
            "evidence_verified": n.evidence_verified,
            "page_text": page_text_by.get((n.material_id, n.page_no)),
            "legacy_point_id": n.legacy_point_id,
            "is_new": n.is_new,
            "status": st["status"],
            "evidence": st.get("evidence", ""),
            "errorPattern": st.get("errorPattern"),
            "statusRule": st.get("statusRule"),
            "streak": st.get("streak"),
            "recent_correct": st.get("recent_correct"),
            "recent_total": st.get("recent_total"),
            "last_practiced_at": st.get("last_practiced_at"),
            "history": st.get("history", []),
            "questions_count": st.get("questions_count", 0),
            "distinct_questions": st.get("distinct_questions"),
            "distinct_correct": st.get("distinct_correct"),
            "independent_questions": st.get("independent_questions"),
            "independent_correct": st.get("independent_correct"),
            "assisted_correct_questions": st.get("assisted_correct_questions"),
            "hint_attempts": st.get("hint_attempts"),
            "hint_correct": st.get("hint_correct"),
            "legacy_attempts": st.get("legacy_attempts"),
            "legacy_correct_questions": st.get("legacy_correct_questions"),
            "recovered_after_error": st.get("recovered_after_error"),
            "redo_attempts": st.get("redo_attempts"),
            "redo_correct": st.get("redo_correct"),
            "last_outcome": st.get("last_outcome"),
            "in_scope": in_scope,
        }
        nodes_out.append(item)
        if in_scope:
            in_scope_nodes.append({
                "id": n.id,
                "title": n.title,
                "status": st["status"],
                "ability_goal": n.ability_goal,
                "material_id": n.material_id,
                "material_filename": mat.filename if mat else "",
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

    title_by_id = {n.id: n.title for n in nodes}
    plan_node_ids = {n["id"] for n in in_scope_nodes}
    edges = []
    if material_ids:
        edges = (
            db.query(MapEdge)
            .filter(MapEdge.material_id.in_(material_ids))
            .order_by(MapEdge.id.asc())
            .all()
        )
    edges_out = [
        {
            "id": e.id,
            "from_node_id": e.from_node_id,
            "to_node_id": e.to_node_id,
            "fromTitle": title_by_id.get(e.from_node_id, ""),
            "toTitle": title_by_id.get(e.to_node_id, ""),
            "suggested": e.suggested,
            "confirmed": e.confirmed,
        }
        for e in edges
        if e.from_node_id in title_by_id and e.to_node_id in title_by_id
    ]
    plan_edges = [
        {"from": e.from_node_id, "to": e.to_node_id}
        for e in edges
        if e.confirmed and e.from_node_id in plan_node_ids and e.to_node_id in plan_node_ids
    ]
    if uses_exam_plan:
        from .planning import filter_plan_for_course

        plan = filter_plan_for_course(exam_plan, course.id)
        note = exam_plan["note"]
    else:
        plan = build_scope_plan(in_scope_nodes, plan_edges, plan_budget, plan_days, today=today)
        note = exam_ctx["plan_note"]
    if not materials:
        note += " 该课程暂无已确认共享资料；个人材料默认不公开。"
    elif scope_titles and not in_scope_nodes:
        note += " 考试范围未匹配到该课程的共享考点。"
    plan["note"] = note
    plan["plan_scope"] = plan.get("scope", "course")
    exam_plan_summary = None
    if uses_exam_plan:
        exam_plan_summary = {
            "exam_id": exam_for_plan.id,
            "exam_name": exam_for_plan.name,
            "budget": exam_plan["budget"],
            "total": exam_plan["total"],
            "days": exam_plan["days"],
            "groups": [
                {
                    "course_id": g["course_id"],
                    "course_name": g["course_name"],
                    "total": g["total"],
                    "task_count": g["fitted_count"] + g["deferred_count"],
                    "fitted_count": g["fitted_count"],
                    "deferred_count": g["deferred_count"],
                    "scheduled_count": g["scheduled_count"],
                    "scope_task_count": g["scope_task_count"],
                }
                for g in exam_plan["groups"]
            ],
        }

    materials_out = [
        {
            "id": m.id,
            "filename": m.filename,
            "page_count": m.page_count,
            "submitter_label": owner_label(m),
            "share_status": m.share_status,
            "confirmed_at": m.confirmed_at.isoformat() if m.confirmed_at else None,
            "is_owner": m.session_id == session.id,
        }
        for m in materials
    ]
    return {
        "course": {
            "id": course.id,
            "name": course.name,
            "description": course.description or "",
        },
        "materials": materials_out,
        "nodes": nodes_out,
        "edges": edges_out,
        "plan": plan,
        "plan_scope": plan.get("plan_scope", "course"),
        "exam_plan": exam_plan_summary,
        "plan_note": note,
        "exam": exam_ctx["exam"],
        "budget": plan_budget,
        "days": plan_days,
    }


@app.get("/api/courses")
def list_courses(request: Request, db: Session = Depends(get_db)):
    sess = _require_session(request, db)
    _ensure_seeded(db)
    out = []
    for c in db.query(Course).order_by(Course.name.asc()).all():
        materials = (
            db.query(Material)
            .filter(Material.course_id == c.id, Material.share_status == "confirmed")
            .all()
        )
        ids = [m.id for m in materials]
        node_count = 0
        if ids:
            node_count = db.query(MapNode).filter(MapNode.material_id.in_(ids)).count()
        out.append({
            "id": c.id,
            "name": c.name,
            "description": c.description or "",
            "confirmed_material_count": len(materials),
            "node_count": node_count,
        })
    return {"courses": out}


@app.get("/api/courses/{cid}")
def get_course(
    cid: str,
    request: Request,
    exam_id: str | None = None,
    today: str | None = None,
    db: Session = Depends(get_db),
):
    sess = _require_session(request, db)
    _ensure_seeded(db)
    course = db.query(Course).filter(Course.id == cid).first()
    if not course:
        raise HTTPException(status_code=404, detail="course not found")
    exam = None
    if exam_id:
        exam = db.query(Exam).filter(Exam.id == exam_id).first()
        if not exam or not exam_visible_to_session(db, sess, exam):
            raise HTTPException(status_code=404, detail="exam not found")
    return _course_payload(db, sess, course, exam=exam, today=today)


@app.get("/api/exams/{eid}/plan")
def get_exam_plan(
    eid: str,
    request: Request,
    today: str | None = None,
    db: Session = Depends(get_db),
):
    sess = _require_session(request, db)
    _ensure_seeded(db)
    exam = db.query(Exam).filter(Exam.id == eid).first()
    if not exam or not exam_visible_to_session(db, sess, exam):
        raise HTTPException(status_code=404, detail="exam not found")
    from .planning import build_exam_plan

    plan = build_exam_plan(db, sess, exam, today=today)
    return {"exam": _exam_payload(db, sess, exam), "plan": plan}


@app.get("/api/exams/{eid}/map")
def get_exam_map(eid: str, request: Request, db: Session = Depends(get_db)):
    sess = _require_session(request, db)
    _ensure_seeded(db)
    exam = db.query(Exam).filter(Exam.id == eid).first()
    if not exam or not exam_visible_to_session(db, sess, exam):
        raise HTTPException(status_code=404, detail="exam not found")
    from .planning import build_exam_map

    data = build_exam_map(db, sess, exam)
    if data is None:
        raise HTTPException(status_code=404, detail="exam not found")
    return data


@app.get("/api/exams")
def list_exams(request: Request, db: Session = Depends(get_db)):
    sess = _require_session(request, db)
    _ensure_seeded(db)
    return _exams_payload(db, sess)


@app.post("/api/exams")
def create_exam(body: ExamIn, request: Request, db: Session = Depends(get_db)):
    sess = _require_session(request, db)
    _ensure_seeded(db)
    name = body.name.strip()
    if not name:
        raise HTTPException(status_code=422, detail="考试名称不能为空。")
    if not 5 <= body.daily_minutes <= 180:
        raise HTTPException(status_code=422, detail="每日可用学习时间需在 5–180 分钟。")
    if body.exam_date:
        try:
            datetime.date.fromisoformat(body.exam_date)
        except ValueError:
            raise HTTPException(status_code=422, detail="考试日期格式应为 YYYY-MM-DD。")
    course_ids = list(dict.fromkeys(body.course_ids))
    if not course_ids:
        raise HTTPException(status_code=422, detail="至少选择一门课程。")
    courses = db.query(Course).filter(Course.id.in_(course_ids)).all()
    if len(courses) != len(course_ids):
        raise HTTPException(status_code=422, detail="存在无效课程。")
    exam = Exam(
        name=name,
        description=(body.description or "").strip(),
        scope_titles=[t.strip() for t in body.scope_titles if t.strip()],
        owner_session_id=sess.id,
        visibility="personal",
    )
    db.add(exam)
    db.flush()
    for c in courses:
        db.add(ExamCourse(exam_id=exam.id, course_id=c.id))
    ue = UserExam(
        session_id=sess.id,
        exam_id=exam.id,
        exam_date=body.exam_date,
        daily_minutes=body.daily_minutes,
    )
    db.add(ue)
    sess.current_exam_id = exam.id
    db.commit()
    return _exams_payload(db, sess)


@app.get("/api/exams/{eid}/detail")
def get_exam_detail(eid: str, request: Request, db: Session = Depends(get_db)):
    sess = _require_session(request, db)
    _ensure_seeded(db)
    exam = db.query(Exam).filter(Exam.id == eid).first()
    if not exam or not exam_visible_to_session(db, sess, exam):
        raise HTTPException(status_code=404, detail="exam not found")
    ue = (
        db.query(UserExam)
        .filter(UserExam.session_id == sess.id, UserExam.exam_id == exam.id)
        .first()
    )
    course_ids = [
        row.course_id
        for row in db.query(ExamCourse).filter(ExamCourse.exam_id == exam.id).all()
    ]
    is_public = (exam.visibility or "personal") == "public"
    is_owner = exam.owner_session_id == sess.id or (
        exam.owner_session_id is None and ue is not None
    )
    return {
        "id": exam.id,
        "name": exam.name,
        "description": exam.description or "",
        "exam_date": ue.exam_date if ue else None,
        "daily_minutes": ue.daily_minutes if ue else None,
        "course_ids": course_ids,
        "scope_titles": exam.scope_titles or [],
        "is_public": is_public,
        "editable": is_owner and not is_public,
    }


@app.put("/api/exams/{eid}")
def update_exam(eid: str, body: ExamUpdateIn, request: Request, db: Session = Depends(get_db)):
    sess = _require_session(request, db)
    _ensure_seeded(db)
    exam = db.query(Exam).filter(Exam.id == eid).first()
    if not exam or not exam_visible_to_session(db, sess, exam):
        raise HTTPException(status_code=404, detail="exam not found")
    if (exam.visibility or "personal") == "public":
        raise HTTPException(status_code=403, detail="公共考试不支持编辑，请创建自己的考试。")
    is_owner = exam.owner_session_id == sess.id or (
        exam.owner_session_id is None
        and db.query(UserExam)
        .filter(UserExam.session_id == sess.id, UserExam.exam_id == exam.id)
        .first()
        is not None
    )
    if not is_owner:
        raise HTTPException(status_code=403, detail="只能编辑自己创建的考试。")

    if body.name is not None:
        name = body.name.strip()
        if not name:
            raise HTTPException(status_code=422, detail="考试名称不能为空。")
        exam.name = name
    if body.description is not None:
        exam.description = body.description.strip()
    if body.scope_titles is not None:
        exam.scope_titles = [t.strip() for t in body.scope_titles if t.strip()]
    if body.exam_date:
        try:
            datetime.date.fromisoformat(body.exam_date)
        except ValueError:
            raise HTTPException(status_code=422, detail="考试日期格式应为 YYYY-MM-DD。")
    if body.daily_minutes is not None and not 5 <= body.daily_minutes <= 180:
        raise HTTPException(status_code=422, detail="每日可用学习时间需在 5–180 分钟。")

    if body.course_ids is not None:
        course_ids = list(dict.fromkeys(body.course_ids))
        if not course_ids:
            raise HTTPException(status_code=422, detail="至少选择一门课程。")
        courses = db.query(Course).filter(Course.id.in_(course_ids)).all()
        if len(courses) != len(course_ids):
            raise HTTPException(status_code=422, detail="存在无效课程。")
        db.query(ExamCourse).filter(ExamCourse.exam_id == exam.id).delete()
        for c in courses:
            db.add(ExamCourse(exam_id=exam.id, course_id=c.id))

    if body.exam_date is not None or body.daily_minutes is not None:
        ue = (
            db.query(UserExam)
            .filter(UserExam.session_id == sess.id, UserExam.exam_id == exam.id)
            .first()
        )
        if not ue:
            ue = UserExam(session_id=sess.id, exam_id=exam.id, daily_minutes=30)
            db.add(ue)
        if body.exam_date is not None:
            ue.exam_date = body.exam_date
        if body.daily_minutes is not None:
            ue.daily_minutes = body.daily_minutes
    db.commit()
    return _exams_payload(db, sess)


# ---------------- 错题回顾 / 学习助手 ----------------

@app.get("/api/mistakes")
def list_mistakes(request: Request, db: Session = Depends(get_db)):
    sess = _require_session(request, db)
    attempts = (
        db.query(NodeAttempt)
        .filter(NodeAttempt.session_id == sess.id)
        .order_by(NodeAttempt.created_at.asc(), NodeAttempt.id.asc())
        .all()
    )
    by_question: dict[str, list[NodeAttempt]] = {}
    for a in attempts:
        by_question.setdefault(a.question_id, []).append(a)

    wrong_qids = [
        qid for qid, rows in by_question.items() if any(not r.correct for r in rows)
    ]
    if not wrong_qids:
        return {"mistakes": [], "resolved": [], "total": 0, "resolved_total": 0}
    questions = (
        db.query(GeneratedQuestion)
        .filter(
            GeneratedQuestion.id.in_(wrong_qids),
            GeneratedQuestion.session_id == sess.id,
        )
        .all()
    )
    qmap = {q.id: q for q in questions}
    material_ids = {q.material_id for q in questions}
    node_ids = {q.node_id for q in questions}
    materials = (
        db.query(Material).filter(Material.id.in_(material_ids)).all() if material_ids else []
    )
    mmap = {m.id: m for m in materials}
    nodes = db.query(MapNode).filter(MapNode.id.in_(node_ids)).all() if node_ids else []
    nmap = {n.id: n for n in nodes}
    courses = {c.id: c for c in db.query(Course).all()}
    status_map = build_node_status_map(db, sess, nodes, _attempt_dicts(db, sess.id))

    open_items: list[dict] = []
    resolved_items: list[dict] = []
    for qid in wrong_qids:
        q = qmap.get(qid)
        rows = by_question.get(qid) or []
        if not q or not rows:
            continue
        m = mmap.get(q.material_id)
        if not m or (m.session_id != sess.id and m.share_status != "confirmed"):
            continue
        node = nmap.get(q.node_id)
        course = courses.get(m.course_id) if m.course_id else None
        st = status_map.get(q.node_id, {})
        last_wrong = next((r for r in reversed(rows) if not r.correct), None)
        latest = rows[-1]
        if last_wrong is None:
            continue
        base = {
            "question_id": q.id,
            "material_id": q.material_id,
            "material_filename": m.filename,
            "node_id": q.node_id,
            "node_title": node.title if node else "",
            "page_no": q.page_no,
            "evidence_quote": q.evidence_quote,
            "course_id": course.id if course else None,
            "course_name": course.name if course else None,
            "stem": q.stem,
            "options": q.options or [],
            "correct_index": q.correct_index,
            "explanation": q.explanation,
            "attempt_count": len(rows),
            "node_status": st.get("status", "untested"),
            "node_evidence": st.get("evidence", ""),
        }
        if latest.correct:
            resolved_items.append({
                **base,
                "selected_index": last_wrong.selected_index,
                "correct": True,
                "resolved": True,
                "resolved_selected_index": latest.selected_index,
                "resolved_at": latest.created_at.isoformat() if latest.created_at else None,
                "wrong_at": last_wrong.created_at.isoformat() if last_wrong.created_at else None,
            })
        else:
            open_items.append({
                **base,
                "selected_index": latest.selected_index,
                "correct": False,
                "resolved": False,
                "resolved_selected_index": None,
                "resolved_at": None,
                "wrong_at": latest.created_at.isoformat() if latest.created_at else None,
            })
    open_items.sort(key=lambda x: x.get("wrong_at") or "", reverse=True)
    resolved_items.sort(key=lambda x: x.get("resolved_at") or "", reverse=True)
    return {
        "mistakes": open_items,
        "resolved": resolved_items,
        "total": len(open_items),
        "resolved_total": len(resolved_items),
    }


def _assistant_public(msg: AssistantMessage) -> dict:
    return {
        "id": msg.id,
        "role": msg.role,
        "mode": msg.mode or "ask",
        "content": msg.content,
        "citations": msg.citations or [],
        "detail": msg.detail or {},
        "supported": msg.supported,
        "model": msg.model,
        "created_at": msg.created_at.isoformat() if msg.created_at else None,
    }


def _assistant_node(db: Session, sess: DemoSession, mid: str, nid: str):
    m = _viewable_material(db, sess, mid)
    node = db.query(MapNode).filter(MapNode.id == nid, MapNode.material_id == m.id).first()
    if not node:
        raise HTTPException(status_code=404, detail="node not found")
    return m, node


@app.get("/api/materials/{mid}/nodes/{nid}/assistant")
def list_assistant(mid: str, nid: str, request: Request, db: Session = Depends(get_db)):
    sess = _require_session(request, db)
    m, node = _assistant_node(db, sess, mid, nid)
    rows = (
        db.query(AssistantMessage)
        .filter(
            AssistantMessage.session_id == sess.id,
            AssistantMessage.material_id == m.id,
            AssistantMessage.node_id == node.id,
        )
        .order_by(AssistantMessage.created_at.asc(), AssistantMessage.id.asc())
        .all()
    )
    return {
        "node_id": node.id,
        "node_title": node.title,
        "messages": [_assistant_public(x) for x in rows],
    }


@app.post("/api/materials/{mid}/nodes/{nid}/assistant")
def ask_assistant(
    mid: str,
    nid: str,
    body: AssistantAskIn,
    request: Request,
    db: Session = Depends(get_db),
):
    sess = _require_session(request, db)
    m, node = _assistant_node(db, sess, mid, nid)
    mode = (body.mode or "ask").strip().lower()
    if mode not in ("ask", "hint", "explain"):
        raise HTTPException(status_code=422, detail="未知的助手模式。")
    hint_level = max(1, min(3, int(body.hint_level or 1)))
    target_question = None
    if body.question_id:
        target_question = (
            db.query(GeneratedQuestion)
            .filter(GeneratedQuestion.id == body.question_id)
            .first()
        )
        if (
            not target_question
            or target_question.session_id != sess.id
            or target_question.material_id != m.id
            or target_question.node_id != node.id
        ):
            raise HTTPException(status_code=404, detail="question not found")
    question = (body.question or "").strip()
    if mode in ("ask", "explain") and not question:
        raise HTTPException(status_code=422, detail="请输入内容后再提交。")
    if mode == "ask" and len(question) > 500:
        raise HTTPException(status_code=422, detail="问题请控制在 500 字以内。")
    if mode == "explain" and len(question) > 1000:
        raise HTTPException(status_code=422, detail="你的讲解请控制在 1000 字以内。")

    drafts = (
        db.query(SimulationPaper)
        .filter(
            SimulationPaper.session_id == sess.id,
            SimulationPaper.status == "draft",
        )
        .all()
    )
    for paper in drafts:
        if (
            db.query(SimulationItem.id)
            .filter(
                SimulationItem.paper_id == paper.id,
                SimulationItem.node_id == node.id,
            )
            .first()
        ):
            raise HTTPException(
                status_code=409,
                detail="模拟考试进行中，交卷前不开放该考点的提问、提示或讲解。",
            )

    page_rows = (
        db.query(MaterialPage)
        .filter(MaterialPage.material_id == m.id)
        .order_by(MaterialPage.page_no.asc())
        .all()
    )
    pages = [p.text for p in page_rows]
    page_numbers = [p.page_no for p in page_rows]
    if not pages:
        raise HTTPException(status_code=422, detail="该材料缺少原文，无法回答。")
    if not maas_configured():
        raise HTTPException(
            status_code=503,
            detail="学习助手不可用：未配置 MAAS_BASE_URL / MAAS_API_KEY / MAAS_MODEL。未生成回答，可重试。",
        )

    model_name = maas_config().get("model") or None
    try:
        if mode == "hint":
            previous_hints = [
                row.content
                for row in db.query(AssistantMessage)
                .filter(
                    AssistantMessage.session_id == sess.id,
                    AssistantMessage.material_id == m.id,
                    AssistantMessage.node_id == node.id,
                    AssistantMessage.mode == "hint",
                    AssistantMessage.role == "assistant",
                )
                .order_by(AssistantMessage.created_at.desc(), AssistantMessage.id.desc())
                .limit(3)
                .all()
            ][::-1]
            raw = maas.hint_material(
                node.title,
                node.ability_goal,
                node.page_no,
                node.evidence_quote,
                pages,
                m.filename,
                level=hint_level,
                previous_hints=previous_hints,
                page_numbers=page_numbers,
                question_stem=target_question.stem if target_question else "",
                question_options=list(target_question.options or []) if target_question else None,
            )
            payload = normalize_hint(raw, pages, hint_level, page_numbers)
            user_content = f"学习提示（第 {hint_level} 级）"
            assistant_content = payload["hint"]
        elif mode == "explain":
            raw = maas.explain_material(
                question,
                node.title,
                node.page_no,
                node.evidence_quote,
                pages,
                m.filename,
                page_numbers=page_numbers,
            )
            payload = normalize_explain(raw, pages, page_numbers)
            user_content = question
            assistant_content = payload["summary"] or "学习反馈"
        else:
            raw = maas.ask_material(
                question,
                node.title,
                node.page_no,
                node.evidence_quote,
                pages,
                m.filename,
                page_numbers=page_numbers,
            )
            payload = normalize_assistant(raw, pages, page_numbers)
            user_content = question
            assistant_content = payload["answer"]
    except MaasError as exc:
        label = {"hint": "学习提示生成失败", "explain": "学习反馈生成失败"}.get(mode, "学习助手回答失败")
        raise HTTPException(status_code=502, detail=f"{label}：{exc}。未保存内容，可重试。")
    except ValueError as exc:
        label = {"hint": "学习提示生成失败", "explain": "学习反馈生成失败"}.get(mode, "学习助手回答失败")
        raise HTTPException(status_code=502, detail=f"{label}：{exc}。未保存内容，可重试。")

    db.add(AssistantMessage(
        session_id=sess.id,
        material_id=m.id,
        node_id=node.id,
        role="user",
        mode=mode,
        content=user_content,
        citations=[],
        detail={"hint_level": hint_level} if mode == "hint" else None,
        supported=None,
        model=model_name,
        question_id=body.question_id,
    ))
    db.add(AssistantMessage(
        session_id=sess.id,
        material_id=m.id,
        node_id=node.id,
        role="assistant",
        mode=mode,
        content=assistant_content,
        citations=payload["citations"],
        detail=payload,
        supported=payload["supported"],
        model=model_name,
        question_id=body.question_id,
    ))
    db.commit()
    rows = (
        db.query(AssistantMessage)
        .filter(
            AssistantMessage.session_id == sess.id,
            AssistantMessage.material_id == m.id,
            AssistantMessage.node_id == node.id,
        )
        .order_by(AssistantMessage.created_at.asc(), AssistantMessage.id.asc())
        .all()
    )
    return {
        "answer": payload,
        "mode": mode,
        "node_id": node.id,
        "node_title": node.title,
        "messages": [_assistant_public(x) for x in rows],
    }


@app.post("/api/exams/{eid}/select")
def select_exam(eid: str, body: ExamSettingsIn, request: Request, db: Session = Depends(get_db)):
    sess = _require_session(request, db)
    _ensure_seeded(db)
    exam = db.query(Exam).filter(Exam.id == eid).first()
    if not exam:
        raise HTTPException(status_code=404, detail="exam not found")
    if body.exam_date:
        try:
            datetime.date.fromisoformat(body.exam_date)
        except ValueError:
            raise HTTPException(status_code=422, detail="考试日期格式应为 YYYY-MM-DD。")
    if body.daily_minutes is not None and not 5 <= body.daily_minutes <= 180:
        raise HTTPException(status_code=422, detail="每日可用学习时间需在 5–180 分钟。")
    ue = (
        db.query(UserExam)
        .filter(UserExam.session_id == sess.id, UserExam.exam_id == exam.id)
        .first()
    )
    if not ue:
        ue = UserExam(session_id=sess.id, exam_id=exam.id, daily_minutes=30)
        db.add(ue)
    if body.exam_date is not None:
        ue.exam_date = body.exam_date
    if body.daily_minutes is not None:
        ue.daily_minutes = body.daily_minutes
    sess.current_exam_id = exam.id
    db.commit()
    return _exams_payload(db, sess)

from .b_api import router as _b_router  # Prompt B APIs
app.include_router(_b_router)


from .focus_api import router as _focus_router  # D phase focus APIs
app.include_router(_focus_router)
