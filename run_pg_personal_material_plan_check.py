"""个人材料纳入统一考试计划的真实 PostgreSQL 验收。"""
import json
import pathlib
import sys
import time

import httpx

BASE = "http://127.0.0.1:18080"
ROOT = pathlib.Path(__file__).resolve().parent
OUT = ROOT / "docs" / "screenshots"
PDF_A = ROOT / "docs" / "materials" / "A_由两点求一次函数式.pdf"
PDF_B = ROOT / "docs" / "materials" / "B_读图判断一次函数增减性.pdf"
TODAY = "2026-12-05"
EXAM_DATE = "2026-12-08"
TOKENS = ROOT / ".tmp_pg_personal_plan.json"
checks = []


def check(name, ok, detail=""):
    checks.append({"name": name, "ok": bool(ok), "detail": detail})
    print(("PASS " if ok else "FAIL ") + name + (f" :: {detail}" if detail else ""))


def new_client():
    c = httpx.Client(base_url=BASE, timeout=180, follow_redirects=True)
    if c.post("/api/session").status_code != 200:
        raise RuntimeError("session failed")
    return c


def upload(c, path):
    with path.open("rb") as fh:
        r = c.post("/api/materials/upload", files={"file": (path.name, fh, "application/pdf")}, data={"mode": "sample"})
    if r.status_code != 200:
        raise RuntimeError(f"upload {path.name}: {r.status_code} {r.text}")
    s = r.json()
    return s["material"]["id"], next(n for n in s["nodes"] if not n.get("legacy_point_id"))["id"]


def tasks(plan):
    return plan["fitted"] + plan["deferred"] + plan["review_scheduled"]


def main():
    a = new_client()
    courses = {c["name"]: c for c in a.get("/api/courses").json()["courses"]}
    math_course = courses["高等数学"]

    mid1, nid1 = upload(a, PDF_A)
    mid2, nid2 = upload(a, PDF_B)

    created = a.post("/api/exams", json={
        "name": "个人材料纳入验收", "exam_date": EXAM_DATE, "daily_minutes": 10,
        "course_ids": [math_course["id"]], "scope_titles": [],
    })
    check("创建个人考试", created.status_code == 200, str(created.status_code))
    exam = next(e for e in a.get("/api/exams").json()["exams"] if e["name"] == "个人材料纳入验收")
    a.post(f"/api/exams/{exam['id']}/select", json={"exam_date": EXAM_DATE, "daily_minutes": 10})

    plan0 = a.get(f"/api/exams/{exam['id']}/plan?today={TODAY}").json()["plan"]
    check("未共享未纳入的个人材料默认不在计划", not any(t.get("materialId") in (mid1, mid2) for t in tasks(plan0)))
    st0 = a.get(f"/api/materials/{mid1}/state").json()
    check("材料 state 默认标记未纳入", exam["id"] not in (st0["material"].get("exam_enrolled_ids") or []), str(st0["material"].get("exam_enrolled_ids")))

    enrolled = a.post(f"/api/materials/{mid1}/exam", json={"exam_id": exam["id"]})
    check("个人材料可纳入考试（无需共享）", enrolled.status_code == 200, str(enrolled.status_code))
    st1 = enrolled.json()
    check("纳入后材料 state 记录考试", exam["id"] in st1["material"]["exam_enrolled_ids"])
    check("纳入后材料计划标记为考试统一计划", st1["plan"].get("scope") == "exam_material", str(st1["plan"].get("scope")))

    plan1 = a.get(f"/api/exams/{exam['id']}/plan?today={TODAY}").json()["plan"]
    check("统一计划包含已纳入的个人材料节点", any(t.get("materialId") == mid1 for t in tasks(plan1)))
    check("统一计划排除未纳入的另一材料", not any(t.get("materialId") == mid2 for t in tasks(plan1)))
    check("个人材料与共享材料共用每日预算", plan1["total"] <= 10, f"{plan1['total']}/{plan1['budget']}")
    check("按课程分组含个人材料组", any(g["course_id"] is None and g["course_name"] == "个人材料" for g in plan1["groups"]), str([(g["course_name"], g["total"]) for g in plan1["groups"]]))
    check("分组分钟数之和等于统一总额", sum(g["total"] for g in plan1["groups"]) == plan1["total"])
    check(
        "统计口径计数一致",
        plan1["fitted_count"] == len(plan1["fitted"])
        and plan1["fitted_count"] + plan1["deferred_count"] + plan1["scheduled_count"] == plan1["scope_task_count"],
        f"fitted={plan1['fitted_count']} deferred={plan1['deferred_count']} scope={plan1['scope_task_count']}",
    )

    d = a.get(f"/api/courses/{math_course['id']}?exam_id={exam['id']}&today={TODAY}").json()
    check("课程接口统一计划总额与考试计划一致", d["exam_plan"]["total"] == plan1["total"], str(d["exam_plan"]["total"]))

    a.post(f"/api/materials/{mid1}/share", json={"course_id": math_course["id"], "action": "submit"})
    a.post(f"/api/materials/{mid1}/share", json={"course_id": math_course["id"], "action": "confirm"})
    plan2 = a.get(f"/api/exams/{exam['id']}/plan?today={TODAY}").json()["plan"]
    nids = [t.get("nodeId") for t in tasks(plan2) if t.get("materialId") == mid1]
    check("同一材料多入口不重复安排", len(nids) == len(set(nids)), str(nids))
    keys = [t["key"] for t in tasks(plan2)]
    check("计划任务 key 唯一", len(keys) == len(set(keys)))

    b = new_client()
    b_courses = {c["name"]: c for c in b.get("/api/courses").json()["courses"]}
    cb = b.post("/api/exams", json={"name": "B 隔离考试", "exam_date": EXAM_DATE, "daily_minutes": 10, "course_ids": [b_courses["生物"]["id"]], "scope_titles": []})
    exam_b = next(e for e in b.get("/api/exams").json()["exams"] if e["name"] == "B 隔离考试")
    forbidden = b.post(f"/api/materials/{mid1}/exam", json={"exam_id": exam_b["id"]})
    check("其他用户不能把本人材料纳入自己的计划", forbidden.status_code == 404, str(forbidden.status_code))
    plan_b = b.get(f"/api/exams/{exam_b['id']}/plan?today={TODAY}").json()["plan"]
    check("其他用户计划不含本人材料", not any(t.get("materialId") in (mid1, mid2) for t in tasks(plan_b)))

    TOKENS.write_text(json.dumps({
        "token": a.cookies.get("nengkao_sid"), "exam_id": exam["id"],
        "mid1": mid1, "nid1": nid1, "mid2": mid2, "course": math_course["id"],
    }, ensure_ascii=False), encoding="utf-8")
    a.close(); b.close()

    out = {
        "startedAt": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "today": TODAY, "examDate": EXAM_DATE,
        "checks": checks,
        "passed": sum(c["ok"] for c in checks), "failed": sum(not c["ok"] for c in checks),
        "note": "真实 PostgreSQL + 真实接口；材料样例提取，计划与纳入口径走真实 HTTP。",
    }
    (OUT / "pg-personal-material-plan-results.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"RESULT {out['passed']} passed, {out['failed']} failed")
    if out["failed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()