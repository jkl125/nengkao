"""知识点、题目与示例数据（与前端 src/data/catalog.ts 保持一致）。"""

POINT_ORDER = ["read-coords", "slope", "intercept", "two-point-form"]

POINT_NAMES = {
    "read-coords": "读坐标",
    "slope": "求斜率",
    "intercept": "代入求截距",
    "two-point-form": "由两点求解析式",
}

DIAGNOSTIC = {
    "stem": "直线经过 (1, 3) 和 (3, 7)，求它的解析式 y = kx + b。",
    "A": {"x": 1, "y": 3},
    "B": {"x": 3, "y": 7},
    "kCorrect": 2,
    "bCorrect": 1,
}

EXERCISES = {
    "read-coords": {"stem": "点 P(2, 5) 的纵坐标 y 是多少？", "answer": 5, "hint": "有序数对 (x, y) 中，后一个数是纵坐标。"},
    "slope": {"stem": "直线经过 (2, 5) 和 (4, 9)，求斜率 k。", "answer": 2, "hint": "k = (9-5)/(4-2)，注意分子分母同向相减。"},
    "intercept": {"stem": "已知斜率 k = 2，直线经过点 (1, 3)，求截距 b。", "answer": 1, "hint": "b = y0 - k·x0 = 3 - 2×1。"},
    "two-point-form": {"stem": "直线经过 (0, 1) 和 (2, 5)，求解析式 y=kx+b 中的截距 b。", "answer": 1, "hint": "先求 k=(5-1)/(2-0)=2，再代 (0,1) 得 b=1。"},
}

# 题目表：诊断题三个步骤 + 四个节点练习
QUESTIONS = [
    {"id": "diag-slope", "point_id": "slope", "kind": "slope_expr", "stem": "诊断题·求斜率", "answer_value": 2},
    {"id": "diag-intercept", "point_id": "intercept", "kind": "value", "stem": "诊断题·求截距", "answer_value": 1},
    {"id": "diag-intercept-isolated", "point_id": "intercept", "kind": "value", "stem": "单独测截距（已知 k=2）", "answer_value": 1},
    {"id": "ex-read-coords", "point_id": "read-coords", "kind": "value", "stem": EXERCISES["read-coords"]["stem"], "answer_value": 5},
    {"id": "ex-slope", "point_id": "slope", "kind": "value", "stem": EXERCISES["slope"]["stem"], "answer_value": 2},
    {"id": "ex-intercept", "point_id": "intercept", "kind": "value", "stem": EXERCISES["intercept"]["stem"], "answer_value": 1},
    {"id": "ex-two-point-form", "point_id": "two-point-form", "kind": "value", "stem": EXERCISES["two-point-form"]["stem"], "answer_value": 1},
]