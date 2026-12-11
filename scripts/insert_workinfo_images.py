import copy
import pathlib

import docx
from docx.shared import Cm

DOCX = pathlib.Path("docs/参赛作品信息收集表-能考-修订稿-2026-12-05.docx")
IMG1 = pathlib.Path("docs/screenshots/workinfo-current-image1.png")
IMG2 = pathlib.Path("docs/screenshots/workinfo-current-image2.png")

doc = docx.Document(str(DOCX))
table = doc.tables[0]
assert len(table.rows) == 16
cell = table.rows[15].cells[1]

# 删除模板原有的浮动/锚定旧图，仅保留文字
for drawing in list(cell._element.xpath(".//w:drawing")):
    drawing.getparent().remove(drawing)

# 追加两张真实当前截图（内联，Word 可见）
para = cell.add_paragraph()
para.alignment = 1
run = para.add_run()
run.add_picture(str(IMG1), width=Cm(4.2))
run.add_text("   ")
run.add_picture(str(IMG2), width=Cm(4.2))
doc.save(str(DOCX))

check = docx.Document(str(DOCX))
t = check.tables[0]
print("rows", len(t.rows), "team_ok", t.rows[1].cells[1].text == "中国矿业大学" and t.rows[2].cells[1].text == "CUMTCS")
print("drawings_in_show", len(t.rows[15].cells[1]._element.xpath(".//w:drawing")))
print("show_head", t.rows[15].cells[1].text.splitlines()[0])
print("inline_shapes", len(check.inline_shapes))