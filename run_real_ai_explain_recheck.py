"""补测：我来讲一遍四类反馈（使用与材料匹配的线性代数考点）。"""
import json
import pathlib
import time

import httpx

BASE = "http://127.0.0.1:18080"
ROOT = pathlib.Path(__file__).resolve().parent
PDF = pathlib.Path(r"C:/Users/jkl/Documents/deepseek-harness/default-workspace/harmony/DshPhone/nengkao-linear-algebra-review.pdf")
OUT = ROOT / "docs" / "screenshots" / "real-ai-explain-recheck.json"
CASES = {
    "正确表述": "向量组(1,0,0),(1,t,0),(1,1,t-1)按列拼成上三角矩阵，行列式为t(t-1)，所以t≠0且t≠1时线性无关，t=0或t=1时线性相关。",
    "等价表达": "把三个列向量排成矩阵，算得行列式是 t 乘 (t-1)；只要参数 t 不等于 0 也不等于 1 就线性无关，若 t 取 0 或 1 就线性相关。",
    "部分遗漏": "这个考点是判断一个含参数 t 的向量组是否线性无关，需要讨论 t 的取值。",
    "明显错误": "这个向量组对任意 t 都线性无关，和 t 取什么值没有关系。",
}


def main():
    c = httpx.Client(base_url=BASE, timeout=420, follow_redirects=True)
    c.post("/api/session")
    with PDF.open("rb") as fh:
        r = c.post("/api/materials/upload", files={"file": (PDF.name, fh, "application/pdf")},
                   data={"mode": "maas", "start_page": "40", "end_page": "44"})
    if r.status_code != 200:
        print("UPLOAD_FAIL", r.status_code, r.text[:200])
        OUT.write_text(json.dumps({"error": r.text[:300], "status": r.status_code}, ensure_ascii=False), encoding="utf-8")
        return
    state = r.json()
    mid = state["material"]["id"]
    node = state["nodes"][0]
    records = []
    for label, text in CASES.items():
        t0 = time.time()
        rr = c.post(f"/api/materials/{mid}/nodes/{node['id']}/assistant",
                    json={"mode": "explain", "question": text})
        item = {"label": label, "input": text, "status": rr.status_code, "ms": int((time.time() - t0) * 1000)}
        if rr.status_code == 200:
            ans = rr.json()["answer"]
            item.update({"supported": ans.get("supported"), "summary": ans.get("summary"),
                         "correct_points": ans.get("correct_points"), "missing_points": ans.get("missing_points"),
                         "correction_points": ans.get("correction_points"), "out_of_scope": ans.get("out_of_scope"),
                         "citation_count": len(ans.get("citations") or [])})
        else:
            item["error"] = rr.text[:300]
        records.append(item)
        print(label, rr.status_code, (item.get("summary") or "")[:80])
    out = {"startedAt": time.strftime("%Y-%m-%dT%H:%M:%S"), "node": {"id": node["id"], "title": node["title"]},
           "records": records}
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    c.close()


if __name__ == "__main__":
    main()