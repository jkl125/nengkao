"""撤回地图夹具材料的公共共享（保留材料/节点/试题/作答/证据），并核对历史演示材料不受影响。"""
import json
import pathlib
import shutil
import subprocess
import time

import httpx

BASE = "http://127.0.0.1:18080"
ROOT = pathlib.Path(__file__).resolve().parent
OUT = ROOT / "docs" / "screenshots" / "map-fixture-share-retract-results.json"
fx = json.loads((ROOT / ".tmp_pg_map_fixture.json").read_text(encoding="utf-8"))
demo = json.loads((ROOT / ".tmp_pg_demo_dataset.json").read_text(encoding="utf-8"))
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


def counts(mid):
    return {
        "materials": psql(f"select count(*) from materials where id='{mid}'"),
        "nodes": psql(f"select count(*) from map_nodes where material_id='{mid}'"),
        "questions": psql(f"select count(*) from generated_questions where material_id='{mid}'"),
        "attempts": psql(f"select count(*) from node_attempts where material_id='{mid}'"),
    }


def main():
    c = httpx.Client(base_url=BASE, timeout=120, follow_redirects=True)
    c.cookies.set("nengkao_sid", fx["token"])
    fixture_mids = [m for m in (fx.get("midA"), fx.get("midB"), fx.get("midA2")) if m]
    before = {m: counts(m) for m in fixture_mids}
    retracted = []
    for m in fixture_mids:
        r = c.post(f"/api/materials/{m}/share", json={"action": "retract"})
        st = c.get(f"/api/materials/{m}/state")
        share = st.json().get("share", {}) if st.status_code == 200 else {}
        retracted.append({
            "material_id": m,
            "retract_status": r.status_code,
            "share_status": share.get("status"),
            "course_id": share.get("course_id"),
            "shared_pages": share.get("shared_pages"),
        })
    after = {m: counts(m) for m in fixture_mids}
    # 课程/考试地图不再包含夹具材料
    detail = c.get(f"/api/courses/{fx['course_id']}?exam_id={fx['exam_id']}").json()
    course_mids = {m['id'] for m in detail.get('materials', [])}
    fixture_in_course = [m for m in fixture_mids if m in course_mids]
    # 历史演示材料仍保持共享/纳入（不受影响）
    d = httpx.Client(base_url=BASE, timeout=120)
    d.cookies.set("nengkao_sid", demo["token"])
    demo_map = d.get(f"/api/exams/{demo['exam_id']}/map").json()
    demo_mids = {m['id'] for m in demo_map.get('materials', [])}
    demo_ok = demo['midA'] in demo_mids and demo['midD'] in demo_mids
    out = {
        "startedAt": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "fixture_mids": fixture_mids,
        "retracted": retracted,
        "counts_before": before,
        "counts_after": after,
        "data_preserved": all(before[m] == after[m] for m in fixture_mids),
        "fixture_still_in_course_materials": fixture_in_course,
        "historical_demo_materials_intact": demo_ok,
        "note": "仅撤回 run_pg_map_fixture_prepare.py 及其补充夹具材料的公共共享；材料、节点、试题、作答、证据均保留；未删除或修改历史 A/D/F 等真实/旧演示材料。80 节点为人工构造的数据库夹具，非模型从真实材料提取的考点。",
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    main()