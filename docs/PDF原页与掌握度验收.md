# PDF 原页预览与掌握度证据验收（2026-12-05）

本文件记录「能考」本轮两项能力的实现与验收：**PDF 原页预览**与**基于不同题目证据的掌握度判断**。保持既有账号、材料、作答、考试、错题、计划与共享数据；未创建/删除云资源，未执行 Terraform apply，未输出密码、Cookie、令牌或 MaaS Key。

## 一、PDF 原页预览

### 1. 存储与关联

- 上传 PDF 时保存原始文件到可配置目录：`PDF_STORAGE_DIR`（默认 `backend/storage/pdfs`）。
- 数据库 `materials` 新增 `source_key`、`source_size`、`source_saved_at`，并沿用 `sha256` 作为文件摘要关联。
- Docker 通过 `pdfdata` 持久卷挂载到 `/app/storage`，`PDF_STORAGE_DIR=/app/storage/pdfs`；容器重建/重启后原件保留。
- 原件目录不在公开静态目录（Nginx 只服务 `dist/`），只能经鉴权接口读取。

### 2. 接口（均按材料可见权限校验）

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/materials/{mid}/source` | 返回整份原始 PDF（inline），本人或已确认共享可见 |
| GET | `/api/materials/{mid}/pages/{page}/preview.png` | 用 PyMuPDF 渲染指定**原 PDF 物理页**为 PNG |
| POST | `/api/materials/{mid}/source` | 材料所有者补传原件：**sha256 必须与材料记录一致、页数必须一致**，否则 409，不误绑 |

- 旧材料无原件时返回 404「原件不可用」，前端明确提示并允许所有者重新提供。
- 页码沿用原 PDF 物理页码；导入第 15–17 页后，引用第 16 页打开原文件第 16 页。

### 3. 前端

- 新增 `src/components/PdfPagePreview.vue`：弹窗展示原页 PNG，标题「PDF 第 N 页」，同时提供「打开原始 PDF」页锚点；加载失败显示「原件不可用或无权查看」，所有者可重新上传（按摘要/页数核对）。
- 接入位置：材料考点详情、共享课程考点详情、单题练习解析、错题/原题重做出处、学习助手引用（含当前页与每条 citation）。
- 保留原有「查看该页原文」整页文本查看。

## 二、掌握度证据

### 1. 规则（简单可解释）

- 统计按**不同题目**（以规范化题干去重，兼容同一题干被重新生成的不同题目 id）。
- 最近一次答错 → `needs_improvement`（待加强，保留历史）。
- 不同题目累计答对 ≥3 道 → `proficient`（较熟练）。
- 不同题目累计答对 1–2 道 → `mastering`（正在掌握）。
- 同一题反复答对只算同一道题，另计「原题重做答对次数」作为补充证据。
- 单题练习与模拟考试共用同一 `NodeAttempt` 汇总规则；模拟复用已做题不会重复增加独立题目数。
- 旧作答数据（`NodeAttempt`）可直接纳入统计，无需回填。

### 2. 输出字段与展示

- 节点状态新增：`distinct_questions`、`distinct_correct`、`redo_attempts`、`redo_correct`、`last_outcome`，并保留 `last_practiced_at`、`recent_*`、`statusRule`。
- 依据示例：「最近一次答错；不同题目答对 3/4 道；原题重做答对 3 次；待加强」。
- 材料考点详情与共享课程考点详情展示：最近练习时间、不同题目作答/答对数量、原题重做次数、最近一次对错、状态规则。
- 复习计划任务的 `basis`/`reason` 引用不同题目与原题重做证据，说明为什么安排当前任务。

## 三、数据结构与迁移

- 新增 `backend/alembic/versions/0009_material_pdf_source.py`：`materials.source_key/source_size/source_saved_at`（可空，兼容旧材料）。
- SQLite 开发库与 PostgreSQL 测试库均增量升级到 **0009 (head)**，历史材料/作答/错题/共享数据保留。

## 四、验收结果（如实标注）

> **数据来源：真实 MaaS（glm-5.3）** 用于公式表/长讲义解析与题目生成；原页预览使用服务端 PyMuPDF 渲染原始 PDF。

### 1. 后端测试（SQLite）

- `pytest`：**30 passed**。
- 新增覆盖：
  - 原件保存、整份 PDF 读取、单页 PNG 渲染；
  - 个人原件隔离、确认共享后可读；
  - 摘要不一致 409 不绑定；旧材料无原件 404；所有者重传恢复；
  - 同题多次答对只算 1 道、不同题累计 3 道→较熟练、相同题干重新生成不重复计数、近期再次答错→待加强并保留历史。

### 2. 真实浏览器（桌面 + 手机）

- 脚本：`run_pdf_source_mastery_acceptance.mjs`（`playwright-core` + 本机 Chrome 无头）。
- 结果：**37/37 通过**；结果文件 `docs/screenshots/pdf-source-mastery-results.json`。
- 覆盖：公式表原页（含分式/上下标/求和）、长讲义第 15–17 页引用打开第 16 页、个人/共享/他人权限、旧材料缺原件提示与重传、题号证据（同题重复/不同题/模拟复用/近期答错）、计划依据、手机与桌面弹窗、错题重做与模拟卷回归。
- 截图：`pdf-source-formula-desktop.png`、`pdf-source-calculus-page16.png`、`pdf-source-mobile.png`、`mastery-evidence-desktop.png`、`mastery-needs-improvement-desktop.png`、`mastery-evidence-mobile.png`、`pdf-source-legacy-missing.png`、`pdf-source-legacy-restored.png`。
- 图像核验：对上述原页截图做视觉分析，确认弹窗标题为题述物理页码，分式/上下标/求和等数学排版清晰可读，桌面与手机弹窗无裁切。

### 3. 真实 PostgreSQL（Compose + Nginx）

- 脚本：`run_pg_source_mastery_check.py`（经 18080，落库 PostgreSQL）。
- 结果：**11/11 通过** —— 真实 MaaS 上传（原件可用）、本人读取整份/单页、其他访客 404、4 道不同题目答对后 `distinct_correct=4`、状态 `proficient`、依据含不同题目/原题重做、最近练习与结果。
- 重启后端容器后：**5/5 通过** —— 原始 PDF 与第 2 页原页仍可读取（卷持久化）、掌握度证据与状态保留。
- 结果文件：`pg-source-mastery-results.json`、`pg-source-mastery-restart-results.json`。

### 4. 回归

- 账号浏览器验收 **27/27**；PG 基线 **22/22**；PG 模拟考试关键流程 **33/33**；PG 重启持久化 **12/12**。
- 材料练习、错题重做、模拟卷交卷、账号隔离与历史数据均未受影响。

## 五、限制与未完成（如实）

- 掌握度是**可解释的学习依据汇总，不是对学生真实能力的精确测量**；不做心理测量意义上的能力估计。
- 原页预览依赖服务端 PyMuPDF 渲染；截图为 PNG，未提供文本选择/搜索。
- 长讲义范围内可能没有恰好第 16 页的考点，验收按实际范围内节点页码验证物理页映射（本次为第 16 页）。
- 并发补题/交卷仍为单进程内存锁；多 worker/多实例部署需外部锁。
- 浏览器验收使用 `playwright-core` + 本机 Chrome 无头，**未使用 Playwright MCP**。
- 未创建云资源、未执行 Terraform apply；公网部署与生产 RDS 未验证。

## 六、复现命令（本地）

```bash
# 后端（SQLite）
cd backend && python -m pytest -q
MAAS_TIMEOUT=300 python -m uvicorn app.main:app --host 127.0.0.1 --port 8000

# 前端
npm run dev        # http://localhost:5173
npm run build

# 浏览器验收（需先运行 legacy 样例准备脚本）
python run_pdf_legacy_prepare.py
node run_pdf_source_mastery_acceptance.mjs

# 真实 PostgreSQL（nengkao-pgtest 栈，Nginx 18080）
python run_pg_source_mastery_check.py
# 重启后端容器后
python run_pg_source_mastery_check.py --verify
```