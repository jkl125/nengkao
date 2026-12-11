import json
import pathlib
import sys
import time

import httpx

BASE = "http://127.0.0.1:18080"
FORMULA = pathlib.Path(r"C:/Users/jkl/Documents/deepseek-harness/default-workspace/harmony/DshPhone/nengkao-differentiation-formulas.pdf")
STATE = pathlib.Path(".tmp_pg_newuser.json")
TOKEN = pathlib.Path(".tmp_pg_newuser_token.txt")
checks = []


def check(name, ok, detail=""):
    checks.append({"name": name, "ok": bool(ok), "detail": detail})
    print(("PASS " if ok else "FAIL ") + name + (f" :: {detail}" if detail else ""))


def session():
    c = httpx.Client(base_url=BASE, timeout=360, follow_redirects=True)
    c.post("/api/session")
    return c


def register(c, username, password):
    r = c.post("/api/auth/register", json={"username": username, "password": password, "migrate_guest": False})
    return r


def prepare():
    suffix = str(int(time.time()))
    username = f"newuser_{suffix}"
    password = f"Passw0rd!{suffix}"
    a = session()
    reg = register(a, username, password)
    check("新账号注册", reg.status_code == 200 and reg.json()["authenticated"] is True, str(reg.status_code))
    courses = a.get("/api/courses").json()["courses"]
    demo = next((c for c in courses if c["name"] == "演示·高等数学"), None)
    check("存在独立演示课程", demo is not None and demo.get("node_count", 0) > 0, demo["name"] if demo else "")
    cid = demo["id"]

    created = a.post("/api/exams", json={
        "name": f"新用户演示考试-{suffix}",
        "exam_date": "2027-06-30",
        "daily_minutes": 20,
        "course_ids": [cid],
        "scope_titles": [],
        "description": "新用户收口演示",
    })
    check("创建个人考试并关联演示课程", created.status_code == 200, str(created.status_code))
    exam = next((e for e in created.json()["exams"] if e["name"] == f"新用户演示考试-{suffix}"), None)
    check("考试详情含关联课程", exam is not None and any(c["id"] == cid for c in exam["courses"]), exam["name"] if exam else "")
    check("考试范围为空时明确说明全部课程节点", exam is not None and exam["scope_titles"] == [])
    a.post(f"/api/exams/{exam['id']}/select", json={"exam_date": "2027-06-30", "daily_minutes": 20})

    with FORMULA.open("rb") as fh:
        up = a.post("/api/materials/upload", files={"file": (FORMULA.name, fh, "application/pdf")}, data={"mode": "maas"})
    check("真实 MaaS 上传高数公式表", up.status_code == 200, str(up.status_code))
    state = up.json()
    mid = state["material"]["id"]
    check("材料为本人材料且原件可用", state["material"]["is_owner"] is True and state["material"]["source_available"] is True)
    a.post(f"/api/materials/{mid}/activate")
    a.post(f"/api/materials/{mid}/share", json={"course_id": cid, "action": "submit"})
    src = a.get(f"/api/materials/{mid}/source")
    png = a.get(f"/api/materials/{mid}/pages/1/preview.png")
    check("本人可查看 PDF 原件与原页", src.status_code == 200 and src.content[:4] == b"%PDF" and png.status_code == 200)

    state = a.get(f"/api/materials/{mid}/state").json()
    node = next((n for n in state["nodes"] if not n.get("legacy_point_id")), state["nodes"][0])
    nid = node["id"]

    q = a.post(f"/api/materials/{mid}/nodes/{nid}/questions")
    check("单题练习真实出题", q.status_code == 200, str(q.status_code))
    qid = q.json()["question"]["id"]
    wrong = None
    for i in range(4):
        r = a.post(f"/api/questions/{qid}/answer", json={"selectedIndex": i, "submissionId": f"newuser-wrong-{qid}-{i}"})
        if r.status_code == 200 and r.json().get("correct") is False:
            wrong = r.json()
            break
    check("单题练习答错并返回解析", wrong is not None and wrong.get("explanation"))
    mistakes = a.get("/api/mistakes").json()
    check("错题记录生效", mistakes["total"] >= 1, f"total={mistakes['total']}")

    preview = a.post("/api/simulations/preview", json={"course_id": cid, "question_count": 2, "duration_minutes": 5}).json()
    check("模拟预览显示缺少题量", preview["missing_count"] >= 1, f"missing={preview['missing_count']}")
    paper = a.post("/api/simulations", json={"course_id": cid, "question_count": 2, "duration_minutes": 5, "title": "新用户演示模拟卷"}).json()
    check("进入准备阶段", paper["status"] in ("preparing", "ready"), paper["status"])
    pid = paper["id"]
    guard = 0
    while paper["status"] == "preparing" and guard < 5:
        paper = a.post(f"/api/simulations/{pid}/fill", json={"max_new": 2}).json()["paper"]
        guard += 1
    check("补题后试卷准备好", paper["status"] == "ready" and paper["question_count"] == 2, paper["status"])
    check("准备阶段不返回答案", all("correct_index" not in it for it in paper["items"]))

    started = a.post(f"/api/simulations/{pid}/start").json()
    check("开始考试并服务端计时", started["status"] == "draft" and started["remaining_seconds"] > 0)
    first = started["items"][0]
    a.post(f"/api/simulations/{pid}/answers", json={"item_id": first["id"], "selected_index": 0})
    result = a.post(f"/api/simulations/{pid}/submit").json()
    check("模拟卷交卷成功", result["status"] == "submitted")
    check("结果统计含未答", (result["correct_count"] + result["wrong_count"] + result["unanswered_count"]) == 2 and result["unanswered_count"] >= 1)
    check("交卷后返回答案与解析", all("correct_index" in it and "explanation" in it for it in result["items"]))

    state_after = a.get(f"/api/materials/{mid}/state").json()
    node_after = next(n for n in state_after["nodes"] if n["id"] == nid)
    check("掌握度证据按不同题目记录", node_after.get("distinct_questions", 0) >= 1 and "distinct_correct" in node_after)
    plan_tasks = state_after["plan"]["fitted"] + state_after["plan"]["deferred"]
    plan_task = next((t for t in plan_tasks if t.get("nodeId") == nid), None)
    plan_text = f"{plan_task.get('basis', '')} {plan_task.get('reason', '')}" if plan_task else ""
    check("复习计划联动并含证据", plan_task is not None and ("不同题目答对" in plan_text or "上次作答错误" in plan_text), plan_text[:160])

    course_a = a.get(f"/api/courses/{cid}").json()
    a_course_mats = {m["id"] for m in course_a["materials"]}
    a_course_nodes = {n["id"] for n in course_a["nodes"]}

    b = session()
    reg_b = register(b, f"newuser_b_{suffix}", f"Passw0rd!B{suffix}")
    check("第二账号注册", reg_b.status_code == 200)
    course_b = b.get(f"/api/courses/{cid}").json()
    b_course_mats = {m["id"] for m in course_b["materials"]}
    b_course_nodes = {n["id"] for n in course_b["nodes"]}
    check("第二账号看同一共享课程内容一致", a_course_mats == b_course_mats and a_course_nodes == b_course_nodes, f"materials={len(b_course_mats)}, nodes={len(b_course_nodes)}")
    check("个人材料不因未确认共享而泄漏", mid not in b_course_mats)
    check("第二账号看不到本人模拟卷", b.get(f"/api/simulations/{pid}").status_code == 404)
    check("第二账号模拟卷列表为空", b.get("/api/simulations").json()["simulations"] == [])
    check("第二账号看不到本人材料状态", b.get(f"/api/materials/{mid}/state").status_code == 404)
    b_node_statuses = {n["status"] for n in course_b["nodes"]}
    check("第二账号个人状态隔离", b_node_statuses == {"untested"}, ",".join(sorted(b_node_statuses)))

    a2 = session()
    login = a2.post("/api/auth/login", json={"username": username, "password": password, "migrate_guest": False})
    check("另一浏览器登录本人", login.status_code == 200)
    mat_ids = {m["id"] for m in a2.get("/api/materials").json()["materials"]}
    exam_ids = {e["id"] for e in a2.get("/api/exams").json()["exams"]}
    sims = a2.get("/api/simulations").json()["simulations"]
    check("另一浏览器恢复个人材料", mid in mat_ids)
    check("另一浏览器恢复个人考试", exam["id"] in exam_ids)
    check("另一浏览器恢复模拟卷记录", any(s["id"] == pid and s["status"] == "submitted" for s in sims))
    state_a2 = a2.get(f"/api/materials/{mid}/state").json()
    check("另一浏览器恢复学习状态", any(n["status"] != "untested" for n in state_a2["nodes"]))

    token = a.cookies.get("nengkao_sid")
    STATE.write_text(json.dumps({
        "mid": mid, "nid": nid, "pid": pid, "cid": cid, "exam_id": exam["id"],
        "username": username, "password": password, "score": result["score"],
        "course_materials": sorted(a_course_mats), "course_nodes": sorted(a_course_nodes),
    }, ensure_ascii=False), encoding="utf-8")
    TOKEN.write_text(token, encoding="utf-8")
    a.close(); b.close(); a2.close()

    out = {"startedAt": time.strftime("%Y-%m-%dT%H:%M:%S"), "checks": checks, "passed": sum(c["ok"] for c in checks), "failed": sum(not c["ok"] for c in checks)}
    pathlib.Path("docs/screenshots/pg-newuser-flow-results.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"RESULT {out['passed']} passed, {out['failed']} failed")
    if out["failed"]:
        raise SystemExit(1)


def verify():
    ids = json.loads(STATE.read_text(encoding="utf-8"))
    token = TOKEN.read_text(encoding="utf-8").strip()
    a = httpx.Client(base_url=BASE, cookies={"nengkao_sid": token}, timeout=120)
    check("重启后 /api/health", a.get("/api/health").status_code == 200)
    src = a.get(f"/api/materials/{ids['mid']}/source")
    png = a.get(f"/api/materials/{ids['mid']}/pages/1/preview.png")
    check("重启后 PDF 原件保留", src.status_code == 200 and src.content[:4] == b"%PDF", str(src.status_code))
    check("重启后原页可渲染", png.status_code == 200 and png.content[:8] == b"\x89PNG\r\n\x1a\n", str(png.status_code))
    exam_ids = {e["id"] for e in a.get("/api/exams").json()["exams"]}
    check("重启后个人考试保留", ids["exam_id"] in exam_ids)
    sims = a.get("/api/simulations").json()["simulations"]
    check("重启后模拟卷与分数保留", any(s["id"] == ids["pid"] and s["status"] == "submitted" and s["score"] == ids["score"] for s in sims))
    state = a.get(f"/api/materials/{ids['mid']}/state").json()
    check("重启后学习记录保留", any(n["status"] != "untested" for n in state["nodes"]))
    a.close()
    out = {"checks": checks, "passed": sum(c["ok"] for c in checks), "failed": sum(not c["ok"] for c in checks)}
    pathlib.Path("docs/screenshots/pg-newuser-flow-restart-results.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"RESULT {out['passed']} passed, {out['failed']} failed")
    if out["failed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    if "--verify" in sys.argv:
        verify()
    else:
        prepare()