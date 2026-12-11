"""生成一份自编的两页“蒸腾作用”文字 PDF（仅用于流程验收，非正式教材）。

材料无个人信息，内容为自编整理，可自由使用。用于验证真实 AI 提取链路中的
“上传 → 页码/引文核验 → 地图 → 原页”是否工作，以及旧的一次函数节点不会混入。
"""

import os

from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.pdfgen import canvas

pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))

OUT_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "docs", "materials")
os.makedirs(OUT_DIR, exist_ok=True)

BIOLOGY_PAGES = [
    [
        "自编示例材料 D · 第 1 页：蒸腾作用（仅用于流程验收，非正式教材）",
        "",
        "一、蒸腾作用是指水分以水蒸气形式从植物体散失到大气中的过程。",
        "二、蒸腾作用的主要器官是叶，叶片上的气孔是水分散失的门户。",
        "三、气孔由两个保卫细胞围成，其开闭控制水分散失。",
        "四、蒸腾作用能促进根对水分的吸收，并促进水分和无机盐在植物体内的运输。",
    ],
    [
        "自编示例材料 D · 第 2 页：蒸腾作用（仅用于流程验收，非正式教材）",
        "",
        "五、蒸腾作用受光照、温度和空气湿度等环境因素影响。",
        "六、光照增强、温度升高时，蒸腾作用通常增强；空气湿度增大时，蒸腾作用减弱。",
        "七、蒸腾作用的意义：降低叶片温度，参与生物圈的水循环。",
        "八、农业生产中可通过合理灌溉、遮阴等措施调节蒸腾作用。",
    ],
]


def make(path, pages):
    c = canvas.Canvas(path, pagesize=A4)
    _, height = A4
    for lines in pages:
        c.setFont("STSong-Light", 15)
        y = height - 80
        for line in lines:
            c.drawString(60, y, line)
            y -= 30
        c.showPage()
    c.save()


if __name__ == "__main__":
    out = os.path.join(OUT_DIR, "D_蒸腾作用_自编示例.pdf")
    make(out, BIOLOGY_PAGES)
    print("written:", os.path.abspath(out))