"""材料文本提取、候选考点/关系生成、引文校验、按考试范围的复习计划。"""

import datetime
import io

import re

from pypdf import PdfReader

# 明确标注：本机无 MaaS 配置时使用「测试样例联调」——基于文本内容的规则/样例提取（非真实 AI）。
SAMPLE_RULES = [
    {
        "key": "expr_concept",
        "keywords": ["叫做一次函数", "y=kx+b"],
        "title": "一次函数表达式 y=kx+b",
        "goal": "理解一次函数 y=kx+b（k≠0）的结构，知道 k 是斜率、b 是截距",
        "legacy": None,
    },
    {
        "key": "slope_k",
        "keywords": ["由两点求斜率", "k=(y2-y1)", "斜率 k"],
        "title": "由两点求斜率 k",
        "goal": "能由两点坐标计算斜率 k=(y2-y1)/(x2-x1)",
        "legacy": "slope",
    },
    {
        "key": "intercept_b",
        "keywords": ["截距 b", "b=y-kx"],
        "title": "代入求截距 b",
        "goal": "已知斜率 k 与一点，代入求截距 b=y-kx",
        "legacy": "intercept",
    },
    {
        "key": "two_point_form",
        "keywords": ["由两点求解析式", "写出 y=kx+b"],
        "title": "由两点求一次函数式",
        "goal": "先求斜率 k，再求截距 b，写出完整解析式 y=kx+b",
        "legacy": "two-point-form",
    },
    {
        "key": "image_line",
        "keywords": ["图像是一条直线", "读图", "找到直线"],
        "title": "读图识别一次函数图像",
        "goal": "能从图像识别一次函数（直线），并找到直线与坐标轴的交点",
        "legacy": None,
    },
    {
        "key": "increase",
        "keywords": ["k>0", "y 随 x 的增大而增大"],
        "title": "由 k 的符号判断增减性",
        "goal": "根据 k 的正负判断 y 随 x 的增大而增大/减小",
        "legacy": None,
    },
    {
        "key": "graph_trend",
        "keywords": ["图像走势", "增减性", "从左到右上升", "从左到右下降"],
        "title": "由图像走势判断增减性",
        "goal": "根据图像自左向右的升降走势判断函数的增减性",
        "legacy": None,
    },
]

EDGE_RULES = [
    ("expr_concept", "slope_k"),
    ("slope_k", "intercept_b"),
    ("slope_k", "two_point_form"),
    ("intercept_b", "two_point_form"),
    ("expr_concept", "image_line"),
    ("expr_concept", "increase"),
    ("increase", "graph_trend"),
    ("image_line", "graph_trend"),
]


def extract_pdf_pages(
    data: bytes, start_page: int = 1, end_page: int | None = None
) -> tuple[list[str], int, int, int]:
    """提取指定页码范围；返回 (texts, total_pages, start_page, end_page)，页码保持原 PDF 编号。

    优先使用 PyMuPDF（对 CJK/数学字体更完整），不可用时回退 pypdf。
    """
    try:
        import pymupdf

        doc = pymupdf.open(stream=data, filetype="pdf")
        try:
            total = doc.page_count
            if total <= 0:
                return [], 0, 1, 1
            start = int(start_page or 1)
            end = total if end_page is None else int(end_page)
            if start < 1 or end > total or start > end:
                raise ValueError(f"页码范围应在 1–{total} 之间，且起始页不大于结束页。")
            texts = [doc[i].get_text("text") or "" for i in range(start - 1, end)]
            return texts, total, start, end
        finally:
            doc.close()
    except ImportError:
        pass
    except ValueError:
        raise
    except Exception:
        pass

    reader = PdfReader(io.BytesIO(data))
    total = len(reader.pages)
    if total <= 0:
        return [], 0, 1, 1
    start = int(start_page or 1)
    end = total if end_page is None else int(end_page)
    if start < 1 or end > total or start > end:
        raise ValueError(f"页码范围应在 1–{total} 之间，且起始页不大于结束页。")
    texts = [(reader.pages[i].extract_text() or "") for i in range(start - 1, end)]
    return texts, total, start, end


def extraction_mode() -> tuple[str, bool]:
    """返回 (方法, 是否真实 AI)。只有地址、密钥、模型标识三项齐全才进入真实 AI 模式。"""
    from .config import maas_configured

    if maas_configured():
        return "maas", True
    return "sample", False


def _sentences(text: str) -> list[str]:
    parts = re.split(r"[。\n]", text)
    return [p.strip() for p in parts if p.strip()]


def _find_quote(text: str, keywords: list[str]) -> str | None:
    for s in _sentences(text):
        if any(k in s for k in keywords):
            return s
    return None


def _norm(s: str) -> str:
    return re.sub(r"\s+", "", s)


def extract_candidates(pages: list[str], page_numbers: list[int] | None = None) -> tuple[list[dict], list[dict]]:
    numbers = page_numbers or list(range(1, len(pages) + 1))
    found: dict[str, dict] = {}
    for text, page_no in zip(pages, numbers):
        for rule in SAMPLE_RULES:
            if rule["key"] in found:
                continue
            if any(k in text for k in rule["keywords"]):
                quote = _find_quote(text, rule["keywords"])
                if not quote:
                    continue
                found[rule["key"]] = {
                    "key": rule["key"],
                    "title": rule["title"],
                    "ability_goal": rule["goal"],
                    "page_no": page_no,
                    "evidence_quote": quote,
                    "evidence_verified": _norm(quote) in _norm(text),
                    "legacy_point_id": rule["legacy"],
                    "is_new": rule["legacy"] is None,
                }
    nodes = [found[r["key"]] for r in SAMPLE_RULES if r["key"] in found]
    edges = [
        {"from_key": a, "to_key": b}
        for a, b in EDGE_RULES
        if a in found and b in found
    ]
    return nodes, edges


def verify_candidates(
    pages: list[str],
    raw_nodes: list[dict],
    raw_edges: list[dict],
    page_numbers: list[int] | None = None,
) -> tuple[list[dict], list[dict], dict]:
    """对模型返回的候选考点做页内引文核验；未通过的不发布。"""
    numbers = page_numbers or list(range(1, len(pages) + 1))
    page_by_no = {no: text for no, text in zip(numbers, pages)}
    nodes: list[dict] = []
    key_by_title: dict[str, str] = {}
    dropped: list[dict] = []

    for raw in raw_nodes or []:
        if not isinstance(raw, dict):
            dropped.append({"title": "", "page_no": None, "reason": "候选不是对象"})
            continue
        title = str(raw.get("title") or "").strip()
        goal = str(raw.get("ability_goal") or raw.get("goal") or "").strip()
        quote = str(raw.get("evidence_quote") or raw.get("quote") or "").strip()
        try:
            page_no = int(raw.get("page_no") or raw.get("page") or 0)
        except (TypeError, ValueError):
            page_no = 0

        reason = None
        if not title:
            reason = "缺少考点名称"
        elif title in key_by_title:
            reason = "考点名称重复"
        elif not goal:
            reason = "缺少可检验的学习目标"
        elif not quote:
            reason = "缺少原文引文"

        elif page_no not in page_by_no:
            reason = f"页码 {page_no} 不在本次处理范围内"
        elif _norm(quote) not in _norm(page_by_no[page_no]):
            reason = "引文与对应页原文不一致"

        if reason:
            dropped.append({"title": title, "page_no": page_no, "reason": reason})
            continue

        key = f"ai_{len(nodes) + 1}"
        key_by_title[title] = key
        nodes.append(
            {
                "key": key,
                "title": title,
                "ability_goal": goal,
                "page_no": page_no,
                "evidence_quote": quote,
                "evidence_verified": True,
                "legacy_point_id": None,
                "is_new": True,
            }
        )

    edges: list[dict] = []
    dropped_edges: list[dict] = []
    for raw in raw_edges or []:
        if not isinstance(raw, dict):
            continue
        from_title = str(raw.get("from_title") or raw.get("from") or "").strip()
        to_title = str(raw.get("to_title") or raw.get("to") or "").strip()
        if from_title in key_by_title and to_title in key_by_title:
            edges.append({"from_key": key_by_title[from_title], "to_key": key_by_title[to_title]})
        else:
            dropped_edges.append({"from": from_title, "to": to_title, "reason": "端点未通过核验"})

    stats = {
        "model_total": len(raw_nodes or []),
        "verified": len(nodes),
        "dropped": len(dropped),
        "dropped_items": dropped,
        "edge_total": len(raw_edges or []),
        "edges_kept": len(edges),
        "dropped_edges": dropped_edges,
    }
    return nodes, edges, stats


def extract_candidates_real(pages: list[str], page_numbers: list[int] | None = None) -> tuple[list[dict], list[dict], dict]:
    """调用真实 MaaS 并做页内引文核验。失败抛 MaasError，不静默回退样例。"""
    from .maas import call_maas

    raw_nodes, raw_edges = call_maas(pages, page_numbers)
    return verify_candidates(pages, raw_nodes, raw_edges, page_numbers)


STATUS_PRIORITY = {
    "needs_improvement": 0,
    "needs_hint": 0,
    "incorrect": 0,
    "untested": 1,
    "unverified": 1,
    "mastering": 2,
    "proficient": 3,
    "mastered": 3,
}

STATUS_MINUTES = {
    "needs_improvement": 5,
    "needs_hint": 5,
    "incorrect": 5,
    "untested": 5,
    "unverified": 5,
    "mastering": 4,
    "proficient": 3,
    "mastered": 3,
}

STATUS_LABEL = {
    "needs_improvement": "待加强",
    "needs_hint": "待加强",
    "incorrect": "待加强",
    "untested": "未测",
    "unverified": "待独立验证",
    "mastering": "正在掌握",
    "proficient": "较熟练",
    "mastered": "已掌握",
}

# 间隔复习的简单可解释规则：两次练习之间建议间隔的天数。
REVIEW_INTERVAL_DAYS = {
    "needs_improvement": 0,
    "needs_hint": 0,
    "incorrect": 0,
    "untested": 0,
    "unverified": 0,
    "mastering": 1,
    "proficient": 3,
    "mastered": 7,
}

URGENCY_LABEL = {
    "sprint": "冲刺期",
    "near": "临近考试",
    "normal": "常规复习",
    "ample": "时间充裕",
}


def _urgency_level(days: int) -> str:
    if days <= 2:
        return "sprint"
    if days <= 7:
        return "near"
    if days <= 21:
        return "normal"
    return "ample"


def _minutes_for(status: str, urgency: str) -> int:
    if urgency == "sprint":
        return {
            "needs_improvement": 6,
            "needs_hint": 6,
            "incorrect": 6,
            "untested": 5,
            "unverified": 5,
            "mastering": 4,
        }.get(status, 6)
    if urgency == "near":
        return {
            "needs_improvement": 5,
            "needs_hint": 5,
            "incorrect": 5,
            "untested": 5,
            "unverified": 5,
            "mastering": 4,
            "proficient": 2,
            "mastered": 2,
        }.get(status, 5)
    return STATUS_MINUTES.get(status, 5)


def _parse_day(value) -> datetime.date:
    if isinstance(value, datetime.datetime):
        return value.date()
    if isinstance(value, datetime.date):
        return value
    if value:
        try:
            return datetime.date.fromisoformat(str(value)[:10])
        except ValueError:
            pass
    return datetime.date.today()


def _review_meta(n: dict, today: datetime.date) -> dict:
    status = n.get("status", "untested")
    interval = REVIEW_INTERVAL_DAYS.get(status, 0)
    last_raw = n.get("last_practiced_at")
    if not last_raw:
        return {
            "lastPracticedAt": None,
            "nextReviewAt": None,
            "reviewIntervalDays": interval,
            "reviewDue": None,
        }
    last = _parse_day(last_raw)
    next_day = last + datetime.timedelta(days=interval)
    return {
        "lastPracticedAt": last.isoformat(),
        "nextReviewAt": next_day.isoformat(),
        "reviewIntervalDays": interval,
        "reviewDue": next_day <= today,
    }


def _task_for_node(n: dict, today: datetime.date, days: int, urgency: str) -> dict:
    status = n.get("status", "untested")
    meta = _review_meta(n, today)
    independent_correct = n.get("independent_correct")
    independent_questions = n.get("independent_questions")
    hint_attempts = n.get("hint_attempts") or 0
    redo_correct = n.get("redo_correct") or 0
    legacy_attempts = n.get("legacy_attempts") or 0
    proof = ""
    if independent_questions is not None:
        proof = (
            f"独立答对 {independent_correct or 0} 道不同题目"
            f"（独立作答 {independent_questions} 道）"
        )
        if hint_attempts:
            proof += f"、提示辅助 {hint_attempts} 次（不计入独立）"
        if redo_correct:
            proof += f"、原题重做答对 {redo_correct} 次（不计入独立）"
        if legacy_attempts:
            proof += f"、历史记录未区分 {legacy_attempts} 条（不计入独立）"
        proof += "；"
    base = {
        "key": f"practice-{n['id']}",
        "nodeId": n["id"],
        "materialId": n.get("material_id"),
        "courseId": n.get("course_id"),
        "courseName": n.get("course_name"),
        "pointName": n["title"],
        "action": "practice",
        "available": True,
        "note": None,
        "status": status,
        "review": False,
        "reviewEarly": False,
        "reviewStatus": "非间隔复习",
        "minutes": _minutes_for(status, urgency),
        **meta,
    }
    if n.get("legacy_point_id"):
        return {
            **base,
            "key": f"legacy-{n['id']}",
            "title": f"{n['title']}·示例任务（暂无新材料题目）",
            "minutes": 3,
            "action": "legacy",
            "available": False,
            "basis": f"一次函数固定示例；当前状态：{STATUS_LABEL.get(status, status)}",
            "note": "一次函数固定示例保留在未导入材料时的诊断地图；该任务暂无新材料 AI 题目。",
            "reason": "一次函数固定示例，暂无新材料题目，保留在诊断地图中。",
        }
    if status in ("needs_improvement", "needs_hint", "incorrect"):
        last_text = f"上次练习于 {meta['lastPracticedAt']}；" if meta["lastPracticedAt"] else ""
        return {
            **base,
            "title": f"{n['title']}·错题重练（AI 出题）",
            "basis": f"{last_text}{proof}最近一次作答错误，优先巩固；基于材料原文生成 1 道选择题",
            "reason": f"{last_text}{proof}上次作答错误；距考试约 {days} 天（{URGENCY_LABEL[urgency]}），待加强考点优先安排重练。",
        }
    if status == "unverified":
        last_text = f"上次练习于 {meta['lastPracticedAt']}；" if meta["lastPracticedAt"] else ""
        return {
            **base,
            "title": f"{n['title']}·独立验证（AI 出题）",
            "basis": f"{last_text}{proof}已有辅助作答或历史记录，但缺少独立作答证据；生成 1 道选择题独立作答",
            "reason": (
                f"{last_text}{proof}距考试约 {days} 天（{URGENCY_LABEL[urgency]}），"
                "先独立完成一道新题，确认是否真的掌握。"
            ),
        }
    if status == "mastering":
        last_text = f"上次练习于 {meta['lastPracticedAt']}；" if meta["lastPracticedAt"] else ""
        return {
            **base,
            "title": f"{n['title']}·继续巩固（AI 出题）",
            "basis": f"{last_text}{proof}当前状态：正在掌握；再练一次以稳定掌握",
            "reason": f"{last_text}{proof}距考试约 {days} 天（{URGENCY_LABEL[urgency]}），继续巩固以升为较熟练。",
        }
    if status in ("proficient", "mastered"):
        next_day = meta["nextReviewAt"]
        gap = (_parse_day(next_day) - today).days if next_day else None
        early = bool(next_day and not meta["reviewDue"] and days - 1 <= gap)
        if meta["reviewDue"]:
            review_status = "已到期"
            reason = (
                f"上次练习于 {meta['lastPracticedAt']}，按 {meta['reviewIntervalDays']} 天间隔"
                f"建议 {next_day} 复习，今天 {today.isoformat()} 已到期；"
                f"距考试约 {days} 天，安排间隔复习。"
            )
        elif early:
            review_status = "未到期，考试前提前"
            reason = (
                f"上次练习于 {meta['lastPracticedAt']}，按 {meta['reviewIntervalDays']} 天间隔"
                f"建议 {next_day} 复习，尚未到期；但距考试仅 {days} 天，考试早于建议复习日，提前安排。"
            )
        elif next_day:
            review_status = "未到期"
            reason = (
                f"上次练习于 {meta['lastPracticedAt']}，按 {meta['reviewIntervalDays']} 天间隔"
                f"建议 {next_day} 复习，尚未到期；距考试约 {days} 天，不占用今日预算。"
            )
        else:
            review_status = "无练习时间，安排一次"
            reason = f"暂无作答时间记录；距考试约 {days} 天，按{STATUS_LABEL.get(status, status)}安排一次间隔复习。"
        return {
            **base,
            "title": f"{n['title']}·间隔复习（AI 出题）",
            "basis": (
                f"上次练习：{meta['lastPracticedAt'] or '暂无'}；"
                f"建议复习：{next_day or '立即'}；状态：{review_status}"
            ),
            "reason": f"{proof}{reason}",
            "review": True,
            "reviewEarly": early,
            "reviewStatus": review_status,
        }
    return {
        **base,
        "title": f"{n['title']}·专项练习（AI 出题）",
        "basis": "尚未测试；基于材料原文生成 1 道选择题，先摸清掌握情况",
        "reason": f"尚未作答；距考试约 {days} 天（{URGENCY_LABEL[urgency]}），先用一道题确认掌握程度。",
    }


def _effective_priority(task: dict) -> float:
    status = task.get("status")
    if status in ("needs_improvement", "needs_hint", "incorrect"):
        return 0
    if task.get("review"):
        return 1
    if status == "untested":
        return 2
    if status == "unverified":
        return 2.5
    if status == "mastering":
        return 3
    return 4


def build_scope_plan(
    nodes_with_status: list[dict],
    edges: list[dict],
    budget: int,
    days: int = 3,
    today=None,
) -> dict:
    """按考试日期、剩余考点、每日预算与个人状态生成可解释的今日计划。

    today 可传入固定日期（测试用），避免依赖当天日期。
    """
    days = max(1, int(days))
    today_date = _parse_day(today)
    urgency = _urgency_level(days)
    in_cnt: dict[str, int] = {}
    for e in edges:
        in_cnt[e["to"]] = in_cnt.get(e["to"], 0) + 1

    tasks = [_task_for_node(n, today_date, days, urgency) for n in nodes_with_status]
    candidates: list[dict] = []
    deferred: list[dict] = []
    review_scheduled: list[dict] = []
    sprint_deferred_keys: set[str] = set()
    for t in tasks:
        if (
            t.get("review")
            and urgency == "sprint"
            and t.get("status") in ("proficient", "mastered")
        ):
            sprint_deferred_keys.add(t["key"])
            deferred.append({
                **t,
                "reason": (
                    f"距考试仅 {days} 天（冲刺期），优先待加强、未测与正在掌握；"
                    f"较熟练间隔复习顺延（建议复习日 {t.get('nextReviewAt') or '—'}）。"
                ),
            })
        elif t.get("review") and t.get("reviewDue") is False and not t.get("reviewEarly"):
            review_scheduled.append(t)
        else:
            candidates.append(t)

    candidates.sort(
        key=lambda t: (
            _effective_priority(t),
            in_cnt.get(t.get("nodeId"), 0),
            t.get("nodeId") or "",
        )
    )

    used = 0
    fitted: list[dict] = []
    for t in candidates:
        if used + t["minutes"] <= budget:
            fitted.append(t)
            used += t["minutes"]
        else:
            deferred.append({
                **t,
                "reason": (
                    f"超出本次 {budget} 分钟预算；距考试约 {days} 天，"
                    "按待加强→到期复习→未测→正在掌握的顺序顺延。"
                ),
            })

    excluded_keys = {t["key"] for t in review_scheduled} | sprint_deferred_keys
    active_tasks = [t for t in tasks if t["key"] not in excluded_keys]
    remaining_minutes = sum(t["minutes"] for t in active_tasks)
    per_day = max(1, budget)
    required_days = (remaining_minutes + per_day - 1) // per_day
    remaining_tasks = len(active_tasks)
    if urgency == "sprint":
        capacity_note = (
            f"距考试约 {days} 天（冲刺期）：优先待加强、未测与正在掌握，"
            f"较熟练间隔复习顺延。剩余 {remaining_tasks} 个任务约 {remaining_minutes} 分钟，"
            f"按每日 {budget} 分钟需 {required_days} 天。"
        )
    elif required_days > days:
        capacity_note = (
            f"距考试约 {days} 天：剩余 {remaining_tasks} 个任务约 {remaining_minutes} 分钟，"
            f"按每日 {budget} 分钟需 {required_days} 天，时间不足；"
            "已按薄弱点优先并顺延部分任务。"
        )
    else:
        capacity_note = (
            f"距考试约 {days} 天：剩余 {remaining_tasks} 个任务约 {remaining_minutes} 分钟，"
            f"按每日 {budget} 分钟约需 {required_days} 天，可完成。"
        )

    exempted = [
        {"pointName": n["title"], "reason": "一次函数固定示例已掌握；无新材料题目，保留在诊断地图中。"}
        for n in nodes_with_status
        if n.get("legacy_point_id") and n["status"] == "mastered"
    ]
    return {
        "fitted": fitted,
        "deferred": deferred,
        "review_scheduled": review_scheduled,
        "exempted": exempted,
        "total": used,
        "budget": budget,
        "days": days,
        "today": today_date.isoformat(),
        "fitted_count": len(fitted),
        "deferred_count": len(deferred),
        "scheduled_count": len(review_scheduled),
        "scope_task_count": len(tasks),
        "urgency": {
            "level": urgency,
            "label": URGENCY_LABEL[urgency],
            "days": days,
            "budget": budget,
            "remainingTasks": remaining_tasks,
            "remainingMinutes": remaining_minutes,
            "requiredDays": required_days,
            "note": capacity_note,
        },
        "capacityNote": capacity_note,
        "statusRule": (
            "待加强优先，其次到期/提前间隔复习、未测、正在掌握；"
            "冲刺期较熟练复习顺延；未到期复习不占今日预算。"
        ),
    }


def build_material_state(db, material, session, attempts: list) -> dict:
    from .models import MapNode, MapEdge, MaterialPage, Course
    from .learning import build_node_status_map, session_exam_context

    nodes = (
        db.query(MapNode)
        .filter(MapNode.material_id == material.id)
        .order_by(MapNode.page_no.asc(), MapNode.title.asc())
        .all()
    )
    status_map = build_node_status_map(db, session, nodes, attempts)
    exam_ctx = session_exam_context(db, session, course_id=material.course_id)

    nodes_out = []
    scope_nodes = []
    for n in nodes:
        st = status_map.get(n.id, {
            "status": "untested",
            "evidence": "尚未作答该考点题目",
            "history": [],
            "questions_count": 0,
        })
        nodes_out.append({
            "id": n.id,
            "title": n.title,
            "material_filename": material.filename,
            "material_id": n.material_id,
            "ability_goal": n.ability_goal,
            "page_no": n.page_no,
            "evidence_quote": n.evidence_quote,
            "evidence_verified": n.evidence_verified,
            "legacy_point_id": n.legacy_point_id,
            "is_new": n.is_new,
            "status": st["status"],
            "evidence": st.get("evidence", ""),
            "errorPattern": st.get("errorPattern"),
            "statusRule": st.get("statusRule"),
            "streak": st.get("streak"),
            "recent_correct": st.get("recent_correct"),
            "recent_total": st.get("recent_total"),
            "last_practiced_at": st.get("last_practiced_at"),
            "distinct_questions": st.get("distinct_questions"),
            "distinct_correct": st.get("distinct_correct"),
            "independent_questions": st.get("independent_questions"),
            "independent_correct": st.get("independent_correct"),
            "assisted_correct_questions": st.get("assisted_correct_questions"),
            "hint_attempts": st.get("hint_attempts"),
            "hint_correct": st.get("hint_correct"),
            "legacy_attempts": st.get("legacy_attempts"),
            "legacy_correct_questions": st.get("legacy_correct_questions"),
            "recovered_after_error": st.get("recovered_after_error"),
            "redo_attempts": st.get("redo_attempts"),
            "redo_correct": st.get("redo_correct"),
            "last_outcome": st.get("last_outcome"),
            "history": st.get("history", []),
            "questions_count": st.get("questions_count", 0),
        })
        scope_nodes.append({
            "id": n.id,
            "title": n.title,
            "status": st["status"],
            "ability_goal": n.ability_goal,
            "material_id": n.material_id,
            "legacy_point_id": n.legacy_point_id,
            "last_practiced_at": st.get("last_practiced_at"),
            "distinct_questions": st.get("distinct_questions"),
            "distinct_correct": st.get("distinct_correct"),
            "independent_questions": st.get("independent_questions"),
            "independent_correct": st.get("independent_correct"),
            "assisted_correct_questions": st.get("assisted_correct_questions"),
            "hint_attempts": st.get("hint_attempts"),
            "legacy_attempts": st.get("legacy_attempts"),
            "legacy_correct_questions": st.get("legacy_correct_questions"),
            "redo_attempts": st.get("redo_attempts"),
            "redo_correct": st.get("redo_correct"),
            "last_outcome": st.get("last_outcome"),
        })

    title_by_id = {n.id: n.title for n in nodes}
    edges = db.query(MapEdge).filter(MapEdge.material_id == material.id).all()
    edges_out = [
        {
            "id": e.id,
            "from_node_id": e.from_node_id,
            "to_node_id": e.to_node_id,
            "fromTitle": title_by_id.get(e.from_node_id, ""),
            "toTitle": title_by_id.get(e.to_node_id, ""),
            "suggested": e.suggested,
            "confirmed": e.confirmed,
        }
        for e in edges
    ]
    plan_edges = [
        {"from": e.from_node_id, "to": e.to_node_id}
        for e in edges
        if e.confirmed
    ]
    plan = None
    from .models import Exam, ExamMaterial

    enrolled_ids = [
        row[0]
        for row in db.query(ExamMaterial.exam_id)
        .filter(ExamMaterial.material_id == material.id)
        .all()
    ]
    enrolled_in_current = bool(
        session.current_exam_id
        and session.current_exam_id in enrolled_ids
        and material.session_id == session.id
    )
    if (material.course_id or enrolled_in_current) and session.current_exam_id:
        from .planning import build_exam_plan, filter_plan_for_material

        exam = db.query(Exam).filter(Exam.id == session.current_exam_id).first()
        exam_plan = build_exam_plan(db, session, exam) if exam else None
        if exam_plan and (material.course_id in exam_plan["course_ids"] or enrolled_in_current):
            plan = filter_plan_for_material(exam_plan, material.id)
            plan["note"] = exam_plan.get("note") or exam_ctx["plan_note"]
            plan["material_note"] = (
                f"本材料任务是考试统一计划的一部分；"
                f"统一计划已排 {exam_plan['total']}/{exam_plan['budget']} 分钟。"
            )
    if plan is None:
        plan = build_scope_plan(scope_nodes, plan_edges, exam_ctx["budget"], exam_ctx["days"])
        plan["note"] = exam_ctx["plan_note"]

    pages = [
        {"page_no": p.page_no, "text": p.text}
        for p in db.query(MaterialPage)
        .filter(MaterialPage.material_id == material.id)
        .order_by(MaterialPage.page_no.asc())
        .all()
    ]
    page_start = pages[0]["page_no"] if pages else None
    page_end = pages[-1]["page_no"] if pages else None

    courses = db.query(Course).order_by(Course.name.asc()).all()
    course = next((c for c in courses if c.id == material.course_id), None)
    is_owner = material.session_id == session.id
    imported_pages = [p["page_no"] for p in pages]
    shared_pages = None
    if getattr(material, "shared_pages", None):
        try:
            shared_pages = sorted({int(x) for x in material.shared_pages})
        except (TypeError, ValueError):
            shared_pages = None
    share = {
        "course_id": material.course_id,
        "status": material.share_status or "personal",
        "can_edit": is_owner,
        "course_name": course.name if course else None,
        "submitter_label": "我" if is_owner else f"访客 {material.session_id[:6]}",
        "courses": [{"id": c.id, "name": c.name} for c in courses],
        "page_count": material.page_count,
        "imported_pages": imported_pages,
        "shared_pages": shared_pages,
        "scope_known": bool(shared_pages),
        "source_note": (
            "来源：材料所有者上传的原件；作者与许可见材料说明，由所有者补充。"
            "“本人确认共享”为演示审核流程，不代表版权审核。"
        ),
    }

    if material.is_real_ai:
        from .config import maas_config

        model_name = maas_config()["model"]
        note = f"真实 AI 提取（模型：{model_name}）；候选考点已逐条做页内引文核验。"
    else:
        model_name = None
        note = "测试样例联调（规则/样例提取，非真实 AI）；任意材料真实 AI 提取待验。"
    if page_start is not None and (page_start > 1 or page_end < material.page_count):
        note += f" 本次处理原 PDF 第 {page_start}–{page_end} 页（共 {material.page_count} 页）。"
    return {
        "material": {
            "id": material.id,
            "filename": material.filename,
            "page_count": material.page_count,
            "page_start": page_start,
            "page_end": page_end,
            "extraction_method": material.extraction_method,
            "is_real_ai": material.is_real_ai,
            "is_current": material.id == session.current_material_id,
            "is_owner": is_owner,
            "share_status": material.share_status or "personal",
            "course_id": material.course_id,
            "course_name": course.name if course else None,
            "exam_enrolled_ids": enrolled_ids,
            "source_available": bool(getattr(material, "source_key", None)),
            "source_saved_at": (
                material.source_saved_at.isoformat()
                if getattr(material, "source_saved_at", None)
                else None
            ),
        },
        "nodes": nodes_out,
        "edges": edges_out,
        "pages": pages,
        "plan": plan,
        "budget": exam_ctx["budget"],
        "exam": exam_ctx,
        "share": share,
        "plan_note": exam_ctx["plan_note"],
        "extraction_method": material.extraction_method,
        "is_real_ai": material.is_real_ai,
        "extraction_note": note,
    }