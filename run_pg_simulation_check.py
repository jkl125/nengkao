import json
import pathlib
import time
from concurrent.futures import ThreadPoolExecutor

import httpx

BASE = "http://127.0.0.1:18080"
FORMULA = pathlib.Path(r"C:/Users/jkl/Documents/deepseek-harness/default-workspace/harmony/DshPhone/nengkao-differentiation-formulas.pdf")
checks = []


def check(name, ok, detail=""):
    checks.append({"name": name, "ok": bool(ok), "detail": detail})
    print(("PASS " if ok else "FAIL ") + name + (f" :: {detail}" if detail else ""))


def new_session():
    client = httpx.Client(base_url=BASE, timeout=360, follow_redirects=True)
    r = client.post("/api/session")
    if r.status_code != 200:
        raise RuntimeError(f"session failed {r.status_code}")
    return client


a = new_session()
course = next((c for c in a.get("/api/courses").json()["courses"] if c["name"] == "演示·高等数学"), None)
check("PostgreSQL 存在演示课程", course is not None)
if not course:
    raise SystemExit("demo course missing")

with FORMULA.open("rb") as fh:
    resp = a.post("/api/materials/upload", files={"file": (FORMULA.name, fh, "application/pdf")}, data={"mode": "maas"})
check("上传材料成功", resp.status_code == 200, str(resp.status_code))
state = resp.json()
mid = state["material"]["id"]
nodes = [n for n in state["nodes"] if not n.get("legacy_point_id")] or state["nodes"]
check("解析出可出题考点", len(nodes) >= 1, f"nodes={len(nodes)}")

a.post(f"/api/materials/{mid}/share", json={"course_id": course["id"], "action": "submit"})

preview = a.post("/api/simulations/preview", json={"course_id": course["id"], "question_count": 3, "duration_minutes": 5}).json()
check("新访客可用题量为 0 且缺少 3", preview["available_count"] == 0 and preview["missing_count"] == 3, f"{preview['available_count']}/{preview['missing_count']}")
check("预览含考点范围", len(preview["nodes"]) >= 1)

created = a.post("/api/simulations", json={"course_id": course["id"], "question_count": 3, "duration_minutes": 5, "title": "PG准备流程"})
check("创建进入准备阶段", created.status_code == 200 and created.json()["status"] == "preparing", str(created.status_code))
paper = created.json()
pid = paper["id"]
check("准备阶段未计时且无答案", paper["remaining_seconds"] == 300 and all("correct_index" not in it and "explanation" not in it for it in paper["items"]))
check("未开始禁止作答/交卷", a.post(f"/api/simulations/{pid}/answers", json={"item_id": "x", "selected_index": 0}).status_code == 409 and a.post(f"/api/simulations/{pid}/submit").status_code == 409)

# 并发补题：另建 target=5 的卷，可用 0，并发两次 fill 不应重复
second = a.post("/api/simulations", json={"course_id": course["id"], "question_count": 5, "duration_minutes": 5, "title": "PG并发补题"}).json()
check("第二卷准备中", second["status"] == "preparing")


def fire_fill(_):
    c = httpx.Client(base_url=BASE, cookies={"nengkao_sid": a.cookies.get("nengkao_sid")}, timeout=360)
    try:
        return c.post(f"/api/simulations/{second['id']}/fill", json={"max_new": 1}).json()
    finally:
        c.close()


with ThreadPoolExecutor(max_workers=2) as pool:
    conc = list(pool.map(fire_fill, range(2)))
check("并发补题请求均返回", all(r and r.get("paper") for r in conc))
second_paper = a.get(f"/api/simulations/{second['id']}").json()
if second_paper["status"] != "ready":
    second_paper = a.post(f"/api/simulations/{second['id']}/fill", json={"max_new": 5}).json()["paper"]
second_stems = [it["stem"] for it in second_paper["items"]]
check("并发补题不产生重复题干", len(second_stems) == len(set(second_stems)), f"q={second_paper['question_count']}")
check("并发补题不超过目标", second_paper["question_count"] <= 5)
a.delete(f"/api/simulations/{second['id']}")

# 主卷补足 3 题
guard = 0
while paper["status"] != "ready" and guard < 6:
    paper = a.post(f"/api/simulations/{pid}/fill", json={"max_new": 1}).json()["paper"]
    guard += 1
check("补题后准备完成", paper["status"] == "ready" and paper["question_count"] == 3, f"q={paper['question_count']}")
stems = [it["stem"] for it in paper["items"]]
check("卷内题干不重复", len(stems) == len(set(stems)))
check("准备完成不泄露答案", all("correct_index" not in it and "explanation" not in it for it in paper["items"]))

started = a.post(f"/api/simulations/{pid}/start").json()
check("开始考试进入进行中", started["status"] == "draft")
check("开始后设置截止时间与倒计时", bool(started["started_at"]) and bool(started["deadline_at"]) and 290 <= started["remaining_seconds"] <= 300, f"{started['remaining_seconds']}s")
check("开始后仍不返回答案", all("correct_index" not in it for it in started["items"]))
deadline = started["deadline_at"]
check("重复开始不重置截止时间", a.post(f"/api/simulations/{pid}/start").json()["deadline_at"] == deadline)

item0, item1, item2 = started["items"]
a.post(f"/api/simulations/{pid}/answers", json={"item_id": item0["id"], "selected_index": 0})
a.post(f"/api/simulations/{pid}/answers", json={"item_id": item1["id"], "selected_index": 1})
refreshed = a.get(f"/api/simulations/{pid}").json()
check("作答保存并刷新一致", refreshed["items"][0]["selected_index"] == 0 and refreshed["items"][1]["selected_index"] == 1)
check("作答后不泄露答案", all("correct_index" not in it for it in refreshed["items"]))

submitted = a.post(f"/api/simulations/{pid}/submit").json()
check("交卷成功", submitted["status"] == "submitted")
total = submitted["correct_count"] + submitted["wrong_count"] + submitted["unanswered_count"]
check("统计合计为 3", total == 3, f"{submitted['correct_count']}/{submitted['wrong_count']}/{submitted['unanswered_count']}")
check("未答被统计", submitted["unanswered_count"] >= 1)
check("分数按实际正确数计算", submitted["score"] == round(submitted["correct_count"] * 100 / 3), f"score={submitted['score']}")
check("交卷后返回答案与解析", all("correct_index" in it and "explanation" in it for it in submitted["items"]))

repeat = a.post(f"/api/simulations/{pid}/submit").json()
check("重复交卷幂等", repeat["score"] == submitted["score"] and (repeat["correct_count"] + repeat["wrong_count"] + repeat["unanswered_count"]) == 3)

token_a = a.cookies.get("nengkao_sid")


def fire_submit(_):
    c = httpx.Client(base_url=BASE, cookies={"nengkao_sid": token_a}, timeout=120)
    try:
        return c.post(f"/api/simulations/{pid}/submit").json()
    finally:
        c.close()


with ThreadPoolExecutor(max_workers=3) as pool:
    conc_sub = list(pool.map(fire_submit, range(3)))
check("并发交卷结果一致", all(r["score"] == submitted["score"] and (r["correct_count"] + r["wrong_count"] + r["unanswered_count"]) == 3 for r in conc_sub))

mistakes = a.get("/api/mistakes").json()
check("错题可读取（PostgreSQL）", mistakes["total"] >= 0, f"total={mistakes['total']}")
mstate = a.get(f"/api/materials/{mid}/state").json()
check("考点状态随作答更新（PostgreSQL）", any(n["status"] != "untested" for n in mstate["nodes"]))

b = new_session()
check("他人访问试卷 404", b.get(f"/api/simulations/{pid}").status_code == 404)
check("他人模拟卷列表为空", b.get("/api/simulations").json()["simulations"] == [])
check("他人无法访问未确认共享材料", b.get(f"/api/materials/{mid}/state").status_code == 404)
b.close()

pathlib.Path(".tmp_pg_sim2.json").write_text(json.dumps({"pid": pid, "score": submitted["score"], "correct": submitted["correct_count"], "wrong": submitted["wrong_count"], "unanswered": submitted["unanswered_count"]}, ensure_ascii=False), encoding="utf-8")
pathlib.Path(".tmp_pg_sim2_cookie.txt").write_text(token_a, encoding="utf-8")

a.close()
out = {"startedAt": time.strftime("%Y-%m-%dT%H:%M:%S"), "checks": checks, "passed": sum(c["ok"] for c in checks), "failed": sum(not c["ok"] for c in checks)}
pathlib.Path("docs/screenshots/pg-simulation-prep-results.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
print(f"RESULT {out['passed']} passed, {out['failed']} failed")
if out["failed"]:
    raise SystemExit(1)