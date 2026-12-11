"""学习/专注统计契约测试。

仅使用独立的内存 SQLite 与真实 helper/endpoint 函数，不连接真实用户库。
"""
import datetime as dt

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app import b_api, focus_api
from app.db import Base
from app.models import (
    DemoSession,
    FocusSegment,
    FocusSession,
    GeneratedQuestion,
    MapNode,
    Material,
    NodeAttempt,
    StudyWindow,
)

UTC = dt.timezone.utc
STATS_KEYS = {
    "attempts", "questions", "independent_attempts", "independent_questions",
    "independent_correct", "hint_attempts", "hint_correct", "redo_attempts",
    "redo_correct", "legacy_attempts", "legacy_correct", "wrong", "resolved", "nodes",
}


@pytest.fixture()
def db():
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        future=True,
    )
    Base.metadata.create_all(engine)
    maker = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
    session = maker()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


def bj_day(y: int, m: int, d: int) -> dt.datetime:
    """北京某日 00:00 对应的 UTC 时刻（库内时间为 naive UTC）。"""
    return dt.datetime(y, m, d) - dt.timedelta(hours=8)


def seed_session(db: Session, sid: str = "stats-user", token: str = "stats-token"):
    sess = DemoSession(id=sid, token=token)
    material = Material(
        id=f"mat-{sid}", session_id=sid, filename="团队自编测试材料.pdf",
        page_count=2, sha256=f"sha-{sid}",
    )
    db.add_all([sess, material])
    db.add_all([
        MapNode(id=f"n1-{sid}", material_id=material.id, key=f"n1-{sid}",
                title="数学考点", ability_goal="审计", page_no=1),
        MapNode(id=f"n2-{sid}", material_id=material.id, key=f"n2-{sid}",
                title="生物考点", ability_goal="审计", page_no=1),
    ])
    db.commit()
    return sess, material


def add_question(db: Session, sess: DemoSession, material: Material, node_id: str,
                 qid: str, stem: str) -> None:
    db.add(GeneratedQuestion(
        id=qid, session_id=sess.id, material_id=material.id, node_id=node_id,
        stem=stem, options=["甲", "乙", "丙", "丁"], correct_index=0,
    ))


def add_attempt(db: Session, sess: DemoSession, material: Material, node_id: str, qid: str,
                at: dt.datetime, correct: bool, *, hint=False, seen=False, redo=False,
                sub: str | None = None) -> None:
    db.add(NodeAttempt(
        session_id=sess.id, material_id=material.id, node_id=node_id, question_id=qid,
        selected_index=0, correct=correct, hint_used=hint, explanation_seen=seen,
        is_redo=redo, submission_id=sub or f"{qid}-{at.isoformat()}-{len(at.isoformat())}",
        created_at=at,
    ))


def stats_for(db: Session, sess: DemoSession, start: dt.datetime, end: dt.datetime) -> dict:
    return b_api._stats(db, sess.id, start, end)


# ---------------- 订正口径 ----------------

def test_correct_again_after_first_correction_is_not_recounted(db):
    sess, material = seed_session(db)
    node = f"n1-{sess.id}"
    add_question(db, sess, material, node, "q-resolution", "求解 x+1=2")
    base = bj_day(2026, 12, 1) + dt.timedelta(hours=1)
    add_attempt(db, sess, material, node, "q-resolution", base, False, sub="r1")
    add_attempt(db, sess, material, node, "q-resolution", base + dt.timedelta(days=1), True, redo=True, sub="r2")
    add_attempt(db, sess, material, node, "q-resolution", base + dt.timedelta(days=2), True, redo=True, sub="r3")
    db.commit()

    day3 = bj_day(2026, 12, 3)
    assert stats_for(db, sess, day3, day3 + dt.timedelta(days=1))["resolved"] == 0
    day2 = bj_day(2026, 12, 2)
    assert stats_for(db, sess, day2, day2 + dt.timedelta(days=1))["resolved"] == 1
    period = stats_for(db, sess, bj_day(2026, 12, 1), bj_day(2026, 12, 4))
    assert period["resolved"] == 1


def test_wrong_right_wrong_is_unresolved_at_cutoff(db):
    sess, material = seed_session(db)
    node = f"n1-{sess.id}"
    add_question(db, sess, material, node, "q-flip", "判断函数单调性")
    base = bj_day(2026, 12, 1) + dt.timedelta(hours=1)
    add_attempt(db, sess, material, node, "q-flip", base, False, sub="f1")
    add_attempt(db, sess, material, node, "q-flip", base + dt.timedelta(days=1), True, sub="f2")
    add_attempt(db, sess, material, node, "q-flip", base + dt.timedelta(days=2), False, sub="f3")
    db.commit()

    period = stats_for(db, sess, bj_day(2026, 12, 1), bj_day(2026, 12, 4))
    assert period["resolved"] == 0
    day2 = bj_day(2026, 12, 2)
    assert stats_for(db, sess, day2, day2 + dt.timedelta(days=1))["resolved"] == 1


def test_wrong_right_wrong_right_counts_one_new_correction(db):
    sess, material = seed_session(db)
    node = f"n1-{sess.id}"
    add_question(db, sess, material, node, "q-again", "再错再对")
    base = bj_day(2026, 12, 1) + dt.timedelta(hours=1)
    add_attempt(db, sess, material, node, "q-again", base, False, sub="a1")
    add_attempt(db, sess, material, node, "q-again", base + dt.timedelta(days=1), True, sub="a2")
    add_attempt(db, sess, material, node, "q-again", base + dt.timedelta(days=2), False, sub="a3")
    add_attempt(db, sess, material, node, "q-again", base + dt.timedelta(days=3), True, sub="a4")
    db.commit()

    day4 = bj_day(2026, 12, 4)
    assert stats_for(db, sess, day4, day4 + dt.timedelta(days=1))["resolved"] == 1
    period = stats_for(db, sess, bj_day(2026, 12, 1), bj_day(2026, 12, 5))
    assert period["resolved"] == 1


def test_hint_or_redo_correction_counts_but_not_independent_correct(db):
    sess, material = seed_session(db)
    node = f"n1-{sess.id}"
    add_question(db, sess, material, node, "q-hint", "提示订正")
    add_question(db, sess, material, node, "q-redo", "重做订正")
    base = bj_day(2026, 12, 1) + dt.timedelta(hours=1)
    add_attempt(db, sess, material, node, "q-hint", base, False, sub="h1")
    add_attempt(db, sess, material, node, "q-hint", base + dt.timedelta(days=1), True, hint=True, sub="h2")
    add_attempt(db, sess, material, node, "q-redo", base, False, sub="d1")
    add_attempt(db, sess, material, node, "q-redo", base + dt.timedelta(days=1), True, redo=True, sub="d2")
    db.commit()

    period = stats_for(db, sess, bj_day(2026, 12, 1), bj_day(2026, 12, 3))
    assert period["resolved"] == 2
    assert period["independent_correct"] == 0
    assert period["hint_correct"] == 1 and period["redo_correct"] == 1


# ---------------- 去重边界 ----------------

def test_generic_stem_is_not_merged_across_nodes(db):
    sess, material = seed_session(db)
    n1, n2 = f"n1-{sess.id}", f"n2-{sess.id}"
    add_question(db, sess, material, n1, "q-math", "下列说法正确的是")
    add_question(db, sess, material, n2, "q-bio", "下列说法正确的是")
    at = bj_day(2026, 12, 5) + dt.timedelta(hours=1)
    # 数学考点先错后对；生物考点同泛化题干后来答错。
    # 若按题干全局合并，latest 会变成“错”，数学的订正会被吞掉。
    add_attempt(db, sess, material, n1, "q-math", at - dt.timedelta(days=1), False, sub="g0")
    add_attempt(db, sess, material, n1, "q-math", at, True, sub="g1")
    add_attempt(db, sess, material, n2, "q-bio", at + dt.timedelta(minutes=1), False, sub="g2")
    db.commit()

    day = stats_for(db, sess, bj_day(2026, 12, 5), bj_day(2026, 12, 6))
    assert day["questions"] == 2
    assert day["independent_questions"] == 2
    assert day["independent_correct"] == 1
    assert day["wrong"] == 1
    assert day["resolved"] == 1  # 数学考点订正保留，生物错题不覆盖它


def test_same_node_normalized_stem_dedupes(db):
    sess, material = seed_session(db)
    n1 = f"n1-{sess.id}"
    add_question(db, sess, material, n1, "q-a", "下列说法正确的是")
    add_question(db, sess, material, n1, "q-b", " 下列说法 正确的是 ")
    at = bj_day(2026, 12, 5) + dt.timedelta(hours=1)
    add_attempt(db, sess, material, n1, "q-a", at, True, sub="s1")
    add_attempt(db, sess, material, n1, "q-b", at + dt.timedelta(minutes=1), True, sub="s2")
    db.commit()

    day = stats_for(db, sess, bj_day(2026, 12, 5), bj_day(2026, 12, 6))
    assert day["questions"] == 1
    assert day["attempts"] == 2


def test_missing_question_row_falls_back_to_question_id(db):
    sess, material = seed_session(db)
    n1 = f"n1-{sess.id}"
    at = bj_day(2026, 12, 5) + dt.timedelta(hours=1)
    add_attempt(db, sess, material, n1, "legacy-q1", at, True, sub="l1")
    add_attempt(db, sess, material, n1, "legacy-q2", at + dt.timedelta(minutes=1), True, sub="l2")
    db.commit()

    day = stats_for(db, sess, bj_day(2026, 12, 5), bj_day(2026, 12, 6))
    assert day["questions"] == 2


def test_period_distinct_is_not_sum_of_daily_distinct(db):
    sess, material = seed_session(db)
    n1 = f"n1-{sess.id}"
    add_question(db, sess, material, n1, "q-repeat", "同一道题练三天")
    for i in range(3):
        add_attempt(
            db, sess, material, n1, "q-repeat",
            bj_day(2026, 12, 1 + i) + dt.timedelta(hours=1), True,
            sub=f"p{i}",
        )
    db.commit()

    days = [
        stats_for(db, sess, bj_day(2026, 12, 1 + i), bj_day(2026, 12, 2 + i))["questions"]
        for i in range(3)
    ]
    period = stats_for(db, sess, bj_day(2026, 12, 1), bj_day(2026, 12, 4))
    assert days == [1, 1, 1]
    assert sum(days) == 3
    assert period["questions"] == 1
    assert period["attempts"] == 3


# ---------------- 分类次数守恒与空样本 ----------------

def test_attempt_categories_are_conserved_and_empty_stats(db):
    sess, material = seed_session(db)
    n1 = f"n1-{sess.id}"
    empty = stats_for(db, sess, bj_day(2026, 12, 1), bj_day(2026, 12, 2))
    assert empty["attempts"] == 0 and empty["questions"] == 0 and empty["nodes"] == []
    assert set(empty) == STATS_KEYS

    cases = [
        ("c1", False, dict(), "indep-wrong"),
        ("c2", True, dict(), "indep-ok"),
        ("c3", False, dict(hint=True), "hint-wrong"),
        ("c4", True, dict(hint=True), "hint-ok"),
        ("c5", False, dict(redo=True), "redo-wrong"),
        ("c6", True, dict(redo=True), "redo-ok"),
        ("c7", False, dict(hint=None, seen=None, redo=None), "legacy-wrong"),
        ("c8", True, dict(hint=None, seen=None, redo=None), "legacy-ok"),
    ]
    at = bj_day(2026, 12, 5) + dt.timedelta(hours=1)
    for qid, correct, flags, sub in cases:
        add_question(db, sess, material, n1, qid, f"题 {qid}")
        kwargs = {"hint": flags.get("hint", False), "seen": flags.get("seen", False),
                  "redo": flags.get("redo", False)}
        add_attempt(db, sess, material, n1, qid, at, correct, sub=sub, **kwargs)
    db.commit()

    day = stats_for(db, sess, bj_day(2026, 12, 5), bj_day(2026, 12, 6))
    assert day["attempts"] == 8
    assert day["questions"] == 8
    assert day["wrong"] == 4
    assert day["independent_attempts"] == 2
    assert day["independent_questions"] == 2
    assert day["independent_correct"] == 1
    assert day["hint_attempts"] == 2 and day["hint_correct"] == 1
    assert day["redo_attempts"] == 2 and day["redo_correct"] == 1
    assert day["legacy_attempts"] == 2 and day["legacy_correct"] == 1
    classified = (
        day["independent_attempts"] + day["hint_attempts"]
        + day["redo_attempts"] + day["legacy_attempts"]
    )
    assert classified == day["attempts"]


# ---------------- 小结快照 ----------------

def test_end_snapshot_survives_plan_changes_and_repeat_end(db, monkeypatch):
    sess, material = seed_session(db)
    n1 = f"n1-{sess.id}"
    add_question(db, sess, material, n1, "q-window", "窗口统计题")
    started = bj_day(2026, 12, 5) + dt.timedelta(hours=1)
    db.add(StudyWindow(id="win-ended", session_id=sess.id, started_at=started))
    add_attempt(db, sess, material, n1, "q-window", started + dt.timedelta(minutes=10), True, sub="w1")
    db.commit()

    monkeypatch.setattr(
        b_api, "_current_summary_plan",
        lambda _db, _sess: ([{"pointName": "当时计划", "minutes": 30}], 99),
    )
    first = b_api._end_session_impl(db, sess)
    assert first["already_ended"] is False
    assert first["summary_state"] == "ended"
    assert first["snapshot_available"] is True
    assert first["planned_minutes"] == 99
    assert first["next_tasks"][0]["pointName"] == "当时计划"
    assert first["period"]["attempts"] == 1
    assert first["ended_at"].endswith("Z")

    stored = db.get(StudyWindow, "win-ended").meta
    assert stored["planned_minutes"] == 99 and stored["period"]["attempts"] == 1

    # 当前计划已变化，重复结束仍必须返回结束时快照。
    monkeypatch.setattr(
        b_api, "_current_summary_plan",
        lambda _db, _sess: ([{"pointName": "后来计划", "minutes": 5}], 5),
    )
    repeat = b_api._end_session_impl(db, sess)
    assert repeat["already_ended"] is True
    assert repeat["planned_minutes"] == 99
    assert repeat["next_tasks"][0]["pointName"] == "当时计划"
    assert repeat["snapshot_available"] is True

    monkeypatch.setattr(b_api, "_sess", lambda _request, _db: sess)
    fetched = b_api.end_summary(None, since=None, db=db)
    assert fetched["planned_minutes"] == 99
    assert fetched["summary_state"] == "ended"
    assert fetched["snapshot_available"] is True


def test_old_closed_window_without_snapshot_does_not_invent_plan(db, monkeypatch):
    sess, material = seed_session(db)
    n1 = f"n1-{sess.id}"
    add_question(db, sess, material, n1, "q-old", "旧窗口题")
    started = bj_day(2026, 12, 2) + dt.timedelta(hours=1)
    ended = started + dt.timedelta(hours=1)
    # 旧数据只留下结束时间，没有 period/next_tasks/planned_minutes 快照。
    db.add(StudyWindow(id="win-old", session_id=sess.id, started_at=started,
                       ended_at=ended, meta={"planned_minutes": 99}))
    add_attempt(db, sess, material, n1, "q-old", started + dt.timedelta(minutes=5), True, sub="o1")
    db.commit()

    monkeypatch.setattr(
        b_api, "_current_summary_plan",
        lambda *_a, **_k: pytest.fail("已结束且无快照的窗口不应重算当前计划"),
    )
    payload = b_api._summary_payload(db, sess, db.get(StudyWindow, "win-old"), started, ended)
    assert payload["summary_state"] == "ended"
    assert payload["snapshot_available"] is False
    assert payload["planned_minutes"] == 0
    assert payload["next_tasks"] == []
    assert payload["period"]["attempts"] == 1
    assert "没有保存当时的计划快照" in payload["note"]


# ---------------- records DTO ----------------

def test_records_dto_period_and_summary_states(db, monkeypatch):
    sess, material = seed_session(db)
    n1 = f"n1-{sess.id}"
    add_question(db, sess, material, n1, "q-records", "记录 DTO 题")
    now = dt.datetime.utcnow()
    add_attempt(db, sess, material, n1, "q-records", now - dt.timedelta(minutes=5), True, sub="rec1")
    db.commit()
    monkeypatch.setattr(b_api, "_sess", lambda _request, _db: sess)

    record = b_api.learning_records(None, days=7, db=db)
    for key in ("timezone", "today", "days", "today_date", "range_start", "range_end",
                "as_of", "period", "summary_state", "latest_summary", "note"):
        assert key in record, key
    assert record["summary_state"] == "none" and record["latest_summary"] is None
    assert record["today_date"] == record["range_end"]
    start = dt.date.fromisoformat(record["range_start"])
    end = dt.date.fromisoformat(record["range_end"])
    assert (end - start).days == 6
    assert len(record["days"]) == 7 and record["days"][-1]["date"] == record["range_end"]
    assert record["as_of"].endswith("Z")
    dt.datetime.fromisoformat(record["as_of"].replace("Z", "+00:00"))
    assert set(record["today"]) == STATS_KEYS and set(record["period"]) == STATS_KEYS
    assert record["period"]["questions"] == record["today"]["questions"] == 1

    # open：可结束，尚无快照
    started = now - dt.timedelta(hours=1)
    db.add(StudyWindow(id="win-open", session_id=sess.id, started_at=started))
    db.commit()
    opened = b_api.learning_records(None, days=7, db=db)
    assert opened["summary_state"] == "open"
    assert opened["latest_summary"]["summary_state"] == "open"
    assert opened["latest_summary"]["ended_at"] is None
    assert opened["latest_summary"]["snapshot_available"] is False

    # ended：使用快照，后续作答不漂移
    monkeypatch.setattr(
        b_api, "_current_summary_plan",
        lambda _db, _sess: ([{"pointName": "快照计划", "minutes": 20}], 40),
    )
    ended = b_api._end_session_impl(db, sess)
    assert ended["already_ended"] is False
    after_end = b_api.learning_records(None, days=7, db=db)
    assert after_end["summary_state"] == "ended"
    assert after_end["latest_summary"]["snapshot_available"] is True
    assert after_end["latest_summary"]["period"]["attempts"] == 1

    add_attempt(db, sess, material, n1, "q-records", dt.datetime.utcnow(), True, sub="rec2")
    db.commit()
    later = b_api.learning_records(None, days=7, db=db)
    assert later["today"]["attempts"] == 2
    assert later["latest_summary"]["period"]["attempts"] == 1  # 历史小结不被新作答改写


# ---------------- 专注周统计 ----------------

def add_focus(db: Session, sess: DemoSession, *, sid: str, title: str,
              started: dt.datetime, finished: dt.datetime, actual: int,
              category: str = "数学", status: str = "finished") -> FocusSession:
    row = FocusSession(
        id=sid, session_id=sess.id, task_title=title, category_name=category,
        category_color="pink", mode="stopwatch", target_seconds=0,
        started_at=started, finished_at=finished if status == "finished" else None,
        actual_seconds=actual if status == "finished" else None, status=status,
    )
    db.add(row)
    return row


def test_focus_stats_cross_week_detail_and_pause(db, monkeypatch):
    sess, _material = seed_session(db)
    # 北京周日 23:30 → 周一 00:30，跨自然周。
    cross_start = dt.datetime(2026, 12, 6, 15, 30)
    cross = add_focus(db, sess, sid="focus-cross", title="周日跨周专注",
                      started=cross_start, finished=cross_start + dt.timedelta(hours=1),
                      actual=3600)
    # 北京周日 23:50–23:55 暂停，周一 00:05–00:10 继续；暂停跨日不计。
    pause_start = dt.datetime(2026, 12, 6, 15, 50)
    pause = add_focus(db, sess, sid="focus-pause", title="暂停跨日专注",
                      started=pause_start, finished=dt.datetime(2026, 12, 6, 16, 10),
                      actual=600, category="英语")
    for row, segs in (
        (cross, [("start", cross_start), ("finish", cross_start + dt.timedelta(hours=1))]),
        (pause, [
            ("start", pause_start),
            ("pause", dt.datetime(2026, 12, 6, 15, 55)),
            ("resume", dt.datetime(2026, 12, 6, 16, 5)),
            ("finish", dt.datetime(2026, 12, 6, 16, 10)),
        ]),
    ):
        for kind, at in segs:
            db.add(FocusSegment(focus_session_id=row.id, kind=kind, at=at))
    # 进行中会话不应混入周统计。
    add_focus(db, sess, sid="focus-running", title="进行中专注",
              started=dt.datetime(2026, 12, 6, 16, 20), finished=None,
              actual=0, status="running")
    db.commit()

    monkeypatch.setattr(focus_api, "_sess", lambda _request, _db: sess)
    monkeypatch.setattr(focus_api, "_now", lambda: dt.datetime(2026, 12, 7, 2, 0))

    current = focus_api.focus_stats(None, week_start="2026-12-07", db=db)
    assert current["today_date"] == "2026-12-07"
    assert current["week_start"] == "2026-12-07"
    assert current["week_end"] == "2026-12-13"
    assert current["as_of"].endswith("Z")
    by_title = {s["task_title"]: s for s in current["sessions"]}
    assert by_title["周日跨周专注"]["period_seconds"] == 1800
    assert by_title["周日跨周专注"]["actual_seconds"] == 3600
    assert by_title["暂停跨日专注"]["period_seconds"] == 300
    assert by_title["暂停跨日专注"]["actual_seconds"] == 600
    assert "进行中专注" not in by_title
    assert current["week_seconds"] == 2100
    assert current["today_seconds"] == 2100
    assert current["days"][0]["seconds"] == 2100
    assert {c["name"]: c["seconds"] for c in current["categories"]} == {"数学": 1800, "英语": 300}

    previous = focus_api.focus_stats(None, week_start="2026-11-30", db=db)
    assert previous["week_start"] == "2026-11-30"
    assert previous["week_end"] == "2026-12-06"
    prev_by_title = {s["task_title"]: s for s in previous["sessions"]}
    assert prev_by_title["周日跨周专注"]["period_seconds"] == 1800
    assert prev_by_title["暂停跨日专注"]["period_seconds"] == 300
    assert previous["week_seconds"] == 2100
    assert previous["days"][6]["date"] == "2026-12-06"
    assert previous["days"][6]["seconds"] == 2100
    # 今日卡不受翻周影响。
    assert previous["today_seconds"] == 2100


def test_stats_are_isolated_by_account(db, monkeypatch):
    first, mat1 = seed_session(db, sid="user-a", token="token-a")
    second, mat2 = seed_session(db, sid="user-b", token="token-b")
    at = bj_day(2026, 12, 7) + dt.timedelta(hours=1)
    add_question(db, first, mat1, f"n1-{first.id}", "qa", "A 的题")
    add_question(db, second, mat2, f"n1-{second.id}", "qb", "B 的题")
    add_attempt(db, first, mat1, f"n1-{first.id}", "qa", at, True, sub="ia")
    add_attempt(db, second, mat2, f"n1-{second.id}", "qb", at, False, sub="ib")
    add_focus(db, first, sid="focus-a", title="A 专注",
              started=dt.datetime(2026, 12, 7, 0, 0),
              finished=dt.datetime(2026, 12, 7, 0, 10), actual=600)
    add_focus(db, second, sid="focus-b", title="B 专注",
              started=dt.datetime(2026, 12, 7, 1, 0),
              finished=dt.datetime(2026, 12, 7, 1, 20), actual=1200)
    db.commit()

    day = bj_day(2026, 12, 7)
    a_stats = stats_for(db, first, day, day + dt.timedelta(days=1))
    b_stats = stats_for(db, second, day, day + dt.timedelta(days=1))
    assert a_stats["attempts"] == 1 and a_stats["wrong"] == 0
    assert b_stats["attempts"] == 1 and b_stats["wrong"] == 1

    monkeypatch.setattr(focus_api, "_now", lambda: dt.datetime(2026, 12, 7, 2, 0))
    monkeypatch.setattr(focus_api, "_sess", lambda _request, db_: first)
    a_focus = focus_api.focus_stats(None, week_start="2026-12-07", db=db)
    monkeypatch.setattr(focus_api, "_sess", lambda _request, db_: second)
    b_focus = focus_api.focus_stats(None, week_start="2026-12-07", db=db)
    assert a_focus["week_seconds"] == 600
    assert b_focus["week_seconds"] == 1200
    assert [s["task_title"] for s in a_focus["sessions"]] == ["A 专注"]
    assert [s["task_title"] for s in b_focus["sessions"]] == ["B 专注"]



# ---------------- 专注统计：整秒分配与零计入明细 ----------------

def assert_focus_totals_match(payload):
    total = payload["week_seconds"]
    assert sum(day["seconds"] for day in payload["days"]) == total
    assert sum(category["seconds"] for category in payload["categories"]) == total
    assert sum(session["period_seconds"] for session in payload["sessions"]) == total
    assert len(payload["sessions"]) == payload["week_sessions"]


def test_focus_fractional_midnight_uses_cumulative_whole_seconds(db, monkeypatch):
    sess, _ = seed_session(db)
    # 北京周一 23:59:59.100 -> 周二 00:00:01.900，整次事实为 2 秒。
    start = dt.datetime(2026, 12, 7, 15, 59, 59, 100000)
    end = dt.datetime(2026, 12, 7, 16, 0, 1, 900000)
    row = add_focus(db, sess, sid="fraction-midnight", title="跨午夜余秒",
                    started=start, finished=end, actual=2)
    db.add_all([FocusSegment(focus_session_id=row.id, kind="start", at=start),
                FocusSegment(focus_session_id=row.id, kind="finish", at=end)])
    db.commit()
    before = (row.actual_seconds, row.started_at, row.finished_at, row.status)
    monkeypatch.setattr(focus_api, "_sess", lambda _request, _db: sess)
    monkeypatch.setattr(focus_api, "_now", lambda: dt.datetime(2026, 12, 9, 12))

    result = focus_api.focus_stats(None, week_start="2026-12-07", db=db)
    assert_focus_totals_match(result)
    assert result["week_seconds"] == 2
    assert [day["seconds"] for day in result["days"]] == [0, 2, 0, 0, 0, 0, 0]
    db.refresh(row)
    assert (row.actual_seconds, row.started_at, row.finished_at, row.status) == before
    # 计时业务 helper 没有替换成按日的统计取整算法。
    assert focus_api._seconds_between(db, row, start, end) == 2


def test_focus_fractional_cross_week_conserves_whole_session(db, monkeypatch):
    sess, _ = seed_session(db)
    start = dt.datetime(2026, 12, 6, 15, 59, 59, 100000)
    end = dt.datetime(2026, 12, 6, 16, 0, 1, 900000)
    row = add_focus(db, sess, sid="fraction-week", title="跨周余秒",
                    started=start, finished=end, actual=2)
    db.commit()
    monkeypatch.setattr(focus_api, "_sess", lambda _request, _db: sess)
    monkeypatch.setattr(focus_api, "_now", lambda: dt.datetime(2026, 12, 9, 12))

    previous = focus_api.focus_stats(None, week_start="2026-11-30", db=db)
    current = focus_api.focus_stats(None, week_start="2026-12-07", db=db)
    assert_focus_totals_match(previous)
    assert_focus_totals_match(current)
    assert previous["week_seconds"] + current["week_seconds"] == row.actual_seconds == 2
    assert previous["sessions"] == []  # 周日前半只有不足1秒，不虚构一个计入会话。
    assert current["sessions"][0]["period_seconds"] == 2


def test_focus_pause_across_week_has_no_zero_period_detail(db, monkeypatch):
    sess, _ = seed_session(db)
    start = dt.datetime(2026, 12, 6, 15, 58)
    pause = dt.datetime(2026, 12, 6, 15, 59)
    end = dt.datetime(2026, 12, 6, 16, 5)
    row = add_focus(db, sess, sid="zero-week", title="暂停跨周结束",
                    started=start, finished=end, actual=60)
    db.add_all([FocusSegment(focus_session_id=row.id, kind="start", at=start),
                FocusSegment(focus_session_id=row.id, kind="pause", at=pause),
                FocusSegment(focus_session_id=row.id, kind="finish", at=end)])
    db.commit()
    monkeypatch.setattr(focus_api, "_sess", lambda _request, _db: sess)
    monkeypatch.setattr(focus_api, "_now", lambda: dt.datetime(2026, 12, 9, 12))

    current = focus_api.focus_stats(None, week_start="2026-12-07", db=db)
    assert_focus_totals_match(current)
    assert current["week_sessions"] == 0
    assert current["sessions"] == [] and current["categories"] == []
    previous = focus_api.focus_stats(None, week_start="2026-11-30", db=db)
    assert_focus_totals_match(previous)
    assert previous["week_seconds"] == 60
    assert previous["sessions"][0]["actual_seconds"] == 60


def test_focus_fractional_pause_segments_and_saved_actual_cap(db, monkeypatch):
    sess, _ = seed_session(db)
    start = dt.datetime(2026, 12, 7, 15, 59, 58, 100000)
    pause = dt.datetime(2026, 12, 7, 15, 59, 58, 700000)
    resume = dt.datetime(2026, 12, 7, 15, 59, 59, 200000)
    end = dt.datetime(2026, 12, 7, 16, 0, 1, 100000)
    row = add_focus(db, sess, sid="fraction-pause", title="含暂停的余秒",
                    started=start, finished=end, actual=2)
    db.add_all([FocusSegment(focus_session_id=row.id, kind=kind, at=at)
                for kind, at in (("start", start), ("pause", pause), ("resume", resume), ("finish", end))])
    db.commit()
    monkeypatch.setattr(focus_api, "_sess", lambda _request, _db: sess)
    monkeypatch.setattr(focus_api, "_now", lambda: dt.datetime(2026, 12, 9, 12))

    result = focus_api.focus_stats(None, week_start="2026-12-07", db=db)
    assert_focus_totals_match(result)
    assert result["week_seconds"] == 2
    assert [day["seconds"] for day in result["days"][:2]] == [1, 1]
    assert result["sessions"][0]["actual_seconds"] == 2
    # 若存储事实低于活动段重建，统计也不能凭重建增大整次事实。
    row.actual_seconds = 1
    db.commit()
    capped = focus_api.focus_stats(None, week_start="2026-12-07", db=db)
    assert_focus_totals_match(capped)
    assert capped["week_seconds"] == capped["sessions"][0]["actual_seconds"] == 1
