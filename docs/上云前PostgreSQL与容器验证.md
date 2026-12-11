> 2026-12-07 当前状态：SQLite/PostgreSQL 0017(head)，后端50 tests；安全持久登录、创建幂等及真机范围见 [当前交付索引](当前交付索引.md)。下方早期版本/测试表保留为历史记录，不代表已完成云部署。

# 上云前 PostgreSQL 与容器验证

日期：2026-12-05（初版 2026-12-04，补充模拟考试准备与 PDF 原页/掌握度 0009 复核）
状态：本地 Docker Desktop + 独立 PostgreSQL 16 + Nginx 实测通过。
本轮未创建收费云资源，未执行 Terraform apply；未输出数据库密码或 MaaS Key。

## 一、验证结论

| 项目 | 状态 |
| --- | --- |
| Docker Desktop / Docker Engine | **可用**，Linux 容器 |
| Docker Compose | **可用** |
| 独立 PostgreSQL 测试库 | **可用**，PostgreSQL 16 Alpine |
| 空库 Alembic 迁移到 0009 | **通过**（含模拟考试表、准备状态与 PDF 原件存储） |
| 前后端镜像构建 | **通过** |
| 镜像内 PyMuPDF / fonttools / psycopg | **通过** |
| Nginx 反向代理 / API health | **通过** |
| Cookie 会话 / PDF 上传 / 考试 / 练习 / 错题 / 助手 / 共享 / 双访客 | **通过** |
| 模拟考试准备/补题/开始/作答/交卷/幂等/并发/隔离 | **通过**（PostgreSQL 33/33；重启持久化 5/5） |
| PDF 原页预览与掌握度证据 | **通过**（PostgreSQL 11/11；重启后原件与证据 5/5） |
| 容器重启数据保留 | **通过** |
| 独立测试库 0003→0009 增量升级 | **通过** |
| 现有 SQLite 开发库 | **已增量升级到 0009，历史数据保留** |
| HTTPS 容器 / 公网部署 / Terraform | **未验证/未执行** |

## 二、Docker 环境

Docker CLI 实际位于：

`C:\Users\jkl\AppData\Local\Programs\DockerDesktop\resources\bin\docker.exe`

- Docker Engine：`29.10.1`，Linux x86_64，Docker Desktop `4.101.0`
- Docker Compose：`v5.8.1`
- 首次构建失败：`docker-credential-desktop` 不在 PATH；将 `resources\bin` 加入 PATH 后解决。
- Docker Hub 直连超时（`auth.docker.io` 不可达）；通过配置可访问的镜像源拉取 `python:3.12-slim`、`node:20-alpine`、`nginx:1.27-alpine`、`postgres:16-alpine` 并重命名本地标签后完成构建。
  - 这是本机网络/镜像源绕行，不代表所有环境都能直接访问 Docker Hub。

使用独立项目名 `nengkao-pgtest`，显式使用：

```bash
docker compose --env-file .tmp_pgtest.env \
  -p nengkao-pgtest \
  -f docker-compose.yml -f docker-compose.local.yml ...
```

- 未使用 HTTPS override，避免依赖缺失证书。
- PostgreSQL 使用独立卷 `nengkao-pgtest_pgdata`；现有 SQLite 不在容器内、未被触碰。
- 测试前端端口：`18080`。
- 临时数据库密码由脚本生成并写入被忽略的 `.tmp_pgtest.env`，未输出、未写入文档。
- `docker compose config --quiet` 通过；服务为 db/backend/frontend，启动后全部 healthy。
- `nginx -t` 通过；`/`、`/healthz`、`/api/health` 均 200。

## 三、PostgreSQL 迁移与镜像依赖

- 空 PostgreSQL 库经 `docker-entrypoint.sh` 执行 `alembic upgrade head`，`alembic current` → `0009 (head)`。
- 容器内依赖导入：
  - `pymupdf 2.2`
  - `fontTools 4.69.1`
  - `psycopg 3.2.13`
- 说明：本地开发环境 PyMuPDF 为 1.28.2；容器实际为 **PyMuPDF 2.2**（`importlib.metadata.version("PyMuPDF")`），两者均通过验收。`requirements.txt` 已锁定 `pymupdf==2.2`、`fonttools==4.69.1`、`psycopg[binary]==3.2.13`。
- 独立测试库 `nengkao_legacy_pgtest`：
  - `alembic upgrade 0003`
  - 插入 1 条 demo_sessions 旧数据
  - `alembic upgrade head`（至 0009）
  - 结果：`0003 → 0009`，旧 session 保留 1 条；验证后删除该独立库。
  - 不触碰主测试库与 SQLite。

## 四、完整 API 验收（经 Nginx：18080）

脚本：`run_pg_container_acceptance.py`
结果：**22 passed, 0 failed**

覆盖：

1. Nginx 下 HttpOnly Cookie 会话；
2. `/api/health` 与前端 `/`；
3. 创建个人考试、日期/每日时间/课程/范围；
4. 通过 Nginx 上传两页公式表，真实 MaaS 提取；
   - 耗时 **21.3 秒**（容器环境）
   - 10 个考点、9 条关系，全部引文核验；
   - 材料保持 `personal`；
5. 真实 MaaS 出题、答错判分、答对判分；
6. 错题进入已解决（`open=0 / resolved≥1`），考点状态变为 `mastering`；
7. 学习助手回答与页码引用；
8. 材料提交共享 + 确认共享；
9. 第二访客看到共享课程节点，状态为 `untested`；
10. 第二访客错题为 0，看不到个人考试。

截图：`docs/screenshots/pg-container-frontend.png`

可视化检查：页面正常渲染，出现“PG容器验收考试”和材料导入入口；无空白页/错误页。图像分析工具对长页面局部 OCR 可能不精确，关键数据以 API 结果为准。

## 五、容器重启持久化

重启 db/backend/frontend 后脚本：`run_pg_persistence_check.py`
结果：**12 passed, 0 failed**

保留确认：

- 个人考试、日期、45 分钟/天、考试范围；
- 材料、考点、`mastering` 状态；
- 共享 `confirmed`；
- 错题 `open=0 / resolved≥1`；
- 助手历史 2 条；
- 课程共享内容；
- 第二访客仍看到一致节点、未测状态与错题隔离；
- Nginx `/api/health` 正常。

### 模拟考试准备流程与 PDF 原页（0009 追加）

脚本：`run_pg_simulation_check.py`（经 Nginx 18080，落库 PostgreSQL）
结果：**33 passed, 0 failed**；重启后端容器后持久化复核 **5 passed**。

覆盖：新访客可用题量 0 → 预览 → 创建准备卷 → 未开始禁止作答/交卷 → 并发补题不重复 → 补足 3 题（真实 MaaS）→ 开始考试（服务端设截止、倒计时约 5 分钟）→ 重复开始不重置 → 作答/刷新一致 → 交卷计分（正确+错误+未答=3）→ 重复/并发交卷幂等 → 错题与考点状态更新 → 跨访客 404/未确认共享材料不可见 → 重启后试卷/分数/状态保留。
结果文件：`docs/screenshots/pg-simulation-prep-results.json`。

### PDF 原页与掌握度（0009 追加）

脚本：`run_pg_source_mastery_check.py`（经 Nginx 18080，落库 PostgreSQL）
结果：**11 passed, 0 failed**；重启后端容器后 **5 passed**。

覆盖：真实 MaaS 上传并保存原件 → 本人读取整份 PDF/第 2 页 PNG 原页 → 其他访客 404 → 不同题目答对 4 道后 `distinct_correct=4`、状态 `proficient`、依据含不同题目/原题重做 → 重启后原件与状态仍可读取（`pdfdata` 持久卷）。
结果文件：`docs/screenshots/pg-source-mastery-results.json`、`pg-source-mastery-restart-results.json`。

## 六、修复与发现

1. **Nginx 超时**：原 180s 小于 MaaS 300s，长 PDF 提取可能提前 504；已改为 **360s**（HTTP/HTTPS），并在容器内 `nginx -t` 通过。
2. **Compose/env 参数缺失**：补充 `MAAS_MAX_TOKENS`、`MAAS_REASONING_EFFORT`；镜像后端可用。
3. **Docker CLI/凭据助手路径**：Docker Desktop 安装在用户目录，需用绝对路径并把 `resources\bin` 加入 PATH。
4. **Docker Hub 不可达**：使用可访问镜像源拉取基础镜像；正式部署需配置可靠的镜像仓库/加速器。
5. **本地 psycopg 不可导入**：宿主 Python 3.15 限制；容器 Python 3.12 内 `psycopg 3.2.13` 已验证可导入并完成 PG 全流程。

## 七、SQLite 未受影响

开发库 `backend/nengkao_dev.db`：

- Alembic `0009`
- 历史材料、题目、作答、考试与共享数据保留（条数以当前库为准）
- 原有材料、题目、作答、考试和共享未修改。

容器测试只使用独立 PostgreSQL 卷。

## 八、未完成 / 未验证

- HTTPS 容器：`deploy/certs` 无证书，override 未启动。
- 公网部署、Terraform、云资源：未执行。
- 生产 PostgreSQL 高可用/备份/SSL：未验证；本地容器使用临时库。
- Docker Hub 镜像源绕行仅为本机网络方案，正式环境需固定镜像源并锁定关键依赖版本。
- 生产环境 MaaS Key 与数据库密码需通过部署环境/Secret 管理，未写入仓库或文档。

**影响**：本地 PostgreSQL、容器、Nginx、Cookie、真实 MaaS PDF、双访客隔离和重启持久化均已通过；上云前仍需补 HTTPS 证书、生产 PostgreSQL SSL/备份和正式镜像仓库验证。

日志：`docs/上云前验证日志.txt`
结果：`docs/screenshots/pg-container-results.json`、`pg-container-persistence-results.json`、`pg-container-ui-results.json`