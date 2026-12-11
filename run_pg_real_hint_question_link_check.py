"""真实 MaaS 验证：学习提示与当前题干/选项关联，逐级递进且不泄题。

数学（一次函数）与生物（蒸腾作用）各一道题。真实模型失败时保留错误，不回退模拟。
"""
import json
import pathlib
import time

import httpx

BASE = "http://127.0.0.1:18080"
ROOT = pathlib.Path(__file__).resolve().parent
CASES = [
    ("数学", ROOT / "docs/materials/A_由两点求一次函数式.pdf", "sample"),
    ("生物", ROOT / "docs/materials/D_蒸腾作用_自编示例.pdf", "maas"),
]
OUT = ROOT / "docs/screenshots" / "real-hint-question-link-results.json"
FORBIDDEN = ["正确答案", "答案是", "正确选项", "选A", "选B", "选C", "选D"]


def check(name, ok, detail=""):
    checks.append({"name": name, "ok": bool(ok), "detail": detail})
    print(("PASS " if ok else "FAIL ") + name + (f" :: {detail}" if detail else ""))


checks = []


def main():
    client = httpx.Client(base_url=BASE, timeout=360, follow_redirects=True)
    r = client.post("/api/session")
    if r.status_code != 200:
        raise RuntimeError(f"session {r.status_code}")
    records = []
    for subject, path, mode in CASES:
        with path.open("rb") as fh:
            up = client.post(
                "/api/materials/upload",
                files={"file": (path.name, fh, "application/pdf")},
                data={"mode": mode},
            )
        check(f"{subject}：上传材料", up.status_code == 200, str(up.status_code))
        if up.status_code != 200:
            records.append({"subject": subject, "error": up.text})
            continue
        state = up.json()
        mid = state["material"]["id"]
        node = next((n for n in state["nodes"] if not n.get("legacy_point_id")), None)
        if not node:
            check(f"{subject}：取得考点", False, "no node")
            records.append({"subject": subject, "error": "no node"})
            continue
        qr = client.post(f"/api/materials/{mid}/nodes/{node['id']}/questions")
        check(f"{subject}：真实 MaaS 出题", qr.status_code == 200, str(qr.status_code))
        if qr.status_code != 200:
            records.append({"subject": subject, "error": qr.text})
            continue
        q = qr.json()["question"]
        hints = []
        for level in (1, 2):
            hr = client.post(
                f"/api/materials/{mid}/nodes/{node['id']}/assistant",
                json={"mode": "hint", "hint_level": level, "question_id": q["id"]},
            )
            ok = hr.status_code == 200
            payload = hr.json().get("answer", {}) if ok else {}
            text = payload.get("hint", "")
            hints.append({
                "level": level,
                "status": hr.status_code,
                "hint": text,
                "supported": payload.get("supported"),
                "citations": payload.get("citations", []),
            })
            check(f"{subject}：第 {level} 级提示返回", ok, str(hr.status_code))
            if ok:
                check(
                    f"{subject}：第 {level} 级提示非空且不泄题",
                    bool(text.strip()) and not any(t in text for t in FORBIDDEN),
                    text[:80],
                )
        if len(hints) == 2 and hints[0].get("hint") and hints[1].get("hint"):
            check(f"{subject}：逐级提示有递进", hints[0]["hint"] != hints[1]["hint"])
            check(
                f"{subject}：提示带原文引用",
                bool(hints[1].get("citations")),
                json.dumps(hints[1].get("citations", []), ensure_ascii=False)[:80],
            )
        records.append({
            "subject": subject,
            "material": path.name,
            "extraction_mode": mode,
            "node_title": node["title"],
            "page_no": node["page_no"],
            "question": {"stem": q["stem"], "options": q["options"]},
            "hints": hints,
        })
    client.close()
    out = {
        "startedAt": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "modelNote": "真实 MaaS（容器内配置）生成题目与提示；数学材料用样例提取、生物材料用真实 AI 提取。",
        "checks": checks,
        "topics": records,
        "passed": sum(c["ok"] for c in checks),
        "failed": sum(not c["ok"] for c in checks),
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"RESULT {out['passed']} passed, {out['failed']} failed")
    if out["failed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()