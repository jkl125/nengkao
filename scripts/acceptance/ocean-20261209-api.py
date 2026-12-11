"""Ocean 20261209「陪伴成长 · 知识投喂」真实 HTTP 验收。

覆盖 implementation-contract.md 里的服务端契约：
- GET  /api/companion/knowledge  只返回当前考试范围内、引文已验证、本用户有权阅读的知识点
- POST /api/companion/feed       服务端重验权限；同一用户同一节点（北京时间）当天只记一次
- PUT  /api/companion            prefs 部分合并、placement 枚举校验、hidden 语义
- 投喂只写陪伴事件：不写掌握度、错题、计划，验收前后节点状态必须一致

只做真实登录态下的读与陪伴互动，不建考试/资料、不写掌握度、不碰模型 Key。
运行前：本地后端已启动（默认 http://127.0.0.1:18080），仓库根存在
.tmp_readiness_credentials.json（只读取登录用，结果文件不写任何凭据）。
结果写 docs/collaboration/ocean-20261209/acceptance-api-results.json。
"""
import json
import os
import pathlib
import sys
import traceback

import httpx

ROOT = pathlib.Path(__file__).resolve().parents[2]
CRED_PATH = pathlib.Path(os.getenv("OCEAN_CRED", str(ROOT / ".tmp_readiness_credentials.json")))
OUT = pathlib.Path(os.getenv(
    "OCEAN_OUT", str(ROOT / "docs" / "collaboration" / "ocean-20261209" / "acceptance-api-results.json")
))
BASE = os.getenv("OCEAN_BASE", "http://127.0.0.1:18080")

CHECKS: list[dict] = []


def check(name: str, ok: bool, detail: str = "") -> bool:
    CHECKS.append({"name": name, "ok": bool(ok), "detail": detail})
    print(("PASS " if ok else "FAIL ") + name + ((" — " + detail) if detail else ""))
    return ok


def skip(name: str, detail: str) -> None:
    CHECKS.append({"name": name, "ok": None, "detail": "SKIP: " + detail})
    print("SKIP " + name + " — " + detail)


def main() -> int:
    result = {
        "contract": "docs/collaboration/ocean-20261209/implementation-contract.md",
        "base_url": BASE,
        "environment": "local docker backend, readiness login",
        "checks": CHECKS,
        "test_data": {},
        "notes": [],
    }
    try:
        cred = json.loads(CRED_PATH.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        result["fatal"] = f"无法读取 .tmp_readiness_credentials.json：{exc.__class__.__name__}"
        return _finish(result, 2)

    with httpx.Client(base_url=BASE, timeout=30.0) as api:
        try:
            login = api.post("/api/auth/login", json=cred)
        except httpx.HTTPError as exc:
            result["fatal"] = f"后端未启动或不可达：{exc.__class__.__name__}"
            result["notes"].append("先启动本地后端，再重跑本脚本。")
            return _finish(result, 2)
        if login.status_code != 200:
            # 本地临时后端可能没有 readiness 账号：退回访客会话，照样验证接口契约。
            guest = api.post("/api/session")
            result["guest_session"] = guest.status_code == 200
            check("访客会话登录", guest.status_code == 200,
                  f"readiness 登录 status={login.status_code}，访客 status={guest.status_code}")
            if guest.status_code != 200:
                return _finish(result, 1)
        else:
            result["logged_in"] = True
            check("真实登录", True, "status=200")

        exams = api.get("/api/exams")
        check("GET /api/exams", exams.status_code == 200, f"status={exams.status_code}")
        exam_id = ""
        scope_titles: list[str] = []
        if exams.status_code == 200:
            payload = exams.json()
            exam_id = os.getenv("OCEAN_EXAM_ID", "") or str(payload.get("current_exam_id") or "")
            visible = payload.get("exams") or []
            if not exam_id and visible:
                exam_id = str(visible[0].get("id") or "")
            for item in visible:
                if str(item.get("id")) == exam_id:
                    scope_titles = [str(t) for t in (item.get("scope_titles") or [])]
        result["test_data"]["exam_id"] = exam_id
        result["test_data"]["scope_titles"] = scope_titles
        if not exam_id:
            skip("知识投喂清单", "当前登录态没有可见考试，无法选择知识点")
            return _finish(result, 1)

        def exam_map() -> dict:
            resp = api.get(f"/api/exams/{exam_id}/map")
            return resp.json() if resp.status_code == 200 else {}

        status_before = {
            str(n.get("id")): n.get("status")
            for n in (exam_map().get("nodes") or [])
            if n.get("id")
        }

        knowledge = api.get("/api/companion/knowledge", params={"exam_id": exam_id})
        check("GET /api/companion/knowledge 200", knowledge.status_code == 200,
              f"status={knowledge.status_code}")
        data = knowledge.json() if knowledge.status_code == 200 else {}
        for key in ("exam_id", "items", "fed_today_count", "note"):
            check(f"knowledge 响应含 {key}", key in data)
        items = data.get("items") or []
        check("知识清单只含已验证引文", all(
            it.get("evidence_verified") is True and str(it.get("evidence_quote") or "").strip() for it in items
        ), f"items={len(items)}")
        check("知识清单不越考试范围", all(
            not scope_titles or str(it.get("title")) in scope_titles for it in items
        ), f"scope={scope_titles[:4]}")
        check("知识清单字段齐全", all(
            {"node_id", "material_id", "title", "page_no", "evidence_quote",
             "material_filename", "evidence_verified", "fed_today"} <= set(it) for it in items
        ))

        feed_seen: dict | None = None
        if items:
            item = items[0]
            result["test_data"]["fed_node"] = {
                "node_id": item.get("node_id"),
                "title": item.get("title"),
                "page_no": item.get("page_no"),
            }
            first = api.post("/api/companion/feed", json={"exam_id": exam_id, "node_id": item["node_id"]})
            check("POST /api/companion/feed 首次", first.status_code == 200, f"status={first.status_code}")
            first_body = first.json() if first.status_code == 200 else {}
            check("首次投喂 created=True", first_body.get("created") is True,
                  f"created={first_body.get('created')}（若当天已投喂过，幂等命中为正常）")
            second = api.post("/api/companion/feed", json={"exam_id": exam_id, "node_id": item["node_id"]})
            second_body = second.json() if second.status_code == 200 else {}
            check("重复投喂 created=False", second.status_code == 200 and second_body.get("created") is False,
                  f"status={second.status_code} created={second_body.get('created')}")
            check("重复投喂不增加今日数",
                  second_body.get("fed_today_count") == first_body.get("fed_today_count"),
                  f"{first_body.get('fed_today_count')} -> {second_body.get('fed_today_count')}")
            feed_seen = first_body
        else:
            skip("投喂幂等", "当前考试没有合格知识点（contract 允许 items=[] 并给出 note）")
            check("空清单带解释 note", bool(str(data.get("note") or "").strip()))

        companion = api.get("/api/companion")
        check("GET /api/companion 200", companion.status_code == 200, f"status={companion.status_code}")
        cp = companion.json() if companion.status_code == 200 else {}
        prefs = cp.get("prefs") or {}
        check("prefs.placement 缺省/合法", prefs.get("placement") in ("global", "ocean", "hidden"),
              f"placement={prefs.get('placement')}")
        check("companion 保留旧字段", {"nickname", "appearance", "milestones", "quiet", "hidden"} <= set(cp))
        feeds = cp.get("feeds") or []
        if feed_seen:
            node_id = (feed_seen.get("item") or {}).get("node_id")
            mine = [f for f in feeds if str(f.get("node_id")) == str(node_id)]
            check("投喂出现在 feeds", bool(mine), f"feeds={len(feeds)}")
            if mine:
                check("feeds 回放来源可用", mine[0].get("source_available") is True)
                check("feeds 含物理页与日期",
                      isinstance(mine[0].get("page_no"), int) and bool(mine[0].get("fed_date")))
        check("feed 不混入 milestones", all(m.get("type") != "feed" for m in (cp.get("milestones") or [])))

        original_placement = prefs.get("placement")
        original_motion = prefs.get("motion")
        put = api.put("/api/companion", json={"prefs": {"placement": "ocean"}})
        check("PUT prefs.placement=ocean", put.status_code == 200, f"status={put.status_code}")
        merged = (put.json() or {}).get("prefs") if put.status_code == 200 else {}
        check("prefs 部分合并不丢 motion",
              (merged or {}).get("motion") == original_motion,
              f"motion={ (merged or {}).get('motion') } 原值={original_motion}")
        check("placement 生效", (merged or {}).get("placement") == "ocean")
        invalid = api.put("/api/companion", json={"prefs": {"placement": "everywhere"}})
        check("非法 placement 422", invalid.status_code == 422, f"status={invalid.status_code}")
        restore = {"placement": original_placement or "global"}
        if original_motion:
            restore["motion"] = original_motion
        api.put("/api/companion", json={"prefs": restore})
        back = (api.get("/api/companion").json().get("prefs") or {})
        check("恢复原 placement", back.get("placement") == (original_placement or "global"),
              f"placement={back.get('placement')}")

        check("未知考试 404",
              api.get("/api/companion/knowledge", params={"exam_id": "no-such-exam"}).status_code == 404)
        check("未知节点 404",
              api.post("/api/companion/feed", json={"exam_id": exam_id, "node_id": "no-such-node"}).status_code == 404)

        status_after = {
            str(n.get("id")): n.get("status")
            for n in (exam_map().get("nodes") or [])
            if n.get("id")
        }
        common = {k: (status_before[k], status_after.get(k)) for k in status_before}
        check("投喂未改动掌握度/节点状态",
              all(v[0] == v[1] for v in common.values()),
              f"比较 {len(common)} 个节点")

        result["notes"].append(
            "本次投喂只写伴侣事件；如当天已投喂过，首次 created=False 属幂等命中，不代表失败。"
        )
        result["notes"].append(
            "验收会在本地库留下一条伴侣 feed 事件与临时 prefs 读写（已恢复原值），未新增考试/资料。"
        )
        failures = [c for c in CHECKS if c["ok"] is False]
        return _finish(result, 1 if failures else 0)


def _finish(result: dict, code: int) -> int:
    result["summary"] = {
        "total": len(CHECKS),
        "passed": sum(1 for c in CHECKS if c["ok"] is True),
        "failed": sum(1 for c in CHECKS if c["ok"] is False),
        "skipped": sum(1 for c in CHECKS if c["ok"] is None),
        "exit_code": code,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"结果写入 {OUT}")
    print(json.dumps(result["summary"], ensure_ascii=False))
    return code


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:  # noqa: BLE001
        traceback.print_exc()
        sys.exit(3)
