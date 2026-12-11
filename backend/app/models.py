import datetime
import uuid

from sqlalchemy import (
    String,
    Integer,
    Boolean,
    Float,
    DateTime,
    ForeignKey,
    UniqueConstraint,
    JSON,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def _uuid() -> str:
    return uuid.uuid4().hex


def _now() -> datetime.datetime:
    return datetime.datetime.utcnow()


class DemoSession(Base):
    __tablename__ = "demo_sessions"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    token: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    budget: Mapped[int] = mapped_column(Integer, default=15)
    current_material_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    current_exam_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime, default=_now)
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime, default=_now, onupdate=_now)

    attempts = relationship("Attempt", back_populates="session", cascade="all, delete-orphan")


class Question(Base):
    __tablename__ = "questions"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    point_id: Mapped[str] = mapped_column(String(32))
    kind: Mapped[str] = mapped_column(String(32))
    stem: Mapped[str] = mapped_column(String(512))
    answer_value: Mapped[float | None] = mapped_column(Float, nullable=True)


class Attempt(Base):
    __tablename__ = "attempts"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    session_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("demo_sessions.id", ondelete="CASCADE"), index=True
    )
    question_id: Mapped[str] = mapped_column(String(64))
    step: Mapped[str] = mapped_column(String(32))
    point_id: Mapped[str] = mapped_column(String(32))
    raw_answer: Mapped[str] = mapped_column(String(512))
    used_hint: Mapped[bool] = mapped_column(Boolean, default=False)
    correct: Mapped[bool] = mapped_column(Boolean, default=False)
    judgement: Mapped[dict] = mapped_column(JSON, default=dict)
    submission_id: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime, default=_now, index=True)

    session = relationship("DemoSession", back_populates="attempts")

    __table_args__ = (
        UniqueConstraint("session_id", "submission_id", name="uq_attempt_session_submission"),
    )


class Course(Base):
    __tablename__ = "courses"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    description: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime, default=_now)


class Exam(Base):
    __tablename__ = "exams"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String(128), index=True)
    description: Mapped[str] = mapped_column(Text, default="")
    scope_titles: Mapped[list] = mapped_column(JSON, default=list)
    owner_session_id: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    visibility: Mapped[str] = mapped_column(String(16), default="personal", index=True)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime, default=_now)


class ExamCourse(Base):
    __tablename__ = "exam_courses"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    exam_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("exams.id", ondelete="CASCADE"), index=True
    )
    course_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("courses.id", ondelete="CASCADE"), index=True
    )

    __table_args__ = (
        UniqueConstraint("exam_id", "course_id", name="uq_exam_course"),
    )


class ExamMaterial(Base):
    """用户明确纳入某个考试的个人材料（无需先公开共享）。"""

    __tablename__ = "exam_materials"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    exam_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("exams.id", ondelete="CASCADE"), index=True
    )
    material_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("materials.id", ondelete="CASCADE"), index=True
    )
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime, default=_now)

    __table_args__ = (
        UniqueConstraint("exam_id", "material_id", name="uq_exam_material"),
    )


class UserExam(Base):
    __tablename__ = "user_exams"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    session_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("demo_sessions.id", ondelete="CASCADE"), index=True
    )
    exam_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("exams.id", ondelete="CASCADE"), index=True
    )
    exam_date: Mapped[str | None] = mapped_column(String(10), nullable=True)
    daily_minutes: Mapped[int] = mapped_column(Integer, default=30)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime, default=_now)
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime, default=_now, onupdate=_now)

    __table_args__ = (
        UniqueConstraint("session_id", "exam_id", name="uq_user_exam"),
    )


class Material(Base):
    __tablename__ = "materials"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    session_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("demo_sessions.id", ondelete="CASCADE"), index=True
    )
    filename: Mapped[str] = mapped_column(String(256))
    page_count: Mapped[int] = mapped_column(Integer, default=0)
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    source_key: Mapped[str | None] = mapped_column(String(256), nullable=True)
    source_size: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source_saved_at: Mapped[datetime.datetime | None] = mapped_column(DateTime, nullable=True)
    extraction_method: Mapped[str] = mapped_column(String(32), default="sample")
    is_real_ai: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(32), default="ok")
    course_id: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    share_status: Mapped[str] = mapped_column(String(16), default="personal", index=True)
    submitted_by_session_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    submitted_at: Mapped[datetime.datetime | None] = mapped_column(DateTime, nullable=True)
    confirmed_at: Mapped[datetime.datetime | None] = mapped_column(DateTime, nullable=True)
    shared_pages: Mapped[list | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime, default=_now, index=True)

    pages = relationship("MaterialPage", back_populates="material", cascade="all, delete-orphan")
    nodes = relationship("MapNode", back_populates="material", cascade="all, delete-orphan")
    edges = relationship("MapEdge", back_populates="material", cascade="all, delete-orphan")


class MaterialPage(Base):
    __tablename__ = "material_pages"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    material_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("materials.id", ondelete="CASCADE"), index=True
    )
    page_no: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text, default="")

    material = relationship("Material", back_populates="pages")


class MapNode(Base):
    __tablename__ = "map_nodes"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    material_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("materials.id", ondelete="CASCADE"), index=True
    )
    key: Mapped[str] = mapped_column(String(64))
    title: Mapped[str] = mapped_column(String(128))
    ability_goal: Mapped[str] = mapped_column(String(256))
    page_no: Mapped[int] = mapped_column(Integer)
    evidence_quote: Mapped[str] = mapped_column(Text, default="")
    evidence_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    legacy_point_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    is_new: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime, default=_now)

    material = relationship("Material", back_populates="nodes")


class MapEdge(Base):
    __tablename__ = "map_edges"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    material_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("materials.id", ondelete="CASCADE"), index=True
    )
    from_node_id: Mapped[str] = mapped_column(String(32))
    to_node_id: Mapped[str] = mapped_column(String(32))
    suggested: Mapped[bool] = mapped_column(Boolean, default=True)
    confirmed: Mapped[bool] = mapped_column(Boolean, default=False)

    material = relationship("Material", back_populates="edges")


class GeneratedQuestion(Base):
    __tablename__ = "generated_questions"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    session_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("demo_sessions.id", ondelete="CASCADE"), index=True
    )
    material_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("materials.id", ondelete="CASCADE"), index=True
    )
    node_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("map_nodes.id", ondelete="CASCADE"), index=True
    )
    stem: Mapped[str] = mapped_column(Text, default="")
    options: Mapped[list] = mapped_column(JSON, default=list)
    correct_index: Mapped[int] = mapped_column(Integer, default=0)
    explanation: Mapped[str] = mapped_column(Text, default="")
    page_no: Mapped[int] = mapped_column(Integer, default=1)
    evidence_quote: Mapped[str] = mapped_column(Text, default="")
    source: Mapped[str] = mapped_column(String(16), default="maas")
    model: Mapped[str | None] = mapped_column(String(64), nullable=True)
    quality_status: Mapped[str] = mapped_column(String(16), default="ok", index=True)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime, default=_now, index=True)


class NodeAttempt(Base):
    __tablename__ = "node_attempts"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    session_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("demo_sessions.id", ondelete="CASCADE"), index=True
    )
    material_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("materials.id", ondelete="CASCADE"), index=True
    )
    node_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("map_nodes.id", ondelete="CASCADE"), index=True
    )
    question_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("generated_questions.id", ondelete="CASCADE"), index=True
    )
    selected_index: Mapped[int] = mapped_column(Integer, default=0)
    correct: Mapped[bool] = mapped_column(Boolean, default=False)
    hint_used: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    explanation_seen: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    is_redo: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    submission_id: Mapped[str] = mapped_column(String(64), default=_uuid)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime, default=_now, index=True)

    __table_args__ = (
        UniqueConstraint("session_id", "submission_id", name="uq_node_attempt_submission"),
    )

class AssistantMessage(Base):
    __tablename__ = "assistant_messages"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    session_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("demo_sessions.id", ondelete="CASCADE"), index=True
    )
    material_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("materials.id", ondelete="CASCADE"), index=True
    )
    node_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("map_nodes.id", ondelete="CASCADE"), index=True
    )
    question_id: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    role: Mapped[str] = mapped_column(String(16))
    mode: Mapped[str] = mapped_column(String(16), default="ask")
    content: Mapped[str] = mapped_column(Text, default="")
    citations: Mapped[list] = mapped_column(JSON, default=list)
    detail: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    supported: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    model: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime, default=_now, index=True)

class UserAccount(Base):
    __tablename__ = "user_accounts"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(256))
    session_id: Mapped[str] = mapped_column(
        String(32),
        ForeignKey("demo_sessions.id", ondelete="CASCADE"),
        unique=True,
        index=True,
    )
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime, default=_now)


class AccountLogin(Base):
    __tablename__ = "account_logins"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    account_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("user_accounts.id", ondelete="CASCADE"), index=True
    )
    token: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime, default=_now)
    expires_at: Mapped[datetime.datetime] = mapped_column(DateTime)
    revoked_at: Mapped[datetime.datetime | None] = mapped_column(DateTime, nullable=True)


class SimulationPaper(Base):
    __tablename__ = "simulation_papers"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    session_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("demo_sessions.id", ondelete="CASCADE"), index=True
    )
    exam_id: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    course_id: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    title: Mapped[str] = mapped_column(String(128), default="模拟考试")
    scope_titles: Mapped[list] = mapped_column(JSON, default=list)
    question_count: Mapped[int] = mapped_column(Integer, default=0)
    target_count: Mapped[int] = mapped_column(Integer, default=0)
    duration_minutes: Mapped[int] = mapped_column(Integer, default=30)
    status: Mapped[str] = mapped_column(String(16), default="preparing", index=True)
    score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    correct_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    wrong_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    unanswered_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime, default=_now, index=True)
    started_at: Mapped[datetime.datetime | None] = mapped_column(DateTime, nullable=True)
    deadline_at: Mapped[datetime.datetime] = mapped_column(DateTime)
    submitted_at: Mapped[datetime.datetime | None] = mapped_column(DateTime, nullable=True)

    items = relationship("SimulationItem", back_populates="paper", cascade="all, delete-orphan")


class SimulationCreateRequest(Base):
    """Durable, session-scoped creation receipt; retained if a paper is discarded."""
    __tablename__ = "simulation_create_requests"
    __table_args__ = (UniqueConstraint("session_id", "request_id", name="uq_simulation_create_request"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    session_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("demo_sessions.id", ondelete="CASCADE"), index=True
    )
    request_id: Mapped[str] = mapped_column(String(64))
    request_hash: Mapped[str] = mapped_column(String(64))
    paper_id: Mapped[str | None] = mapped_column(
        String(32), ForeignKey("simulation_papers.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime, default=_now)


class SimulationItem(Base):
    __tablename__ = "simulation_items"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    paper_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("simulation_papers.id", ondelete="CASCADE"), index=True
    )
    position: Mapped[int] = mapped_column(Integer)
    question_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("generated_questions.id", ondelete="CASCADE"), index=True
    )
    material_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("materials.id", ondelete="CASCADE"), index=True
    )
    node_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("map_nodes.id", ondelete="CASCADE"), index=True
    )
    node_title: Mapped[str] = mapped_column(String(128), default="")
    material_filename: Mapped[str] = mapped_column(String(256), default="")
    page_no: Mapped[int] = mapped_column(Integer, default=1)
    evidence_quote: Mapped[str] = mapped_column(Text, default="")
    stem: Mapped[str] = mapped_column(Text, default="")
    options: Mapped[list] = mapped_column(JSON, default=list)
    correct_index: Mapped[int] = mapped_column(Integer, default=0)
    explanation: Mapped[str] = mapped_column(Text, default="")
    selected_index: Mapped[int | None] = mapped_column(Integer, nullable=True)
    answered_at: Mapped[datetime.datetime | None] = mapped_column(DateTime, nullable=True)
    correct: Mapped[bool | None] = mapped_column(Boolean, nullable=True)

    paper = relationship("SimulationPaper", back_populates="items")

    __table_args__ = (
        UniqueConstraint("paper_id", "position", name="uq_simulation_item_position"),
    )

class LearningNote(Base):
    __tablename__ = "learning_notes"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    session_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("demo_sessions.id", ondelete="CASCADE"), index=True
    )
    material_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("materials.id", ondelete="CASCADE"), index=True
    )
    node_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("map_nodes.id", ondelete="CASCADE"), index=True
    )
    page_no: Mapped[int] = mapped_column(Integer, default=1)
    quote: Mapped[str] = mapped_column(Text, default="")
    body: Mapped[str] = mapped_column(Text, default="")
    kind: Mapped[str] = mapped_column(String(16), default="note", index=True)
    ref_type: Mapped[str] = mapped_column(String(16), default="node")
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime, default=_now, index=True)
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime, default=_now)


class CompanionProfile(Base):
    __tablename__ = "companion_profiles"

    session_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("demo_sessions.id", ondelete="CASCADE"), primary_key=True
    )
    nickname: Mapped[str] = mapped_column(String(32), default="小考")
    appearance: Mapped[dict] = mapped_column(JSON, default=dict)
    prefs: Mapped[dict] = mapped_column(JSON, default=dict)
    quiet: Mapped[bool] = mapped_column(Boolean, default=False)
    hidden: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime, default=_now)
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime, default=_now)


class CompanionEvent(Base):
    __tablename__ = "companion_events"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    session_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("demo_sessions.id", ondelete="CASCADE"), index=True
    )
    type: Mapped[str] = mapped_column(String(32), default="milestone")
    dedupe_key: Mapped[str] = mapped_column(String(128))
    meta: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime, default=_now, index=True)

    __table_args__ = (
        UniqueConstraint("session_id", "dedupe_key", name="uq_companion_event_dedupe"),
    )


class StudyWindow(Base):
    __tablename__ = "study_windows"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    session_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("demo_sessions.id", ondelete="CASCADE"), index=True
    )
    started_at: Mapped[datetime.datetime] = mapped_column(DateTime, default=_now, index=True)
    ended_at: Mapped[datetime.datetime | None] = mapped_column(DateTime, nullable=True)
    meta: Mapped[dict] = mapped_column(JSON, default=dict)


class FocusCategory(Base):
    __tablename__ = "focus_categories"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    session_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("demo_sessions.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(40))
    color: Mapped[str] = mapped_column(String(16), default="blue")
    sort: Mapped[int] = mapped_column(Integer, default=0)
    archived: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime, default=_now)
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime, default=_now)


class FocusTask(Base):
    __tablename__ = "focus_tasks"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    session_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("demo_sessions.id", ondelete="CASCADE"), index=True
    )
    category_id: Mapped[str | None] = mapped_column(
        String(32), ForeignKey("focus_categories.id", ondelete="SET NULL"), nullable=True, index=True
    )
    title: Mapped[str] = mapped_column(String(120))
    target_minutes: Mapped[int] = mapped_column(Integer, default=25)
    exam_id: Mapped[str | None] = mapped_column(
        String(32), ForeignKey("exams.id", ondelete="SET NULL"), nullable=True
    )
    material_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    node_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="active", index=True)
    archived_at: Mapped[datetime.datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime, default=_now)
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime, default=_now)


class FocusSession(Base):
    __tablename__ = "focus_sessions"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    session_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("demo_sessions.id", ondelete="CASCADE"), index=True
    )
    task_id: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    category_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    task_title: Mapped[str] = mapped_column(String(120), default="")
    category_name: Mapped[str] = mapped_column(String(40), default="")
    category_color: Mapped[str] = mapped_column(String(16), default="blue")
    mode: Mapped[str] = mapped_column(String(16), default="countdown")
    target_seconds: Mapped[int] = mapped_column(Integer, default=0)
    started_at: Mapped[datetime.datetime] = mapped_column(DateTime, default=_now, index=True)
    ends_at: Mapped[datetime.datetime | None] = mapped_column(DateTime, nullable=True)
    paused_started_at: Mapped[datetime.datetime | None] = mapped_column(DateTime, nullable=True)
    paused_seconds: Mapped[int] = mapped_column(Integer, default=0)
    finished_at: Mapped[datetime.datetime | None] = mapped_column(DateTime, nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="running", index=True)
    actual_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    active_key: Mapped[str | None] = mapped_column(String(32), nullable=True, unique=True)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime, default=_now)
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime, default=_now)


class FocusSegment(Base):
    __tablename__ = "focus_segments"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    focus_session_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("focus_sessions.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[str] = mapped_column(String(16), default="start")
    at: Mapped[datetime.datetime] = mapped_column(DateTime, default=_now, index=True)
    meta: Mapped[dict] = mapped_column(JSON, default=dict)
