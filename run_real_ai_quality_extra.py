"""补测：高等数学复习册连续讲义多页范围重试，尝试补足第 4 份真实材料。"""
import json
import pathlib
import time

import httpx

BASE = "http://127.0.0.1:18080"
ROOT = pathlib.Path(__file__).resolve().parent
OUT = ROOT / "docs" / "screenshots" / "real-ai-content-quality-extra.json"
PDF = pathlib.Path(r"C:/Users/jkl/Documents/deepseek-harness/default-workspace/harmony/DshPhone/nengkao-calculus-review.pdf")
RANGES = [(30, 31), (100, 101), (100, 102), (200, 201)]
records = []


def main():
    c = httpx.Client(base_url=BASE, timeout=420, follow_redirects=True)
    c.post("/api/session")
    for start, end in RANGES:
        rec = {"range": f"{start}-{end}"}
        t0 = time.time()
        try:
            with PDF.open("rb") as fh:
                r = c.post("/api/materials/upload",
                           files={"file": (PDF.name, fh, "application/pdf")},
                           data={"mode": "maas", "start_page": str(start), "end_page": str(end)})
        except Exception as exc:  # noqa: BLE001
            rec.update({"status": "exception", "error": str(exc)})
            records.append(rec)
            continue
        rec["ms"] = int((time.time() - t0) * 1000)
        rec["status"] = r.status_code
        if r.status_code != 200:
            rec["error"] = r.text[:300]
            records.append(rec)
            continue
        state = r.json()
        mid = state["material"]["id"]
        nodes = state["nodes"]
        rec["material_id"] = mid
        rec["node_count"] = len(nodes)
        rec["nodes"] = [{"id": n["id"], "title": n["title"], "page_no": n["page_no"]} for n in nodes]
        if nodes:
            qs = []
            for _ in range(3):
                qr = c.post(f"/api/materials/{mid}/nodes/{nodes[0]['id']}/questions")
                if qr.status_code == 200:
                    q = qr.json()["question"]
                    qs.append({"id": q["id"], "stem": q["stem"], "options": q["options"],
                               "page_no": q["page_no"], "evidence_quote": q["evidence_quote"]})
            rec["questions_sampled"] = qs
            ar = c.post(f"/api/materials/{mid}/nodes/{nodes[0]['id']}/assistant",
                        json={"mode": "ask", "question": "请用原文概括这个考点的关键结论。"})
            rec["assistant_status"] = ar.status_code
            if ar.status_code == 200:
                ans = ar.json()["answer"]
                rec["assistant"] = {"supported": ans.get("supported"), "answer": (ans.get("answer") or "")[:400],
                                    "citations": ans.get("citations")}
        records.append(rec)
        break

    out = {"startedAt": time.strftime("%Y-%m-%dT%H:%M:%S"), "records": records,
           "note": "仅补测高等数学复习册连续讲义；真实 MaaS 提取与出题。"}
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in records[-1].items() if k in ("range", "status", "node_count", "material_id", "error")}, ensure_ascii=False))
    c.close()


if __name__ == "__main__":
    main()