# 陪伴成长 · 知识投喂（DSH 结果）

范围：只改 `backend/app/b_api.py`、`backend/app/schemas.py`；新增 `backend/tests/test_companion_knowledge.py`、`scripts/acceptance/ocean-20261209-api.py`、本报告与同目录 `acceptance-api-results.json`。未动 models、planning、旧测试、前端、真实数据。

## 契约落地

1. `GET /api/companion`：`prefs.placement` 缺省 `global`，保留 appearance/motion/tone/quiet/hidden/milestones；新增 `feeds`（20 条，含节点/材料/物理页/日期/`source_available`）与 `fed_today_count`；feed 不进 milestones。
2. `PUT /api/companion`：prefs 部分合并；placement 只收 `global|ocean|hidden`、motion 只收 `standard|reduce|off`，非法 422。`placement=hidden` 自动 `hidden=true`；只改 hidden 时沿用原 placement。
3. `GET /api/companion/knowledge?exam_id=`：返回 `exam_id/items/fed_today_count/note`；item 为八个固定字段；只取考试范围（scope_titles 非空时）、`evidence_verified`、引文非空、`_note_permission` 可读的节点。无合格点 `items=[]` 并解释；考试不可见 404。
4. `POST /api/companion/feed`：服务端重验权限与范围，404/422 区分；`dedupe_key=feed:{node}:{北京时间日期}`，沿用 `CompanionEvent` 唯一键，`IntegrityError` 回滚后查重返回 `created=false`；只写 feed 事件，不写 NodeAttempt、掌握度或计划；feeds 回放按当前权限裁剪，来源失效给 `source_available=false`。

## 权限与幂等

- 本人材料全页可读；他人材料须 confirmed 且页在 `shared_pages`。测试用「考试归我、材料归他人」验证共享页边界（第 3 页被挡）。
- 日期由服务端北京时间判定，不读客户端时钟。
- 测试不建 public 考试（旧测试断言公共考试名单全等），改用 `exam_owner=自己`。

## 验证

- 单测 9 个全过。`pytest tests`：45 passed / 0 failed / 14 errors；14 个 error 全是 `tmp_path` 被沙箱拒绝（`WinError 5 … Temp\dsh-viIeH4\pytest-of-jkl`），不跑我的测试同样出现，属环境既有问题。
- 真实 HTTP：新代码隔离实例（18081 + dev 库副本 + 四类知识点夹具）29/29 通过，覆盖过滤、首次/重复投喂、feeds、prefs 合并与 422、404、掌握度不变。18080 的服务器启动早于改动、没有新端点，直接跑会 404，不作为结论。

## 未验证与提醒

- Web、原生接入与部署后复测不在我范围；18080 需重启才能拿到新代码。
- 环境残留：`backend/.pytest-tmp/` 空目录（沙箱拒绝删除）；库副本已删除，夹具数据随之消失。
- 未构建镜像、未操作设备、未读取 .env 或凭据。
