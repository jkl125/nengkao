# 能考（Nengkao）—— 基于个人知识地图的 AI 备考助手

> 第十一届华为 ICT 大赛 · 中国创新赛 · 赛题1：基于华为云产品打造 AI 创新应用

能考面向高校课程复习与自主备考，把「材料中的考点、原文依据、练习、错题、复习安排与模拟考试」串成一个闭环：导入 PDF 即可在知识地图中点选考点、回看原页，通过练习、分层提示与“我来讲一遍”检验理解，系统再依据作答证据与可用时间安排复习，并给出学习小结与下一步建议。

## 复现与演示

- [部署指导](docs/部署指导.txt) 和 [使用手册与演示路线](docs/使用手册与演示路线.txt)
- [自研学习计划 Skill](codearts/skills/nengkao-study-planner/SKILL.md) 和 [两份复习计划的对照样例](docs/学习计划对照样例.md)
- [知识地图关系示例](docs/showcase/web-point-relations.png)

在项目根目录使用 Python 3 运行以下命令。第一条只使用标准库，第二条需先安装后端依赖。两条命令均无需云端密钥。

```bash
python codearts/skills/nengkao-study-planner/scripts/generate_plan.py codearts/skills/nengkao-study-planner/diagnosis.json
python backend/demo_local.py
```

## 核心功能

- **PDF 按页导入与原页追溯**：对有文字层的 PDF 逐页提取，核验页码与原文引文，点选考点可回看原页。
- **可导航知识地图**：材料总览 — 当前考点 — 先修与后续知识的局部关系图。
- **练习 · 分层提示 · 我来讲一遍**：区分“独立答对 / 提示后答对 / 重做”，学习建议不直接记为掌握。
- **证据驱动复习计划**：结合错题与已确认的先修关系，在给定时间预算内安排任务，超预算任务顺延而非静默超支。
- **模拟考试**：两阶段组卷与题目质量状态（ok / needs_review / rejected）。
- **学习记录与专注统计**：今日练习、近 7 日趋势、学习小结；题数去重，专注暂停时间不计入有效时长。
- **原创伙伴「小考」**：抽象海浪「小考的海」、可拖动伙伴与带原文依据的知识投喂；陪伴记录不影响成绩与掌握度。
- **账号与数据隔离**：账号 / 访客模式、跨设备恢复、多课程与考试共享、个人材料纳入与数据权限隔离。

## 技术栈

| 层 | 技术 |
|---|---|
| Web 前端 | Vue 3 + TypeScript + Vite |
| 移动端 | HarmonyOS ArkTS / ArkUI（原生，非 Android 套壳） |
| 后端 | FastAPI + SQLAlchemy + Alembic |
| 数据库 | SQLite（本地）/ PostgreSQL（含华为云 RDS for PostgreSQL 16） |
| AI 能力 | 华为云 MaaS（OpenAI 兼容 Chat Completions） |
| 部署 | Nginx + Docker Compose |
| 开发平台 | 华为云码道 CodeArts + 自研 `nengkao-study-planner` Skill |

## 功能展示

> 截图来自开发期 Web / 鸿蒙验收记录，界面数据为验收账号，非真实学习成果统计。

### Web 端（Vue 3）

<table>
  <tr>
    <td align="center" width="33%"><img src="docs/showcase/web-today.png" width="100%"><br><sub>今日 · 学习总览</sub></td>
    <td align="center" width="33%"><img src="docs/showcase/web-materials.png" width="100%"><br><sub>资料与材料导入</sub></td>
    <td align="center" width="33%"><img src="docs/showcase/web-knowledge-map.png" width="100%"><br><sub>可导航知识地图</sub></td>
  </tr>
  <tr>
    <td align="center" width="33%"><img src="docs/showcase/web-study.png" width="100%"><br><sub>学习页 · 原页与学习助手</sub></td>
    <td align="center" width="33%"><img src="docs/showcase/web-practice.png" width="100%"><br><sub>练习与作答</sub></td>
    <td align="center" width="33%"><img src="docs/showcase/web-mock-exam.png" width="100%"><br><sub>模拟考试</sub></td>
  </tr>
  <tr>
    <td align="center" width="33%"><img src="docs/showcase/web-focus.png" width="100%"><br><sub>专注 · 计时统计</sub></td>
    <td align="center" width="33%"><img src="docs/showcase/web-records.png" width="100%"><br><sub>学习记录与小结</sub></td>
    <td align="center" width="33%"><img src="docs/showcase/web-companion.png" width="100%"><br><sub>小考的海 · 知识陪伴</sub></td>
  </tr>
  <tr>
    <td align="center" width="33%"><img src="docs/showcase/web-courses.png" width="100%"><br><sub>课程与考试</sub></td>
    <td align="center" width="33%"><img src="docs/showcase/web-account.png" width="100%"><br><sub>账号与数据隔离</sub></td>
    <td align="center" width="33%"></td>
  </tr>
</table>

### 鸿蒙原生端（ArkTS / ArkUI）

<table>
  <tr>
    <td align="center" width="16%"><img src="docs/showcase/native-today.jpeg" width="100%"><br><sub>今日</sub></td>
    <td align="center" width="16%"><img src="docs/showcase/native-records-summary.jpeg" width="100%"><br><sub>学习记录与小结</sub></td>
    <td align="center" width="16%"><img src="docs/showcase/native-records-trend.jpeg" width="100%"><br><sub>近 7 日趋势</sub></td>
    <td align="center" width="16%"><img src="docs/showcase/native-review.jpeg" width="100%"><br><sub>复习</sub></td>
    <td align="center" width="16%"><img src="docs/showcase/native-focus.jpeg" width="100%"><br><sub>专注</sub></td>
    <td align="center" width="16%"><img src="docs/showcase/native-ocean.jpeg" width="100%"><br><sub>小考的海</sub></td>
  </tr>
</table>

## 目录结构

```
backend/         FastAPI 后端、Alembic 迁移、pytest
src/             Vue 3 前端源码
harmony/         鸿蒙原生应用（ArkTS / ArkUI）
deploy/          部署配置（nginx、docker .env.example、证书占位）
docs/            设计与验收文档
scripts/         验收与工具脚本
Dockerfile       前端多阶段构建
docker-compose.yml / docker-compose.local.yml / docker-compose.https.yml
```

## 快速开始

### 前端（Web）

```bash
npm ci
npm run dev      # 本地开发
npm run build    # 类型检查 + 构建
```

### 后端

```bash
cd backend
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env          # 填写 MaaS 等服务端配置，保持 DATABASE_URL 未设置可用 SQLite，切勿提交
alembic upgrade head
uvicorn app.main:app --reload
```

### 本地一键（Docker，含 PostgreSQL）

```bash
cp .env.local.example deploy/.env   # 填写 POSTGRES_PASSWORD 与 MaaS 配置
docker compose --env-file deploy/.env -f docker-compose.yml -f docker-compose.local.yml up -d --build
```

## 配置说明

- 所有密钥通过环境变量注入，示例见 `backend/.env.example` 与 `deploy/.env.example`。
- **请勿提交** `backend/.env`、`deploy/.env`、证书私钥与任何真实 API Key（仓库已在 `.gitignore` 中排除）。
- MaaS 采用 OpenAI 兼容接口：`MAAS_BASE_URL` / `MAAS_API_KEY` / `MAAS_MODEL`；`glm-5.3` 建议 `MAAS_MAX_TOKENS=2000`、`MAAS_REASONING_EFFORT=low`。
- 数据库连接：`DATABASE_URL=postgresql+psycopg://USER:PASSWORD@HOST:5432/nengkao?sslmode=require`。

## 华为云部署（可选，使用华为云 Skills）

借助华为云码道 CodeArts 与 `auto-deploy`、`huawei-iac` 等 Skills 可完成云上部署：

1. 开通 ECS（Ubuntu 22.04）与 **RDS for PostgreSQL 16**（同 VPC 私网）；
2. 用 Docker Compose 部署 Web 后端与 Nginx，配置 `deploy/.env` 的 `DATABASE_URL` 指向 RDS；
3. 初始化数据库后由 Alembic 迁移到最新版本；
4. 通过公网访问做冒烟验证（`/api/health`、`/api/config`）。

> 说明：本项目在开发期完成过一次 ECS + RDS 的云上部署与 HTTP 冒烟验证，演示后按需销毁；正式使用请自行准备域名与 HTTPS 证书，并遵守云资源计费与安全规范。

## 测试与验收

- 后端：`cd backend && python -m pytest -q`（使用本地测试库）。
- 前端：`npm run build`。
- 在项目根目录执行 `node scripts/acceptance/recall-chart-20261214.mjs` 验证页面交互，需使用 Windows 和脚本指定路径下的 Chrome。
- 这些均为**功能验证**，不等同于模型准确率或提分效果。

## 边界与说明

- 扫描件 OCR、主观题批改、大规模教学效果评估不在当前已完成能力范围内。
- 第三方学习资料的版权与许可由使用者自行确认，请勿将受限材料用于分发。
- 界面中的测试数据来自验收账号，非真实教学成效统计。

## 团队

中国矿业大学 **CUMTCS**：指导老师 孙彦景；队员 蒋康乐、杜长烘、许天赐。

## 许可证

本项目基于 [MIT License](LICENSE) 开源。
