from pydantic import BaseModel, Field


class AttemptIn(BaseModel):
    questionId: str
    step: str
    rawAnswer: str
    usedHint: bool = False
    submissionId: str


class BudgetIn(BaseModel):
    budget: int


class ConfirmIn(BaseModel):
    confirmed: bool = True


class QuestionAnswerIn(BaseModel):
    selectedIndex: int
    submissionId: str | None = None
    hint_used: bool = False
    explanation_seen: bool = False
    is_redo: bool = False


class ShareIn(BaseModel):
    course_id: str | None = None
    action: str = "submit"


class MaterialExamIn(BaseModel):
    exam_id: str


class ExamIn(BaseModel):
    name: str
    exam_date: str | None = None
    daily_minutes: int = 30
    course_ids: list[str] = []
    scope_titles: list[str] = []
    description: str = ""


class ExamSettingsIn(BaseModel):
    exam_date: str | None = None
    daily_minutes: int | None = None

class ExamUpdateIn(BaseModel):
    name: str | None = None
    description: str | None = None
    exam_date: str | None = None
    daily_minutes: int | None = None
    course_ids: list[str] | None = None
    scope_titles: list[str] | None = None


class AssistantAskIn(BaseModel):
    question: str = ""
    mode: str = "ask"
    hint_level: int = 1
    question_id: str | None = None

class AuthIn(BaseModel):
    username: str
    password: str
    migrate_guest: bool = False

class SimulationIn(BaseModel):
    request_id: str | None = Field(default=None, min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    exam_id: str | None = None
    course_id: str | None = None
    scope_titles: list[str] = []
    question_count: int = 5
    duration_minutes: int = 30
    title: str = "模拟考试"


class SimulationAnswerIn(BaseModel):
    item_id: str
    selected_index: int

class SimulationFillIn(BaseModel):
    max_new: int = 1

class NoteIn(BaseModel):
    material_id: str
    node_id: str
    page_no: int = 1
    quote: str = ""
    body: str = ""
    kind: str = "note"
    ref_type: str = "node"


class NoteUpdateIn(BaseModel):
    body: str | None = None
    quote: str | None = None
    page_no: int | None = None


class CompanionIn(BaseModel):
    nickname: str | None = None
    appearance: dict | None = None
    prefs: dict | None = None
    quiet: bool | None = None
    hidden: bool | None = None


class CompanionFeedIn(BaseModel):
    exam_id: str = ""
    node_id: str = ""


class CompanionEventIn(BaseModel):
    type: str = "milestone"
    dedupe_key: str
    meta: dict = {}


class FocusCategoryIn(BaseModel):
    name: str
    color: str = "blue"
    sort: int = 0


class FocusCategoryUpdateIn(BaseModel):
    name: str | None = None
    color: str | None = None
    sort: int | None = None
    archived: bool | None = None


class FocusTaskIn(BaseModel):
    title: str
    category_id: str | None = None
    target_minutes: int = 25
    exam_id: str | None = None
    material_id: str | None = None
    node_id: str | None = None


class FocusTaskUpdateIn(BaseModel):
    title: str | None = None
    category_id: str | None = None
    target_minutes: int | None = None
    exam_id: str | None = None
    material_id: str | None = None
    node_id: str | None = None
    status: str | None = None


class FocusStartIn(BaseModel):
    task_id: str | None = None
    category_id: str | None = None
    mode: str = "countdown"
    target_minutes: int = 25

class FocusActionIn(BaseModel):
    focus_session_id: str
