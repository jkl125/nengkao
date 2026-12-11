import json
import os
import pathlib

_TEST_DB = pathlib.Path(__file__).resolve().parent / "test_nengkao.db"
if _TEST_DB.exists():
    _TEST_DB.unlink()
os.environ["DATABASE_URL"] = f"sqlite:///{_TEST_DB.as_posix()}"

BASE = pathlib.Path(__file__).resolve().parents[2]
CASES = json.loads((BASE / "contracts" / "cases.json").read_text(encoding="utf-8"))

from app.scoring import judge_slope  # noqa: E402
from app.planner import build_plan  # noqa: E402
from app.main import app as fastapi_app  # noqa: E402

POINTS = ["read-coords", "slope", "intercept", "two-point-form"]


def _nodes(case):
    nodes = {p: {"status": "untested"} for p in POINTS}
    for p, st in case["nodes"].items():
        nodes[p] = {"status": st["status"]}
    return nodes


def test_slope_cases():
    for c in CASES["slope"]:
        j = judge_slope(c["expr"])
        assert j["verdict"] == c["verdict"], (c, j)
        assert j["orderConsistent"] == c["orderConsistent"], (c, j)
        if c["numericValue"] is None:
            assert j["numericValue"] is None
        else:
            assert abs(j["numericValue"] - c["numericValue"]) < 1e-9, (c, j)


def test_plan_cases():
    for c in CASES["plans"]:
        plan = build_plan(_nodes(c), c["budget"])
        titles = [t["title"] for t in plan["fitted"]]
        assert titles == c["expectFitTitles"], (c["name"], titles)
        assert plan["total"] == c["total"], (c["name"], plan["total"])
        names = {d["pointName"] for d in plan["deferred"]}
        for n in c.get("expectDeferPointNames", []):
            assert n in names, (c["name"], names)
        if c.get("expectDeferContainsTitle"):
            dts = {d["title"] for d in plan["deferred"]}
            assert c["expectDeferContainsTitle"] in dts, (c["name"], dts)


def test_idempotency_and_isolation():
    from fastapi.testclient import TestClient
    from app.main import app
    from app.db import SessionLocal
    from app.models import Attempt

    with TestClient(app) as client:
        client.post("/api/session")
        body = {
            "questionId": "diag-slope",
            "step": "slope",
            "rawAnswer": "(3-7)/(3-1)",
            "usedHint": False,
            "submissionId": "sub-dup-1",
        }
        r1 = client.post("/api/attempts", json=body).json()
        r2 = client.post("/api/attempts", json=body).json()
        assert r1["duplicate"] is False
        assert r2["duplicate"] is True

        db = SessionLocal()
        try:
            cnt = db.query(Attempt).count()
        finally:
            db.close()
        assert cnt == 1, cnt

        st = client.get("/api/state").json()
        assert st["nodes"]["slope"]["status"] == "needs_hint"

        # 独立浏览器上下文（另一个 TestClient，独立 Cookie）
        with TestClient(app) as other:
            other.post("/api/session")
            st2 = other.get("/api/state").json()
            assert st2["nodes"]["slope"]["status"] == "untested"

def _upload_material(client, path: pathlib.Path, mode: str = "sample"):
    data = path.read_bytes()
    return client.post(
        "/api/materials/upload",
        files={"file": (path.name, data, "application/pdf")},
        data={"mode": mode},
    )


def test_ai_question_updates_node_status_and_plan(monkeypatch):
    from fastapi.testclient import TestClient
    import app.main as main_mod
    from app import maas

    counter = {"n": 0}

    def fake_question(*args, **kwargs):
        counter["n"] += 1
        n = counter["n"]
        return {
            "stem": f"基于原文的选择题 {n}：以下哪项正确？",
            "options": ["选项甲", "选项乙", "选项丙", "选项丁"],
            "correct_index": 2,
            "explanation": f"原文支持选项丙（第 {n} 题）；其余选项与原文不符。",
        }

    monkeypatch.setattr(maas, "generate_question", fake_question)
    monkeypatch.setattr(main_mod, "maas_configured", lambda: True)

    with TestClient(fastapi_app) as client:
        client.post("/api/session")
        resp = _upload_material(client, BASE / "docs/materials/A_由两点求一次函数式.pdf")
        assert resp.status_code == 200, resp.text
        state = resp.json()
        node = next(n for n in state["nodes"] if not n["legacy_point_id"])
        mid = state["material"]["id"]
        nid = node["id"]

        qresp = client.post(f"/api/materials/{mid}/nodes/{nid}/questions")
        assert qresp.status_code == 200, qresp.text
        question = qresp.json()["question"]
        assert "correct_index" not in question
        assert "explanation" not in question
        assert len(question["options"]) == 4

        wrong = client.post(
            f"/api/questions/{question['id']}/answer",
            json={"selectedIndex": 0, "submissionId": "node-wrong-1"},
        )
        assert wrong.status_code == 200, wrong.text
        wrong_data = wrong.json()
        assert wrong_data["correct"] is False
        assert wrong_data["correct_index"] == 2
        st = wrong_data["state"]
        node_state = next(n for n in st["nodes"] if n["id"] == nid)
        assert node_state["status"] == "needs_improvement"
        assert "答错" in node_state["statusRule"]
        tasks = st["plan"]["fitted"] + st["plan"]["deferred"]
        task = next(t for t in tasks if t.get("nodeId") == nid)
        assert task["available"] is True
        assert task["action"] == "practice"
        assert "错误" in task["reason"]

        q2 = client.post(f"/api/materials/{mid}/nodes/{nid}/questions").json()["question"]
        right = client.post(
            f"/api/questions/{q2['id']}/answer",
            json={"selectedIndex": 2, "submissionId": "node-right-1"},
        )
        assert right.status_code == 200, right.text
        right_data = right.json()
        assert right_data["correct"] is True
        st2 = right_data["state"]
        node_state2 = next(n for n in st2["nodes"] if n["id"] == nid)
        assert node_state2["status"] == "mastering"
        task2 = next(
            t for t in st2["plan"]["fitted"] + st2["plan"]["deferred"] if t.get("nodeId") == nid
        )
        assert task2["action"] == "practice"
        assert task2["review"] is False

        # 再连续答对两次 → 较熟练，但仍保留间隔复习机会
        for i in range(2):
            qn = client.post(f"/api/materials/{mid}/nodes/{nid}/questions").json()["question"]
            rn = client.post(
                f"/api/questions/{qn['id']}/answer",
                json={"selectedIndex": 2, "submissionId": f"node-right-{i + 2}"},
            )
            assert rn.status_code == 200, rn.text
        st3 = rn.json()["state"]
        node_state3 = next(n for n in st3["nodes"] if n["id"] == nid)
        assert node_state3["status"] == "proficient"
        review = next(
            t for t in st3["plan"]["fitted"] + st3["plan"]["deferred"] if t.get("nodeId") == nid
        )
        assert review["action"] == "practice"
        assert review["review"] is True
        assert review["available"] is True

        saved = client.get(f"/api/materials/{mid}/nodes/{nid}/questions").json()["questions"]
        assert any(q["answered"] for q in saved)
        answered = next(q for q in saved if q["answered"])
        assert answered["explanation"]
        assert answered["correct_index"] == 2


def test_course_share_and_guest_isolation():
    from fastapi.testclient import TestClient

    with TestClient(fastapi_app) as a:
        a.post("/api/session")
        resp = _upload_material(a, BASE / "docs/materials/A_由两点求一次函数式.pdf")
        assert resp.status_code == 200, resp.text
        material_id = resp.json()["material"]["id"]
        course = next(c for c in a.get("/api/courses").json()["courses"] if c["name"] == "高等数学")

        submitted = a.post(
            f"/api/materials/{material_id}/share",
            json={"course_id": course["id"], "action": "submit"},
        )
        assert submitted.status_code == 200, submitted.text
        assert submitted.json()["share"]["status"] == "submitted"
        confirmed = a.post(
            f"/api/materials/{material_id}/share",
            json={"course_id": course["id"], "action": "confirm"},
        )
        assert confirmed.status_code == 200, confirmed.text
        assert confirmed.json()["share"]["status"] == "confirmed"

        # A 在旧一次函数诊断中答错斜率，个人状态变化
        a.post(
            "/api/attempts",
            json={
                "questionId": "diag-slope",
                "step": "slope",
                "rawAnswer": "(3-7)/(3-1)",
                "usedHint": False,
                "submissionId": "share-a-slope",
            },
        )
        course_a = a.get(f"/api/courses/{course['id']}").json()
        slope_a = next(n for n in course_a["nodes"] if n["legacy_point_id"] == "slope")
        assert slope_a["status"] in ("needs_hint", "incorrect")

        with TestClient(fastapi_app) as b:
            b.post("/api/session")
            course_b = b.get(f"/api/courses/{course['id']}").json()
            assert any(m["filename"].startswith("A_") for m in course_b["materials"])
            slope_b = next(n for n in course_b["nodes"] if n["legacy_point_id"] == "slope")
            assert slope_b["status"] == "untested"

            # B 的个人材料默认不进入公共课程
            personal_b = _upload_material(b, BASE / "docs/materials/B_读图判断一次函数增减性.pdf")
            assert personal_b.status_code == 200, personal_b.text
            course_b2 = b.get(f"/api/courses/{course['id']}").json()
            assert all(not m["filename"].startswith("B_") for m in course_b2["materials"])

            # B 不能修改 A 的共享状态；但可读取已确认共享材料，状态仍为 B 自己的
            assert b.post(
                f"/api/materials/{material_id}/share",
                json={"course_id": course["id"], "action": "retract"},
            ).status_code == 404
            state_b = b.get(f"/api/materials/{material_id}/state")
            assert state_b.status_code == 200
            slope_state_b = next(n for n in state_b.json()["nodes"] if n["legacy_point_id"] == "slope")
            assert slope_state_b["status"] == "untested"

def test_exam_creation_scope_filters_shared_plan():
    from fastapi.testclient import TestClient

    with TestClient(fastapi_app) as c:
        c.post("/api/session")
        resp = _upload_material(c, BASE / "docs/materials/A_由两点求一次函数式.pdf")
        assert resp.status_code == 200, resp.text
        material_id = resp.json()["material"]["id"]
        course = next(x for x in c.get("/api/courses").json()["courses"] if x["name"] == "高等数学")
        assert c.post(
            f"/api/materials/{material_id}/share",
            json={"course_id": course["id"], "action": "submit"},
        ).status_code == 200
        assert c.post(
            f"/api/materials/{material_id}/share",
            json={"course_id": course["id"], "action": "confirm"},
        ).status_code == 200

        scope = "由两点求斜率 k"
        created = c.post("/api/exams", json={
            "name": "范围测试考试",
            "exam_date": "2026-12-31",
            "daily_minutes": 60,
            "course_ids": [course["id"]],
            "scope_titles": [scope],
            "description": "接口测试",
        })
        assert created.status_code == 200, created.text
        payload = created.json()
        created_exam = next(e for e in payload["exams"] if e["name"] == "范围测试考试")
        assert created_exam["scope_titles"] == [scope]
        assert payload["current_exam_id"] == created_exam["id"]

        detail = c.get(f"/api/courses/{course['id']}").json()
        tasks = detail["plan"]["fitted"] + detail["plan"]["deferred"]
        assert tasks, detail["plan"]
        assert all(t["pointName"] == scope for t in tasks)
        assert "考试范围" in detail["plan_note"] or scope in detail["plan_note"]
        # 样例材料的一次函数节点没有新材料题，计划中明确标不可练
        assert all(t["available"] is False for t in tasks if t.get("action") == "legacy")

def test_exam_ownership_edit_and_isolation():
    from fastapi.testclient import TestClient

    with TestClient(fastapi_app) as a:
        a.post("/api/session")
        course = next(x for x in a.get("/api/courses").json()["courses"] if x["name"] == "高等数学")
        created = a.post("/api/exams", json={
            "name": "A 的个人考试",
            "exam_date": "2027-03-01",
            "daily_minutes": 60,
            "course_ids": [course["id"]],
            "scope_titles": ["由两点求斜率 k"],
            "description": "个人考试隔离测试",
        })
        assert created.status_code == 200, created.text
        payload = created.json()
        mine = next(e for e in payload["exams"] if e["name"] == "A 的个人考试")
        assert mine["visibility"] == "personal"
        assert mine["editable"] is True
        public_exam = next(e for e in payload["exams"] if e["visibility"] == "public")
        assert public_exam["name"] in ("考研数学", "高等数学", "生物", "演示·高等数学", "演示·生物")
        assert public_exam["editable"] is False

        detail = a.get(f"/api/courses/{course['id']}").json()
        assert detail["plan"]["budget"] == 60
        assert "60 分钟" in detail["plan_note"]

        updated = a.put(f"/api/exams/{mine['id']}", json={
            "name": "A 的个人考试（改）",
            "exam_date": "2027-03-05",
            "daily_minutes": 45,
            "scope_titles": ["由两点求斜率 k", "读图识别一次函数图像"],
        })
        assert updated.status_code == 200, updated.text
        changed = next(e for e in updated.json()["exams"] if e["id"] == mine["id"])
        assert changed["name"] == "A 的个人考试（改）"
        assert changed["settings"]["daily_minutes"] == 45
        assert changed["scope_titles"] == ["由两点求斜率 k", "读图识别一次函数图像"]

        assert a.put(f"/api/exams/{public_exam['id']}", json={"name": "篡改公共考试"}).status_code == 403

        with TestClient(fastapi_app) as b:
            b.post("/api/session")
            names_b = {e["name"] for e in b.get("/api/exams").json()["exams"]}
            assert "A 的个人考试（改）" not in names_b
            assert names_b & {"考研数学", "高等数学"}
            assert b.put(f"/api/exams/{mine['id']}", json={"name": "B 篡改"}).status_code == 404


def test_mistakes_isolation_and_reanswer(monkeypatch):
    from fastapi.testclient import TestClient
    import app.main as main_mod
    from app import maas

    def fake_question(*args, **kwargs):
        return {
            "stem": "错题回顾测试题：以下哪项正确？",
            "options": ["甲", "乙", "丙", "丁"],
            "correct_index": 1,
            "explanation": "原文支持乙；其余选项与原文不符。",
        }

    monkeypatch.setattr(maas, "generate_question", fake_question)
    monkeypatch.setattr(main_mod, "maas_configured", lambda: True)

    with TestClient(fastapi_app) as a:
        a.post("/api/session")
        state = _upload_material(a, BASE / "docs/materials/A_由两点求一次函数式.pdf").json()
        node = next(n for n in state["nodes"] if not n["legacy_point_id"])
        mid, nid = state["material"]["id"], node["id"]

        q = a.post(f"/api/materials/{mid}/nodes/{nid}/questions").json()["question"]
        wrong = a.post(
            f"/api/questions/{q['id']}/answer",
            json={"selectedIndex": 0, "submissionId": "mistake-wrong-1"},
        )
        assert wrong.status_code == 200, wrong.text

        mistakes = a.get("/api/mistakes").json()
        assert mistakes["total"] == 1, mistakes
        item = mistakes["mistakes"][0]
        assert item["node_title"] == node["title"]
        assert item["stem"] == "错题回顾测试题：以下哪项正确？"
        assert item["selected_index"] == 0
        assert item["correct_index"] == 1
        assert item["explanation"]
        assert item["material_filename"].startswith("A_")
        assert item["page_no"] == node["page_no"]

        # 再次作答同一题并答对后，该题不再是未解决错题
        fixed = a.post(
            f"/api/questions/{q['id']}/answer",
            json={"selectedIndex": 1, "submissionId": "mistake-fix-1"},
        )
        assert fixed.status_code == 200, fixed.text
        assert fixed.json()["correct"] is True
        assert a.get("/api/mistakes").json()["total"] == 0

        with TestClient(fastapi_app) as b:
            b.post("/api/session")
            assert b.get("/api/mistakes").json()["total"] == 0


def test_assistant_citation_validation_and_isolation(monkeypatch):
    from fastapi.testclient import TestClient
    import app.main as main_mod
    from app import maas

    monkeypatch.setattr(main_mod, "maas_configured", lambda: True)

    with TestClient(fastapi_app) as a:
        a.post("/api/session")
        state = _upload_material(a, BASE / "docs/materials/A_由两点求一次函数式.pdf").json()
        node = next(n for n in state["nodes"] if not n["legacy_point_id"])
        mid, nid = state["material"]["id"], node["id"]
        page_text = next(p["text"] for p in state["pages"] if p["page_no"] == node["page_no"])
        valid_quote = page_text.strip().splitlines()[0][:20]

        # 引用无法在原文中找到 → 降级为不支持
        monkeypatch.setattr(
            maas,
            "ask_material",
            lambda *args, **kwargs: {
                "answer": "材料说斜率等于两坐标之差。",
                "supported": True,
                "citations": [{"page_no": node["page_no"], "quote": "这段原文根本不存在"}],
            },
        )
        bad = a.post(f"/api/materials/{mid}/nodes/{nid}/assistant", json={"question": "斜率怎么求？"})
        assert bad.status_code == 200, bad.text
        assert bad.json()["answer"]["supported"] is False
        assert bad.json()["answer"]["citations"] == []
        assert "没有找到" in bad.json()["answer"]["answer"]

        # 有效引用 → 保留并写入历史
        monkeypatch.setattr(
            maas,
            "ask_material",
            lambda *args, **kwargs: {
                "answer": "由两点求斜率，用纵坐标差除以横坐标差。",
                "supported": True,
                "citations": [{"page_no": node["page_no"], "quote": valid_quote}],
            },
        )
        ok = a.post(f"/api/materials/{mid}/nodes/{nid}/assistant", json={"question": "斜率怎么求？"})
        assert ok.status_code == 200, ok.text
        answer = ok.json()["answer"]
        assert answer["supported"] is True
        assert len(answer["citations"]) == 1
        assert answer["citations"][0]["page_no"] == node["page_no"]

        history = a.get(f"/api/materials/{mid}/nodes/{nid}/assistant").json()["messages"]
        assert len(history) == 4
        assert history[0]["role"] == "user"
        assert history[-1]["role"] == "assistant"
        assert history[-1]["citations"]

        # 材料不支持 → 明确说明且无引用
        monkeypatch.setattr(
            maas,
            "ask_material",
            lambda *args, **kwargs: {
                "answer": "材料中没有找到相关内容。",
                "supported": False,
                "citations": [],
            },
        )
        unsupported = a.post(
            f"/api/materials/{mid}/nodes/{nid}/assistant",
            json={"question": "材料的作者是谁？"},
        )
        assert unsupported.status_code == 200, unsupported.text
        assert unsupported.json()["answer"]["supported"] is False

        with TestClient(fastapi_app) as b:
            b.post("/api/session")
            denied = b.get(f"/api/materials/{mid}/nodes/{nid}/assistant")
            assert denied.status_code == 404

def test_plan_uses_exam_date_with_fixed_today():
    from app.mapgen import build_scope_plan

    nodes = [
        {"id": "a", "title": "待加强考点", "status": "needs_improvement", "material_id": "m", "last_practiced_at": "2027-01-08"},
        {"id": "b", "title": "未测考点", "status": "untested", "material_id": "m"},
        {"id": "c", "title": "掌握中考点", "status": "mastering", "material_id": "m", "last_practiced_at": "2027-01-09"},
        {"id": "d", "title": "较熟练考点", "status": "proficient", "material_id": "m", "last_practiced_at": "2027-01-09"},
    ]
    sprint = build_scope_plan(nodes, [], 20, 1, today="2027-01-10")
    near = build_scope_plan(nodes, [], 20, 3, today="2027-01-10")
    ample = build_scope_plan(nodes, [], 20, 30, today="2027-01-10")

    assert sprint["urgency"]["level"] == "sprint"
    assert near["urgency"]["level"] == "near"
    assert ample["urgency"]["level"] == "ample"
    assert sprint["today"] == "2027-01-10"

    sprint_keys = {t["key"] for t in sprint["fitted"]}
    near_keys = {t["key"] for t in near["fitted"]}
    ample_keys = {t["key"] for t in ample["fitted"]}
    assert "practice-d" not in sprint_keys
    assert "practice-d" in near_keys
    assert "practice-d" not in ample_keys
    assert any(t["key"] == "practice-d" for t in sprint["deferred"])
    assert any(t["key"] == "practice-d" for t in ample["review_scheduled"])
    assert sprint["total"] == 15
    assert near["total"] == 16
    assert ample["total"] == 14
    assert "距考试约 1 天" in sprint["capacityNote"]
    assert "距考试约 30 天" in ample["capacityNote"]


def test_interval_review_timing_with_fixed_today():
    from app.mapgen import build_scope_plan

    base = {"id": "d", "title": "较熟练考点", "status": "proficient", "material_id": "m"}
    due_node = {**base, "last_practiced_at": "2027-01-05"}
    pending_node = {**base, "last_practiced_at": "2027-01-09"}

    due = build_scope_plan([due_node], [], 30, 30, today="2027-01-10")
    task = due["fitted"][0]
    assert task["review"] is True
    assert task["reviewDue"] is True
    assert task["lastPracticedAt"] == "2027-01-05"
    assert task["nextReviewAt"] == "2027-01-08"
    assert "已到期" in task["reason"]

    pending = build_scope_plan([pending_node], [], 30, 30, today="2027-01-10")
    assert pending["fitted"] == []
    scheduled = pending["review_scheduled"][0]
    assert scheduled["reviewDue"] is False
    assert scheduled["nextReviewAt"] == "2027-01-12"
    assert "尚未到期" in scheduled["reason"]

    early = build_scope_plan([pending_node], [], 30, 3, today="2027-01-10")
    early_task = early["fitted"][0]
    assert early_task["reviewEarly"] is True
    assert "提前" in early_task["reason"]

    sprint = build_scope_plan([due_node], [], 30, 1, today="2027-01-10")
    assert sprint["fitted"] == []
    assert "冲刺期" in sprint["deferred"][0]["reason"]


def test_original_mistake_redo_resolves_and_persists(monkeypatch):
    from fastapi.testclient import TestClient
    import app.main as main_mod
    from app import maas

    def fake_question(*args, **kwargs):
        return {
            "stem": "原题重做测试：以下哪项正确？",
            "options": ["甲", "乙", "丙", "丁"],
            "correct_index": 2,
            "explanation": "原文支持丙。",
        }

    monkeypatch.setattr(maas, "generate_question", fake_question)
    monkeypatch.setattr(main_mod, "maas_configured", lambda: True)

    with TestClient(fastapi_app) as a:
        a.post("/api/session")
        state = _upload_material(a, BASE / "docs/materials/A_由两点求一次函数式.pdf").json()
        node = next(n for n in state["nodes"] if not n["legacy_point_id"])
        mid, nid = state["material"]["id"], node["id"]
        q = a.post(f"/api/materials/{mid}/nodes/{nid}/questions").json()["question"]
        a.post(
            f"/api/questions/{q['id']}/answer",
            json={"selectedIndex": 0, "submissionId": "redo-wrong-1"},
        )
        first = a.get("/api/mistakes").json()
        assert first["total"] == 1
        assert first["resolved_total"] == 0

        redo = a.post(
            f"/api/questions/{q['id']}/answer",
            json={"selectedIndex": 2, "submissionId": "redo-right-1"},
        )
        assert redo.status_code == 200, redo.text
        assert redo.json()["correct"] is True

        solved = a.get("/api/mistakes").json()
        assert solved["total"] == 0
        assert solved["resolved_total"] == 1
        item = solved["resolved"][0]
        assert item["question_id"] == q["id"]
        assert item["selected_index"] == 0
        assert item["resolved_selected_index"] == 2
        assert item["resolved_at"]
        assert item["resolved"] is True

        st = a.get(f"/api/materials/{mid}/state").json()
        node_state = next(n for n in st["nodes"] if n["id"] == nid)
        assert node_state["status"] == "needs_improvement"
        assert node_state["redo_correct"] >= 1 and node_state["independent_correct"] == 0
        assert "只答对旧题/辅助作答不会立即恢复较熟练" in node_state["evidence"]
        assert node_state["last_practiced_at"]
        tasks = st["plan"]["fitted"] + st["plan"]["deferred"] + st["plan"]["review_scheduled"]
        task = next(t for t in tasks if t.get("nodeId") == nid)
        assert task["action"] == "practice"
        assert task["status"] == "needs_improvement"
        cookie = dict(a.cookies)

    # 重新创建客户端（模拟刷新/重启）仍保持已解决
    with TestClient(fastapi_app) as a2:
        a2.cookies.update(cookie)
        persisted = a2.get("/api/mistakes").json()
        assert persisted["total"] == 0
        assert persisted["resolved_total"] == 1

    # 其他用户看不到该错题
    with TestClient(fastapi_app) as b:
        b.post("/api/session")
        other = b.get("/api/mistakes").json()
        assert other["total"] == 0
        assert other["resolved_total"] == 0

def test_course_map_exposes_page_text_and_edge_kind():
    from fastapi.testclient import TestClient

    with TestClient(fastapi_app) as a:
        a.post("/api/session")
        resp = _upload_material(a, BASE / "docs/materials/A_由两点求一次函数式.pdf")
        assert resp.status_code == 200, resp.text
        material_id = resp.json()["material"]["id"]
        course = next(x for x in a.get("/api/courses").json()["courses"] if x["name"] == "高等数学")
        assert a.post(
            f"/api/materials/{material_id}/share",
            json={"course_id": course["id"], "action": "submit"},
        ).status_code == 200
        assert a.post(
            f"/api/materials/{material_id}/share",
            json={"course_id": course["id"], "action": "confirm"},
        ).status_code == 200

        detail = a.get(f"/api/courses/{course['id']}").json()
        assert detail["nodes"], detail
        assert all(n.get("page_text") for n in detail["nodes"]), "课程节点应带真实该页原文"
        assert detail["edges"], "样例材料应有先修关系"
        assert any(not e["confirmed"] for e in detail["edges"])

        current_ids = {n["id"] for n in resp.json()["nodes"]}
        first = next(
            e
            for e in detail["edges"]
            if e["from_node_id"] in current_ids and e["to_node_id"] in current_ids
        )
        confirm = a.post(f"/api/map-edges/{first['id']}/confirm", json={"confirmed": True})
        assert confirm.status_code == 200, confirm.text
        after = a.get(f"/api/courses/{course['id']}").json()
        edge = next(e for e in after["edges"] if e["id"] == first["id"])
        assert edge["confirmed"] is True
        assert any(e["confirmed"] for e in after["edges"])
        assert any(not e["confirmed"] for e in after["edges"])

        with TestClient(fastapi_app) as b:
            b.post("/api/session")
            detail_b = b.get(f"/api/courses/{course['id']}").json()
            assert [n["title"] for n in detail_b["nodes"]] == [n["title"] for n in after["nodes"]]
            assert all(n["page_text"] for n in detail_b["nodes"])

def test_course_isolation_and_duplicate_titles_not_merged():
    from fastapi.testclient import TestClient

    def share(client, path: pathlib.Path, course_id: str):
        resp = _upload_material(client, path)
        assert resp.status_code == 200, resp.text
        mid = resp.json()["material"]["id"]
        assert client.post(
            f"/api/materials/{mid}/share",
            json={"course_id": course_id, "action": "submit"},
        ).status_code == 200
        assert client.post(
            f"/api/materials/{mid}/share",
            json={"course_id": course_id, "action": "confirm"},
        ).status_code == 200
        return mid, resp.json()["nodes"]

    with TestClient(fastapi_app) as a:
        a.post("/api/session")
        courses = {c["name"]: c for c in a.get("/api/courses").json()["courses"]}
        assert "生物" in courses
        math = courses["高等数学"]
        linear = courses["线性代数"]
        bio = courses["生物"]

        mid_a1, nodes_a1 = share(a, BASE / "docs/materials/A_由两点求一次函数式.pdf", math["id"])
        with TestClient(fastapi_app) as b:
            b.post("/api/session")
            mid_a2, _ = share(b, BASE / "docs/materials/A_由两点求一次函数式.pdf", math["id"])
            mid_b, nodes_b = share(b, BASE / "docs/materials/B_读图判断一次函数增减性.pdf", linear["id"])

        detail_math = a.get(f"/api/courses/{math['id']}").json()
        detail_linear = a.get(f"/api/courses/{linear['id']}").json()
        detail_bio = a.get(f"/api/courses/{bio['id']}").json()

        math_material_ids = {m["id"] for m in detail_math["materials"]}
        linear_material_ids = {m["id"] for m in detail_linear["materials"]}
        assert mid_a1 in math_material_ids and mid_a2 in math_material_ids
        assert mid_b not in math_material_ids
        assert mid_b in linear_material_ids
        assert mid_a1 not in linear_material_ids and mid_a2 not in linear_material_ids
        assert detail_bio["materials"] == [] and detail_bio["nodes"] == []

        title = next(n["title"] for n in nodes_a1 if not n.get("legacy_point_id"))
        duplicates = [n for n in detail_math["nodes"] if n["title"] == title]
        assert len(duplicates) >= 2
        assert len({n["id"] for n in duplicates}) == len(duplicates)
        assert len({n["material_id"] for n in duplicates}) >= 2
        assert all(n["material_filename"] for n in duplicates)
        assert any(n["material_id"] == mid_a1 for n in duplicates)
        assert any(n["material_id"] == mid_a2 for n in duplicates)
        assert nodes_b, "B 材料应有真实节点"

def test_pdf_page_range_preserves_original_page_numbers():
    from app.mapgen import extract_pdf_pages, verify_candidates

    data = (BASE / "docs/materials/A_由两点求一次函数式.pdf").read_bytes()
    pages, total, start, end = extract_pdf_pages(data, 2, 2)
    assert total >= 2
    assert (start, end) == (2, 2)
    assert len(pages) == 1 and pages[0].strip()

    quote = pages[0].strip().splitlines()[0]
    raw = [{
        "title": "按原页码核验",
        "ability_goal": "验证原 PDF 第 2 页引文",
        "page_no": 2,
        "evidence_quote": quote,
    }]
    nodes, edges, stats = verify_candidates(pages, raw, [], [2])
    assert len(nodes) == 1 and nodes[0]["page_no"] == 2
    assert edges == [] and stats["verified"] == 1

    wrong_page = [{**raw[0], "page_no": 1}]
    dropped_nodes, _, dropped_stats = verify_candidates(pages, wrong_page, [], [2])
    assert dropped_nodes == []
    assert dropped_stats["dropped"] == 1
    assert "不在本次处理范围内" in dropped_stats["dropped_items"][0]["reason"]


def test_account_register_login_isolation_and_guest_migration(monkeypatch):
    from fastapi.testclient import TestClient
    import app.main as main_mod
    from app import maas
    from app.db import SessionLocal
    from app.models import UserAccount

    monkeypatch.setattr(main_mod, "maas_configured", lambda: True)
    monkeypatch.setattr(maas, "generate_question", lambda *a, **k: {
        "stem": "账号迁移测试题：以下哪项正确？",
        "options": ["甲", "乙", "丙", "丁"],
        "correct_index": 2,
        "explanation": "原文支持丙。",
    })

    password = "Passw0rd!123"
    username = "auth_account_a"
    with TestClient(fastapi_app) as guest:
        guest.post("/api/session")
        course = next(x for x in guest.get("/api/courses").json()["courses"] if x["name"] == "高等数学")
        state = _upload_material(guest, BASE / "docs/materials/A_由两点求一次函数式.pdf").json()
        node = next(n for n in state["nodes"] if not n["legacy_point_id"])
        exam = guest.post("/api/exams", json={
            "name": "账号迁移考试",
            "exam_date": "2027-06-30",
            "daily_minutes": 45,
            "course_ids": [course["id"]],
            "scope_titles": [node["title"]],
        }).json()["exams"]
        assert any(e["name"] == "账号迁移考试" for e in exam)
        q = guest.post(f"/api/materials/{state['material']['id']}/nodes/{node['id']}/questions").json()["question"]
        guest.post(f"/api/questions/{q['id']}/answer", json={"selectedIndex": 0, "submissionId": "auth-guest-1"})
        status = guest.get("/api/auth/status").json()
        assert status["authenticated"] is False and status["can_migrate"] is True
        registered = guest.post("/api/auth/register", json={
            "username": username, "password": password, "migrate_guest": True
        })
        assert registered.status_code == 200, registered.text
        assert registered.json()["authenticated"] is True
        assert registered.json()["migrated"] is True
        assert registered.json()["username"] == username
        assert len(guest.get("/api/materials").json()["materials"]) >= 1
        assert any(e["name"] == "账号迁移考试" for e in guest.get("/api/exams").json()["exams"])

    db = SessionLocal()
    try:
        account = db.query(UserAccount).filter(UserAccount.username == username).first()
        assert account is not None
        assert account.password_hash.startswith("scrypt$")
        assert password not in account.password_hash
    finally:
        db.close()

    with TestClient(fastapi_app) as other_device:
        logged = other_device.post("/api/auth/login", json={"username": username, "password": password})
        assert logged.status_code == 200, logged.text
        assert logged.json()["authenticated"] is True
        materials = other_device.get("/api/materials").json()["materials"]
        assert any(m["filename"].startswith("A_") for m in materials)
        exams = other_device.get("/api/exams").json()["exams"]
        assert any(e["name"] == "账号迁移考试" and not e["is_public"] for e in exams)
        assert other_device.post("/api/auth/login", json={"username": username, "password": "wrong-password"}).status_code == 401

    with TestClient(fastapi_app) as other_account:
        other_account.post("/api/session")
        assert other_account.get("/api/materials").json()["materials"] == []
        public_names = {e["name"] for e in other_account.get("/api/exams").json()["exams"] if e["is_public"]}
        assert "高等数学" in public_names
        assert "账号迁移考试" not in {e["name"] for e in other_account.get("/api/exams").json()["exams"]}
        duplicate = other_account.post("/api/auth/register", json={
            "username": username, "password": password, "migrate_guest": False
        })
        assert duplicate.status_code == 409


def test_account_migration_conflict_does_not_overwrite(monkeypatch):
    from fastapi.testclient import TestClient

    password = "Passw0rd!456"
    username = "auth_account_c"
    with TestClient(fastapi_app) as c:
        c.post("/api/session")
        registered = c.post("/api/auth/register", json={
            "username": username, "password": password, "migrate_guest": False
        })
        assert registered.status_code == 200, registered.text
        c_material = _upload_material(c, BASE / "docs/materials/A_由两点求一次函数式.pdf").json()["material"]
        assert c.get("/api/materials").json()["materials"]

        with TestClient(fastapi_app) as guest:
            guest.post("/api/session")
            guest_material = _upload_material(guest, BASE / "docs/materials/A_由两点求一次函数式.pdf").json()["material"]
            conflict = guest.post("/api/auth/login", json={
                "username": username, "password": password, "migrate_guest": True
            })
            assert conflict.status_code == 409
            # 冲突不能改变目标账号数据
            still_c = c.get("/api/materials").json()["materials"]
            assert len(still_c) == 1 and still_c[0]["id"] == c_material["id"]
            # 取消迁移后可以正常登录，访客数据保留在访客会话
            normal = guest.post("/api/auth/login", json={
                "username": username, "password": password, "migrate_guest": False
            })
            assert normal.status_code == 200, normal.text
            assert len(guest.get("/api/materials").json()["materials"]) == 1
            assert guest.get("/api/materials").json()["materials"][0]["id"] == c_material["id"]
            # 同一账号会话再次请求迁移是幂等的
            again = guest.post("/api/auth/login", json={
                "username": username, "password": password, "migrate_guest": True
            })
            assert again.status_code == 200, again.text
            assert again.json()["migrated"] is False


def test_account_login_sessions_are_independent_and_revocable():
    from fastapi.testclient import TestClient

    password = "Passw0rd!S1"
    username = "auth_session_a"
    with TestClient(fastapi_app) as first:
        first.post("/api/session")
        r = first.post("/api/auth/register", json={
            "username": username, "password": password, "migrate_guest": False
        })
        assert r.status_code == 200, r.text
        first_token = first.cookies.get("nengkao_sid")
        assert first_token

    with TestClient(fastapi_app) as second:
        r = second.post("/api/auth/login", json={"username": username, "password": password})
        assert r.status_code == 200, r.text
        second_token = second.cookies.get("nengkao_sid")
        assert second_token and second_token != first_token
        assert second.get("/api/materials").status_code == 200

    # 重新构造旧 token 客户端，模拟浏览器 A 退出前保存的凭据
    with TestClient(fastapi_app) as first_again:
        first_again.post("/api/session")
        first_again.cookies.set("nengkao_sid", first_token)
        assert first_again.post("/api/auth/logout").status_code == 200

    stale = TestClient(fastapi_app)
    stale.cookies.set("nengkao_sid", first_token)
    assert stale.get("/api/materials").status_code == 401
    assert stale.get("/api/auth/status").json()["authenticated"] is False

    # 第二个浏览器的独立登录仍有效
    assert second.get("/api/auth/status").json()["authenticated"] is True
    assert second.get("/api/materials").status_code == 200


def test_account_login_expiry_and_guest_token_rotation():
    import datetime as dt
    from fastapi.testclient import TestClient
    from app.db import SessionLocal
    from app.models import AccountLogin

    password = "Passw0rd!S2"
    username = "auth_session_b"
    with TestClient(fastapi_app) as client:
        client.post("/api/session")
        r = client.post("/api/auth/register", json={
            "username": username, "password": password, "migrate_guest": False
        })
        assert r.status_code == 200, r.text
        token = client.cookies.get("nengkao_sid")

    db = SessionLocal()
    try:
        login = db.query(AccountLogin).filter(AccountLogin.token == token).first()
        assert login is not None
        login.expires_at = dt.datetime.utcnow() - dt.timedelta(seconds=1)
        db.commit()
    finally:
        db.close()

    expired = TestClient(fastapi_app)
    expired.cookies.set("nengkao_sid", token)
    assert expired.get("/api/materials").status_code == 401

    # 访客迁移后，旧访客 token 失效；新账号登录会话仍能访问完整数据
    with TestClient(fastapi_app) as guest:
        guest.post("/api/session")
        state = _upload_material(guest, BASE / "docs/materials/A_由两点求一次函数式.pdf").json()
        old_guest_token = guest.cookies.get("nengkao_sid")
        migrated = guest.post("/api/auth/register", json={
            "username": "auth_session_c", "password": password, "migrate_guest": True
        })
        assert migrated.status_code == 200 and migrated.json()["migrated"] is True
        assert guest.get("/api/materials").status_code == 200
        new_login_token = guest.cookies.get("nengkao_sid")
        assert new_login_token and new_login_token != old_guest_token

        stale_guest = TestClient(fastapi_app)
        stale_guest.cookies.set("nengkao_sid", old_guest_token)
        assert stale_guest.get("/api/materials").status_code == 401


def test_simulation_prepare_fill_start_and_exam_flow(monkeypatch):
    import datetime as dt
    from fastapi.testclient import TestClient
    import app.main as main_mod
    from app import maas
    from app.db import SessionLocal
    from app.models import SimulationPaper

    counter = {"n": 0}

    def fake_question(*args, **kwargs):
        counter["n"] += 1
        n = counter["n"]
        return {
            "stem": f"模拟考试题 {n}：以下哪项正确？",
            "options": ["甲", "乙", "丙", "丁"],
            "correct_index": 2,
            "explanation": f"原文支持丙（第 {n} 题）。",
        }

    monkeypatch.setattr(main_mod, "maas_configured", lambda: True)
    monkeypatch.setattr(maas, "generate_question", fake_question)

    with TestClient(fastapi_app) as a:
        a.post("/api/session")
        course = next(x for x in a.get("/api/courses").json()["courses"] if x["name"] == "高等数学")
        state = _upload_material(a, BASE / "docs/materials/A_由两点求一次函数式.pdf").json()
        material_id = state["material"]["id"]
        assert a.post(f"/api/materials/{material_id}/share", json={"course_id": course["id"], "action": "submit"}).status_code == 200
        assert a.post(f"/api/materials/{material_id}/share", json={"course_id": course["id"], "action": "confirm"}).status_code == 200
        nodes = [n for n in state["nodes"] if not n["legacy_point_id"]]
        assert nodes

        # 新账号 0 题：预览显示可用/缺少与考点范围
        preview = a.post("/api/simulations/preview", json={"course_id": course["id"], "question_count": 3, "duration_minutes": 5}).json()
        assert preview["available_count"] == 0 and preview["missing_count"] == 3
        assert preview["nodes"] and preview["nodes"][0]["available_questions"] == 0

        created = a.post("/api/simulations", json={"course_id": course["id"], "question_count": 3, "duration_minutes": 5, "title": "模拟考试验收"})
        assert created.status_code == 200, created.text
        paper = created.json()
        assert paper["status"] == "preparing"
        assert paper["question_count"] == 0 and paper["target_count"] == 3
        assert paper["can_start"] is False and paper["can_answer"] is False
        assert all("correct_index" not in it and "explanation" not in it for it in paper["items"])
        pid = paper["id"]

        # 未开始不能作答/交卷/开始
        assert a.post(f"/api/simulations/{pid}/answers", json={"item_id": "x", "selected_index": 0}).status_code == 409
        assert a.post(f"/api/simulations/{pid}/submit").status_code == 409
        assert a.post(f"/api/simulations/{pid}/start").status_code == 409

        # 分批补题；重复/多余点击不重复生成
        f1 = a.post(f"/api/simulations/{pid}/fill", json={"max_new": 1}).json()
        assert f1["added"] == 1 and f1["paper"]["question_count"] == 1 and f1["paper"]["status"] == "preparing"
        f2 = a.post(f"/api/simulations/{pid}/fill", json={"max_new": 1}).json()
        assert f2["added"] == 1 and f2["paper"]["question_count"] == 2
        f3 = a.post(f"/api/simulations/{pid}/fill", json={"max_new": 5}).json()
        assert f3["added"] == 1 and f3["paper"]["status"] == "ready" and f3["paper"]["question_count"] == 3
        f4 = a.post(f"/api/simulations/{pid}/fill", json={"max_new": 5}).json()
        assert f4["added"] == 0 and f4["paper"]["question_count"] == 3
        stems = [it["stem"] for it in f3["paper"]["items"]]
        assert len(stems) == len(set(stems)) == 3

        # 准备阶段不返回正确答案/解析
        ready = a.get(f"/api/simulations/{pid}").json()
        assert ready["status"] == "ready" and ready["can_start"] is True
        assert all("correct_index" not in it and "correct" not in it and "explanation" not in it for it in ready["items"])

        # 开始考试：服务端设置截止时间，准备期间不计时
        started = a.post(f"/api/simulations/{pid}/start").json()
        assert started["status"] == "draft" and started["can_answer"] is True
        assert started["started_at"] is not None and started["deadline_at"] is not None
        assert 290 <= started["remaining_seconds"] <= 300
        assert a.post(f"/api/simulations/{pid}/start").json()["status"] == "draft"

        first, second, third = started["items"]
        assert a.post(f"/api/simulations/{pid}/answers", json={"item_id": first["id"], "selected_index": 0}).status_code == 200
        a.post(f"/api/simulations/{pid}/answers", json={"item_id": second["id"], "selected_index": 2})
        refreshed = a.get(f"/api/simulations/{pid}").json()
        assert refreshed["items"][0]["selected_index"] == 0
        assert refreshed["items"][1]["selected_index"] == 2
        assert all("correct_index" not in it for it in refreshed["items"])

        submitted = a.post(f"/api/simulations/{pid}/submit").json()
        assert submitted["status"] == "submitted"
        assert (submitted["correct_count"], submitted["wrong_count"], submitted["unanswered_count"]) == (1, 1, 1)
        assert submitted["score"] == 33
        assert submitted["items"][0]["correct"] is False and submitted["items"][1]["correct"] is True
        assert submitted["items"][2]["correct"] is None
        assert submitted["items"][1]["explanation"]
        assert a.post(f"/api/simulations/{pid}/submit").json()["score"] == 33
        assert a.get("/api/mistakes").json()["total"] >= 1

        # 第二张卷复用已生成题目，直接 ready；开始后构造过期触发惰性交卷
        exp = a.post("/api/simulations", json={"course_id": course["id"], "question_count": 3, "duration_minutes": 5, "title": "超时试卷"}).json()
        guard = 0
        while exp["status"] == "preparing" and guard < 5:
            exp = a.post(f"/api/simulations/{exp['id']}/fill", json={"max_new": 3}).json()["paper"]
            guard += 1
        assert exp["status"] == "ready"
        assert a.post(f"/api/simulations/{exp['id']}/start").status_code == 200
        db = SessionLocal()
        try:
            p = db.query(SimulationPaper).filter(SimulationPaper.id == exp["id"]).first()
            p.deadline_at = dt.datetime.utcnow() - dt.timedelta(seconds=1)
            db.commit()
        finally:
            db.close()
        expired = a.get(f"/api/simulations/{exp['id']}").json()
        assert expired["status"] == "submitted" and expired["unanswered_count"] == 3

        # 已开始/已交卷不可放弃
        assert a.delete(f"/api/simulations/{pid}").status_code == 409

    with TestClient(fastapi_app) as b:
        b.post("/api/session")
        assert b.get(f"/api/simulations/{pid}").status_code == 404
        assert b.get("/api/simulations").json()["simulations"] == []


def test_simulation_fill_partial_failure_then_retry(monkeypatch):
    from fastapi.testclient import TestClient
    import app.main as main_mod
    from app import maas

    state = {"allow": False, "n": 0}

    def flaky_question(*args, **kwargs):
        if not state["allow"]:
            raise maas.MaasError("模拟网络错误")
        state["n"] += 1
        return {
            "stem": f"重试成功题目 {state['n']}：以下哪项正确？",
            "options": ["甲", "乙", "丙", "丁"],
            "correct_index": 1,
            "explanation": "重试后成功生成。",
        }

    monkeypatch.setattr(main_mod, "maas_configured", lambda: True)
    monkeypatch.setattr(maas, "generate_question", flaky_question)

    with TestClient(fastapi_app) as client:
        client.post("/api/session")
        course = next(x for x in client.get("/api/courses").json()["courses"] if x["name"] == "高等数学")
        state_json = _upload_material(client, BASE / "docs/materials/A_由两点求一次函数式.pdf").json()
        material_id = state_json["material"]["id"]
        client.post(f"/api/materials/{material_id}/share", json={"course_id": course["id"], "action": "submit"})
        client.post(f"/api/materials/{material_id}/share", json={"course_id": course["id"], "action": "confirm"})

        created = client.post("/api/simulations", json={"course_id": course["id"], "question_count": 1, "duration_minutes": 5}).json()
        assert created["status"] == "preparing"
        pid = created["id"]

        first = client.post(f"/api/simulations/{pid}/fill", json={"max_new": 5}).json()
        assert first["added"] == 0 and first["failed"], first
        assert any("失败" in f["reason"] for f in first["failed"])
        assert first["paper"]["status"] == "preparing" and first["paper"]["question_count"] == 0

        state["allow"] = True
        second = client.post(f"/api/simulations/{pid}/fill", json={"max_new": 5}).json()
        assert second["added"] == 1 and second["paper"]["status"] == "ready"
        assert second["paper"]["question_count"] == 1

def test_material_source_preview_permissions_and_retry(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient
    import app.main as main_mod
    from app.db import SessionLocal
    from app.models import Material

    monkeypatch.setattr(main_mod, "PDF_STORAGE_DIR", str(tmp_path))
    a_bytes = (BASE / "docs/materials/A_由两点求一次函数式.pdf").read_bytes()
    b_bytes = (BASE / "docs/materials/B_读图判断一次函数增减性.pdf").read_bytes()

    with TestClient(fastapi_app) as a:
        a.post("/api/session")
        state = _upload_material(a, BASE / "docs/materials/A_由两点求一次函数式.pdf").json()
        mid = state["material"]["id"]
        assert state["material"]["source_available"] is True
        assert state["material"]["source_saved_at"]

        src = a.get(f"/api/materials/{mid}/source")
        assert src.status_code == 200 and src.content[:4] == b"%PDF"
        png = a.get(f"/api/materials/{mid}/pages/1/preview.png")
        assert png.status_code == 200
        assert png.headers["content-type"].startswith("image/png")
        assert png.content[:8] == b"\x89PNG\r\n\x1a\n"
        assert a.get(f"/api/materials/{mid}/pages/99/preview.png").status_code == 422

        with TestClient(fastapi_app) as b:
            b.post("/api/session")
            assert b.get(f"/api/materials/{mid}/source").status_code == 404
            assert b.get(f"/api/materials/{mid}/pages/1/preview.png").status_code == 404

            course = next(x for x in a.get("/api/courses").json()["courses"] if x["name"] == "高等数学")
            a.post(f"/api/materials/{mid}/share", json={"course_id": course["id"], "action": "submit"})
            a.post(f"/api/materials/{mid}/share", json={"course_id": course["id"], "action": "confirm"})
            assert b.get(f"/api/materials/{mid}/source").status_code == 200
            assert b.get(f"/api/materials/{mid}/pages/1/preview.png").status_code == 200

        bad = a.post(
            f"/api/materials/{mid}/source",
            files={"file": ("B.pdf", b_bytes, "application/pdf")},
        )
        assert bad.status_code == 409 and "摘要" in bad.json()["detail"]

        db = SessionLocal()
        try:
            m = db.query(Material).filter(Material.id == mid).first()
            m.source_key = None
            m.source_size = None
            m.source_saved_at = None
            db.commit()
        finally:
            db.close()
        missing = a.get(f"/api/materials/{mid}/source")
        assert missing.status_code == 404 and "原件不可用" in missing.json()["detail"]
        assert a.get(f"/api/materials/{mid}/pages/1/preview.png").status_code == 404

        again = a.post(
            f"/api/materials/{mid}/source",
            files={"file": ("A.pdf", a_bytes, "application/pdf")},
        )
        assert again.status_code == 200 and again.json()["source_available"] is True
        assert a.get(f"/api/materials/{mid}/source").status_code == 200
        assert a.get(f"/api/materials/{mid}/pages/1/preview.png").status_code == 200


def test_node_status_distinct_evidence(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient
    import app.main as main_mod
    from app import maas
    from app.db import SessionLocal
    from app.models import Material, NodeAttempt, GeneratedQuestion

    monkeypatch.setattr(main_mod, "PDF_STORAGE_DIR", str(tmp_path))
    counter = {"n": 0}

    def fake_question(*args, **kwargs):
        counter["n"] += 1
        n = counter["n"]
        stem = f"掌握度证据题 {n}：以下哪项正确？"
        return {
            "stem": stem,
            "options": ["甲", "乙", "丙", "丁"],
            "correct_index": 2,
            "explanation": f"原文支持丙（{n}）。",
        }

    monkeypatch.setattr(main_mod, "maas_configured", lambda: True)
    monkeypatch.setattr(maas, "generate_question", fake_question)

    with TestClient(fastapi_app) as a:
        a.post("/api/session")
        state = _upload_material(a, BASE / "docs/materials/A_由两点求一次函数式.pdf").json()
        mid = state["material"]["id"]
        node = next(n for n in state["nodes"] if not n["legacy_point_id"])

        qids = []
        for _ in range(5):
            r = a.post(f"/api/materials/{mid}/nodes/{node['id']}/questions")
            assert r.status_code == 200, r.text
            qids.append(r.json()["question"]["id"])

        def answer(qid, idx, sub, **extra):
            r = a.post(
                f"/api/questions/{qid}/answer",
                json={"selectedIndex": idx, "submissionId": sub, **extra},
            )
            assert r.status_code == 200, r.text

        def node_state():
            st = a.get(f"/api/materials/{mid}/state").json()
            return next(n for n in st["nodes"] if n["id"] == node["id"])

        answer(qids[0], 2, "same-0")
        for i in range(1, 3):
            answer(qids[0], 2, f"same-{i}", is_redo=True)
        st = node_state()
        assert st["distinct_questions"] == 1 and st["distinct_correct"] == 1
        assert st["redo_attempts"] >= 2 and st["redo_correct"] >= 2
        assert st["status"] == "mastering"
        assert "独立答对" in st["evidence"] and "原题重做" in st["evidence"]

        answer(qids[1], 2, "distinct-1")
        answer(qids[2], 2, "distinct-2")
        st = node_state()
        assert st["distinct_correct"] == 3 and st["status"] == "proficient"

        before = st["distinct_questions"]
        db = SessionLocal()
        try:
            base_q = db.query(GeneratedQuestion).filter(GeneratedQuestion.id == qids[0]).first()
            m = db.query(Material).filter(Material.id == mid).first()
            db.add(GeneratedQuestion(
                id="dupstemq1",
                session_id=m.session_id,
                material_id=mid,
                node_id=node["id"],
                stem=base_q.stem,
                options=base_q.options,
                correct_index=2,
                explanation="重复题干用于验证去重",
                page_no=1,
                evidence_quote="",
                source="sample",
            ))
            db.add(NodeAttempt(
                session_id=m.session_id,
                material_id=mid,
                node_id=node["id"],
                question_id="dupstemq1",
                selected_index=2,
                correct=True,
                submission_id="dup-stem-attempt",
            ))
            db.commit()
        finally:
            db.close()
        st = node_state()
        assert st["distinct_questions"] == before
        assert st["distinct_correct"] == 3
        assert st["status"] == "proficient"

        answer(qids[4], 2, "new-distinct")
        st = node_state()
        assert st["distinct_questions"] == before + 1
        assert st["distinct_correct"] == 4
        assert st["status"] == "proficient"

        answer(qids[3], 0, "recent-wrong")
        st = node_state()
        assert st["status"] == "needs_improvement"
        assert st["last_outcome"] == "wrong"
        assert st["distinct_questions"] == 5 and st["distinct_correct"] == 4
        assert "最近一次答错" in st["evidence"]

def test_assistant_citations_use_physical_page_numbers():
    from app.learning import normalize_hint, normalize_explain

    pages = ["第15页原文甲", "第16页原文乙", "第17页原文丙"]
    numbers = [15, 16, 17]
    hint = normalize_hint(
        {
            "hint": "先观察第16页的乙，再推导",
            "supported": True,
            "citations": [
                {"page_no": 16, "quote": "第16页原文乙"},
                {"page_no": 1, "quote": "第16页原文乙"},
            ],
        },
        pages,
        1,
        numbers,
    )
    assert hint["supported"] is True
    assert len(hint["citations"]) == 1 and hint["citations"][0]["page_no"] == 16
    explain = normalize_explain(
        {
            "supported": True,
            "summary": "对照第16页",
            "correct_points": ["乙"],
            "missing_points": [],
            "correction_points": [],
            "out_of_scope": [],
            "citations": [{"page_no": 16, "quote": "第16页原文乙"}],
        },
        pages,
        numbers,
    )
    assert explain["supported"] is True and explain["citations"][0]["page_no"] == 16


def test_assistant_hint_explain_modes_and_sim_block(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient
    import app.main as main_mod
    from app import maas
    from app.db import SessionLocal
    from app.models import NodeAttempt

    monkeypatch.setattr(main_mod, "PDF_STORAGE_DIR", str(tmp_path))
    flags = {"leak": False, "nocite": False}
    quote_holder = {"text": ""}

    def fake_hint(*args, **kwargs):
        level = kwargs.get("level", 1)
        if flags["leak"]:
            return {"hint": "正确答案是 A，选A。", "supported": True, "citations": [{"page_no": 1, "quote": quote_holder["text"]}]}
        return {"hint": f"第{level}级学习提示：先回忆原文关键词，再逐步推导。", "supported": True, "citations": [{"page_no": 1, "quote": quote_holder["text"]}]}

    def fake_explain(*args, **kwargs):
        if flags["nocite"]:
            return {"supported": True, "summary": "你的表述基本正确。", "correct_points": ["方向正确"], "missing_points": [], "correction_points": [], "out_of_scope": [], "citations": []}
        return {"supported": True, "summary": "你的表述部分正确。", "correct_points": ["抓住了斜率方向"], "missing_points": ["尚未说明截距"], "correction_points": ["需要区分横纵坐标"], "out_of_scope": ["材料未涉及更高阶导数"], "citations": [{"page_no": 1, "quote": quote_holder["text"]}]}

    def fake_ask(*args, **kwargs):
        return {"answer": "原文支持该回答。", "supported": True, "citations": [{"page_no": 1, "quote": quote_holder["text"]}]}

    def fake_question(*args, **kwargs):
        return {"stem": "助手模式测试题：以下哪项正确？", "options": ["甲", "乙", "丙", "丁"], "correct_index": 2, "explanation": "原文支持丙。"}

    monkeypatch.setattr(main_mod, "maas_configured", lambda: True)
    monkeypatch.setattr(maas, "hint_material", fake_hint)
    monkeypatch.setattr(maas, "explain_material", fake_explain)
    monkeypatch.setattr(maas, "ask_material", fake_ask)
    monkeypatch.setattr(maas, "generate_question", fake_question)

    with TestClient(fastapi_app) as a:
        a.post("/api/session")
        state = _upload_material(a, BASE / "docs/materials/A_由两点求一次函数式.pdf").json()
        mid = state["material"]["id"]
        node = next(n for n in state["nodes"] if not n["legacy_point_id"])
        nid = node["id"]
        quote_holder["text"] = state["pages"][0]["text"][:12].strip()
        db = SessionLocal()
        try:
            before_attempts = db.query(NodeAttempt).filter(NodeAttempt.material_id == mid).count()
        finally:
            db.close()

        h1 = a.post(f"/api/materials/{mid}/nodes/{nid}/assistant", json={"mode": "hint", "hint_level": 1})
        assert h1.status_code == 200, h1.text
        p1 = h1.json()["answer"]
        assert p1["level"] == 1 and "第1级" in p1["hint"] and p1["supported"] is True
        assert p1["citations"][0]["page_no"] == 1
        assert h1.json()["messages"][-1]["mode"] == "hint"

        h2 = a.post(f"/api/materials/{mid}/nodes/{nid}/assistant", json={"mode": "hint", "hint_level": 2})
        assert h2.status_code == 200 and "第2级" in h2.json()["answer"]["hint"]

        flags["leak"] = True
        leak = a.post(f"/api/materials/{mid}/nodes/{nid}/assistant", json={"mode": "hint", "hint_level": 1})
        assert leak.status_code == 502 and "泄露" in leak.json()["detail"]
        flags["leak"] = False

        ex = a.post(f"/api/materials/{mid}/nodes/{nid}/assistant", json={"mode": "explain", "question": "我认为 k 是斜率，b 是截距。"})
        assert ex.status_code == 200, ex.text
        exp = ex.json()["answer"]
        assert exp["correct_points"] and exp["missing_points"] and exp["correction_points"]
        assert exp["out_of_scope"] and exp["citations"][0]["page_no"] == 1
        assert ex.json()["messages"][-1]["mode"] == "explain"

        flags["nocite"] = True
        ex2 = a.post(f"/api/materials/{mid}/nodes/{nid}/assistant", json={"mode": "explain", "question": "我认为任意函数都是线性的。"})
        assert ex2.status_code == 200
        exp2 = ex2.json()["answer"]
        assert exp2["supported"] is False and "材料中没有找到" in exp2["summary"]
        flags["nocite"] = False

        history = a.get(f"/api/materials/{mid}/nodes/{nid}/assistant").json()["messages"]
        assert {m["mode"] for m in history} >= {"hint", "explain"}
        st = a.get(f"/api/materials/{mid}/state").json()
        node_after = next(n for n in st["nodes"] if n["id"] == nid)
        assert node_after["status"] == "untested"
        assert a.get("/api/mistakes").json()["total"] == 0
        db = SessionLocal()
        try:
            after_attempts = db.query(NodeAttempt).filter(NodeAttempt.material_id == mid).count()
        finally:
            db.close()
        assert after_attempts == before_attempts

        course = next(x for x in a.get("/api/courses").json()["courses"] if x["name"] == "高等数学")
        a.post(f"/api/materials/{mid}/share", json={"course_id": course["id"], "action": "submit"})
        q = a.post(f"/api/materials/{mid}/nodes/{nid}/questions")
        assert q.status_code == 200, q.text
        paper = a.post("/api/simulations", json={"course_id": course["id"], "question_count": 1, "duration_minutes": 5, "title": "助手阻断测试卷"}).json()
        assert paper["status"] == "ready"
        a.post(f"/api/simulations/{paper['id']}/start")
        blocked = a.post(f"/api/materials/{mid}/nodes/{nid}/assistant", json={"mode": "hint", "hint_level": 1})
        assert blocked.status_code == 409 and "模拟考试进行中" in blocked.json()["detail"]
        a.post(f"/api/simulations/{paper['id']}/submit")
        resumed = a.post(f"/api/materials/{mid}/nodes/{nid}/assistant", json={"mode": "hint", "hint_level": 1})
        assert resumed.status_code == 200

    with TestClient(fastapi_app) as b:
        b.post("/api/session")
        assert b.get(f"/api/materials/{mid}/nodes/{nid}/assistant").status_code == 404

def test_attempt_evidence_kinds_and_recovery(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient
    import app.main as main_mod
    from app import maas
    from app.db import SessionLocal
    from app.models import Material, NodeAttempt, AssistantMessage

    monkeypatch.setattr(main_mod, "PDF_STORAGE_DIR", str(tmp_path))
    counter = {"n": 0}
    hint_quote = {"text": ""}
    hint_seen = {}

    def fake_question(*args, **kwargs):
        counter["n"] += 1
        n = counter["n"]
        return {
            "stem": f"证据分类题 {n}：以下哪项正确？",
            "options": ["甲", "乙", "丙", "丁"],
            "correct_index": 2,
            "explanation": f"原文支持丙（{n}）。",
        }

    def fake_hint(*args, **kwargs):
        hint_seen.update(kwargs)
        return {
            "hint": "先看原文中的关键词，再逐步推导。",
            "supported": True,
            "citations": [{"page_no": 1, "quote": hint_quote["text"]}],
        }

    monkeypatch.setattr(main_mod, "maas_configured", lambda: True)
    monkeypatch.setattr(maas, "generate_question", fake_question)
    monkeypatch.setattr(maas, "hint_material", fake_hint)

    with TestClient(fastapi_app) as a:
        a.post("/api/session")
        state = _upload_material(a, BASE / "docs/materials/A_由两点求一次函数式.pdf").json()
        mid = state["material"]["id"]
        node = next(n for n in state["nodes"] if not n["legacy_point_id"])
        nid = node["id"]
        hint_quote["text"] = state["pages"][0]["text"][:12].strip()

        qids = []
        for _ in range(7):
            r = a.post(f"/api/materials/{mid}/nodes/{nid}/questions")
            assert r.status_code == 200, r.text
            qids.append(r.json()["question"]["id"])

        def answer(qid, idx, sub, **extra):
            r = a.post(
                f"/api/questions/{qid}/answer",
                json={"selectedIndex": idx, "submissionId": sub, **extra},
            )
            assert r.status_code == 200, r.text

        def node_state():
            st = a.get(f"/api/materials/{mid}/state").json()
            return next(n for n in st["nodes"] if n["id"] == nid)

        db = SessionLocal()
        try:
            m = db.query(Material).filter(Material.id == mid).first()
            db.add(NodeAttempt(
                session_id=m.session_id,
                material_id=mid,
                node_id=nid,
                question_id=qids[0],
                selected_index=2,
                correct=True,
                submission_id="legacy-unknown-1",
            ))
            db.commit()
        finally:
            db.close()

        st = node_state()
        assert st["status"] == "unverified"
        assert st["legacy_attempts"] == 1 and st["legacy_correct_questions"] == 1
        assert st["independent_correct"] == 0
        assert "历史记录未区分" in st["evidence"]

        hint = a.post(
            f"/api/materials/{mid}/nodes/{nid}/assistant",
            json={"mode": "hint", "hint_level": 1, "question_id": qids[0]},
        )
        assert hint.status_code == 200, hint.text
        assert hint_seen.get("question_stem", "").startswith("证据分类题 1")
        assert hint_seen.get("question_options") == ["甲", "乙", "丙", "丁"]

        answer(qids[0], 2, "hint-1", hint_used=True)
        st = node_state()
        assert st["status"] == "unverified"
        assert st["independent_correct"] == 0
        assert st["assisted_correct_questions"] == 1
        assert st["hint_attempts"] == 1 and st["hint_correct"] == 1
        assert "未计入独立掌握" in st["evidence"]

        db = SessionLocal()
        try:
            linked = (
                db.query(AssistantMessage)
                .filter(AssistantMessage.question_id == qids[0])
                .all()
            )
            assert linked and all(x.question_id == qids[0] for x in linked)
        finally:
            db.close()

        answer(qids[0], 2, "hint-1-independent")
        st = node_state()
        assert st["status"] == "unverified"
        assert st["independent_correct"] == 0
        assert st["hint_attempts"] >= 2
        assert "未计入独立掌握" in st["evidence"]

        answer(qids[1], 2, "independent-2")
        st = node_state()
        assert st["status"] == "mastering" and st["independent_correct"] == 1

        answer(qids[1], 2, "redo-q1", is_redo=True)
        st = node_state()
        assert st["independent_correct"] == 1
        assert st["redo_attempts"] >= 1 and st["redo_correct"] >= 1

        answer(qids[2], 2, "independent-3")
        answer(qids[3], 2, "independent-4")
        st = node_state()
        assert st["status"] == "proficient" and st["independent_correct"] == 3

        answer(qids[4], 0, "wrong-1")
        st = node_state()
        assert st["status"] == "needs_improvement"

        answer(qids[0], 2, "redo-old", is_redo=True)
        st = node_state()
        assert st["status"] == "needs_improvement"
        assert st["recovered_after_error"] is False
        assert "只答对旧题/辅助作答不会立即恢复较熟练" in st["evidence"]

        answer(qids[5], 2, "assisted-after-error", hint_used=True)
        st = node_state()
        assert st["status"] == "needs_improvement"
        assert st["recovered_after_error"] is False

        answer(qids[6], 2, "new-independent-after-error")
        st = node_state()
        assert st["status"] == "proficient"
        assert st["recovered_after_error"] is True


def test_shared_page_scope_enforced(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient
    import pymupdf
    import app.main as main_mod
    from app.db import SessionLocal
    from app.models import Material

    monkeypatch.setattr(main_mod, "PDF_STORAGE_DIR", str(tmp_path))
    pdf_bytes = (BASE / "docs/materials/A_由两点求一次函数式.pdf").read_bytes()

    with TestClient(fastapi_app) as a:
        a.post("/api/session")
        uploaded = a.post(
            "/api/materials/upload",
            files={"file": ("A_由两点求一次函数式.pdf", pdf_bytes, "application/pdf")},
            data={"mode": "sample", "start_page": "2", "end_page": "2"},
        )
        assert uploaded.status_code == 200, uploaded.text
        state = uploaded.json()
        mid = state["material"]["id"]
        assert state["material"]["page_count"] == 2
        assert [p["page_no"] for p in state["pages"]] == [2]

        own_src = a.get(f"/api/materials/{mid}/source")
        assert own_src.status_code == 200
        own_doc = pymupdf.open(stream=own_src.content, filetype="pdf")
        assert own_doc.page_count == 2
        own_first = own_doc[0].get_text()
        own_doc.close()
        assert "Not shared" not in own_first
        assert a.get(f"/api/materials/{mid}/pages/1/preview.png").status_code == 200

        with TestClient(fastapi_app) as b:
            b.post("/api/session")
            assert b.get(f"/api/materials/{mid}/source").status_code == 404
            assert b.get(f"/api/materials/{mid}/pages/2/preview.png").status_code == 404

            course = next(x for x in a.get("/api/courses").json()["courses"] if x["name"] == "高等数学")
            a.post(f"/api/materials/{mid}/share", json={"course_id": course["id"], "action": "submit"})
            a.post(f"/api/materials/{mid}/share", json={"course_id": course["id"], "action": "confirm"})

            share = a.get(f"/api/materials/{mid}/state").json()["share"]
            assert share["page_count"] == 2
            assert share["imported_pages"] == [2]
            assert share["shared_pages"] == [2]
            assert share["scope_known"] is True
            assert "演示审核流程" in share["source_note"]

            src = b.get(f"/api/materials/{mid}/source")
            assert src.status_code == 200, src.text
            doc = pymupdf.open(stream=src.content, filetype="pdf")
            assert doc.page_count == 2
            page1 = doc[0].get_text()
            page2 = doc[1].get_text()
            doc.close()
            assert "Not shared" in page1 and "original PDF page 1" in page1
            assert "Not shared" not in page2

            assert b.get(f"/api/materials/{mid}/pages/1/preview.png").status_code == 403
            assert b.get(f"/api/materials/{mid}/pages/2/preview.png").status_code == 200

            db = SessionLocal()
            try:
                m = db.query(Material).filter(Material.id == mid).first()
                m.shared_pages = None
                db.commit()
            finally:
                db.close()
            legacy_src = b.get(f"/api/materials/{mid}/source")
            assert legacy_src.status_code == 409
            assert "所有者需先确认共享页码" in legacy_src.json()["detail"]
            assert b.get(f"/api/materials/{mid}/pages/2/preview.png").status_code == 409

        confirmed = a.post(f"/api/materials/{mid}/share", json={"action": "confirm"})
        assert confirmed.status_code == 422

def test_attempt_server_side_evidence_inference(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient
    import app.main as main_mod
    from app import maas
    from app.db import SessionLocal
    from app.models import NodeAttempt

    monkeypatch.setattr(main_mod, "PDF_STORAGE_DIR", str(tmp_path))
    counter = {"n": 0}
    hint_quote = {"text": ""}

    def fake_question(*args, **kwargs):
        counter["n"] += 1
        n = counter["n"]
        return {
            "stem": f"服务端证据题 {n}：以下哪项正确？",
            "options": ["甲", "乙", "丙", "丁"],
            "correct_index": 2,
            "explanation": f"原文支持丙（{n}）。",
        }

    def fake_hint(*args, **kwargs):
        return {
            "hint": "先看原文关键词，再判断方向。",
            "supported": True,
            "citations": [{"page_no": 1, "quote": hint_quote["text"]}],
        }

    monkeypatch.setattr(main_mod, "maas_configured", lambda: True)
    monkeypatch.setattr(maas, "generate_question", fake_question)
    monkeypatch.setattr(maas, "hint_material", fake_hint)

    with TestClient(fastapi_app) as a:
        a.post("/api/session")
        state = _upload_material(a, BASE / "docs/materials/A_由两点求一次函数式.pdf").json()
        mid = state["material"]["id"]
        node = next(n for n in state["nodes"] if not n["legacy_point_id"])
        nid = node["id"]
        hint_quote["text"] = state["pages"][0]["text"][:12].strip()

        q1 = a.post(f"/api/materials/{mid}/nodes/{nid}/questions").json()["question"]
        q2 = a.post(f"/api/materials/{mid}/nodes/{nid}/questions").json()["question"]
        hint = a.post(
            f"/api/materials/{mid}/nodes/{nid}/assistant",
            json={"mode": "hint", "hint_level": 1, "question_id": q1["id"]},
        )
        assert hint.status_code == 200, hint.text

        a.post(
            f"/api/questions/{q1['id']}/answer",
            json={"selectedIndex": 2, "submissionId": "server-hint-1"},
        )
        st = a.get(f"/api/materials/{mid}/state").json()
        ns = next(n for n in st["nodes"] if n["id"] == nid)
        assert ns["independent_correct"] == 0
        assert ns["hint_attempts"] == 1 and ns["assisted_correct_questions"] == 1
        assert ns["status"] == "unverified"

        a.post(
            f"/api/questions/{q1['id']}/answer",
            json={"selectedIndex": 2, "submissionId": "server-redo-1"},
        )
        db = SessionLocal()
        try:
            latest = (
                db.query(NodeAttempt)
                .filter(NodeAttempt.submission_id == "server-redo-1")
                .first()
            )
            assert latest is not None
            assert latest.is_redo is True and latest.explanation_seen is True
            assert latest.hint_used is True
        finally:
            db.close()

        a.post(
            f"/api/questions/{q2['id']}/answer",
            json={"selectedIndex": 2, "submissionId": "server-independent-1"},
        )
        st = a.get(f"/api/materials/{mid}/state").json()
        ns = next(n for n in st["nodes"] if n["id"] == nid)
        assert ns["independent_correct"] == 1
        assert ns["status"] == "mastering"


def test_exam_unified_plan_across_courses(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient
    import datetime as dt
    import app.main as main_mod
    from app import maas
    from app.db import SessionLocal
    from app.models import GeneratedQuestion, Material, NodeAttempt

    monkeypatch.setattr(main_mod, "PDF_STORAGE_DIR", str(tmp_path))
    counter = {"n": 0}
    hint_quote = {"text": ""}

    def fake_question(*args, **kwargs):
        counter["n"] += 1
        n = counter["n"]
        return {
            "stem": f"统一计划题 {n}：以下哪项正确？",
            "options": ["甲", "乙", "丙", "丁"],
            "correct_index": 2,
            "explanation": f"原文支持丙（{n}）。",
        }

    def fake_hint(*args, **kwargs):
        return {
            "hint": "先看原文关键词。",
            "supported": True,
            "citations": [{"page_no": 1, "quote": hint_quote["text"]}],
        }

    monkeypatch.setattr(main_mod, "maas_configured", lambda: True)
    monkeypatch.setattr(maas, "generate_question", fake_question)
    monkeypatch.setattr(maas, "hint_material", fake_hint)

    with TestClient(fastapi_app) as a:
        a.post("/api/session")
        courses = {c["name"]: c for c in a.get("/api/courses").json()["courses"]}
        math_course = courses["高等数学"]
        bio_course = courses["生物"]

        s1 = _upload_material(a, BASE / "docs/materials/A_由两点求一次函数式.pdf").json()
        mid1 = s1["material"]["id"]
        nid1 = next(n for n in s1["nodes"] if not n["legacy_point_id"])["id"]
        hint_quote["text"] = s1["pages"][0]["text"][:12].strip()
        a.post(f"/api/materials/{mid1}/share", json={"course_id": math_course["id"], "action": "submit"})
        a.post(f"/api/materials/{mid1}/share", json={"course_id": math_course["id"], "action": "confirm"})

        s2 = _upload_material(a, BASE / "docs/materials/B_读图判断一次函数增减性.pdf").json()
        mid2 = s2["material"]["id"]
        nid2 = next(n for n in s2["nodes"] if not n["legacy_point_id"])["id"]
        a.post(f"/api/materials/{mid2}/share", json={"course_id": bio_course["id"], "action": "submit"})
        a.post(f"/api/materials/{mid2}/share", json={"course_id": bio_course["id"], "action": "confirm"})

        q = a.post(f"/api/materials/{mid1}/nodes/{nid1}/questions").json()["question"]
        hint = a.post(
            f"/api/materials/{mid1}/nodes/{nid1}/assistant",
            json={"mode": "hint", "hint_level": 1, "question_id": q["id"]},
        )
        assert hint.status_code == 200, hint.text
        a.post(
            f"/api/questions/{q['id']}/answer",
            json={"selectedIndex": 2, "submissionId": "unified-hint-1"},
        )

        db = SessionLocal()
        try:
            m2 = db.query(Material).filter(Material.id == mid2).first()
            for i in range(3):
                qid = f"planq{i:04d}"
                db.add(GeneratedQuestion(
                    id=qid,
                    session_id=m2.session_id,
                    material_id=mid2,
                    node_id=nid2,
                    stem=f"旧题 {i}：以下哪项正确？",
                    options=["甲", "乙", "丙", "丁"],
                    correct_index=2,
                    explanation="原文支持丙。",
                    page_no=1,
                    evidence_quote="",
                    source="sample",
                ))
                db.add(NodeAttempt(
                    session_id=m2.session_id,
                    material_id=mid2,
                    node_id=nid2,
                    question_id=qid,
                    selected_index=2,
                    correct=True,
                    hint_used=False,
                    explanation_seen=False,
                    is_redo=False,
                    submission_id=f"plan-old-{i}",
                    created_at=dt.datetime(2026, 11, 1, 10, i),
                ))
            db.commit()
        finally:
            db.close()

        created = a.post(
            "/api/exams",
            json={
                "name": "统一计划验收考试",
                "exam_date": "2026-12-08",
                "daily_minutes": 10,
                "course_ids": [math_course["id"], bio_course["id"]],
                "scope_titles": [],
            },
        )
        assert created.status_code == 200, created.text
        exam = next(
            e for e in a.get("/api/exams").json()["exams"] if e["name"] == "统一计划验收考试"
        )
        a.post(
            f"/api/exams/{exam['id']}/select",
            json={"exam_date": "2026-12-08", "daily_minutes": 10},
        )

        plan_resp = a.get(f"/api/exams/{exam['id']}/plan?today=2026-12-05")
        assert plan_resp.status_code == 200, plan_resp.text
        plan = plan_resp.json()["plan"]
        assert plan["budget"] == 10
        assert plan["total"] <= 10
        assert sum(g["total"] for g in plan["groups"]) == plan["total"]
        assert [g["course_name"] for g in plan["groups"]] == sorted([math_course["name"], bio_course["name"]])

        d1 = a.get(
            f"/api/courses/{math_course['id']}?exam_id={exam['id']}&today=2026-12-05"
        ).json()
        d2 = a.get(
            f"/api/courses/{bio_course['id']}?exam_id={exam['id']}&today=2026-12-05"
        ).json()
        assert d1["plan_scope"] == "exam_course"
        assert d1["exam_plan"]["total"] == plan["total"]
        assert d1["plan"]["total"] + d2["plan"]["total"] == plan["total"]
        assert d1["plan"]["exam_total"] == plan["total"]

        tasks = plan["fitted"] + plan["deferred"] + plan["review_scheduled"]
        assert any(t["status"] == "unverified" and "独立验证" in t["title"] for t in tasks)
        assert any(t["review"] and t["status"] == "proficient" for t in tasks)
        node1 = next(n for n in d1["nodes"] if n["id"] == nid1)
        assert node1["independent_questions"] == 0
        assert node1["hint_attempts"] == 1

        a.put(f"/api/exams/{exam['id']}", json={"daily_minutes": 5})
        a.post(
            f"/api/exams/{exam['id']}/select",
            json={"exam_date": "2026-12-08", "daily_minutes": 5},
        )
        tight = a.get(f"/api/exams/{exam['id']}/plan?today=2026-12-05").json()["plan"]
        assert tight["budget"] == 5 and tight["total"] <= 5
        assert tight["deferred"]
        assert all(d.get("reason") for d in tight["deferred"])


def test_course_material_evidence_consistency_and_isolation(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient
    import app.main as main_mod
    from app import maas

    monkeypatch.setattr(main_mod, "PDF_STORAGE_DIR", str(tmp_path))
    counter = {"n": 0}

    def fake_question(*args, **kwargs):
        counter["n"] += 1
        n = counter["n"]
        return {
            "stem": f"一致性题 {n}：以下哪项正确？",
            "options": ["甲", "乙", "丙", "丁"],
            "correct_index": 2,
            "explanation": f"原文支持丙（{n}）。",
        }

    monkeypatch.setattr(main_mod, "maas_configured", lambda: True)
    monkeypatch.setattr(maas, "generate_question", fake_question)

    fields = [
        "status",
        "evidence",
        "independent_questions",
        "independent_correct",
        "assisted_correct_questions",
        "hint_attempts",
        "redo_attempts",
        "legacy_attempts",
        "last_practiced_at",
        "last_outcome",
    ]

    with TestClient(fastapi_app) as a:
        a.post("/api/session")
        courses = {c["name"]: c for c in a.get("/api/courses").json()["courses"]}
        course = courses["高等数学"]
        state = _upload_material(a, BASE / "docs/materials/A_由两点求一次函数式.pdf").json()
        mid = state["material"]["id"]
        nid = next(n for n in state["nodes"] if not n["legacy_point_id"])["id"]
        a.post(f"/api/materials/{mid}/share", json={"course_id": course["id"], "action": "submit"})
        a.post(f"/api/materials/{mid}/share", json={"course_id": course["id"], "action": "confirm"})

        q1 = a.post(f"/api/materials/{mid}/nodes/{nid}/questions").json()["question"]
        q2 = a.post(f"/api/materials/{mid}/nodes/{nid}/questions").json()["question"]
        a.post(
            f"/api/questions/{q1['id']}/answer",
            json={"selectedIndex": 2, "submissionId": "consistency-1"},
        )
        a.post(
            f"/api/questions/{q2['id']}/answer",
            json={"selectedIndex": 0, "submissionId": "consistency-2", "hint_used": True},
        )
        a.post(
            f"/api/questions/{q2['id']}/answer",
            json={"selectedIndex": 2, "submissionId": "consistency-3", "is_redo": True},
        )

        st = a.get(f"/api/materials/{mid}/state").json()
        node_state = next(n for n in st["nodes"] if n["id"] == nid)
        d = a.get(f"/api/courses/{course['id']}").json()
        node_course = next(n for n in d["nodes"] if n["id"] == nid)
        for field in fields:
            assert node_course.get(field) == node_state.get(field), field

        with TestClient(fastapi_app) as b:
            b.post("/api/session")
            db_payload = b.get(f"/api/courses/{course['id']}").json()
            b_node = next(n for n in db_payload["nodes"] if n["id"] == nid)
            assert b_node["status"] == "untested"
            assert b_node["independent_correct"] == 0
            assert b_node["hint_attempts"] == 0
            assert "独立答对" not in b_node["evidence"]
            b_state = b.get(f"/api/materials/{mid}/state")
            assert b_state.status_code == 200
            b_node_state = next(n for n in b_state.json()["nodes"] if n["id"] == nid)
            assert b_node_state["status"] == "untested"
            assert b_node_state["independent_questions"] == 0

def test_personal_material_enrolled_in_exam_plan(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient
    import app.main as main_mod
    from app.db import SessionLocal
    from app.models import ExamMaterial

    monkeypatch.setattr(main_mod, "PDF_STORAGE_DIR", str(tmp_path))

    def tasks_of(plan):
        return plan["fitted"] + plan["deferred"] + plan["review_scheduled"]

    with TestClient(fastapi_app) as a:
        a.post("/api/session")
        courses = {c["name"]: c for c in a.get("/api/courses").json()["courses"]}
        math_course = courses["高等数学"]

        s1 = _upload_material(a, BASE / "docs/materials/A_由两点求一次函数式.pdf").json()
        mid1 = s1["material"]["id"]
        nid1 = next(n for n in s1["nodes"] if not n["legacy_point_id"])["id"]
        s2 = _upload_material(a, BASE / "docs/materials/B_读图判断一次函数增减性.pdf").json()
        mid2 = s2["material"]["id"]

        created = a.post(
            "/api/exams",
            json={
                "name": "个人材料纳入考试",
                "exam_date": "2026-12-08",
                "daily_minutes": 10,
                "course_ids": [math_course["id"]],
                "scope_titles": [],
            },
        )
        assert created.status_code == 200, created.text
        exam = next(e for e in a.get("/api/exams").json()["exams"] if e["name"] == "个人材料纳入考试")
        a.post(
            f"/api/exams/{exam['id']}/select",
            json={"exam_date": "2026-12-08", "daily_minutes": 10},
        )

        plan0 = a.get(f"/api/exams/{exam['id']}/plan?today=2026-12-05").json()["plan"]
        assert not any(t.get("materialId") == mid1 for t in tasks_of(plan0))
        assert not any(t.get("materialId") == mid2 for t in tasks_of(plan0))

        st0 = a.get(f"/api/materials/{mid1}/state").json()
        assert mid1 not in (st0["material"].get("exam_enrolled_ids") or [])
        assert st0["plan"].get("scope") != "exam_material"

        enrolled = a.post(f"/api/materials/{mid1}/exam", json={"exam_id": exam["id"]})
        assert enrolled.status_code == 200, enrolled.text
        st1 = enrolled.json()
        assert exam["id"] in st1["material"]["exam_enrolled_ids"]
        assert st1["plan"].get("scope") == "exam_material"
        assert st1["plan"].get("exam_total") is not None

        plan1 = a.get(f"/api/exams/{exam['id']}/plan?today=2026-12-05").json()["plan"]
        assert any(t.get("materialId") == mid1 for t in tasks_of(plan1))
        assert not any(t.get("materialId") == mid2 for t in tasks_of(plan1))
        assert plan1["total"] <= 10
        assert sum(g["total"] for g in plan1["groups"]) == plan1["total"]
        assert any(g["course_id"] is None and g["course_name"] == "个人材料" for g in plan1["groups"])
        assert plan1["fitted_count"] == len(plan1["fitted"])
        assert (
            plan1["fitted_count"] + plan1["deferred_count"] + plan1["scheduled_count"]
            == plan1["scope_task_count"]
        )

        with TestClient(fastapi_app) as b:
            b.post("/api/session")
            b_courses = {c["name"]: c for c in b.get("/api/courses").json()["courses"]}
            created_b = b.post(
                "/api/exams",
                json={
                    "name": "B 自己的考试",
                    "exam_date": "2026-12-08",
                    "daily_minutes": 10,
                    "course_ids": [b_courses["生物"]["id"]],
                    "scope_titles": [],
                },
            )
            assert created_b.status_code == 200, created_b.text
            exam_b = next(e for e in b.get("/api/exams").json()["exams"] if e["name"] == "B 自己的考试")
            forbidden = b.post(f"/api/materials/{mid1}/exam", json={"exam_id": exam_b["id"]})
            assert forbidden.status_code == 404
            plan_b = b.get(f"/api/exams/{exam_b['id']}/plan?today=2026-12-05").json()["plan"]
            assert not any(t.get("materialId") in (mid1, mid2) for t in tasks_of(plan_b))

        a.post(f"/api/materials/{mid1}/share", json={"course_id": math_course["id"], "action": "submit"})
        a.post(f"/api/materials/{mid1}/share", json={"course_id": math_course["id"], "action": "confirm"})
        plan2 = a.get(f"/api/exams/{exam['id']}/plan?today=2026-12-05").json()["plan"]
        mid1_nodes = [t.get("nodeId") for t in tasks_of(plan2) if t.get("materialId") == mid1]
        assert len(mid1_nodes) == len(set(mid1_nodes))
        keys = [t["key"] for t in tasks_of(plan2)]
        assert len(keys) == len(set(keys))

        db = SessionLocal()
        try:
            rows = db.query(ExamMaterial).filter(ExamMaterial.material_id == mid1).all()
            assert len(rows) == 1
        finally:
            db.close()

def test_question_duplicate_blocked(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient
    import app.main as main_mod
    from app import maas

    monkeypatch.setattr(main_mod, "PDF_STORAGE_DIR", str(tmp_path))

    def fake_question(*args, **kwargs):
        return {
            "stem": "完全相同的题干：以下哪项正确？",
            "options": ["甲", "乙", "丙", "丁"],
            "correct_index": 2,
            "explanation": "原文支持丙。",
        }

    monkeypatch.setattr(main_mod, "maas_configured", lambda: True)
    monkeypatch.setattr(maas, "generate_question", fake_question)

    with TestClient(fastapi_app) as a:
        a.post("/api/session")
        state = _upload_material(a, BASE / "docs/materials/A_由两点求一次函数式.pdf").json()
        mid = state["material"]["id"]
        nid = next(n for n in state["nodes"] if not n["legacy_point_id"])["id"]
        first = a.post(f"/api/materials/{mid}/nodes/{nid}/questions")
        assert first.status_code == 200, first.text
        second = a.post(f"/api/materials/{mid}/nodes/{nid}/questions")
        assert second.status_code == 422, second.text
        assert "重复" in second.json()["detail"]
        listed = a.get(f"/api/materials/{mid}/nodes/{nid}/questions").json()["questions"]
        assert len(listed) == 1

def test_simulation_excludes_non_ok_questions(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient
    import app.main as main_mod
    from app.db import SessionLocal
    from app.models import Material, GeneratedQuestion

    monkeypatch.setattr(main_mod, "PDF_STORAGE_DIR", str(tmp_path))
    with TestClient(fastapi_app) as a:
        a.post("/api/session")
        courses = {c["name"]: c for c in a.get("/api/courses").json()["courses"]}
        course = courses["高等数学"]
        state = _upload_material(a, BASE / "docs/materials/A_由两点求一次函数式.pdf").json()
        mid = state["material"]["id"]
        nid = next(n for n in state["nodes"] if not n["legacy_point_id"])["id"]
        a.post(f"/api/materials/{mid}/share", json={"course_id": course["id"], "action": "submit"})
        a.post(f"/api/materials/{mid}/share", json={"course_id": course["id"], "action": "confirm"})
        db = SessionLocal()
        try:
            m = db.query(Material).filter(Material.id == mid).first()
            for qid, status, stem in [
                ("qok00000000000000000000000000001", "ok", "正常题目"),
                ("qrej0000000000000000000000000002", "rejected", "已拒绝题目"),
                ("qneed000000000000000000000000003", "needs_review", "待复核题目"),
            ]:
                db.add(GeneratedQuestion(
                    id=qid, session_id=m.session_id, material_id=mid, node_id=nid,
                    stem=stem, options=["甲", "乙", "丙", "丁"], correct_index=0,
                    explanation="x", page_no=1, evidence_quote="", source="sample",
                    quality_status=status,
                ))
            db.commit()
        finally:
            db.close()
        r = a.post("/api/simulations/preview", json={"course_id": course["id"], "question_count": 5, "duration_minutes": 30})
        assert r.status_code == 200, r.text
        assert r.json()["available_count"] == 1
        listed = a.get(f"/api/materials/{mid}/nodes/{nid}/questions").json()["questions"]
        statuses = {q["id"]: q["quality_status"] for q in listed}
        assert statuses.get("qrej0000000000000000000000000002") == "rejected"
        assert statuses.get("qneed000000000000000000000000003") == "needs_review"

def test_learning_records_notes_companion_and_auth_counts(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient
    import datetime
    import app.main as main_mod
    from app.db import SessionLocal
    from app.models import Material, NodeAttempt

    monkeypatch.setattr(main_mod, "PDF_STORAGE_DIR", str(tmp_path))
    with TestClient(fastapi_app) as a:
        a.post("/api/session")
        state = _upload_material(a, BASE / "docs/materials/A_由两点求一次函数式.pdf").json()
        mid = state["material"]["id"]
        nid = next(n for n in state["nodes"] if not n["legacy_point_id"])["id"]
        db = SessionLocal()
        try:
            m = db.query(Material).filter(Material.id == mid).first()
            for qid, hint, seen, redo in [
                ("statq0", False, False, False),
                ("statq1", True, False, False),
                ("statq2", False, False, True),
                ("statq3", None, None, None),
            ]:
                db.add(NodeAttempt(
                    session_id=m.session_id, material_id=mid, node_id=nid, question_id=qid,
                    selected_index=2, correct=True, hint_used=hint, explanation_seen=seen,
                    is_redo=redo, submission_id="stats-" + qid,
                    created_at=datetime.datetime.utcnow(),
                ))
            db.commit()
        finally:
            db.close()

        today = a.get("/api/learning/records?days=7").json()["today"]
        assert today["questions"] == 4
        assert today["independent_correct"] == 1
        assert today["hint_correct"] == 1
        assert today["redo_correct"] == 1
        assert today["legacy_attempts"] == 1
        assert "不是实际学习时长" in a.get("/api/learning/records").json()["note"]

        note = a.post("/api/notes", json={
            "material_id": mid, "node_id": nid, "page_no": 1,
            "quote": "原文引文", "body": "我的第一条笔记", "kind": "note",
        })
        assert note.status_code == 200 and note.json()["created"] is True
        note_id = note.json()["note"]["id"]
        fav1 = a.post("/api/notes", json={"material_id": mid, "node_id": nid, "page_no": 1, "quote": "收藏引文", "kind": "favorite"})
        fav2 = a.post("/api/notes", json={"material_id": mid, "node_id": nid, "page_no": 1, "quote": "收藏引文", "kind": "favorite"})
        assert fav1.json()["created"] is True and fav2.json()["created"] is False
        assert a.get("/api/notes?q=第一条").json()["count"] == 1
        assert len(a.get(f"/api/notes/context?materialId={mid}&nodeId={nid}").json()["notes"]) == 2
        assert a.patch(f"/api/notes/{note_id}", json={"body": "修改后的笔记"}).json()["note"]["body"] == "修改后的笔记"

        comp = a.put("/api/companion", json={"nickname": "小蓝", "quiet": True, "appearance": {"theme": "whale", "tone": "calm"}})
        assert comp.json()["nickname"] == "小蓝" and comp.json()["quiet"] is True
        e1 = a.post("/api/companion/events", json={"dedupe_key": "client-ignored", "type": "first_note"})
        e2 = a.post("/api/companion/events", json={"dedupe_key": "client-ignored-2", "type": "first_note"})
        assert e1.json()["created"] is True and e2.json()["created"] is False
        status = a.get("/api/auth/status").json()
        assert status["data_counts"]["learning_notes"] >= 2
        assert status["data_counts"]["companion_events"] >= 1
        assert status["can_migrate"] is True

        with TestClient(fastapi_app) as b:
            b.post("/api/session")
            assert b.get("/api/notes").json()["count"] == 0
            assert b.patch(f"/api/notes/{note_id}", json={"body": "越权"}).status_code == 404

def test_b_api_account_login_and_profile_only_migration(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient
    import secrets
    import app.main as main_mod

    monkeypatch.setattr(main_mod, "PDF_STORAGE_DIR", str(tmp_path))
    with TestClient(fastapi_app) as a:
        a.post("/api/session")
        _upload_material(a, BASE / "docs/materials/A_由两点求一次函数式.pdf")
        username = "buser" + secrets.token_hex(4)
        reg = a.post("/api/auth/register", json={"username": username, "password": "Passw0rd!", "migrate_guest": True})
        assert reg.status_code == 200, reg.text
        assert reg.json()["authenticated"] is True
        assert a.get("/api/learning/records").status_code == 200
        comp = a.put("/api/companion", json={"nickname": "账号小考"})
        assert comp.status_code == 200 and comp.json()["nickname"] == "账号小考"
        status = a.get("/api/auth/status").json()
        assert status["authenticated"] is True
        assert status["data_counts"]["companion_profiles"] >= 1

    with TestClient(fastapi_app) as c:
        c.post("/api/session")
        c.put("/api/companion", json={"nickname": "偏好小考", "quiet": True})
        st = c.get("/api/auth/status").json()
        assert st["data_counts"]["companion_profiles"] == 1
        assert st["data_counts"]["total"] >= 1
        assert st["can_migrate"] is True


def test_b_stats_stem_crossday_windows_and_note_permissions(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient
    import datetime
    import app.main as main_mod
    from app.db import SessionLocal
    from app.models import GeneratedQuestion, Material, NodeAttempt

    monkeypatch.setattr(main_mod, "PDF_STORAGE_DIR", str(tmp_path))
    with TestClient(fastapi_app) as a:
        a.post("/api/session")
        state = _upload_material(a, BASE / "docs/materials/A_由两点求一次函数式.pdf").json()
        mid = state["material"]["id"]
        nid = next(n for n in state["nodes"] if not n["legacy_point_id"])["id"]
        db = SessionLocal()
        try:
            m = db.query(Material).filter(Material.id == mid).first()
            for qid, stem in [("qstemA", "同题干"), ("qstemB", "同题干"), ("qstemC", "另题")]:
                db.add(GeneratedQuestion(
                    id=qid, session_id=m.session_id, material_id=mid, node_id=nid, stem=stem,
                    options=["甲", "乙", "丙", "丁"], correct_index=0, explanation="x",
                    page_no=1, evidence_quote="", source="sample",
                ))
            now = datetime.datetime.utcnow()
            db.add(NodeAttempt(session_id=m.session_id, material_id=mid, node_id=nid, question_id="qstemA",
                               selected_index=0, correct=False, hint_used=False, explanation_seen=False,
                               is_redo=False, submission_id="yesterday-wrong", created_at=now - datetime.timedelta(days=1)))
            db.add(NodeAttempt(session_id=m.session_id, material_id=mid, node_id=nid, question_id="qstemB",
                               selected_index=0, correct=True, hint_used=False, explanation_seen=False,
                               is_redo=False, submission_id="today-independent", created_at=now))
            db.add(NodeAttempt(session_id=m.session_id, material_id=mid, node_id=nid, question_id="qstemC",
                               selected_index=0, correct=True, hint_used=False, explanation_seen=True,
                               is_redo=False, submission_id="today-seen", created_at=now))
            db.commit()
        finally:
            db.close()
        today = a.get("/api/learning/records").json()["today"]
        assert today["questions"] == 2
        assert today["independent_questions"] == 1 and today["independent_correct"] == 1
        assert today["redo_correct"] == 1
        assert today["resolved"] == 1

        assert a.post("/api/learning/session/start").status_code == 200
        db = SessionLocal()
        try:
            m = db.query(Material).filter(Material.id == mid).first()
            db.add(GeneratedQuestion(id="qstemD", session_id=m.session_id, material_id=mid, node_id=nid, stem="窗口题",
                                     options=["甲", "乙", "丙", "丁"], correct_index=0, explanation="x",
                                     page_no=1, evidence_quote="", source="sample"))
            db.add(NodeAttempt(session_id=m.session_id, material_id=mid, node_id=nid, question_id="qstemD",
                               selected_index=0, correct=True, hint_used=False, explanation_seen=False,
                               is_redo=False, submission_id="window-one", created_at=datetime.datetime.utcnow()))
            db.commit()
        finally:
            db.close()
        end = a.post("/api/learning/session/end")
        assert end.status_code == 200, end.text
        assert end.json()["period"]["attempts"] == 1
        assert a.post("/api/learning/session/end").json()["already_ended"] is True

        pdf_bytes = (BASE / "docs/materials/A_由两点求一次函数式.pdf").read_bytes()
        up = a.post("/api/materials/upload", files={"file": ("part.pdf", pdf_bytes, "application/pdf")},
                    data={"mode": "sample", "start_page": "2", "end_page": "2"})
        assert up.status_code == 200, up.text
        part = up.json()
        pmid = part["material"]["id"]
        pnid = next(n for n in part["nodes"] if not n["legacy_point_id"])["id"]
        course = next(c for c in a.get("/api/courses").json()["courses"] if c["name"] == "高等数学")
        a.post(f"/api/materials/{pmid}/share", json={"course_id": course["id"], "action": "submit"})
        a.post(f"/api/materials/{pmid}/share", json={"course_id": course["id"], "action": "confirm"})
        with TestClient(fastapi_app) as b:
            b.post("/api/session")
            bad = b.post("/api/notes", json={"material_id": pmid, "node_id": pnid, "page_no": 1, "body": "越界页", "kind": "note"})
            assert bad.status_code == 403
            ok = b.post("/api/notes", json={"material_id": pmid, "node_id": pnid, "page_no": 2, "body": "共享页笔记", "kind": "note"})
            assert ok.status_code == 200 and ok.json()["created"] is True
            ev = b.post("/api/companion/events", json={"type": "first_note", "dedupe_key": "x"})
            assert ev.json()["created"] is True
            assert b.post("/api/companion/events", json={"type": "first_note", "dedupe_key": "y"}).json()["created"] is False
            assert b.post("/api/companion/events", json={"type": "unknown", "dedupe_key": "z"}).status_code == 422
            assert b.post("/api/companion/events", json={"type": "learning_event", "dedupe_key": "z"}).status_code == 409
            a.post(f"/api/materials/{pmid}/share", json={"action": "retract"})
            notes = b.get("/api/notes").json()["notes"]
            assert len(notes) == 1
            assert notes[0]["body"] == "共享页笔记"
            assert notes[0]["source_available"] is False and notes[0]["quote"] == "" and notes[0]["node_title"] == ""

def test_focus_tasks_timer_stats_archive_and_isolation(monkeypatch):
    from fastapi.testclient import TestClient
    import datetime
    import app.focus_api as focus_mod

    clock = [datetime.datetime(2026, 12, 6, 2, 0, 0)]
    monkeypatch.setattr(focus_mod, "_now", lambda: clock[0])

    with TestClient(fastapi_app) as a:
        a.post("/api/session")
        cd = a.get("/api/exams/countdowns")
        assert cd.status_code == 200 and "exams" in cd.json()
        cat = a.post("/api/focus/categories", json={"name": "数学", "color": "pink"})
        assert cat.status_code == 200
        cid = cat.json()["id"]
        task = a.post("/api/focus/tasks", json={"title": "一次函数专项", "category_id": cid, "target_minutes": 25})
        assert task.status_code == 200
        tid = task.json()["id"]

        start = a.post("/api/focus/start", json={"task_id": tid, "mode": "countdown", "target_minutes": 25})
        assert start.status_code == 200 and start.json()["created"] is True
        sid = start.json()["session"]["id"]
        again = a.post("/api/focus/start", json={"task_id": tid, "mode": "countdown", "target_minutes": 25})
        assert again.json()["created"] is False and again.json()["session"]["id"] == sid

        clock[0] += datetime.timedelta(minutes=5)
        paused = a.post("/api/focus/pause", json={"focus_session_id": sid})
        assert paused.status_code == 200 and paused.json()["session"]["status"] == "paused"
        assert paused.json()["session"]["server_now"].endswith("Z")
        paused_remaining = paused.json()["session"]["remaining_seconds"]
        clock[0] += datetime.timedelta(minutes=3)
        current = a.get("/api/focus/current").json()["active"]
        assert current["remaining_seconds"] == paused_remaining
        assert current["status"] == "paused"

        assert a.post("/api/focus/resume", json={"focus_session_id": sid}).status_code == 200
        clock[0] += datetime.timedelta(minutes=3)
        finished = a.post("/api/focus/finish", json={"focus_session_id": sid})
        assert finished.status_code == 200
        s = finished.json()["session"]
        assert s["actual_seconds"] == 480
        assert s["status"] == "finished"
        repeat = a.post("/api/focus/finish", json={"focus_session_id": sid}).json()
        assert repeat["already_finished"] is True and repeat["session"]["id"] == sid
        assert repeat["session"]["actual_seconds"] == 480

        stats = a.get("/api/focus/stats?week_start=2026-11-30").json()
        assert stats["today_seconds"] == 480 and stats["week_seconds"] == 480
        assert stats["planned_minutes"] == 25
        assert stats["categories"][0]["name"] == "数学"
        assert next(d for d in stats["days"] if d["date"] == "2026-12-06")["seconds"] == 480
        assert stats["sessions"][0]["task_title"] == "一次函数专项"

        archived = a.patch(f"/api/focus/tasks/{tid}", json={"status": "archived"})
        assert archived.status_code == 200 and archived.json()["status"] == "archived"
        after = a.get("/api/focus/stats?week_start=2026-11-30").json()
        assert after["sessions"][0]["task_title"] == "一次函数专项"
        assert after["sessions"][0]["category_name"] == "数学"

        counts = a.get("/api/auth/status").json()["data_counts"]
        assert counts["focus_tasks"] >= 1 and counts["focus_sessions"] >= 1
        assert a.get("/api/auth/status").json()["can_migrate"] is True

        with TestClient(fastapi_app) as b:
            b.post("/api/session")
            assert b.get("/api/focus/categories").json()["categories"] == []
            assert b.get("/api/focus/stats").json()["week_seconds"] == 0
            assert b.get("/api/focus/current").json()["active"] is None

def test_focus_midnight_settlement_and_old_action_isolation(monkeypatch):
    from fastapi.testclient import TestClient
    import datetime
    import app.focus_api as focus_mod

    clock = [datetime.datetime(2026, 12, 6, 15, 59, 0)]
    monkeypatch.setattr(focus_mod, "_now", lambda: clock[0])

    with TestClient(fastapi_app) as a:
        a.post("/api/session")
        started = a.post("/api/focus/start", json={"mode": "countdown", "target_minutes": 2}).json()["session"]
        assert started["server_now"].endswith("Z")
        clock[0] = datetime.datetime(2026, 12, 6, 16, 1, 0)
        finished = a.post("/api/focus/finish", json={"focus_session_id": started["id"]})
        assert finished.status_code == 200
        assert finished.json()["session"]["actual_seconds"] == 120
        previous = a.get("/api/focus/stats?week_start=2026-11-30").json()
        current = a.get("/api/focus/stats?week_start=2026-12-07").json()
        assert next(d for d in previous["days"] if d["date"] == "2026-12-06")["seconds"] == 60
        assert next(d for d in current["days"] if d["date"] == "2026-12-07")["seconds"] == 60
        assert previous["today_seconds"] == 60 and current["today_seconds"] == 60

    with TestClient(fastapi_app) as b:
        b.post("/api/session")
        clock[0] = datetime.datetime(2026, 12, 8, 3, 0, 0)
        expired = b.post("/api/focus/start", json={"mode": "countdown", "target_minutes": 1}).json()["session"]
        clock[0] += datetime.timedelta(minutes=10)
        data = b.get("/api/focus/current").json()
        assert data["active"] is None
        assert data["last_finished"]["id"] == expired["id"]
        assert data["last_finished"]["actual_seconds"] == 60
        assert data["last_finished"]["finished_at"].startswith("2026-12-08T03:01:00")

        clock[0] = datetime.datetime(2026, 12, 8, 4, 0, 0)
        old = b.post("/api/focus/start", json={"mode": "stopwatch"}).json()["session"]
        clock[0] += datetime.timedelta(seconds=10)
        assert b.post("/api/focus/finish", json={"focus_session_id": old["id"]}).status_code == 200
        new = b.post("/api/focus/start", json={"mode": "stopwatch"}).json()["session"]
        repeated = b.post("/api/focus/finish", json={"focus_session_id": old["id"]})
        assert repeated.status_code == 200
        assert repeated.json()["session"]["id"] == old["id"]
        assert b.get("/api/focus/current").json()["active"]["id"] == new["id"]



def test_focus_fractional_pause_preserves_countdown_and_stats(monkeypatch):
    from fastapi.testclient import TestClient
    import datetime
    import app.focus_api as focus
    clock = [datetime.datetime(2026, 12, 7, 2)]
    monkeypatch.setattr(focus, "_now", lambda: clock[0])
    with TestClient(fastapi_app) as c:
        c.post("/api/session")
        s = c.post("/api/focus/start", json={"mode": "countdown", "target_minutes": 1}).json()["session"]
        clock[0] += datetime.timedelta(seconds=10.7)
        c.post("/api/focus/pause", json={"focus_session_id": s["id"]})
        clock[0] += datetime.timedelta(seconds=2.85)
        c.post("/api/focus/resume", json={"focus_session_id": s["id"]})
        clock[0] += datetime.timedelta(seconds=49.1)
        cur = c.get("/api/focus/current").json()
        assert cur["active"]["id"] == s["id"]
        assert cur["active"]["remaining_seconds"] == 1
        clock[0] += datetime.timedelta(seconds=.2)
        cur = c.get("/api/focus/current").json()
        assert cur["active"] is None
        assert cur["last_finished"]["actual_seconds"] == 60
        assert c.get("/api/focus/stats").json()["today_seconds"] == 60


def _simulation_creation_fixture(client, monkeypatch):
    import app.main as main_mod
    from app import maas
    monkeypatch.setattr(main_mod, "maas_configured", lambda: True)
    monkeypatch.setattr(maas, "generate_question", lambda *a, **k: {
        "stem": "创建恢复验收：由两点求斜率应使用什么？", "options": ["纵坐标差除以横坐标差", "相乘", "相加", "只看纵坐标"],
        "correct_index": 0, "explanation": "材料说明两点求斜率。",
    })
    client.post("/api/session")
    course = next(c for c in client.get("/api/courses").json()["courses"] if c["name"] == "高等数学")
    state = _upload_material(client, BASE / "docs/materials/A_由两点求一次函数式.pdf").json()
    mid = state["material"]["id"]
    nid = next(n for n in state["nodes"] if not n["legacy_point_id"])["id"]
    client.post(f"/api/materials/{mid}/share", json={"course_id": course["id"], "action": "submit"})
    client.post(f"/api/materials/{mid}/share", json={"course_id": course["id"], "action": "confirm"})
    made = client.post(f"/api/materials/{mid}/nodes/{nid}/questions")
    assert made.status_code == 200, made.text
    return {"course_id": course["id"], "question_count": 1, "duration_minutes": 5, "title": "创建恢复验收", "request_id": "creation-retry-test"}


def test_simulation_create_request_replay_conflict_isolation_and_discard(monkeypatch):
    from fastapi.testclient import TestClient
    from app.db import SessionLocal
    from app.models import SimulationCreateRequest, SimulationPaper
    with TestClient(fastapi_app) as a:
        body = _simulation_creation_fixture(a, monkeypatch)
        r1 = a.post("/api/simulations", json=body)
        assert r1.status_code == 200, r1.text
        first = r1.json()
        again = a.post("/api/simulations", json=body).json()
        assert first["id"] == again["id"] and first["items"] == again["items"]
        pid = first["id"]
        assert a.post(f"/api/simulations/{pid}/start").status_code == 200
        replay = a.post("/api/simulations", json=body).json()
        assert replay["id"] == pid and replay["status"] == "draft"
        assert all("correct_index" not in item and "explanation" not in item for item in replay["items"])
        assert a.post("/api/simulations", json={**body, "title": "不同配置"}).status_code == 409
        assert a.post("/api/simulations", json={**body, "request_id": "invalid key"}).status_code == 422
        with SessionLocal() as db:
            assert db.query(SimulationCreateRequest).filter_by(paper_id=pid).count() == 1
            assert db.query(SimulationPaper).filter_by(id=pid).count() == 1
        with TestClient(fastapi_app) as b:
            b.post("/api/session")
            assert b.get(f"/api/simulations/{pid}").status_code == 404
            other = b.post("/api/simulations", json=body)
            assert other.status_code == 200 and other.json()["id"] != pid
        dropped_body = {**body, "request_id": "discarded-creation", "question_count": 2}
        dropped = a.post("/api/simulations", json=dropped_body).json()
        assert a.delete(f"/api/simulations/{dropped['id']}").status_code == 200
        assert a.post("/api/simulations", json=dropped_body).status_code == 410
        assert a.get(f"/api/simulations/{dropped['id']}").status_code == 404
        legacy = {k: v for k, v in body.items() if k != "request_id"}
        assert a.post("/api/simulations", json=legacy).json()["id"] != a.post("/api/simulations", json=legacy).json()["id"]


def test_simulation_create_request_failure_rolls_back_receipt(monkeypatch):
    from fastapi.testclient import TestClient
    import app.main as main_mod
    from app.db import SessionLocal
    from app.models import SimulationCreateRequest
    with TestClient(fastapi_app, raise_server_exceptions=False) as a:
        body = _simulation_creation_fixture(a, monkeypatch)
        body["request_id"] = "failure-then-retry"
        add_item = main_mod._add_simulation_item
        def fail_item(*args, **kwargs):
            raise RuntimeError("intentional isolated transaction test")
        monkeypatch.setattr(main_mod, "_add_simulation_item", fail_item)
        assert a.post("/api/simulations", json=body).status_code == 500
        with SessionLocal() as db:
            assert db.query(SimulationCreateRequest).filter_by(request_id=body["request_id"]).count() == 0
        monkeypatch.setattr(main_mod, "_add_simulation_item", add_item)
        first = a.post("/api/simulations", json=body)
        assert first.status_code == 200, first.text
        assert a.post("/api/simulations", json=body).json()["id"] == first.json()["id"]


def test_simulation_create_concurrent_request_has_one_paper(monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from fastapi.testclient import TestClient
    from app.db import SessionLocal
    from app.models import SimulationCreateRequest
    with TestClient(fastapi_app) as a:
        body = _simulation_creation_fixture(a, monkeypatch)
        body["request_id"] = "concurrent-creation"
        with ThreadPoolExecutor(max_workers=4) as pool:
            responses = list(pool.map(lambda _: a.post("/api/simulations", json=body), range(4)))
        assert all(r.status_code == 200 for r in responses), [r.status_code for r in responses]
        assert len({r.json()["id"] for r in responses}) == 1
        with SessionLocal() as db:
            # Keys are scoped to the data session; this test uses a fresh session.
            assert db.query(SimulationCreateRequest).filter_by(request_id=body["request_id"]).count() == 1


def test_simulation_includes_enrolled_private_material_without_sharing(monkeypatch):
    from fastapi.testclient import TestClient
    import app.main as main_mod
    from app import maas
    monkeypatch.setattr(main_mod, "maas_configured", lambda: True)
    monkeypatch.setattr(maas, "generate_question", lambda *a, **k: {
        "stem": "个人材料验收：如何由两点求斜率？", "options": ["纵坐标差除横坐标差", "只取横坐标", "两坐标相加", "不需要两点"],
        "correct_index": 0, "explanation": "两点斜率公式见原文。",
    })
    with TestClient(fastapi_app) as a:
        a.post("/api/session")
        course = next(c for c in a.get("/api/courses").json()["courses"] if c["name"] == "高等数学")
        one = _upload_material(a, BASE / "docs/materials/A_由两点求一次函数式.pdf").json()
        two = _upload_material(a, BASE / "docs/materials/B_读图判断一次函数增减性.pdf").json()
        mid = one["material"]["id"]
        other_mid = two["material"]["id"]
        nid = next(n for n in one["nodes"] if not n["legacy_point_id"])["id"]
        assert a.post(f"/api/materials/{mid}/nodes/{nid}/questions").status_code == 200
        made = a.post("/api/exams", json={"name": "个人原件模拟范围验收", "exam_date": "2026-12-31", "daily_minutes": 15, "course_ids": [course["id"]], "scope_titles": []})
        assert made.status_code == 200, made.text
        eid = next(e for e in made.json()["exams"] if e["name"] == "个人原件模拟范围验收")["id"]
        assert a.post(f"/api/materials/{mid}/exam", json={"exam_id": eid}).status_code == 200
        body = {"exam_id": eid, "question_count": 1, "duration_minutes": 5, "request_id": "personal-material-paper"}
        preview = a.post("/api/simulations/preview", json=body)
        assert preview.status_code == 200, preview.text
        included = {n["material_id"] for n in preview.json()["nodes"]}
        assert mid in included and other_mid not in included
        paper = a.post("/api/simulations", json=body)
        assert paper.status_code == 200, paper.text
        assert paper.json()["status"] == "ready"
        assert all(item["material_id"] == mid for item in paper.json()["items"])
        assert a.get(f"/api/materials/{mid}/state").json()["material"]["share_status"] != "confirmed"
        with TestClient(fastapi_app) as b:
            b.post("/api/session")
            assert b.post("/api/simulations", json=body).status_code == 404
