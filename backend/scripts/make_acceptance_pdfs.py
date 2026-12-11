"""Generate self-authored two-page acceptance PDFs (history and calculus).

No personal information; for local acceptance only, not official textbooks.
"""

import os

from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.pdfgen import canvas

pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))
OUT_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "docs", "materials")
os.makedirs(OUT_DIR, exist_ok=True)

DOCS = {
    "E_中国近代史_自编示例.pdf": [
        [
            "自编示例材料 E · 第 1 页：中国近代史·鸦片战争（仅验收，非正式教材）",
            "",
            "一、1839 年，林则徐在虎门销烟，销毁鸦片。",
            "二、1840 年，英国发动鸦片战争，清朝战败。",
            "三、1842 年，清政府被迫签订《南京条约》。",
            "四、鸦片战争是中国近代史的开端，中国开始沦为半殖民地半封建社会。",
        ],
        [
            "自编示例材料 E · 第 2 页：中国近代史·鸦片战争（仅验收，非正式教材）",
            "",
            "五、《南京条约》开放广州、厦门、福州、宁波、上海五处为通商口岸。",
            "六、《南京条约》割让香港岛给英国，赔款 2100 万银元。",
            "七、鸦片战争后，中国社会的主要矛盾发生变化。",
            "八、学习鸦片战争要理解其背景、过程、结果和影响。",
        ],
    ],
    "F_高等数学_导数与极限_自编示例.pdf": [
        [
            "自编示例材料 F · 第 1 页：高等数学·导数与极限（仅验收，非正式教材）",
            "",
            "一、函数在某点的极限描述自变量趋近该点时函数值的变化趋势。",
            "二、如果函数在某点的极限等于函数值，则函数在该点连续。",
            "三、导数刻画函数在某点处的瞬时变化率。",
            "四、导数的几何意义是曲线在该点处切线的斜率。",
        ],
        [
            "自编示例材料 F · 第 2 页：高等数学·导数与极限（仅验收，非正式教材）",
            "",
            "五、可导必连续，连续不一定可导。",
            "六、求导数可以使用定义法、基本公式和求导法则。",
            "七、函数在某点可导的必要条件是该点连续。",
            "八、利用导数可以判断函数的单调性与极值。",
        ],
    ],
}


def make(path: str, pages: list[list[str]]) -> None:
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
    for filename, pages in DOCS.items():
        path = os.path.join(OUT_DIR, filename)
        make(path, pages)
        print("written:", os.path.abspath(path))