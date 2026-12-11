"""陪伴成长：知识投喂的服务端权限与幂等契约。

来源：docs/collaboration/ocean-20261209/implementation-contract.md

- GET  /api/companion/knowledge 只返回该考试范围内、引文已验证、本用户有权阅读的真实知识点。
- POST /api/companion/feed    服务端重新验证权限；同一用户同一节点（北京时间）当天只记一次。
- 投喂只写 CompanionEvent(type="feed")，不写 NodeAttempt、掌握度、错题或计划。
- 来源被撤回后，历史记录只留事件壳，不再回放标题与原文。

这些用例只创建自己的会话与数据，断言全部限定在自建会话内，可与 test_contracts 共用同一个
sqlite 测试库（test_contracts 在导入时删除该文件，因此这里在 fixture 里再建表）。
"""
import datetime
import os
import pathlib
import uuid

_DB = pathlib.Path(__file__).resolve().parent / "test_nengkao.db"
os.environ.setdefault("DATABASE_URL", f"sqlite:///{_DB.as_posix()}")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.b_api import _record_feed  # noqa: E402
from app.config import COOKIE_NAME  # noqa: E402
from app.db import Base, SessionLocal, engine  # noqa: E402
from app.main import app as fastapi_app  # noqa: E402
from app.models import (  # noqa: E402
    CompanionEvent,
    CompanionProfile,
    Course,
    DemoSession,
    Exam,
    ExamCourse,
    ExamMaterial,
    MapNode,
    Material,
    NodeAttempt,
)


@pytest.fixture(scope="module", autouse=True)
def _schema():
    Base.metadata.create_all(bind=engine)
    yield


def _new_session() -> tuple[TestClient, str]:
    db = SessionLocal()
    sess = DemoSession(token=f"test-feed-{uuid.uuid4().hex}")
    db.add(sess)
    db.commit()
    sid, token = sess.id, sess.token
    db.close()
    client = TestClient(fastapi_app)
    client.cookies.set(COOKIE_NAME, token)
    return client, sid


def _seed(
    owner_id: str,
    *,
    nodes: list[dict],
    scope: list[str] | None = None,
    shared_pages: list[int] | None = (1,),
    share_status: str = "confirmed",
    visibility: str = "personal",
    exam_owner: str | None = None,
    enroll_material: bool = True,
) -> tuple[str, str, str, list[str]]:
    """建一套：课程 + 材料 + 节点 + 考试 + 纳入关系。返回 (exam_id, material_id, course_id, node_ids)。"""
    db = SessionLocal()
    suffix = uuid.uuid4().hex[:10]
    course = Course(name=f"投喂课程 {suffix}")
    db.add(course)
    db.flush()
    mat = Material(
        session_id=owner_id,
        filename=f"投喂材料 {suffix}.pdf",
        page_count=5,
        sha256=(suffix * 8)[:64],
        course_id=course.id,
        share_status=share_status,
        shared_pages=list(shared_pages) if shared_pages is not None else None,
    )
    db.add(mat)
    db.flush()
    node_ids = []
    for i, spec in enumerate(nodes):
        node = MapNode(
            material_id=mat.id,
            key=f"k{i}-{suffix}",
            title=spec["title"],
            ability_goal="",
            page_no=spec["page"],
            evidence_quote=spec.get("quote", "由两点求斜率 k = (y2-y1)/(x2-x1)"),
            evidence_verified=spec.get("verified", True),
        )
        db.add(node)
        db.flush()
        node_ids.append(node.id)
    exam = Exam(
        name=f"投喂考试 {suffix}",
        scope_titles=list(scope or []),
        owner_session_id=exam_owner or owner_id,
        visibility=visibility,
    )
    db.add(exam)
    db.flush()
    db.add(ExamCourse(exam_id=exam.id, course_id=course.id))
    if enroll_material:
        db.add(ExamMaterial(exam_id=exam.id, material_id=mat.id))
    db.commit()
    out = (exam.id, mat.id, course.id, node_ids)
    db.close()
    return out


def _knowledge(client: TestClient, exam_id: str) -> dict:
    resp = client.get("/api/companion/knowledge", params={"exam_id": exam_id})
    assert resp.status_code == 200, resp.text
    return resp.json()


def test_knowledge_filters_unverified_unshared_and_out_of_scope():
    _owner, owner_sid = _new_session()
    client, sid = _new_session()
    exam_id, _mat_id, _course_id, _ = _seed(
        owner_sid,
        exam_owner=sid,
        scope=["一次函数表达式"],
        shared_pages=[1],
        nodes=[
            {"title": "一次函数表达式", "page": 1},
            {"title": "一次函数表达式", "page": 3},  # 页面未共享
            {"title": "一次函数表达式", "page": 1, "verified": False},
            {"title": "一次函数表达式", "page": 1, "quote": "   "},
            {"title": "不在考试范围内的点", "page": 1},
        ],
    )
    data = _knowledge(client, exam_id)
    assert data["exam_id"] == exam_id
    assert [item["title"] for item in data["items"]] == ["一次函数表达式"]
    item = data["items"][0]
    assert set(item) == {
        "node_id",
        "material_id",
        "title",
        "page_no",
        "evidence_quote",
        "material_filename",
        "evidence_verified",
        "fed_today",
    }
    assert item["page_no"] == 1
    assert item["evidence_verified"] is True
    assert item["fed_today"] is False
    assert data["fed_today_count"] == 0
    assert data["note"]
    assert data["items"][0]["material_filename"].endswith(".pdf")


def test_feed_is_idempotent_per_day_and_writes_no_mastery():
    client, sid = _new_session()
    exam_id, _mat_id, _course_id, node_ids = _seed(
        sid,
        nodes=[{"title": "由两点求斜率 k", "page": 1}],
    )
    node_id = node_ids[0]
    first = client.post("/api/companion/feed", json={"exam_id": exam_id, "node_id": node_id})
    assert first.status_code == 200, first.text
    body = first.json()
    assert body["created"] is True
    assert body["fed_today_count"] == 1
    assert body["item"]["node_id"] == node_id
    assert body["item"]["fed_today"] is True

    second = client.post("/api/companion/feed", json={"exam_id": exam_id, "node_id": node_id})
    assert second.status_code == 200, second.text
    assert second.json()["created"] is False
    assert second.json()["fed_today_count"] == 1

    data = _knowledge(client, exam_id)
    assert data["fed_today_count"] == 1
    assert data["items"][0]["fed_today"] is True

    db = SessionLocal()
    feeds = (
        db.query(CompanionEvent)
        .filter(CompanionEvent.session_id == sid, CompanionEvent.type == "feed")
        .all()
    )
    assert len(feeds) == 1  # 幂等：同一天同节点只有一条
    assert feeds[0].meta["node_id"] == node_id
    assert feeds[0].meta["exam_id"] == exam_id
    assert db.query(NodeAttempt).filter(NodeAttempt.session_id == sid).count() == 0
    db.close()


def test_feed_rejects_unknown_exam_and_invisible_nodes():
    _owner, owner_sid = _new_session()
    client, sid = _new_session()
    exam_id, _mat_id, _course_id, node_ids = _seed(
        owner_sid,
        exam_owner=sid,
        shared_pages=[1],
        nodes=[
            {"title": "由两点求斜率 k", "page": 1},
            {"title": "由两点求斜率 k", "page": 3},
            {"title": "由两点求斜率 k", "page": 1, "verified": False},
        ],
    )
    assert client.get("/api/companion/knowledge", params={"exam_id": "no-such-exam"}).status_code == 404
    assert (
        client.post("/api/companion/feed", json={"exam_id": exam_id, "node_id": "no-such-node"}).status_code
        == 404
    )
    assert (
        client.post("/api/companion/feed", json={"exam_id": exam_id, "node_id": ""}).status_code
        == 422
    )
    # 页面未共享 / 引文未验证的节点不能投喂
    for node_id in node_ids[1:]:
        resp = client.post("/api/companion/feed", json={"exam_id": exam_id, "node_id": node_id})
        assert resp.status_code == 404, resp.text
    # 空 exam_id 也不泄露数据
    assert (
        client.post("/api/companion/feed", json={"exam_id": "", "node_id": node_ids[0]}).status_code
        == 404
    )


def test_other_users_personal_material_is_not_feedable():
    viewer, viewer_sid = _new_session()
    _owner, other_sid = _new_session()
    # 考试是「我」的，但材料是别人的个人材料：课程可见、材料不可见。
    exam_id, _mat_id, _course_id, node_ids = _seed(
        other_sid,
        exam_owner=viewer_sid,
        share_status="personal",
        shared_pages=None,
        nodes=[{"title": "别人的个人材料", "page": 1}],
    )
    data = _knowledge(viewer, exam_id)
    assert data["items"] == []
    assert data["note"]
    resp = viewer.post("/api/companion/feed", json={"exam_id": exam_id, "node_id": node_ids[0]})
    assert resp.status_code == 404, resp.text

    private_exam, _m2, _c2, _ = _seed(
        other_sid,
        visibility="personal",
        nodes=[{"title": "别人的考试", "page": 1}],
    )
    assert viewer.get("/api/companion/knowledge", params={"exam_id": private_exam}).status_code == 404


def test_own_personal_material_enrolled_in_exam_is_feedable():
    client, sid = _new_session()
    exam_id, mat_id, _course_id, node_ids = _seed(
        sid,
        share_status="personal",
        shared_pages=None,
        nodes=[{"title": "本人纳入考试的材料", "page": 1}],
    )
    data = _knowledge(client, exam_id)
    assert [item["node_id"] for item in data["items"]] == [node_ids[0]]
    assert data["items"][0]["material_id"] == mat_id

    # 撤销纳入后立刻不可见
    db = SessionLocal()
    db.query(ExamMaterial).filter(
        ExamMaterial.exam_id == exam_id, ExamMaterial.material_id == mat_id
    ).delete()
    db.commit()
    db.close()
    assert _knowledge(client, exam_id)["items"] == []


def test_prefs_partial_merge_default_global_and_validation():
    client, sid = _new_session()
    fresh = client.get("/api/companion")
    assert fresh.status_code == 200
    assert fresh.json()["prefs"]["placement"] == "global"
    assert fresh.json()["prefs"]["motion"] == "standard"

    put = client.put("/api/companion", json={"prefs": {"placement": "ocean"}})
    assert put.status_code == 200, put.text
    assert put.json()["prefs"] == {"motion": "standard", "placement": "ocean"}

    put = client.put("/api/companion", json={"prefs": {"motion": "reduce"}})
    assert put.json()["prefs"] == {"motion": "reduce", "placement": "ocean"}

    client.put("/api/companion", json={"hidden": True})
    assert client.get("/api/companion").json()["hidden"] is True
    client.put("/api/companion", json={"hidden": False})
    shown = client.get("/api/companion")
    assert shown.json()["hidden"] is False
    assert shown.json()["prefs"]["placement"] == "ocean"  # 恢复显示沿用原 placement

    toggled = client.put("/api/companion", json={"prefs": {"placement": "hidden"}})
    assert toggled.json()["prefs"]["placement"] == "hidden"
    assert toggled.json()["hidden"] is True

    bad = client.put("/api/companion", json={"prefs": {"placement": "everywhere"}})
    assert bad.status_code == 422
    assert "global" in bad.json()["detail"]

    bad_motion = client.put("/api/companion", json={"prefs": {"motion": "fast"}})
    assert bad_motion.status_code == 422

    db = SessionLocal()
    profile = db.get(CompanionProfile, sid)
    assert profile.prefs["placement"] == "hidden"
    assert profile.prefs["motion"] == "reduce"
    db.close()


def test_feed_history_is_redacted_after_permission_lost():
    _owner, owner_sid = _new_session()
    client, sid = _new_session()
    exam_id, mat_id, _course_id, node_ids = _seed(
        owner_sid,
        exam_owner=sid,
        shared_pages=[1],
        nodes=[{"title": "后续会被撤回的知识点", "page": 1}],
    )
    assert client.post(
        "/api/companion/feed", json={"exam_id": exam_id, "node_id": node_ids[0]}
    ).status_code == 200
    companion = client.get("/api/companion").json()
    assert companion["feeds"][0]["source_available"] is True
    assert companion["feeds"][0]["title"] == "后续会被撤回的知识点"
    assert companion["milestones"] == []  # 投喂不混入里程碑
    assert companion["fed_today_count"] == 1

    db = SessionLocal()
    db.get(Material, mat_id).shared_pages = [2]  # 撤回第 1 页共享
    db.commit()
    db.close()

    redacted = client.get("/api/companion").json()
    feed = redacted["feeds"][0]
    assert feed["source_available"] is False
    assert feed["title"] == ""
    assert feed["evidence_quote"] == ""
    assert feed["page_no"] == 0
    assert node_ids[0] not in [item["node_id"] for item in _knowledge(client, exam_id)["items"]]


def test_record_feed_unique_conflict_returns_false():
    client, sid = _new_session()
    exam_id, mat_id, _course_id, node_ids = _seed(
        sid,
        nodes=[{"title": "并发冲突节点", "page": 1}],
    )
    db = SessionLocal()
    sess = db.get(DemoSession, sid)
    exam = db.get(Exam, exam_id)
    node = db.get(MapNode, node_ids[0])
    mat = db.get(Material, mat_id)
    day = datetime.datetime.utcnow() + datetime.timedelta(hours=8)
    key = f"feed:{node.id}:{day.date().isoformat()}"
    db.add(
        CompanionEvent(
            session_id=sid,
            type="feed",
            dedupe_key=key,
            meta={"exam_id": exam_id, "node_id": node.id, "material_id": mat.id, "page_no": 1},
        )
    )
    db.commit()
    assert _record_feed(db, sess, exam, node, mat) is False
    count = (
        db.query(CompanionEvent)
        .filter(CompanionEvent.session_id == sid, CompanionEvent.type == "feed")
        .count()
    )
    assert count == 1
    db.close()


def test_companion_payload_keeps_legacy_fields():
    client, _sid = _new_session()
    body = client.get("/api/companion").json()
    for key in (
        "nickname",
        "appearance",
        "prefs",
        "quiet",
        "hidden",
        "milestones",
        "feeds",
        "fed_today_count",
        "note",
    ):
        assert key in body
    assert isinstance(body["feeds"], list)
    assert isinstance(body["fed_today_count"], int)
