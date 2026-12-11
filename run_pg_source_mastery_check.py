import json
import pathlib
import sys
import time

import httpx

BASE = "http://127.0.0.1:18080"
FORMULA = pathlib.Path(r"C:/Users/jkl/Documents/deepseek-harness/default-workspace/harmony/DshPhone/nengkao-differentiation-formulas.pdf")
STATE_FILE = pathlib.Path(".tmp_pg_source_mastery.json")
COOKIE_FILE = pathlib.Path(".tmp_pg_source_mastery_cookie.txt")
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


def prepare():
    a = new_session()
    with FORMULA.open("rb") as fh:
        resp = a.post("/api/materials/upload", files={"file": (FORMULA.name, fh, "application/pdf")}, data={"mode": "maas"})
    check("上传真实公式表材料（含原件）", resp.status_code == 200, str(resp.status_code))
    state = resp.json()
    mid = state["material"]["id"]
    check("材料标记原件可用", state["material"]["source_available"] is True)
    node = next((n for n in state["nodes"] if not n.get("legacy_point_id")), state["nodes"][0])

    src = a.get(f"/api/materials/{mid}/source")
    check("本人可获取整份原始 PDF", src.status_code == 200 and src.content[:4] == b"%PDF", str(src.status_code))
    png = a.get(f"/api/materials/{mid}/pages/2/preview.png")
    check("本人可获取第 2 页 PNG 原页", png.status_code == 200 and png.content[:8] == b"\x89PNG\r\n\x1a\n", str(png.status_code))

    b = new_session()
    check("其他访客不能读取个人原件", b.get(f"/api/materials/{mid}/source").status_code == 404)
    check("其他访客不能读取个人原页", b.get(f"/api/materials/{mid}/pages/2/preview.png").status_code == 404)
    b.close()

    # 生成 4 道不同题干题并答对，验证掌握度证据落库
    answered = 0
    for _ in range(4):
        q = a.post(f"/api/materials/{mid}/nodes/{node['id']}/questions")
        if q.status_code != 200:
            check("真实 MaaS 生成题目", False, q.status_code)
            break
        qid = q.json()["question"]["id"]
        for idx in range(4):
            r = a.post(f"/api/questions/{qid}/answer", json={"selectedIndex": idx, "submissionId": f"pg-{qid}-{idx}"})
            if r.status_code == 200 and r.json().get("correct"):
                answered += 1
                break
    check("真实 MaaS 生成并答对多道不同题", answered >= 3, f"answered={answered}")

    st = a.get(f"/api/materials/{mid}/state").json()
    ns = next(n for n in st["nodes"] if n["id"] == node["id"])
    check("PostgreSQL 掌握度按不同题目统计", ns.get("distinct_correct", 0) >= 3, f"distinct_correct={ns.get('distinct_correct')}")
    check("PostgreSQL 掌握度状态较熟练", ns.get("status") == "proficient", ns.get("status"))
    check("状态依据含不同题目与原题重做说明", "不同题目答对" in ns.get("evidence", "") and "原题重做" in ns.get("evidence", ""), ns.get("evidence"))
    check("节点包含最近练习与最近结果", bool(ns.get("last_practiced_at")) and ns.get("last_outcome") in ("correct", "wrong"))

    STATE_FILE.write_text(
        json.dumps({"mid": mid, "node_id": node["id"], "distinct_correct": ns.get("distinct_correct"), "status": ns.get("status")}, ensure_ascii=False),
        encoding="utf-8",
    )
    COOKIE_FILE.write_text(a.cookies.get("nengkao_sid"), encoding="utf-8")
    a.close()
    out = {"startedAt": time.strftime("%Y-%m-%dT%H:%M:%S"), "checks": checks, "passed": sum(c["ok"] for c in checks), "failed": sum(not c["ok"] for c in checks)}
    pathlib.Path("docs/screenshots/pg-source-mastery-results.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"RESULT {out['passed']} passed, {out['failed']} failed")
    if out["failed"]:
        raise SystemExit(1)


def verify():
    ids = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    token = COOKIE_FILE.read_text(encoding="utf-8").strip()
    a = httpx.Client(base_url=BASE, cookies={"nengkao_sid": token}, timeout=120)
    check("重启后 /api/health", a.get("/api/health").status_code == 200)
    src = a.get(f"/api/materials/{ids['mid']}/source")
    check("重启后原始 PDF 仍可获取（卷持久化）", src.status_code == 200 and src.content[:4] == b"%PDF", str(src.status_code))
    png = a.get(f"/api/materials/{ids['mid']}/pages/2/preview.png")
    check("重启后第 2 页原页仍可渲染", png.status_code == 200 and png.content[:8] == b"\x89PNG\r\n\x1a\n", str(png.status_code))
    st = a.get(f"/api/materials/{ids['mid']}/state").json()
    ns = next(n for n in st["nodes"] if n["id"] == ids["node_id"])
    check("重启后掌握度证据保留", ns.get("distinct_correct") == ids["distinct_correct"], f"{ns.get('distinct_correct')}")
    check("重启后状态保留", ns.get("status") == ids["status"], ns.get("status"))
    a.close()
    out = {"checks": checks, "passed": sum(c["ok"] for c in checks), "failed": sum(not c["ok"] for c in checks)}
    pathlib.Path("docs/screenshots/pg-source-mastery-restart-results.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"RESULT {out['passed']} passed, {out['failed']} failed")
    if out["failed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    if "--verify" in sys.argv:
        verify()
    else:
        prepare()