"""知识地图验收夹具：80 个真实节点 + 两份材料同名节点（不同 ID），仅用于地图验收。"""
import json
import pathlib
import shutil
import subprocess
import time

import httpx

BASE = "http://127.0.0.1:18080"
ROOT = pathlib.Path(__file__).resolve().parent
OUT = ROOT / ".tmp_pg_map_fixture.json"
PDF_A = ROOT / "docs" / "materials" / "A_由两点求一次函数式.pdf"
PDF_B = ROOT / "docs" / "materials" / "B_读图判断一次函数增减性.pdf"
DOCKER = shutil.which("docker") or r"C:\Users\jkl\AppData\Local\Programs\DockerDesktop\resources\bin\docker.exe"


def env():
    d = {}
    for line in (ROOT / ".tmp_pgtest.env").read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.strip().startswith("#"):
            k, v = line.split("=", 1)
            d[k.strip()] = v.strip()
    return d


ENV = env()


def psql(sql):
    cmd = [DOCKER, "exec", "-e", f"PGPASSWORD={ENV['POSTGRES_PASSWORD']}", "nengkao-pgtest-db-1",
           "psql", "-U", ENV.get("POSTGRES_USER", "nengkao"), "-d", ENV.get("POSTGRES_DB", "nengkao"), "-tAc", sql]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
    if p.returncode != 0:
        raise RuntimeError(p.stderr.strip())
    return p.stdout.strip()


def main():
    c = httpx.Client(base_url=BASE, timeout=180, follow_redirects=True)
    c.post("/api/session")
    courses = {x["name"]: x for x in c.get("/api/courses").json()["courses"]}
    math = courses["高等数学"]

    def upload(path):
        with path.open("rb") as fh:
            r = c.post("/api/materials/upload", files={"file": (path.name, fh, "application/pdf")}, data={"mode": "sample"})
        r.raise_for_status()
        return r.json()["material"]["id"]

    midA = upload(PDF_A)
    midB = upload(PDF_B)
    psql(f"delete from map_nodes where id like 'mapfix%'")
    rows = []
    for i in range(1, 81):
        title = "同名夹具考点" if i == 80 else f"地图夹具知识点 {i:03d}"
        rows.append(
            f"('mapfixA{i:04d}','{midA}','fix-a-{i:03d}','{title}','地图验收夹具，仅用于搜索与导航验证',{1 if i % 2 else 2},'夹具原文',false,null,true,now())"
        )
    rows.append(
        f"('mapfixB0001','{midB}','fix-b-001','同名夹具考点','地图验收夹具，仅用于同名不同 ID 验证',1,'夹具原文',false,null,true,now())"
    )
    psql(
        "insert into map_nodes (id,material_id,key,title,ability_goal,page_no,evidence_quote,evidence_verified,legacy_point_id,is_new,created_at) values "
        + ",".join(rows)
    )
    for mid in (midA, midB):
        c.post(f"/api/materials/{mid}/share", json={"course_id": math["id"], "action": "submit"})
        c.post(f"/api/materials/{mid}/share", json={"course_id": math["id"], "action": "confirm"})
    created = c.post("/api/exams", json={
        "name": "知识地图验收夹具", "exam_date": "2026-12-08", "daily_minutes": 15,
        "course_ids": [math["id"]], "scope_titles": [],
    })
    created.raise_for_status()
    exam = next(e for e in c.get("/api/exams").json()["exams"] if e["name"] == "知识地图验收夹具")
    c.post(f"/api/exams/{exam['id']}/select", json={"exam_date": "2026-12-08", "daily_minutes": 15})
    detail = c.get(f"/api/courses/{math['id']}?exam_id={exam['id']}").json()
    ids = [n["id"] for n in detail["nodes"]]
    same = [n for n in detail["nodes"] if n["title"] == "同名夹具考点"]
    OUT.write_text(json.dumps({
        "token": c.cookies.get("nengkao_sid"), "exam_id": exam["id"], "course_id": math["id"],
        "midA": midA, "midB": midB,
        "node_count": len(ids), "same_title_count": len(same),
        "same_title_ids": sorted({n["id"] for n in same}),
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print("NODES", len(ids), "SAME", len(same), "IDS", sorted({n['id'] for n in same}))
    c.close()


if __name__ == "__main__":
    main()