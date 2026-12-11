"""真实 PostgreSQL 验收：作答分类证据 + 共享页码范围 + 重启持久化。

用法：
  python run_pg_attempt_scope_check.py prepare   # 创建数据并验证（不重启）
  python run_pg_attempt_scope_check.py verify    # 重启后端后再次验证持久化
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
PDF = ROOT / "docs" / "materials" / "A_由两点求一次函数式.pdf"
STATE = ROOT / ".tmp_pg_attempt_scope.json"
TOKENS = ROOT / ".tmp_pg_attempt_scope_tokens.json"
RESULT = ROOT / "docs" / "screenshots" / "pg-attempt-scope-results.json"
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
    client = httpx.Client(base_url=BASE, timeout=360, follow_redirects=True)
    r = client.post("/api/session")
    if r.status_code != 200:
        raise RuntimeError(f"session failed {r.status_code}")
    return client


def upload_pages(client, start=None, end=None):
    data = {"mode": "sample"}
    if start is not None:
        data["start_page"] = str(start)
    if end is not None:
        data["end_page"] = str(end)
    with PDF.open("rb") as fh:
        return client.post(
            "/api/materials/upload",
            files={"file": (PDF.name, fh, "application/pdf")},
            data=data,
        )


def node_state(client, mid, nid):
    st = client.get(f"/api/materials/{mid}/state").json()
    return st, next(n for n in st["nodes"] if n["id"] == nid)


def insert_question(session_id, mid, nid, qid, stem):
    psql(
        "insert into generated_questions "
        "(id,session_id,material_id,node_id,stem,options,correct_index,explanation,page_no,evidence_quote,source,model,created_at) values "
        f"('{qid}','{session_id}','{mid}','{nid}','{stem}','[\"A\",\"B\",\"C\",\"D\"]'::json,2,'',1,'','sample',null,clock_timestamp())"
    )


def insert_attempt(session_id, mid, nid, qid, aid, sub, correct, hint=None, redo=None):
    psql(
        "insert into node_attempts "
        "(id,session_id,material_id,node_id,question_id,selected_index,correct,hint_used,explanation_seen,is_redo,submission_id,created_at) values "
        f"('{aid}','{session_id}','{mid}','{nid}','{qid}',{2 if correct else 0},{str(bool(correct)).lower()},"
        f"{'null' if hint is None else str(bool(hint)).lower()},false,"
        f"{'null' if redo is None else str(bool(redo)).lower()},'{sub}',clock_timestamp())"
    )


def save_tokens(client_a, client_b, payload):
    TOKENS.write_text(
        json.dumps(
            {
                "a": client_a.cookies.get("nengkao_sid"),
                "b": client_b.cookies.get("nengkao_sid"),
                **payload,
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )


def load_tokens():
    return json.loads(TOKENS.read_text(encoding="utf-8"))


def client_with(token):
    client = httpx.Client(base_url=BASE, timeout=360, follow_redirects=True)
    client.cookies.set("nengkao_sid", token)
    return client


def prepare():
    psql("delete from node_attempts where id like 'pga00%'")
    psql("delete from generated_questions where id like 'pgq000%'")
    a = new_client()
    uploaded = upload_pages(a, start=2, end=2)
    check("上传原件并仅导入第 2 页", uploaded.status_code == 200, str(uploaded.status_code))
    state = uploaded.json()
    mid = state["material"]["id"]
    check("材料记录原件总页数 2", state["material"]["page_count"] == 2, str(state["material"]["page_count"]))
    check("仅导入第 2 页", [p["page_no"] for p in state["pages"]] == [2], str([p["page_no"] for p in state["pages"]]))

    own_src = a.get(f"/api/materials/{mid}/source")
    check("所有者可读取完整原件", own_src.status_code == 200 and own_src.content[:4] == b"%PDF", str(own_src.status_code))
    import pymupdf

    doc = pymupdf.open(stream=own_src.content, filetype="pdf")
    own_pages = doc.page_count
    own_first = doc[0].get_text()
    doc.close()
    check("所有者原件仍为 2 页且第 1 页可见", own_pages == 2 and "Not shared" not in own_first, str(own_pages))
    check("所有者可预览未导入的第 1 页", a.get(f"/api/materials/{mid}/pages/1/preview.png").status_code == 200)

    b = new_client()
    check("共享前其他用户不能读取原件", b.get(f"/api/materials/{mid}/source").status_code == 404)
    check("共享前其他用户不能预览第 2 页", b.get(f"/api/materials/{mid}/pages/2/preview.png").status_code == 404)

    course = next(x for x in a.get("/api/courses").json()["courses"] if x["name"] == "高等数学")
    a.post(f"/api/materials/{mid}/share", json={"course_id": course["id"], "action": "submit"})
    a.post(f"/api/materials/{mid}/share", json={"course_id": course["id"], "action": "confirm"})
    share = a.get(f"/api/materials/{mid}/state").json()["share"]
    check("共享范围为本次导入页", share.get("shared_pages") == [2], str(share.get("shared_pages")))
    check("共享区展示总页数与已导入页", share.get("page_count") == 2 and share.get("imported_pages") == [2], json.dumps(share, ensure_ascii=False))
    check("共享区保留来源/许可说明入口", bool(share.get("source_note")))

    shared_src = b.get(f"/api/materials/{mid}/source")
    check("共享用户可下载共享范围 PDF", shared_src.status_code == 200, str(shared_src.status_code))
    doc = pymupdf.open(stream=shared_src.content, filetype="pdf")
    shared_pages = doc.page_count
    page1 = doc[0].get_text()
    page2 = doc[1].get_text()
    doc.close()
    check("共享 PDF 保留原物理页数", shared_pages == 2, str(shared_pages))
    check("共享 PDF 第 1 页为未共享占位", "Not shared" in page1 and "original PDF page 1" in page1, page1.strip()[:60])
    check("共享 PDF 第 2 页为原页内容", "Not shared" not in page2)
    check("共享用户访问未共享第 1 页被拒", b.get(f"/api/materials/{mid}/pages/1/preview.png").status_code == 403)
    check("共享用户可预览共享第 2 页", b.get(f"/api/materials/{mid}/pages/2/preview.png").status_code == 200)

    session_id = psql(f"select session_id from materials where id='{mid}'")
    nid = psql(
        f"select id from map_nodes where material_id='{mid}' and legacy_point_id is null order by page_no limit 1"
    )
    check("取得真实 PostgreSQL 会话与考点", bool(session_id) and bool(nid), f"{session_id[:6]}…/{nid[:6]}…")

    for i in range(1, 7):
        insert_question(session_id, mid, nid, f"pgq000{i}", f"pg evidence q{i}")
    for i in range(1, 4):
        insert_attempt(session_id, mid, nid, f"pgq000{i}", f"pga00{i}", f"pg-sub-{i}", True)
    st, ns = node_state(a, mid, nid)
    check("三次新题独立答对→较熟练", ns["status"] == "proficient" and ns.get("independent_correct") == 3, ns.get("status"))
    check("状态依据使用独立答对口径", "独立答对" in ns.get("evidence", "") and "独立作答" in ns.get("evidence", ""), ns.get("evidence"))

    insert_attempt(session_id, mid, nid, "pgq0004", "pga004", "pg-sub-wrong", False)
    _, ns = node_state(a, mid, nid)
    check("最近一次答错→待加强", ns["status"] == "needs_improvement", ns.get("status"))

    insert_attempt(session_id, mid, nid, "pgq0001", "pga005", "pg-sub-redo", True, redo=True)
    _, ns = node_state(a, mid, nid)
    check("错后只重做旧题不恢复较熟练", ns["status"] == "needs_improvement" and ns.get("recovered_after_error") is False, ns.get("status"))
    check("依据提示旧题/辅助作答不会恢复", "只答对旧题/辅助作答不会立即恢复较熟练" in ns.get("evidence", ""), ns.get("evidence"))
    check("原题重做计入重做次数且不计独立", ns.get("redo_correct", 0) >= 1 and ns.get("independent_correct") == 3, json.dumps(ns, ensure_ascii=False)[:120])

    insert_attempt(session_id, mid, nid, "pgq0005", "pga006", "pg-sub-hint", True, hint=True)
    _, ns = node_state(a, mid, nid)
    check("错后提示辅助答对仍不恢复", ns["status"] == "needs_improvement", ns.get("status"))
    check("提示辅助不计入独立答对", ns.get("hint_correct", 0) >= 1 and ns.get("independent_correct") == 3, str(ns.get("independent_correct")))

    insert_attempt(session_id, mid, nid, "pgq0006", "pga007", "pg-sub-new", True)
    _, ns = node_state(a, mid, nid)
    check("新不同题目独立答对后恢复较熟练", ns["status"] == "proficient" and ns.get("recovered_after_error") is True, ns.get("status"))

    uploaded2 = upload_pages(a, start=1, end=1)
    check("上传第二份材料（另一页范围）", uploaded2.status_code == 200, str(uploaded2.status_code))
    state2 = uploaded2.json()
    mid2 = state2["material"]["id"]
    nid2 = psql(
        f"select id from map_nodes where material_id='{mid2}' and legacy_point_id is null order by page_no limit 1"
    )
    insert_question(session_id, mid2, nid2, "pgq0007", "pg evidence hint only")
    insert_attempt(session_id, mid2, nid2, "pgq0007", "pga008", "pg-sub-hint-only", True, hint=True)
    _, ns2 = node_state(a, mid2, nid2)
    check("仅有提示辅助正确→待独立验证", ns2["status"] == "unverified", ns2.get("status"))
    check("待独立验证说明不计入独立掌握", "未计入独立掌握" in ns2.get("evidence", ""), ns2.get("evidence"))

    save_tokens(a, b, {"mid": mid, "nid": nid, "mid2": mid2, "nid2": nid2})
    a.close()
    b.close()


def verify():
    tokens = load_tokens()
    a = client_with(tokens["a"])
    b = client_with(tokens["b"])
    _, ns = node_state(a, tokens["mid"], tokens["nid"])
    check("[重启后] 较熟练状态与独立证据保留", ns["status"] == "proficient" and ns.get("independent_correct", 0) >= 3, f"{ns.get('status')}/{ns.get('independent_correct')}")
    check("[重启后] 错后恢复标记保留", ns.get("recovered_after_error") is True)
    check("[重启后] 重做/提示计数保留", ns.get("redo_correct", 0) >= 1 and ns.get("hint_correct", 0) >= 1)
    share = a.get(f"/api/materials/{tokens['mid']}/state").json()["share"]
    check("[重启后] 共享页码保留", share.get("shared_pages") == [2], str(share.get("shared_pages")))
    src = b.get(f"/api/materials/{tokens['mid']}/source")
    check("[重启后] 共享用户仍只能获取共享范围 PDF", src.status_code == 200, str(src.status_code))
    import pymupdf

    doc = pymupdf.open(stream=src.content, filetype="pdf")
    page1 = doc[0].get_text()
    page2 = doc[1].get_text()
    pages = doc.page_count
    doc.close()
    check("[重启后] 未共享页仍为占位", pages == 2 and "Not shared" in page1 and "Not shared" not in page2, str(pages))
    check("[重启后] 未共享页仍被拒", b.get(f"/api/materials/{tokens['mid']}/pages/1/preview.png").status_code == 403)
    _, ns2 = node_state(a, tokens["mid2"], tokens["nid2"])
    check("[重启后] 待独立验证状态保留", ns2["status"] == "unverified", ns2.get("status"))
    a.close()
    b.close()


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "prepare"
    if mode == "prepare":
        prepare()
    elif mode == "verify":
        verify()
    else:
        raise SystemExit("unknown mode")
    result_path = ROOT / "docs" / "screenshots" / f"pg-attempt-scope-{mode}-results.json"
    out = {
        "mode": mode,
        "startedAt": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "checks": checks,
        "passed": sum(c["ok"] for c in checks),
        "failed": sum(not c["ok"] for c in checks),
        "note": "真实 PostgreSQL + 真实接口；作答分类记录通过数据库构造（非真实 AI 出题），共享与权限走真实 HTTP。",
    }
    result_path.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"RESULT {out['passed']} passed, {out['failed']} failed")
    if out["failed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()