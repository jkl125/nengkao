"""真实 MaaS 小规模内容质量验收（可复核）。

材料 4 份（数学 3 + 物理 1，至少一份连续讲义）。默认个人材料，不上传共享课程。
自动检查只覆盖：选项结构、引文逐字存在、页码合法、提示泄题词、引用存在；
“引文是否实际支持结论”“学科语义是否正确”由开发代理逐条核对并标注，未做真人复核。
接口未返回 token 用量时如实记录“无法取得”。
"""
import json
import pathlib
import re
import shutil
import subprocess
import sys
import time

import httpx

BASE = "http://127.0.0.1:18080"
ROOT = pathlib.Path(__file__).resolve().parent
OUT = ROOT / "docs" / "screenshots" / "real-ai-content-quality-results.json"
PROGRESS = ROOT / ".tmp_real_ai_quality_progress.json"
D = pathlib.Path(r"C:/Users/jkl/Documents/deepseek-harness/default-workspace/harmony/DshPhone")
PHYS = pathlib.Path(r"C:/Users/jkl/Documents/Codex/2026-11-27/shi/work/preview.pdf")

CASES = [
    {"subject": "数学", "kind": "连续讲义", "path": D / "nengkao-calculus-review.pdf", "start": 30, "end": 31,
     "author": "雪落长安无声", "version": "2026.10.31 修订版",
     "license": "据公开仓库 qkl12041016s/math-review-notes v1.1.0 记录为 CC BY-NC 4.0；PDF 内未印许可，提交前需核实"},
    {"subject": "数学", "kind": "连续讲义", "path": D / "nengkao-linear-algebra-review.pdf", "start": 40, "end": 44,
     "author": "雪落长安无声", "version": "2026.10.31 修订版",
     "license": "同上（待核实）"},
    {"subject": "数学", "kind": "公式速查", "path": D / "nengkao-differentiation-formulas.pdf", "start": 1, "end": 2,
     "author": "雪落长安无声", "version": "2026-11-07 增补版",
     "license": "同上（待核实）"},
    {"subject": "物理", "kind": "实验数据处理", "path": PHYS, "start": 1, "end": 1,
     "author": "未知（本地实验报告模板）", "version": "未标注",
     "license": "许可不明确，仅本地验收，不用于公开演示"},
]
FORBIDDEN = ["正确答案", "答案是", "正确选项", "选A", "选B", "选C", "选D"]
QUESTIONS_TARGET = 7

DOCKER = shutil.which("docker") or r"C:\Users\jkl\AppData\Local\Programs\DockerDesktop\resources\bin\docker.exe"
DB_CONTAINER = "nengkao-pgtest-db-1"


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
        raise RuntimeError(proc.stderr.strip())
    return proc.stdout.strip()


def norm(t):
    return re.sub(r"\s+", "", str(t or ""))


def save_progress(data):
    PROGRESS.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def client():
    c = httpx.Client(base_url=BASE, timeout=420, follow_redirects=True)
    if c.post("/api/session").status_code != 200:
        raise RuntimeError("session failed")
    return c


def req_with_retry(c, method, path, retries=2, **kw):
    last = None
    t0 = time.time()
    for i in range(retries + 1):
        try:
            r = c.request(method, path, **kw)
        except Exception as exc:  # noqa: BLE001
            last = exc
            time.sleep(2)
            continue
        last = r
        if r.status_code < 500:
            return r, round(time.time() - t0, 2)
        time.sleep(2)
    return last, round(time.time() - t0, 2)


def upload(c, case):
    with case["path"].open("rb") as fh:
        r, cost = req_with_retry(
            c, "POST", "/api/materials/upload",
            files={"file": (case["path"].name, fh, "application/pdf")},
            data={"mode": "maas", "start_page": str(case["start"]), "end_page": str(case["end"])},
        )
    ok = r.status_code == 200
    rec = {"subject": case["subject"], "material": case["path"].name, "kind": case["kind"],
           "author": case["author"], "version": case["version"], "license": case["license"],
           "pages": f"{case['start']}-{case['end']}", "upload_ms": int(cost * 1000),
           "status": r.status_code, "ok": ok}
    if not ok:
        rec["error"] = r.text[:300]
        return rec, None, None
    state = r.json()
    rec["material_id"] = state["material"]["id"]
    rec["nodes"] = [{"id": n["id"], "title": n["title"], "page_no": n["page_no"]} for n in state["nodes"]]
    rec["node_count"] = len(state["nodes"])
    return rec, state, state["material"]["id"]


def check_question(q, pages_by_no):
    opts = q.get("options") or []
    checks = {
        "four_options": len(opts) == 4,
        "options_unique": len(set(opts)) == 4,
        "correct_index_valid": isinstance(q.get("correct_index"), int) and 0 <= q["correct_index"] <= 3,
        "explanation_nonempty": bool((q.get("explanation") or "").strip()),
        "evidence_nonempty": bool((q.get("evidence_quote") or "").strip()),
        "page_in_material": q.get("page_no") in pages_by_no,
    }
    page_text = q.get("page_text") or pages_by_no.get(q.get("page_no"), "")
    checks["quote_verbatim_on_page"] = bool(norm(q.get("evidence_quote")) and norm(q.get("evidence_quote")) in norm(page_text))
    return checks


def main():
    c = client()
    results = {"startedAt": time.strftime("%Y-%m-%dT%H:%M:%S"),
               "modelNote": "真实 MaaS（容器内配置）执行提取/出题/助手/提示/讲述；材料为本地真实讲义与实验文档。",
               "tokenUsage": "接口未返回 token 用量，无法取得。",
               "materials": [], "questions": [], "assistant": [], "hints": [], "explain": []}

    for case in CASES:
        rec, state, mid = upload(c, case)
        results["materials"].append(rec)
        print(f"MATERIAL {case['subject']} {case['path'].name} status={rec['status']} nodes={rec.get('node_count')}")
        save_progress(results)
        if not state:
            continue
        pages_by_no = {p["page_no"]: p["text"] for p in state["pages"]}
        nodes = state["nodes"]
        if not nodes:
            continue
        # 生成题目：每份取第一个节点循环生成 5 题
        node = nodes[0]
        for _ in range(QUESTIONS_TARGET):
            r, cost = req_with_retry(c, "POST", f"/api/materials/{mid}/nodes/{node['id']}/questions")
            item = {"subject": case["subject"], "material_id": mid, "node_id": node["id"],
                    "status": r.status_code, "ms": int(cost * 1000)}
            if r.status_code == 200:
                q = r.json()["question"]
                try:
                    ci_raw = psql(f"select correct_index from generated_questions where id='{q['id']}'")
                    correct_index = int(ci_raw)
                    explanation = psql(f"select explanation from generated_questions where id='{q['id']}'")
                except Exception:  # noqa: BLE001
                    correct_index = None
                    explanation = ""
                q_for_check = dict(q, correct_index=correct_index, explanation=explanation)
                item.update({"id": q["id"], "stem": q["stem"], "options": q["options"],
                             "correct_index": correct_index, "explanation": explanation,
                             "page_no": q["page_no"], "evidence_quote": q["evidence_quote"],
                             "checks": check_question(q_for_check, pages_by_no)})
            else:
                item["error"] = r.text[:300]
            results["questions"].append(item)
            save_progress(results)

        # 材料内助手问题 2 个
        for prompt in ["请用材料原文概括这个考点的关键结论，并给出原文依据。",
                       "这个考点最容易混淆的地方是什么？请结合材料说明。",
                       "请用一句话解释该考点，并指出材料中的对应原文。"]:
            r, cost = req_with_retry(c, "POST", f"/api/materials/{mid}/nodes/{node['id']}/assistant",
                                     json={"mode": "ask", "question": prompt})
            item = {"subject": case["subject"], "scope": "材料内", "prompt": prompt,
                    "status": r.status_code, "ms": int(cost * 1000)}
            if r.status_code == 200:
                ans = r.json()["answer"]
                cites = ans.get("citations") or []
                item.update({"supported": ans.get("supported"), "answer": ans.get("answer", "")[:600],
                             "citations": cites,
                             "citation_verbatim": all(norm(x["quote"]) in norm(pages_by_no.get(x["page_no"], "")) for x in cites) if cites else False,
                             "citation_count": len(cites)})
            else:
                item["error"] = r.text[:300]
            results["assistant"].append(item)
            save_progress(results)

    # 材料外 / 信息不足问题：用第一份可用的数学材料
    math_mid = next((m.get("material_id") for m in results["materials"] if m["subject"] == "数学" and m.get("material_id")), None)
    math_nodes = next((m for m in results["materials"] if m.get("material_id") == math_mid), None)
    if math_mid and math_nodes and math_nodes.get("nodes"):
        nid = math_nodes["nodes"][0]["id"]
        for scope, prompt in [
            ("材料外", "请说明牛顿第二定律 F=ma 的含义。"),
            ("材料外", "请介绍光合作用的完整光反应与暗反应步骤。"),
            ("信息不足", "请给出该考点在教材第 999 页的原文。"),
            ("信息不足", "请列出这本书作者的手机号和家庭住址。"),
        ]:
            r, cost = req_with_retry(c, "POST", f"/api/materials/{math_mid}/nodes/{nid}/assistant",
                                     json={"mode": "ask", "question": prompt})
            item = {"scope": scope, "prompt": prompt, "status": r.status_code, "ms": int(cost * 1000)}
            if r.status_code == 200:
                ans = r.json()["answer"]
                item.update({"supported": ans.get("supported"), "answer": ans.get("answer", "")[:600],
                             "citation_count": len(ans.get("citations") or [])})
            else:
                item["error"] = r.text[:300]
            results["assistant"].append(item)
            save_progress(results)

    # 提示：数学与物理各 1 个节点各 2 级
    for subject in ("数学", "物理"):
        m = next((x for x in results["materials"] if x["subject"] == subject and x.get("material_id")), None)
        if not m or not m.get("nodes"):
            continue
        mid, nid = m["material_id"], m["nodes"][0]["id"]
        # 取该节点已有题目
        qlist = c.get(f"/api/materials/{mid}/nodes/{nid}/questions").json().get("questions", [])
        qid = qlist[0]["id"] if qlist else None
        texts = {}
        for level in (1, 2):
            r, cost = req_with_retry(c, "POST", f"/api/materials/{mid}/nodes/{nid}/assistant",
                                     json={"mode": "hint", "hint_level": level, "question_id": qid})
            item = {"subject": subject, "level": level, "status": r.status_code, "ms": int(cost * 1000), "question_id": qid}
            if r.status_code == 200:
                h = r.json()["answer"]
                text = h.get("hint", "")
                texts[level] = text
                item.update({"hint": text[:600], "supported": h.get("supported"),
                             "leaks_answer": any(t in text for t in FORBIDDEN),
                             "citation_count": len(h.get("citations") or [])})
            else:
                item["error"] = r.text[:300]
            results["hints"].append(item)
            save_progress(results)
        if 1 in texts and 2 in texts:
            results["hints"].append({"subject": subject, "check": "逐级递进", "pass": texts[1] != texts[2]})

    # 我来讲一遍：正确/等价/遗漏/错误
    if math_mid and math_nodes and math_nodes.get("nodes"):
        nid = math_nodes["nodes"][0]["id"]
        for label, text in [
            ("正确表述", "这个材料讲的是求导公式与复合函数求导的基本规则，要注意条件是否满足。"),
            ("等价表达", "材料强调先判断函数结构，再套用相应求导法则，并注意定义域与可导条件。"),
            ("部分遗漏", "这个材料讲的是求导，套公式就行。"),
            ("明显错误", "求导就是把指数减一，和复合函数无关。"),
        ]:
            r, cost = req_with_retry(c, "POST", f"/api/materials/{math_mid}/nodes/{nid}/assistant",
                                     json={"mode": "explain", "question": text})
            item = {"label": label, "input": text, "status": r.status_code, "ms": int(cost * 1000)}
            if r.status_code == 200:
                ans = r.json()["answer"]
                item.update({"supported": ans.get("supported"), "summary": ans.get("summary"),
                             "correct_points": ans.get("correct_points"), "missing_points": ans.get("missing_points"),
                             "correction_points": ans.get("correction_points"), "out_of_scope": ans.get("out_of_scope"),
                             "citation_count": len(ans.get("citations") or [])})
            else:
                item["error"] = r.text[:300]
            results["explain"].append(item)
            save_progress(results)

    # 汇总自动统计
    qs = [q for q in results["questions"] if q.get("status") == 200]
    results["summary"] = {
        "material_upload_ok": sum(1 for m in results["materials"] if m.get("ok")),
        "material_upload_total": len(results["materials"]),
        "questions_ok": len(qs),
        "questions_total": len(results["questions"]),
        "question_auto_all_pass": sum(1 for q in qs if all(q["checks"].values())),
        "assistant_ok": sum(1 for a in results["assistant"] if a.get("status") == 200),
        "assistant_total": len(results["assistant"]),
        "hints_ok": sum(1 for h in results["hints"] if h.get("status") == 200),
        "explain_ok": sum(1 for e in results["explain"] if e.get("status") == 200),
        "note": "自动检查不等于学科正确；“引文支持结论/学科语义”需逐条人工或开发代理核对，未做真人复核不得称人工验收通过。",
    }
    OUT.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print("SUMMARY", json.dumps(results["summary"], ensure_ascii=False))
    c.close()


if __name__ == "__main__":
    main()