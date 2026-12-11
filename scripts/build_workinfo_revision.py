import copy
import pathlib
import shutil

import docx

SRC = pathlib.Path(r"C:/Users/jkl/Downloads/【赛题1-模板1】创新赛-作品信息收集表-中国矿业大学-CUMTCS-蒋康乐-<PHONE> （初赛阶段）.docx")
DST = pathlib.Path("docs/参赛作品信息收集表-能考-修订稿-2026-12-05.docx")

APP_TECH = """已使用：
• 华为云码道 CodeArts：需求拆解、代码生成、调试修复与交付准备。
• 华为云 MaaS（glm-5.3）：材料解析、四选一命题、学习提示、讲述反馈；密钥仅在服务端环境变量，不进入前端。
• 自研学习计划 Skill（nengkao-study-planner）。
• Playwright 浏览器自动化（本地脚本，用于桌面/手机验收）。
前端 Vue 3 + TypeScript + Vite；后端 FastAPI + SQLAlchemy + Alembic。
本地已验证：Docker Compose + 真实 PostgreSQL 16 + Nginx；开发环境使用 SQLite。
尚未完成：ECS/RDS 云实例、公网 HTTPS、DCS Redis。"""

INTRO = """1、背景与价值
面向初高中、大学、考研和资格考试备考者。临考时间有限时，学生需要知道“先补哪一步”。能考把材料原页、考点、练习、错题、掌握度与复习计划连成一条可解释的学习链：先看原页证据，再做针对练习，最后按考试范围和每日预算安排任务，并说明为什么这样安排。

2、主要流程
导入 PDF（可限定页码）→ 生成带原页出处的知识地图 → 单题练习与错题回顾 → 掌握度与复习计划 → 模拟考试（准备题目→开始考试→交卷）→ 学习提示/我来讲一遍 → 课程共享与个人数据隔离。

3、创新点
• 原页证据：保留原始 PDF，按原 PDF 物理页码鉴权预览；旧材料缺原件可重传，按文件摘要与页数核对，避免误绑。
• 掌握度证据：按不同题目累计，同一题重复答对不重复增加独立题目数；原题重做单列；近期答错保留历史。规则简单可解释，不宣称精确测量能力。
• 模拟考试两阶段：先在准备阶段补齐题目（真实 MaaS 补题，题量不足明确提示），再由服务端设置截止时间；重复/并发交卷幂等。
• 同一助手三模式：自由提问/学习提示/我来讲一遍；学习提示不泄露正确选项或完整答案；讲述按材料指出讲对、遗漏、需纠正和材料外内容；模拟考试进行中阻断卷内考点。
• 账号隔离：数据归属与浏览器登录凭据分离；退出登录清空各面板，另一浏览器可恢复；已确认共享材料按共享规则可见。

4、与已有备考产品的差异
不追求题库规模或社区，而以“材料原页证据 + 可解释掌握度 + 时间预算计划 + 真实 AI 辅助”为闭环。结论尽量给出材料页码和原文依据；材料不足时明确说明，不回退假回答。

5、实际验证（如实）
本地 SQLite 与真实 PostgreSQL 16 + Docker Compose + Nginx 已验证；真实 MaaS 用于材料解析、命题、提示和讲述反馈。测试断言数量（后端 32 项、关键流程若干项）只表示检查通过，不代表模型准确率、学习提升率或真实用户规模。ECS/RDS 云部署、公共 HTTPS、开源仓库和演示视频尚未完成。"""

TECH = """1、总体架构
手机/电脑浏览器 → Nginx → Vue 3 + TypeScript 前端 → FastAPI API → PostgreSQL（生产目标，本地已验证）/ SQLite（开发）→ 华为云 MaaS。
原始 PDF 存于可配置目录（Docker 使用持久卷），数据库保存文件关联与逐页文本；原件不放入公开静态目录，只能经鉴权接口读取。

2、关键模块
• 材料与页码：PyMuPDF 优先，单次最多 20 页，支持页码范围；原页按物理页码渲染，保留整页文本查看。
• 知识地图：节点含能力目标、页码、原文依据；先修关系可确认/删除；课程共享与个人材料分权。
• 练习与证据：四选一判分；提交键唯一，重复提交不重复记分；NodeAttempt 记录作答；掌握度按不同题干累计并区分原题重做。
• 计划：按考试范围、日期和每日分钟预算生成任务；超出预算顺延并给出原因。
• 模拟考试：准备/已准备/进行中/已交卷状态；服务端计时；交卷幂等；结果返回答案、解析与出处。
• 助手：ask/hint/explain 三模式；提示禁泄露答案；讲述引用逐字校验，无有效引文时降级为“无法判断”；不写 NodeAttempt，不提升掌握度、不解决错题。
• 账号：UserAccount 数据归属与 AccountLogin 浏览器登录凭据分离；访客独立会话；退出/登录及时刷新面板。

3、数据与迁移
PostgreSQL 使用 UUID 主键、外键和 Alembic 迁移（当前 0001–0010）；SQLite 与真实 PostgreSQL 均已升级到 0010，历史数据保留。

4、验证与限制
真实 PostgreSQL + Compose + Nginx、真实 MaaS、桌面/手机浏览器、重启持久化均已验证；单进程补题锁限制保留，未引入 Redis 或多实例。
已实现/已验证与计划完成分开：ECS/RDS 云实例、公网 HTTPS、开源仓库、演示视频未完成。"""

SHOW = """本地实测截图（详见 docs/screenshots）：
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


shutil.copy2(SRC, DST)
doc = docx.Document(str(DST))
table = doc.tables[0]
assert len(table.rows) == 16
set_cell(table.rows[12].cells[1], APP_TECH)
set_cell(table.rows[13].cells[1], INTRO)
set_cell(table.rows[14].cells[1], TECH)
set_cell(table.rows[15].cells[1], SHOW)
doc.save(str(DST))

check = docx.Document(str(DST))
t = check.tables[0]
print("saved", DST)
print("rows", len(t.rows), "cols", len(t.columns))
print("team", t.rows[1].cells[1].text, t.rows[2].cells[1].text, t.rows[4].cells[1].text, t.rows[4].cells[2].text, t.rows[4].cells[3].text, t.rows[4].cells[4].text)
for idx in (11, 12, 13, 14, 15):
    print("row", idx, "chars", len(t.rows[idx].cells[1].text))
print("inline_shapes", len(check.inline_shapes))