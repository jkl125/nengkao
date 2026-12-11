"""判分逻辑（与前端 src/logic/slopeJudge.ts 保持一致）。"""

import re

from .catalog import DIAGNOSTIC

PAIR_RE = re.compile(
    r"\(\s*(-?\d+(?:\.\d+)?)\s*[-−]\s*(-?\d+(?:\.\d+)?)\s*\)\s*/\s*\(\s*(-?\d+(?:\.\d+)?)\s*[-−]\s*(-?\d+(?:\.\d+)?)\s*\)"
)


def judge_slope(raw: str) -> dict:
    A = DIAGNOSTIC["A"]
    B = DIAGNOSTIC["B"]
    k_correct = DIAGNOSTIC["kCorrect"]
    expr = (raw.split("=")[0] or "").strip()
    m = PAIR_RE.search(expr)
    if not m:
        return {
            "verdict": "unparsable",
            "numericValue": None,
            "numericCorrect": False,
            "orderConsistent": False,
            "coordinatesRead": False,
            "message": "没能识别算式。请按 (y2-y1)/(x2-x1) 的格式填写，例如 (7-3)/(3-1)。",
        }

    numA, numB, denA, denB = (float(m.group(i)) for i in range(1, 5))
    numIsY = (numA == A["y"] and numB == B["y"]) or (numA == B["y"] and numB == A["y"])
    denIsX = (denA == A["x"] and denB == B["x"]) or (denA == B["x"] and denB == A["x"])
    coordinatesRead = numIsY and denIsX
    den_diff = denA - denB
    numeric_value = None if den_diff == 0 else (numA - numB) / den_diff
    numeric_correct = numeric_value is not None and abs(numeric_value - k_correct) < 1e-9

    if not coordinatesRead:
        return {
            "verdict": "other_error",
            "numericValue": numeric_value,
            "numericCorrect": numeric_correct,
            "orderConsistent": False,
            "coordinatesRead": coordinatesRead,
            "message": "算式应当是「纵坐标之差 ÷ 横坐标之差」。检查是否把横、纵坐标的位置放反了。",
        }

    num_reverse = numA == B["y"]
    den_reverse = denA == B["x"]
    order_consistent = num_reverse == den_reverse

    if numeric_correct and order_consistent:
        return {
            "verdict": "correct",
            "numericValue": numeric_value,
            "numericCorrect": numeric_correct,
            "orderConsistent": order_consistent,
            "coordinatesRead": coordinatesRead,
            "message": "取点顺序一致、结果正确。分子分母同向相减（同时正向或同时反向都算对）。",
        }

    if not order_consistent:
        return {
            "verdict": "inconsistent_order",
            "numericValue": numeric_value,
            "numericCorrect": numeric_correct,
            "orderConsistent": order_consistent,
            "coordinatesRead": coordinatesRead,
            "message": "分子和分母使用了不一致的取点顺序：一个是 A→B、另一个是 B→A。请让分子分母同向相减。",
        }

    return {
        "verdict": "other_error",
        "numericValue": numeric_value,
        "numericCorrect": numeric_correct,
        "orderConsistent": order_consistent,
        "coordinatesRead": coordinatesRead,
        "message": "取点顺序一致，但数值结果不正确，请检查计算。",
    }


def score(question: dict, raw: str) -> dict:
    kind = question["kind"]
    if kind == "slope_expr":
        return judge_slope(raw)
    # value 类题
    try:
        value = float(str(raw).strip())
    except (TypeError, ValueError):
        return {
            "verdict": "unparsable",
            "numericValue": None,
            "numericCorrect": False,
            "orderConsistent": True,
            "coordinatesRead": True,
            "correct": False,
            "message": "请输入一个数字。",
        }
    expected = question["answer_value"]
    correct = expected is not None and abs(value - expected) < 1e-9
    return {
        "verdict": "correct" if correct else "wrong",
        "numericValue": value,
        "numericCorrect": correct,
        "orderConsistent": True,
        "coordinatesRead": True,
        "correct": correct,
        "message": "计算正确。" if correct else f"答案不正确，应为 {expected}。",
    }