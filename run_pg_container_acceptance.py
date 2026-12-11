import json
import time
import pathlib
import httpx

BASE = "http://127.0.0.1:18080"
FORMULA = pathlib.Path(r"C:/Users/jkl/Documents/deepseek-harness/default-workspace/harmony/DshPhone/nengkao-differentiation-formulas.pdf")
OUT = pathlib.Path("docs/screenshots/pg-container-results.json")
checks = []
timings = {}


def check(name, ok, detail=""):
    checks.append({"name": name, "ok": bool(ok), "detail": detail})
    print(("PASS " if ok else "FAIL ") + name + (f" :: {detail}" if detail else ""))


def session():
    client = httpx.Client(base_url=BASE, timeout=360, follow_redirects=True)
    r = client.post("/api/session")
    if r.status_code != 200:
        raise RuntimeError(f"session failed {r.status_code}")
    cookie_header = r.headers.get("set-cookie", "")
    check("Nginx 下创建 HttpOnly Cookie 会话", "HttpOnly" in cookie_header)
    return client


a = session()
r = a.get("/api/health")
check("Nginx /api/health 正常", r.status_code == 200 and r.json().get("ok") is True)
check("Nginx 前端首页正常", httpx.get(BASE + "/", timeout=30).status_code == 200)
exams = a.get("/api/exams").json()
courses = a.get("/api/courses").json()["courses"]
course = next((c for c in courses if c["name"] == "演示·高等数学"), None)
check("PostgreSQL 中存在演示课程", course is not None)
if not course:
    raise SystemExit("demo course missing")

created = a.post("/api/exams", json={
    "name": "PG容器验收考试",
    "exam_date": "2027-06-30",
    "daily_minutes": 45,
    "course_ids": [course["id"]],
    "scope_titles": [],
    "description": "PostgreSQL + Compose 验收",
})
check("PostgreSQL 创建个人考试", created.status_code == 200, str(created.status_code))
exam = next((e for e in created.json()["exams"] if e["name"] == "PG容器验收考试"), None)
check("个人考试写入并返回", bool(exam and exam["settings"]["daily_minutes"] == 45))

t0 = time.perf_counter()
with FORMULA.open("rb") as fh:
    uploaded = a.post(
        "/api/materials/upload",
        files={"file": (FORMULA.name, fh, "application/pdf")},
        data={"mode": "maas"},
    )
timings["pdf_upload_sec"] = round(time.perf_counter() - t0, 1)
check("Nginx 代理 PDF 到真实 MaaS", uploaded.status_code == 200, str(uploaded.status_code))
if uploaded.status_code != 200:
    print(uploaded.text[:500])
    raise SystemExit("upload failed")
state = uploaded.json()
mid = state["material"]["id"]
check("PostgreSQL 保存材料与考点", state["material"]["page_count"] == 2 and len(state["nodes"]) >= 3, f"{len(state['nodes'])} nodes")
check("材料默认个人状态", state["share"]["status"] == "personal", state["share"]["status"])
node = state["nodes"][0]
nid = node["id"]
q = a.post(f"/api/materials/{mid}/nodes/{nid}/questions").json()["question"]
check("真实 MaaS 出题", bool(q.get("id")), q.get("stem", "")[:60])
answer1 = a.post(f"/api/questions/{q['id']}/answer", json={"selectedIndex": 0, "submissionId": "pg-a1"}).json()
if answer1["correct"]:
    answer_wrong = a.post(
        f"/api/questions/{q['id']}/answer",
        json={"selectedIndex": 1 if answer1["correct_index"] != 1 else 2, "submissionId": "pg-a2"},
    ).json()
else:
    answer_wrong = answer1
check("答错判分写入 PostgreSQL", answer_wrong["correct"] is False)
answer_right = a.post(
    f"/api/questions/{q['id']}/answer",
    json={"selectedIndex": answer_wrong["correct_index"], "submissionId": "pg-a3"},
).json()
right_node = next((n for n in answer_right["state"]["nodes"] if n["id"] == nid), None)
check("答对判分与状态更新", answer_right["correct"] is True and right_node is not None and right_node["status"] == "mastering")
open_mistakes = a.get("/api/mistakes").json()
check("错题/已解决写入 PostgreSQL", open_mistakes["total"] == 0 and open_mistakes["resolved_total"] >= 1, f"{open_mistakes['total']}/{open_mistakes['resolved_total']}")
assistant = a.post(
    f"/api/materials/{mid}/nodes/{nid}/assistant",
    json={"question": "乘积求导法则的公式是什么？请给出材料原文依据。"},
).json()
check("学习助手历史写入 PostgreSQL", assistant["answer"]["supported"] is True and len(assistant["answer"]["citations"]) >= 1)
check("助手引用页码", assistant["answer"]["citations"][0]["page_no"] == 1)
share1 = a.post(f"/api/materials/{mid}/share", json={"course_id": course["id"], "action": "submit"})
share2 = a.post(f"/api/materials/{mid}/share", json={"course_id": course["id"], "action": "confirm"})
check("课程共享提交并确认", share1.status_code == 200 and share2.status_code == 200 and share2.json()["share"]["status"] == "confirmed")
updated = a.put(f"/api/exams/{exam['id']}", json={"scope_titles": [node["title"]]})
updated_exam = next((e for e in updated.json().get("exams", []) if e["id"] == exam["id"]), None) if updated.status_code == 200 else None
check("考试范围更新写入 PostgreSQL", updated.status_code == 200 and updated_exam is not None and updated_exam["scope_titles"] == [node["title"]])

b = session()
b_course = b.get(f"/api/courses/{course['id']}").json()
b_node = next((n for n in b_course["nodes"] if n["id"] == nid), None)
check("第二访客看到共享课程节点", b_node is not None)
check("第二访客个人状态未测", b_node is not None and b_node["status"] == "untested", b_node["status"] if b_node else "")
check("第二访客错题隔离", b.get("/api/mistakes").json()["total"] == 0)
check("第二访客看不到个人考试", all(e["id"] != exam["id"] for e in b.get("/api/exams").json()["exams"]))

# 仅保存本地临时 cookie（不写入文档/不打印）
pathlib.Path(".tmp_pg_cookie_a.txt").write_text(a.cookies.get("nengkao_sid"), encoding="utf-8")
pathlib.Path(".tmp_pg_cookie_b.txt").write_text(b.cookies.get("nengkao_sid"), encoding="utf-8")
ids = {"mid": mid, "nid": nid, "course": course["id"], "exam": exam["id"], "node_title": node["title"]}
pathlib.Path(".tmp_pg_ids.json").write_text(json.dumps(ids, ensure_ascii=False), encoding="utf-8")

OUT.write_text(json.dumps({
    "startedAt": time.strftime("%Y-%m-%dT%H:%M:%S"),
    "checks": checks,
    "timings": timings,
    "ids": ids,
    "materials": {"filename": FORMULA.name, "page_count": state["material"]["page_count"], "nodes": len(state["nodes"]), "edges": len(state["edges"])},
}, ensure_ascii=False, indent=2), encoding="utf-8")
print(f"RESULT {sum(c['ok'] for c in checks)} passed, {sum(not c['ok'] for c in checks)} failed; pdf={timings['pdf_upload_sec']}s")
a.close()
b.close()
if not all(c["ok"] for c in checks):
    raise SystemExit(1)