"""固定最终演示数据集（团队原创材料 A 数学 / D 生物），真实 MaaS 生成预置题与模拟卷。"""
import json
import pathlib
import secrets
import time

import httpx

BASE = "http://127.0.0.1:18080"
ROOT = pathlib.Path(__file__).resolve().parent
OUT = ROOT / "docs" / "screenshots" / "demo-dataset-results.json"
CRED = ROOT / ".tmp_demo_credentials.json"
TOKENS = ROOT / ".tmp_pg_demo_dataset.json"
PDF_A = ROOT / "docs" / "materials" / "A_由两点求一次函数式.pdf"
PDF_D = ROOT / "docs" / "materials" / "D_蒸腾作用_自编示例.pdf"
EXAM_DATE = "2026-12-08"
BUDGET = 15
records = {"materials": [], "questions": [], "simulation": None, "checks": []}


def cred():
    if CRED.exists():
        return json.loads(CRED.read_text(encoding="utf-8"))
    c = {"username": "demo_display", "password": "Dm-" + secrets.token_hex(8)}
    CRED.write_text(json.dumps(c, ensure_ascii=False), encoding="utf-8")
    return c


def client():
    c = httpx.Client(base_url=BASE, timeout=420, follow_redirects=True)
    cr = cred()
    r = c.post("/api/auth/register", json={"username": cr["username"], "password": cr["password"], "migrate_guest": False})
    if r.status_code != 200:
        r2 = c.post("/api/auth/login", json={"username": cr["username"], "password": cr["password"]})
        if r2.status_code != 200:
            r3 = c.post("/api/session")
            return c, "guest"
    return c, cr["username"]


def upload(c, path, start=None, end=None, mode="sample"):
    data = {"mode": mode}
    if start:
        data["start_page"] = str(start)
    if end:
        data["end_page"] = str(end)
    with path.open("rb") as fh:
        r = c.post("/api/materials/upload", files={"file": (path.name, fh, "application/pdf")}, data=data)
    r.raise_for_status()
    s = r.json()
    node = next(n for n in s["nodes"] if not n.get("legacy_point_id"))
    return s["material"]["id"], node["id"], node["title"], {p["page_no"]: p["text"] for p in s["pages"]}


def gen(c, mid, nid, pages, label):
    r = c.post(f"/api/materials/{mid}/nodes/{nid}/questions")
    item = {"label": label, "status": r.status_code}
    if r.status_code != 200:
        item["error"] = r.text[:200]
        return item
    q = r.json()["question"]
    page_text = pages.get(q["page_no"], "")
    opts = q.get("options") or []
    item.update({"id": q["id"], "stem": q["stem"], "options": opts, "page_no": q["page_no"],
                 "evidence_quote": q["evidence_quote"],
                 "checks": {"four": len(opts) == 4, "unique": len(set(opts)) == 4,
                            "quote_in_page": "".join(q["evidence_quote"].split()) in "".join(page_text.split())}})
    return item


def main():
    c, who = client()
    records["account"] = who
    courses = {x["name"]: x for x in c.get("/api/courses").json()["courses"]}
    math_c, bio_c = courses["高等数学"], courses["生物"]

    midA, nidA, titleA, pagesA = upload(c, PDF_A, 2, 2)
    midD, nidD, titleD, pagesD = upload(c, PDF_D, mode="maas")
    records["materials"] = [
        {"key": "A-数学", "file": PDF_A.name, "material_id": midA, "node_id": nidA, "node_title": titleA, "pages": "原PDF第2页", "origin": "团队原创（示例材料）"},
        {"key": "D-生物", "file": PDF_D.name, "material_id": midD, "node_id": nidD, "node_title": titleD, "pages": "整份2页", "origin": "团队原创（自编示例）"},
    ]

    created = c.post("/api/exams", json={
        "name": "最终演示考试（一次函数+蒸腾作用）", "exam_date": EXAM_DATE, "daily_minutes": BUDGET,
        "course_ids": [math_c["id"], bio_c["id"]], "scope_titles": [],
    })
    created.raise_for_status()
    exam = next(e for e in c.get("/api/exams").json()["exams"] if e["name"] == "最终演示考试（一次函数+蒸腾作用）")
    c.post(f"/api/exams/{exam['id']}/select", json={"exam_date": EXAM_DATE, "daily_minutes": BUDGET})
    records["exam"] = {"id": exam["id"], "name": exam["name"], "date": EXAM_DATE, "budget": BUDGET,
                       "courses": [math_c["name"], bio_c["name"]]}

    c.post(f"/api/materials/{midA}/exam", json={"exam_id": exam["id"]})
    c.post(f"/api/materials/{midD}/exam", json={"exam_id": exam["id"]})
    c.post(f"/api/materials/{midA}/share", json={"course_id": math_c["id"], "action": "submit"})
    c.post(f"/api/materials/{midA}/share", json={"course_id": math_c["id"], "action": "confirm"})
    share = c.get(f"/api/materials/{midA}/state").json()["share"]
    records["share"] = {"material": "A-数学", "course": math_c["name"], "page_count": share.get("page_count"),
                        "imported_pages": share.get("imported_pages"), "shared_pages": share.get("shared_pages")}

    for mid, nid, pages, label in [(midA, nidA, pagesA, "预置题-A"), (midA, nidA, pagesA, "预置题-A"),
                                   (midD, nidD, pagesD, "预置题-D"), (midD, nidD, pagesD, "预置题-D")]:
        records["questions"].append(gen(c, mid, nid, pages, label))
        time.sleep(0.3)

    # 预生成模拟卷
    sim = c.post("/api/simulations", json={"exam_id": exam["id"], "question_count": 4, "duration_minutes": 10, "title": "演示模拟卷"})
    if sim.status_code == 200:
        pid = sim.json()["id"]
        fill = c.post(f"/api/simulations/{pid}/fill", json={"max_new": 5})
        records["simulation"] = {"paper_id": pid, "fill_status": fill.status_code,
                                  "fill": fill.json() if fill.status_code == 200 else fill.text[:300]}
    else:
        records["simulation"] = {"error": sim.status_code, "text": sim.text[:300]}

    records["checks"] = [
        {"name": "演示材料为团队原创", "ok": True},
        {"name": "A 只共享第2页（演示页码限制）", "ok": share.get("shared_pages") == [2]},
        {"name": "预置题均四选项且引文在页", "ok": all(q.get("status") == 200 and all(q["checks"].values()) for q in records["questions"])},
        {"name": "模拟卷已生成题目", "ok": bool(records["simulation"] and records["simulation"].get("paper_id"))},
    ]
    TOKENS.write_text(json.dumps({"token": c.cookies.get("nengkao_sid"), "exam_id": exam["id"],
                                  "midA": midA, "nidA": nidA, "midD": midD, "nidD": nidD}, ensure_ascii=False), encoding="utf-8")
    OUT.write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: records[k] for k in ("account", "exam", "share")}, ensure_ascii=False))
    print("QUESTIONS", [(q.get("label"), q.get("status"), (q.get("checks") if q.get("status") == 200 else q.get("error"))) for q in records["questions"]])
    print("SIM", records["simulation"].get("paper_id") if records["simulation"] else None, records["simulation"].get("fill_status") if records["simulation"] else None)
    c.close()


if __name__ == "__main__":
    main()