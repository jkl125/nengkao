import json
import pathlib
import sys
import time

import httpx

BASE = "http://127.0.0.1:18080"
BIO_FILE = pathlib.Path("docs/materials/D_蒸腾作用_自编示例.pdf")
IDS = json.loads(pathlib.Path(".tmp_pg_newuser.json").read_text(encoding="utf-8"))
TOKEN_FILE = pathlib.Path(".tmp_pg_newuser_token.txt")
OUT = pathlib.Path(".tmp_pg_assistant.json")
checks = []
forbidden = ("正确答案", "答案是", "正确选项", "选A", "选B", "选C", "选D")


def check(name, ok, detail=""):
    checks.append({"name": name, "ok": bool(ok), "detail": detail})
    print(("PASS " if ok else "FAIL ") + name + (f" :: {detail}" if detail else ""))


def client_with(token=None):
    c = httpx.Client(base_url=BASE, timeout=360, follow_redirects=True)
    if token:
        c.cookies.set("nengkao_sid", token)
    else:
        c.post("/api/session")
    return c


def post_assistant(c, mid, nid, payload, retries=2):
    last = None
    for attempt in range(retries + 1):
        r = c.post(f"/api/materials/{mid}/nodes/{nid}/assistant", json=payload)
        last = r
        if r.status_code < 500:
            return r
        time.sleep(2)
    return last


def node_state(c, mid, nid):
    st = c.get(f"/api/materials/{mid}/state").json()
    n = next(x for x in st["nodes"] if x["id"] == nid)
    return st, n


def run_explain_set(c, mid, nid, label, cases, page_numbers):
    answers = {}
    for key, text in cases.items():
        r = post_assistant(c, mid, nid, {"mode": "explain", "question": text})
        ok = r.status_code == 200
        check(f"{label} 我来讲一遍·{key} 请求成功", ok, str(r.status_code))
        if not ok:
            answers[key] = {"error": r.text[:300]}
            continue
        ans = r.json()["answer"]
        answers[key] = ans
        has = any(
            ans.get(k)
            for k in ("correct_points", "missing_points", "correction_points", "out_of_scope", "summary")
        )
        check(f"{label} 我来讲一遍·{key} 有结构化反馈", bool(has), ans.get("summary", "")[:80])
        cites = ans.get("citations") or []
        pages_ok = all(c.get("page_no") in page_numbers for c in cites)
        check(f"{label} 我来讲一遍·{key} 引用页码为物理页码", pages_ok, str([c.get("page_no") for c in cites]))
        if key == "noscope":
            check(f"{label} 无依据输入标明范围外/不足", bool(ans.get("out_of_scope")) or ans.get("supported") is False)
    return answers


def main():
    token = TOKEN_FILE.read_text(encoding="utf-8").strip()
    a = client_with(token)
    status = a.get("/api/auth/status").json()
    check("复用独立演示账号登录凭据", status.get("authenticated") is True, str(status.get("username")))

    math_mid, math_nid = IDS["mid"], IDS["nid"]
    st_before, node_before = node_state(a, math_mid, math_nid)
    math_pages = {p["page_no"] for p in st_before["pages"]}
    mistakes_before = a.get("/api/mistakes").json()["total"]

    h1 = post_assistant(a, math_mid, math_nid, {"mode": "hint", "hint_level": 1})
    check("数学考点第 1 级学习提示成功", h1.status_code == 200, str(h1.status_code))
    a1 = h1.json()["answer"] if h1.status_code == 200 else {}
    hint1 = a1.get("hint", "")
    check("数学提示非空且不泄露答案", bool(hint1) and not any(t in hint1 for t in forbidden), hint1[:80])
    check("数学提示引用物理页码", all(c.get("page_no") in math_pages for c in a1.get("citations", [])))
    check("数学提示与正式解析区分（级别信息）", h1.json()["messages"][-1].get("mode") == "hint" and a1.get("level") == 1)

    h2 = post_assistant(a, math_mid, math_nid, {"mode": "hint", "hint_level": 2})
    check("数学考点第 2 级学习提示成功", h2.status_code == 200, str(h2.status_code))
    hint2 = h2.json()["answer"].get("hint", "") if h2.status_code == 200 else ""
    check("逐级提示更具体且不等于第 1 级", bool(hint2) and hint2 != hint1, hint2[:80])
    check("第 2 级提示也不泄露答案", not any(t in hint2 for t in forbidden))

    math_answers = run_explain_set(
        a,
        math_mid,
        math_nid,
        "数学",
        {
            "correct": "这份材料主要列出常见函数的导数公式和求导法则。",
            "partial": "复合函数求导只需要对外层函数求导。",
            "wrong": "两个函数乘积的导数等于两个函数导数相乘。",
            "noscope": "勾股定理可以用来计算两点之间的距离。",
        },
        math_pages,
    )

    st_after, node_after = node_state(a, math_mid, math_nid)
    mistakes_after = a.get("/api/mistakes").json()["total"]
    check("提示/讲述不改变掌握度状态", node_after["status"] == node_before["status"], f"{node_before['status']}->{node_after['status']}")
    check("提示/讲述不改错题解决状态", mistakes_after == mistakes_before, f"{mistakes_before}->{mistakes_after}")

    # 第二学科：生物真实材料
    with BIO_FILE.open("rb") as fh:
        up = a.post("/api/materials/upload", files={"file": (BIO_FILE.name, fh, "application/pdf")}, data={"mode": "maas"})
    check("生物真实材料上传", up.status_code == 200, str(up.status_code))
    bio_state = up.json()
    bio_mid = bio_state["material"]["id"]
    bio_node = next((n for n in bio_state["nodes"] if not n.get("legacy_point_id")), bio_state["nodes"][0])
    bio_nid = bio_node["id"]
    bio_pages = {p["page_no"] for p in bio_state["pages"]}
    bio_course = next(c for c in a.get("/api/courses").json()["courses"] if c["name"] == "演示·生物")
    a.post(f"/api/materials/{bio_mid}/share", json={"course_id": bio_course["id"], "action": "submit"})

    bh = post_assistant(a, bio_mid, bio_nid, {"mode": "hint", "hint_level": 1})
    check("生物考点学习提示成功", bh.status_code == 200, str(bh.status_code))
    ba = bh.json()["answer"] if bh.status_code == 200 else {}
    bhint = ba.get("hint", "")
    check("生物提示不泄露答案", bool(bhint) and not any(t in bhint for t in forbidden), bhint[:80])
    check("生物提示引用物理页码", all(c.get("page_no") in bio_pages for c in ba.get("citations", [])))

    bio_answers = run_explain_set(
        a,
        bio_mid,
        bio_nid,
        "生物",
        {
            "correct": "蒸腾作用主要通过气孔散失水分。",
            "partial": "蒸腾作用只在夜晚进行。",
            "wrong": "蒸腾作用与气孔无关。",
            "noscope": "蒸腾作用可以直接合成有机物。",
        },
        bio_pages,
    )

    # 模拟考试进行中阻断卷内考点提示
    math_course = next(c for c in a.get("/api/courses").json()["courses"] if c["name"] == "演示·高等数学")
    paper = a.post("/api/simulations", json={"course_id": math_course["id"], "question_count": 1, "duration_minutes": 5, "title": "助手阻断演示卷"}).json()
    if paper.get("status") == "preparing":
        paper = a.post(f"/api/simulations/{paper['id']}/fill", json={"max_new": 1}).json()["paper"]
    check("阻断测试卷准备好", paper.get("status") == "ready" and paper.get("items"), paper.get("status"))
    a.post(f"/api/simulations/{paper['id']}/start")
    item = paper["items"][0]
    blocked = post_assistant(a, item["material_id"], item["node_id"], {"mode": "hint", "hint_level": 1})
    check("模拟考试进行中阻断卷内提示", blocked.status_code == 409, str(blocked.status_code))
    check("阻断提示明确交卷前不开放", "模拟考试进行中" in blocked.text)
    a.post(f"/api/simulations/{paper['id']}/submit")
    resumed = post_assistant(a, item["material_id"], item["node_id"], {"mode": "hint", "hint_level": 1})
    check("交卷后恢复提示入口", resumed.status_code == 200, str(resumed.status_code))

    hist = a.get(f"/api/materials/{math_mid}/nodes/{math_nid}/assistant").json()
    modes = {m.get("mode") for m in hist["messages"]}
    check("历史含提示与讲述模式", modes >= {"hint", "explain"}, str(modes))
    check("历史按账号可见", len(hist["messages"]) >= 10, f"messages={len(hist['messages'])}")

    b = client_with()
    reg_b = b.post("/api/auth/register", json={"username": f"assistant_b_{int(time.time())}", "password": "Passw0rd!B1", "migrate_guest": False})
    check("第二账号注册", reg_b.status_code == 200)
    check("第二账号看不到本人助手历史", b.get(f"/api/materials/{math_mid}/nodes/{math_nid}/assistant").status_code == 404)
    b.close()

    a2 = client_with()
    login = a2.post("/api/auth/login", json={"username": IDS["username"], "password": IDS["password"], "migrate_guest": False})
    check("另一浏览器重新登录本人", login.status_code == 200)
    hist2 = a2.get(f"/api/materials/{math_mid}/nodes/{math_nid}/assistant").json()
    check("重新登录后助手历史恢复", len(hist2["messages"]) == len(hist["messages"]), f"{len(hist['messages'])}->{len(hist2['messages'])}")
    a2.close()

    OUT.write_text(json.dumps({
        "math": {"mid": math_mid, "nid": math_nid, "pages": sorted(math_pages), "hint1": hint1, "hint2": hint2, "explain": math_answers, "history_count": len(hist["messages"])},
        "bio": {"mid": bio_mid, "nid": bio_nid, "pages": sorted(bio_pages), "hint": bhint, "explain": bio_answers},
    }, ensure_ascii=False, indent=2), encoding="utf-8")

    a.close()
    out = {"startedAt": time.strftime("%Y-%m-%dT%H:%M:%S"), "checks": checks, "passed": sum(c["ok"] for c in checks), "failed": sum(not c["ok"] for c in checks)}
    pathlib.Path("docs/screenshots/pg-assistant-hint-explain-results.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"RESULT {out['passed']} passed, {out['failed']} failed")
    if out["failed"]:
        raise SystemExit(1)


def verify():
    data = json.loads(OUT.read_text(encoding="utf-8"))
    token = TOKEN_FILE.read_text(encoding="utf-8").strip()
    a = client_with(token)
    check("重启后 /api/health", a.get("/api/health").status_code == 200)
    hist = a.get(f"/api/materials/{data['math']['mid']}/nodes/{data['math']['nid']}/assistant").json()
    modes = {m.get("mode") for m in hist["messages"]}
    check("重启后助手历史保留", len(hist["messages"]) == data["math"]["history_count"] and modes >= {"hint", "explain"}, str(modes))
    st = a.get(f"/api/materials/{data['math']['mid']}/state").json()
    node = next(n for n in st["nodes"] if n["id"] == data["math"]["nid"])
    check("重启后学习状态与主流程记录一致", node["status"] == data["math"]["status"], f"{data['math']['status']}->{node['status']}")
    bio = a.get(f"/api/materials/{data['bio']['mid']}/state").json()
    bion = next(n for n in bio["nodes"] if n["id"] == data["bio"]["nid"])
    check("重启后生物考点仍未被提示/讲述改变", bion["status"] == data["bio"]["status"], f"{data['bio']['status']}->{bion['status']}")
    a.close()
    out = {"checks": checks, "passed": sum(c["ok"] for c in checks), "failed": sum(not c["ok"] for c in checks)}
    pathlib.Path("docs/screenshots/pg-assistant-hint-explain-restart-results.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"RESULT {out['passed']} passed, {out['failed']} failed")
    if out["failed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    if "--verify" in sys.argv:
        verify()
    else:
        main()