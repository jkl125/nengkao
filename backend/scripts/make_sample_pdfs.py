"""生成两份自编的、有文字层的两页 PDF 示例材料（中文，使用 STSong-Light 内置 CID 字体）。"""

import os

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont

pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))

OUT_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "docs", "materials")
os.makedirs(OUT_DIR, exist_ok=True)

A_PAGES = [
    [
        "示例材料 A · 第 1 页：由两点求一次函数式",
        "",
        "一、形如 y=kx+b（k≠0）的函数叫做一次函数。",
        "二、其中 k 是斜率，b 是截距。",
        "三、已知两点 A(1,3) 与 B(3,7)，可由两点求斜率：",
        "    k=(y2-y1)/(x2-x1)=(7-3)/(3-1)=2。",
    ],
    [
        "示例材料 A · 第 2 页：由两点求一次函数式",
        "",
        "四、求出 k 后，把一点代入 y=kx+b 求截距 b：",
        "    b=y-kx=3-2×1=1。",
        "五、由两点求解析式的步骤：先求斜率 k，再代入一点求截距 b，",
        "    最后写出 y=kx+b。",
        "六、本例解析式为 y=2x+1。",
    ],
]

B_PAGES = [
    [
        "示例材料 B · 第 1 页：读图判断一次函数的增减性",
        "",
        "一、形如 y=kx+b（k≠0）的函数叫做一次函数。",
        "二、一次函数的图像是一条直线。",
        "三、读图时先找到直线与坐标轴的交点。",
    ],
    [
        "示例材料 B · 第 2 页：读图判断一次函数的增减性",
        "",
        "四、当 k>0 时，y 随 x 的增大而增大，图像从左到右上升。",
        "五、当 k<0 时，y 随 x 的增大而减小，图像从左到右下降。",
        "六、因此可由图像走势判断一次函数的增减性。",
    ],
]


def make(path, pages):
    c = canvas.Canvas(path, pagesize=A4)
    width, height = A4
    for lines in pages:
        c.setFont("STSong-Light", 15)
        y = height - 80
        for line in lines:
            c.drawString(60, y, line)
            y -= 30
        c.showPage()
    c.save()


if __name__ == "__main__":
    a = os.path.join(OUT_DIR, "A_由两点求一次函数式.pdf")
    b = os.path.join(OUT_DIR, "B_读图判断一次函数增减性.pdf")
    make(a, A_PAGES)
    make(b, B_PAGES)
    print("written:", os.path.abspath(a))
    print("written:", os.path.abspath(b))