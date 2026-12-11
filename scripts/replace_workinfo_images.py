import copy
import os
import pathlib
import zipfile

import docx

DOCX = pathlib.Path("docs/参赛作品信息收集表-能考-修订稿-2026-12-05.docx")
IMG1 = pathlib.Path("docs/screenshots/workinfo-current-image1.png")
IMG2 = pathlib.Path("docs/screenshots/workinfo-current-image2.png")

SHOW = """左图：当前移动端材料与知识地图（真实新截图）。
右图：当前移动端知识关系与今日复习计划（真实新截图）。
其他实际截图（详见 docs/screenshots）：
• pg-newuser-desktop.png / pg-newuser-mobile.png：桌面/手机的新用户上下文、材料、课程与计划。
• pg-newuser-desktop-result.png：模拟考试结果（得分/正确/错误/未答 + 逐题回顾）。
• pdf-source-formula-desktop.png、pdf-source-calculus-page16.png、pdf-source-mobile.png：PDF 原页预览与物理页码。
• assistant-hint-desktop.png、assistant-hint-level2-desktop.png、assistant-explain-desktop.png、assistant-mobile.png：学习提示与我来讲一遍。
• account-guest-cleared.png、account-relogin-restored.png：退出登录清空与重新登录恢复。
团队合照未提供，保留模板占位；不虚构团队照片、网址、使用人数或实验数据。"""


def set_cell(cell, text: str) -> None:
    lines = [line for line in text.splitlines() if line.strip()]
    paragraphs = cell.paragraphs
    first = paragraphs[0]
    rpr = None
    if first.runs and first.runs[0]._element.rPr is not None:
        rpr = copy.deepcopy(first.runs[0]._element.rPr)
    for run in list(first.runs):
        run._element.getparent().remove(run._element)
    for extra in paragraphs[1:]:
        extra._element.getparent().remove(extra._element)
    for i, line in enumerate(lines):
        run = first.add_run(line)
        if rpr is not None:
            run._element.insert(0, copy.deepcopy(rpr))
        if i != len(lines) - 1:
            run.add_break()


doc = docx.Document(str(DOCX))
table = doc.tables[0]
assert len(table.rows) == 16
set_cell(table.rows[15].cells[1], SHOW)
doc.save(str(DOCX))

tmp = DOCX.with_suffix(".tmp.docx")
new1 = IMG1.read_bytes()
new2 = IMG2.read_bytes()
with zipfile.ZipFile(DOCX) as zin, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zout:
    for item in zin.infolist():
        data = zin.read(item.filename)
        if item.filename == "word/media/image1.png":
            data = new1
        elif item.filename == "word/media/image2.png":
            data = new2
        zout.writestr(item, data)
os.replace(tmp, DOCX)

check = docx.Document(str(DOCX))
t = check.tables[0]
print("rows", len(t.rows), "team_ok", t.rows[1].cells[1].text == "中国矿业大学" and t.rows[2].cells[1].text == "CUMTCS")
print("show_head", t.rows[15].cells[1].text.splitlines()[0])
with zipfile.ZipFile(DOCX) as z:
    for name in ("word/media/image1.png", "word/media/image2.png"):
        print(name, len(z.read(name)))