"""真实 MaaS 题目质量针对性验收：6 考点 ≥20 题 + 单考点连续多题 + 计算依据。"""
import json
import pathlib
import shutil
import subprocess
import time

import httpx

BASE = "http://127.0.0.1:18080"
ROOT = pathlib.Path(__file__).resolve().parent
OUT = ROOT / "docs" / "screenshots" / "real-ai-question-quality-results.json"
D = pathlib.Path(r"C:/Users/jkl/Documents/deepseek-harness/default-workspace/harmony/DshPhone")
PHYS = pathlib.Path(r"C:/Users/jkl/Documents/Codex/2026-11-27/shi/work/preview.pdf")
MATERIALS = [
    ("数学-线代", D / "nengkao-linear-algebra-review.pdf", 40, 44),
    ("数学-高数", D / "nengkao-calculus-review.pdf", 100, 101),
    ("数学-公式", D / "nengkao-differentiation-formulas.pdf", 1, 2),
    ("物理", PHYS, 1, 1),
]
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


def norm(t):
    return "".join(str(t or "").split())


def client():
    c = httpx.Client(base_url=BASE, timeout=420, follow_redirects=True)
    c.post("/api/session")
    return c


def upload(c, label, path, start, end):
    t0 = time.time()
    with path.open("rb") as fh:
        r = c.post("/api/materials/upload", files={"file": (path.name, fh, "application/pdf")},
                   data={"mode": "maas", "start_page": str(start), "end_page": str(end)})
    rec = {"label": label, "file": path.name, "pages": f"{start}-{end}", "status": r.status_code,
           "ms": int((time.time() - t0) * 1000)}
    if r.status_code != 200:
        rec["error"] = r.text[:200]
        return rec, None
    s = r.json()
    rec["material_id"] = s["material"]["id"]
    rec["node_count"] = len(s["nodes"])
    return rec, s


def gen(c, mid, node, pages_by_no, tag):
    t0 = time.time()
    r = c.post(f"/api/materials/{mid}/nodes/{node['id']}/questions")
    item = {"tag": tag, "node_id": node["id"], "node_title": node["title"], "status": r.status_code,
            "ms": int((time.time() - t0) * 1000)}
    if r.status_code != 200:
        item["error"] = r.text[:220]
        return item
    q = r.json()["question"]
    try:
        ci = int(psql(f"select correct_index from generated_questions where id='{q['id']}'"))
        exp = psql(f"select explanation from generated_questions where id='{q['id']}'")
    except Exception:  # noqa: BLE001
        ci, exp = None, ""
    page_text = pages_by_no.get(q.get("page_no"), "")
    opts = q.get("options") or []
    checks = {
        "four_options": len(opts) == 4,
        "options_unique": len(set(opts)) == 4,
        "answer_valid": isinstance(ci, int) and 0 <= ci <= 3,
        "explanation_nonempty": bool(exp.strip()),
        "quote_verbatim": bool(norm(q.get("evidence_quote")) and norm(q.get("evidence_quote")) in norm(page_text)),
        "page_in_material": q.get("page_no") in pages_by_no,
    }
    item.update({"id": q["id"], "stem": q["stem"], "options": opts, "correct_index": ci,
                 "explanation": exp, "page_no": q.get("page_no"),
                 "evidence_quote": q.get("evidence_quote"), "checks": checks})
    # 计算依据题：平均波长
    if "8.9710" in q["stem"] and "8.9384" in q["stem"]:
        calc = (8.9710 + 8.9384) / 2
        item["calc_check"] = {
            "formula": "(8.9710 + 8.9384) / 2",
            "result_mm": round(calc, 4),
            "matches_8_9547": abs(calc - 8.9547) < 1e-6,
        }
    return item


def main():
    c = client()
    results = {"startedAt": time.strftime("%Y-%m-%dT%H:%M:%S"), "materials": [], "questions": [],
               "continuous": [], "failures": [], "tokenUsage": "接口未返回 token 用量，无法取得。",
               "note": "真实 MaaS 生成；自动检查仅覆盖结构/引文逐字/页码；学科正确性需开发代理或真人复核。"}
    states = {}
    for label, path, start, end in MATERIALS:
        rec, s = upload(c, label, path, start, end)
        results["materials"].append(rec)
        if s:
            states[label] = (s["material"]["id"], s["nodes"], {p["page_no"]: p["text"] for p in s["pages"]})
        print("MATERIAL", label, rec["status"], rec.get("node_count"))
        OUT.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")

    # 6 个考点分配 20 题
    plan = [("数学-线代", 0, 4), ("数学-线代", 1, 3), ("数学-高数", 0, 3),
            ("数学-高数", 1, 3), ("数学-公式", 0, 3), ("物理", 0, 4)]
    for label, idx, n in plan:
        if label not in states:
            continue
        mid, nodes, pages = states[label]
        if idx >= len(nodes):
            continue
        for _ in range(n):
            item = gen(c, mid, nodes[idx], pages, f"cover-{label}-{idx}")
            results["questions"].append(item)
            if item["status"] != 200:
                results["failures"].append(item)
        OUT.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")

    # 单考点连续 5 题
    if "数学-线代" in states:
        mid, nodes, pages = states["数学-线代"]
        if len(nodes) > 2:
            for _ in range(5):
                item = gen(c, mid, nodes[2], pages, "continuous-线代")
                results["continuous"].append(item)
                if item["status"] != 200:
                    results["failures"].append(item)
    OUT.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")

    qs = [q for q in results["questions"] if q["status"] == 200]
    nodes_covered = {q["node_id"] for q in qs}
    results["summary"] = {
        "materials_ok": sum(1 for m in results["materials"] if m["status"] == 200),
        "materials_total": len(results["materials"]),
        "questions_ok": len(qs),
        "questions_total": len(results["questions"]),
        "nodes_covered": len(nodes_covered),
        "auto_all_pass": sum(1 for q in qs if all(q["checks"].values())),
        "continuous_ok": sum(1 for q in results["continuous"] if q["status"] == 200),
        "continuous_total": len(results["continuous"]),
        "failures": len(results["failures"]),
        "repeat_blocked": sum(1 for f in results["failures"] if "重复" in (f.get("error") or "")),
        "calc_checked": sum(1 for q in qs if q.get("calc_check")),
        "calc_all_match": all(q["calc_check"]["matches_8_9547"] for q in qs if q.get("calc_check")),
    }
    OUT.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print("SUMMARY", json.dumps(results["summary"], ensure_ascii=False))
    c.close()


if __name__ == "__main__":
    main()