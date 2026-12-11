"""跨课程统一复习计划验收（真实 PostgreSQL，固定 today=2026-12-05）。

用法：
  python run_pg_cross_course_plan_check.py accept
  python run_pg_cross_course_plan_check.py verify   # 重启后端后验证持久化
"""
import json
import pathlib
import shutil
import subprocess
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
BUDGET = 10
TOKENS = ROOT / ".tmp_pg_cross_course_plan.json"
checks = []

DOCKER = shutil.which("docker") or r"C:\Users\jkl\AppData\Local\Programs\DockerDesktop\resources\bin\docker.exe"
DB_CONTAINER = "nengkao-pgtest-db-1"


def check(name, ok, detail=""):
    checks.append({"name": name, "ok": bool(ok), "detail": detail})
    print(("PASS " if ok else "FAIL ") + name + (f" :: {detail}" if detail else ""))


def _env():
    data = {}
    for line in (ROOT / ".tmp_pgtest.env").read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        data[k.strip()] = v.strip()
    return data


ENV = _env()


def psql(sql: str) -> str:
    cmd = [
        DOCKER, "exec", "-e", f"PGPASSWORD={ENV['POSTGRES_PASSWORD']}",
        DB_CONTAINER, "psql", "-U", ENV.get("POSTGRES_USER", "nengkao"),
        "-d", ENV.get("POSTGRES_DB", "nengkao"), "-tAc", sql,
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or f"psql failed: {proc.returncode}")
    return proc.stdout.strip()


def new_client():
    c = httpx.Client(base_url=BASE, timeout=180, follow_redirects=True)
    r = c.post("/api/session")
    if r.status_code != 200:
        raise RuntimeError(f"session {r.status_code}")
    return c


def upload_and_share(c, path: pathlib.Path, course_id: str):
    with path.open("rb") as fh:
        r = c.post(
            "/api/materials/upload",
            files={"file": (path.name, fh, "application/pdf")},
            data={"mode": "sample"},
        )
    if r.status_code != 200:
        raise RuntimeError(f"upload {path.name}: {r.status_code} {r.text}")
    state = r.json()
    mid = state["material"]["id"]
    c.post(f"/api/materials/{mid}/share", json={"course_id": course_id, "action": "submit"})
    c.post(f"/api/materials/{mid}/share", json={"course_id": course_id, "action": "confirm"})
    node = next(n for n in state["nodes"] if not n.get("legacy_point_id"))
    return mid, node["id"], state


def insert_question(session_id, mid, nid, qid, stem, page_no=1):
    psql(
        "insert into generated_questions "
        "(id,session_id,material_id,node_id,stem,options,correct_index,explanation,page_no,evidence_quote,source,model,created_at) values "
        f"('{qid}','{session_id}','{mid}','{nid}','{stem}','[\"甲\",\"乙\",\"丙\",\"丁\"]'::json,2,'',{page_no},'','sample',null,clock_timestamp())"
    )


def insert_attempt(session_id, mid, nid, qid, aid, sub, correct, hint=False, created_at="2026-11-01 10:00:00"):
    psql(
        "insert into node_attempts "
        "(id,session_id,material_id,node_id,question_id,selected_index,correct,hint_used,explanation_seen,is_redo,submission_id,created_at) values "
        f"('{aid}','{session_id}','{mid}','{nid}','{qid}',{2 if correct else 0},{str(bool(correct)).lower()},"
        f"{str(bool(hint)).lower()},false,false,'{sub}','{created_at}')"
    )


def save(payload):
    TOKENS.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def load():
    return json.loads(TOKENS.read_text(encoding="utf-8"))


def accept():
    psql("delete from node_attempts where id like 'pga1%'")
    psql("delete from generated_questions where id like 'pgq1%'")
    a = new_client()
    courses = {c["name"]: c for c in a.get("/api/courses").json()["courses"]}
    math_course = courses["高等数学"]
    bio_course = courses["生物"]
    check("种子数据含高等数学与生物课程", bool(math_course and bio_course))

    mid1, nid1, s1 = upload_and_share(a, PDF_A, math_course["id"])
    mid2, nid2, s2 = upload_and_share(a, PDF_B, bio_course["id"])
    check("两门课程各有已确认共享材料", bool(mid1 and mid2 and nid1 and nid2))

    session_id = psql(f"select session_id from materials where id='{mid1}'")
    for i in range(3):
        insert_question(session_id, mid2, nid2, f"pgq1{i:03d}", f"pg old {i}")
        insert_attempt(
            session_id, mid2, nid2, f"pgq1{i:03d}", f"pga1{i:03d}",
            f"pg-old-{i}", True, created_at=f"2026-11-01 10:0{i}:00",
        )
    insert_question(session_id, mid1, nid1, "pgq1hint", "pg hint only")
    insert_attempt(
        session_id, mid1, nid1, "pgq1hint", "pga1hint",
        "pg-hint-only", True, hint=True, created_at="2026-11-02 09:00:00",
    )

    created = a.post(
        "/api/exams",
        json={
            "name": "跨课程统一计划验收",
            "description": "两门课程共享每日预算",
            "exam_date": EXAM_DATE,
            "daily_minutes": BUDGET,
            "course_ids": [math_course["id"], bio_course["id"]],
            "scope_titles": [],
        },
    )
    check("创建关联两门课程的考试", created.status_code == 200, str(created.status_code))
    exam = next(
        e for e in a.get("/api/exams").json()["exams"] if e["name"] == "跨课程统一计划验收"
    )
    a.post(f"/api/exams/{exam['id']}/select", json={"exam_date": EXAM_DATE, "daily_minutes": BUDGET})

    resp = a.get(f"/api/exams/{exam['id']}/plan?today={TODAY}")
    check("统一计划接口可用", resp.status_code == 200, str(resp.status_code))
    plan = resp.json()["plan"]
    check("统一计划总时长不超过每日预算", plan["total"] <= BUDGET, f"total={plan['total']} budget={plan['budget']}")
    check(
        "按课程分组分钟数之和等于统一总额",
        sum(g["total"] for g in plan["groups"]) == plan["total"],
        str([(g["course_name"], g["total"]) for g in plan["groups"]]),
    )
    names = [g["course_name"] for g in plan["groups"]]
    check("分组包含两门课程", set(names) == {"高等数学", "生物"}, str(names))

    d1 = a.get(f"/api/courses/{math_course['id']}?exam_id={exam['id']}&today={TODAY}").json()
    d2 = a.get(f"/api/courses/{bio_course['id']}?exam_id={exam['id']}&today={TODAY}").json()
    check("课程接口标记为考试统一计划", d1["plan_scope"] == "exam_course" and d2["plan_scope"] == "exam_course")
    check("课程接口与统一计划总额一致", d1["exam_plan"]["total"] == plan["total"], str(d1["exam_plan"]["total"]))
    check(
        "两课程各自分钟数之和等于统一总额",
        d1["plan"]["total"] + d2["plan"]["total"] == plan["total"],
        f"{d1['plan']['total']}+{d2['plan']['total']}={plan['total']}",
    )

    tasks = plan["fitted"] + plan["deferred"] + plan["review_scheduled"]
    check(
        "仅有提示辅助的考点进入待独立验证任务",
        any(t["status"] == "unverified" and "独立验证" in t["title"] for t in tasks),
        str([(t["pointName"], t["status"]) for t in tasks]),
    )
    check(
        "较熟练但到期复习继续参与统一排期",
        any(t["review"] and t["status"] == "proficient" for t in tasks),
        str([(t["pointName"], t["status"], t.get("review")) for t in tasks]),
    )

    course_node = next(n for n in d1["nodes"] if n["id"] == nid1)
    material_state = a.get(f"/api/materials/{mid1}/state").json()
    material_node = next(n for n in material_state["nodes"] if n["id"] == nid1)
    consistent = all(
        course_node.get(f) == material_node.get(f)
        for f in ("status", "evidence", "independent_questions", "independent_correct", "hint_attempts", "last_practiced_at")
    )
    check("课程节点与材料节点证据字段一致", consistent, json.dumps({
        f: course_node.get(f) for f in ("status", "independent_correct", "hint_attempts")
    }, ensure_ascii=False))
    mplan = material_state["plan"]
    check("材料面板使用考试统一预算", mplan.get("scope") == "exam_material" and mplan.get("exam_total") == plan["total"], json.dumps({
        "scope": mplan.get("scope"), "exam_total": mplan.get("exam_total")
    }, ensure_ascii=False))

    a.put(f"/api/exams/{exam['id']}", json={"daily_minutes": 5})
    a.post(f"/api/exams/{exam['id']}/select", json={"exam_date": EXAM_DATE, "daily_minutes": 5})
    tight = a.get(f"/api/exams/{exam['id']}/plan?today={TODAY}").json()["plan"]
    check("预算不足时总额不超支", tight["total"] <= 5 and tight["budget"] == 5, f"{tight['total']}/{tight['budget']}")
    check(
        "预算不足时明确顺延原因",
        bool(tight["deferred"]) and all(d.get("reason") for d in tight["deferred"]),
        f"deferred={len(tight['deferred'])}",
    )

    a.put(f"/api/exams/{exam['id']}", json={"daily_minutes": BUDGET})
    a.post(f"/api/exams/{exam['id']}/select", json={"exam_date": EXAM_DATE, "daily_minutes": BUDGET})

    save({
        "token": a.cookies.get("nengkao_sid"),
        "mid1": mid1, "mid2": mid2, "nid1": nid1, "nid2": nid2,
        "exam_id": exam["id"], "math_course": math_course["id"], "bio_course": bio_course["id"],
    })
    a.close()


def verify():
    data = load()
    c = httpx.Client(base_url=BASE, timeout=180, follow_redirects=True)
    c.cookies.set("nengkao_sid", data["token"])
    plan = c.get(f"/api/exams/{data['exam_id']}/plan?today={TODAY}").json()["plan"]
    check("[重启后] 统一计划总额仍不超预算", plan["total"] <= BUDGET, f"{plan['total']}/{plan['budget']}")
    check("[重启后] 按课程分组仍一致", sum(g["total"] for g in plan["groups"]) == plan["total"])
    tasks = plan["fitted"] + plan["deferred"] + plan["review_scheduled"]
    check("[重启后] 待独立验证任务保留", any(t["status"] == "unverified" for t in tasks))
    check("[重启后] 到期复习任务保留", any(t["review"] and t["status"] == "proficient" for t in tasks))
    d1 = c.get(f"/api/courses/{data['math_course']}?exam_id={data['exam_id']}&today={TODAY}").json()
    d2 = c.get(f"/api/courses/{data['bio_course']}?exam_id={data['exam_id']}&today={TODAY}").json()
    check("[重启后] 课程分组总额仍等于统一总额", d1["plan"]["total"] + d2["plan"]["total"] == plan["total"])
    c.close()


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "accept"
    if mode == "accept":
        accept()
    elif mode == "verify":
        verify()
    elif mode == "repro":
        raise SystemExit("repro 已归档，本轮使用 accept/verify")
    else:
        raise SystemExit("unknown mode")
    out = {
        "mode": mode,
        "startedAt": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "today": TODAY,
        "examDate": EXAM_DATE,
        "budget": BUDGET,
        "checks": checks,
        "passed": sum(c["ok"] for c in checks),
        "failed": sum(not c["ok"] for c in checks),
        "note": "真实 PostgreSQL + 真实接口；状态记录通过数据库构造（非真实 AI 出题），计划与权限走真实 HTTP。",
    }
    (OUT / f"pg-cross-course-plan-{mode}-results.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"RESULT {out['passed']} passed, {out['failed']} failed")
    if out["failed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()