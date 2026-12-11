import json
import pathlib
import time

import httpx

BASE = "http://127.0.0.1:18080"
ids = json.loads(pathlib.Path(".tmp_pg_assistant.json").read_text(encoding="utf-8"))
token = pathlib.Path(".tmp_pg_newuser_token.txt").read_text(encoding="utf-8").strip()
OUT = pathlib.Path(".tmp_explain_semantic_check.json")
checks = []


def check(name, ok, detail=""):
    checks.append({"name": name, "ok": bool(ok), "detail": detail})
    print(("PASS " if ok else "FAIL ") + name + (f" :: {detail}" if detail else ""))


def explain(c, text, retries=2):
    last = None
    for _ in range(retries + 1):
        r = c.post(f"/api/materials/{ids['math']['mid']}/nodes/{ids['math']['nid']}/assistant", json={"mode": "explain", "question": text})
        last = r
        if r.status_code < 500:
            return r
        time.sleep(2)
    return last


c = httpx.Client(base_url=BASE, cookies={"nengkao_sid": token}, timeout=360)
st0 = c.get(f"/api/materials/{ids['math']['mid']}/state").json()
n0 = next(n for n in st0["nodes"] if n["id"] == ids["math"]["nid"])
m0 = c.get("/api/mistakes").json()["total"]

cases = {
    "correct_explicit": "乘积求导法则：两个函数 u(x)、v(x) 的乘积的导数，等于 u 的导数乘 v 加上 u 乘 v 的导数，即 (uv)′ = u′v + uv′。",
    "correct_equivalent": "两个因子相乘求导时，先把第一个因子求导、第二个保持原样；再把第一个保持原样、第二个求导；最后把这两项相加。",
    "partial_omission": "两个因子相乘求导时，只要先把第一个因子求导、第二个保持原样就可以了。",
    "wrong_factual": "两个因子相乘的导数，就是两个因子各自导数的乘积。",
    "out_of_scope": "勾股定理说明直角三角形两条直角边的平方和等于斜边的平方。",
}
answers = {}
for key, text in cases.items():
    r = explain(c, text)
    check(f"{key} 请求成功", r.status_code == 200, str(r.status_code))
    if r.status_code != 200:
        answers[key] = {"error": r.text[:300]}
        continue
    ans = r.json()["answer"]
    answers[key] = ans
    print(f"\n--- {key} ---\n{text}\nSUMMARY: {ans.get('summary')}")
    for k in ("correct_points", "missing_points", "correction_points", "out_of_scope"):
        print(k, "=>", (ans.get(k) or [])[:2])
    print("citations", [(x.get("page_no"), (x.get("quote") or "")[:24]) for x in (ans.get("citations") or [])][:2])

ce = answers.get("correct_explicit", {})
check("明确完整正确讲述被认可", ce.get("supported") is True and bool(ce.get("correct_points")) and "没有真正讲出" not in (ce.get("summary") or ""), ce.get("summary", "")[:100])
eq = answers.get("correct_equivalent", {})
eq_text = " ".join([eq.get("summary", "")] + (eq.get("correct_points") or []) + (eq.get("missing_points") or []) + (eq.get("correction_points") or []))
check("等价表达区分于事实错误", eq.get("supported") is True and ("错误" not in (eq.get("summary") or "") or bool(eq.get("correct_points"))) and "导数相乘" not in eq_text, eq.get("summary", "")[:100])
pa = answers.get("partial_omission", {})
check("部分遗漏被指出", bool(pa.get("missing_points")) or bool(pa.get("correction_points")), (pa.get("summary") or "")[:100])
wr = answers.get("wrong_factual", {})
check("事实错误被纠正", bool(wr.get("correction_points")) or "错误" in (wr.get("summary") or ""), (wr.get("summary") or "")[:100])
ns = answers.get("out_of_scope", {})
check("材料范围外明确", bool(ns.get("out_of_scope")) or ns.get("supported") is False, (ns.get("summary") or "")[:100])

st1 = c.get(f"/api/materials/{ids['math']['mid']}/state").json()
n1 = next(n for n in st1["nodes"] if n["id"] == ids["math"]["nid"])
m1 = c.get("/api/mistakes").json()["total"]
check("小样本复核不改变掌握度", n1["status"] == n0["status"], f"{n0['status']}->{n1['status']}")
check("小样本复核不改变错题状态", m1 == m0, f"{m0}->{m1}")

OUT.write_text(json.dumps({"cases": cases, "answers": answers}, ensure_ascii=False, indent=2), encoding="utf-8")
c.close()
out = {"checks": checks, "passed": sum(x["ok"] for x in checks), "failed": sum(not x["ok"] for x in checks)}
pathlib.Path("docs/screenshots/pg-explain-semantic-results.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
print(f"RESULT {out['passed']} passed, {out['failed']} failed")
if out["failed"]:
    raise SystemExit(1)