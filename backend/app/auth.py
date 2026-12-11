import base64
import hashlib
import hmac
import re
import secrets

from sqlalchemy.orm import Session

from .models import (
    Attempt,
    AssistantMessage,
    CompanionEvent,
    FocusCategory,
    FocusTask,
    FocusSession,
    FocusSegment,
    Exam,
    GeneratedQuestion,
    LearningNote,
    CompanionProfile,
    StudyWindow,
    Material,
    NodeAttempt,
    UserAccount,
    UserExam,
)

_SCRYPT_N = 16384
_SCRYPT_R = 8
_SCRYPT_P = 1
_SCRYPT_DKLEN = 32
_USERNAME_RE = re.compile(r"^[\w.\-\u4e00-\u9fff]{3,32}$", re.UNICODE)


def normalize_username(username: str) -> str:
    return (username or "").strip().lower()


def validate_username(username: str) -> str:
    normalized = normalize_username(username)
    if not _USERNAME_RE.fullmatch(normalized):
        raise ValueError("用户名需为 3–32 位，可使用中文、字母、数字、下划线、点或短横线。")
    return normalized


def validate_password(password: str) -> None:
    if not isinstance(password, str) or not 8 <= len(password) <= 128:
        raise ValueError("密码长度需为 8–128 位。")


def hash_password(password: str) -> str:
    validate_password(password)
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=_SCRYPT_N,
        r=_SCRYPT_R,
        p=_SCRYPT_P,
        dklen=_SCRYPT_DKLEN,
    )
    return "scrypt$%d$%d$%d$%s$%s" % (
        _SCRYPT_N,
        _SCRYPT_R,
        _SCRYPT_P,
        base64.b64encode(salt).decode("ascii"),
        base64.b64encode(digest).decode("ascii"),
    )


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, n, r, p, salt_b64, digest_b64 = (stored or "").split("$", 5)
        if scheme != "scrypt":
            return False
        salt = base64.b64decode(salt_b64)
        expected = base64.b64decode(digest_b64)
        actual = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt,
            n=int(n),
            r=int(r),
            p=int(p),
            dklen=len(expected),
        )
        return hmac.compare_digest(actual, expected)
    except (ValueError, TypeError):
        return False


def user_for_session(db: Session, session_id: str) -> UserAccount | None:
    return db.query(UserAccount).filter(UserAccount.session_id == session_id).first()


def session_data_counts(db: Session, session_id: str) -> dict:
    counts = {
        "materials": db.query(Material).filter(Material.session_id == session_id).count(),
        "exams": db.query(Exam).filter(Exam.owner_session_id == session_id).count(),
        "user_exams": db.query(UserExam).filter(UserExam.session_id == session_id).count(),
        "attempts": db.query(Attempt).filter(Attempt.session_id == session_id).count(),
        "generated_questions": db.query(GeneratedQuestion)
        .filter(GeneratedQuestion.session_id == session_id)
        .count(),
        "node_attempts": db.query(NodeAttempt)
        .filter(NodeAttempt.session_id == session_id)
        .count(),
        "assistant_messages": db.query(AssistantMessage)
        .filter(AssistantMessage.session_id == session_id)
        .count(),
        "learning_notes": db.query(LearningNote)
        .filter(LearningNote.session_id == session_id)
        .count(),
        "companion_events": db.query(CompanionEvent)
        .filter(CompanionEvent.session_id == session_id)
        .count(),
        "companion_profiles": db.query(CompanionProfile)
        .filter(CompanionProfile.session_id == session_id)
        .count(),
        "study_windows": db.query(StudyWindow)
        .filter(StudyWindow.session_id == session_id)
        .count(),
        "focus_categories": db.query(FocusCategory)
        .filter(FocusCategory.session_id == session_id)
        .count(),
        "focus_tasks": db.query(FocusTask)
        .filter(FocusTask.session_id == session_id)
        .count(),
        "focus_sessions": db.query(FocusSession)
        .filter(FocusSession.session_id == session_id)
        .count(),
        "focus_segments": db.query(FocusSegment)
        .join(FocusSession, FocusSession.id == FocusSegment.focus_session_id)
        .filter(FocusSession.session_id == session_id)
        .count(),
    }
    counts["total"] = sum(v for k, v in counts.items() if k != "total")
    return counts