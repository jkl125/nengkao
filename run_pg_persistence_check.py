import json
import pathlib
import httpx

BASE = "http://127.0.0.1:18080"
ids = json.loads(pathlib.Path(".tmp_pg_ids.json").read_text(encoding="utf-8"))
token_a = pathlib.Path(".tmp_pg_cookie_a.txt").read_text(encoding="utf-8").strip()
token_b = pathlib.Path(".tmp_pg_cookie_b.txt").read_text(encoding="utf-8").strip()
checks = []
def check(name, ok, detail=""):
    checks.append({"name": name, "ok": bool(ok), "detail": detail})
    print(("PASS " if ok else "FAIL ") + name + (f" :: {detail}" if detail else ""))

a = httpx.Client(base_url=BASE, cookies={"nengkao_sid": token_a}, timeout=120)
b = httpx.Client(base_url=BASE, cookies={"nengkao_sid": token_b}, timeout=120)
check("重启后 Nginx /api/health", a.get("/api/health").status_code == 200)
exams = a.get("/api/exams").json()
exam = next((e for e in exams["exams"] if e["id"] == ids["exam"]), None)
check("重启后个人考试保留", exam is not None)
check("重启后考试范围保留", exam is not None and exam["scope_titles"] == [ids["node_title"]])
state = a.get(f"/api/materials/{ids['mid']}/state").json()
check("重启后材料/考点保留", state["material"]["id"] == ids["mid"] and len(state["nodes"]) >= 3)
node = next((n for n in state["nodes"] if n["id"] == ids["nid"]), None)
check("重启后考点状态保留", node is not None and node["status"] == "mastering", node["status"] if node else "")
check("重启后共享状态保留", state["share"]["status"] == "confirmed", state["share"]["status"])
mistakes = a.get("/api/mistakes").json()
check("重启后错题解决状态保留", mistakes["total"] == 0 and mistakes["resolved_total"] >= 1, f"{mistakes['total']}/{mistakes['resolved_total']}")
assistant = a.get(f"/api/materials/{ids['mid']}/nodes/{ids['nid']}/assistant").json()
check("重启后助手历史保留", len(assistant.get("messages", [])) >= 2, str(len(assistant.get("messages", []))))
course = a.get(f"/api/courses/{ids['course']}").json()
check("重启后课程共享内容保留", any(m["id"] == ids["mid"] for m in course["materials"]))
b_node = next((n for n in b.get(f"/api/courses/{ids['course']}").json()["nodes"] if n["id"] == ids["nid"]), None)
check("重启后第二访客仍看到未测状态", b_node is not None and b_node["status"] == "untested", b_node["status"] if b_node else "")
check("重启后第二访客仍看不到个人考试", all(e["id"] != ids["exam"] for e in b.get("/api/exams").json()["exams"]))
check("重启后第二访客错题隔离", b.get("/api/mistakes").json()["total"] == 0)
a.close(); b.close()
out = {"checks": checks, "passed": sum(x["ok"] for x in checks), "failed": sum(not x["ok"] for x in checks)}
pathlib.Path("docs/screenshots/pg-container-persistence-results.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
print(f"RESULT {out['passed']} passed, {out['failed']} failed")
if out["failed"]:
    raise SystemExit(1)