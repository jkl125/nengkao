# 知识点投喂与陪伴偏好：数据/权限讨论（DSH）

**推荐方案**
投喂只读当前考试 `GET /api/exams/{eid}/map`：该接口已按权限剪枝（考试课程内 `share_status=confirmed` 的共享材料 + 本 session 经 `ExamMaterial` 纳入的个人材料），前端再筛 `in_scope && evidence_verified && evidence_quote` 非空，抽 1 条；卡面只回 title / quote / material_filename / page_no / node_id，点击走 study 原文，不弹自动推荐。投喂落 `CompanionEvent(type='feed', dedupe_key='feed:{node_id}:{YYYY-MM-DD}')`，借既有 `uq_companion_event_dedupe` 做服务端幂等，`created=false` 即今天已喂过；`GET /api/companion` 的 `milestones` 要排除 feed，另出 `feeds`（≤20）供回看；回看时按当前权限复核，材料被撤回就隐去原文，防止二次泄露。全程不写 attempts、掌握度、计划、成绩。

投喂端点的可见性必须服务端判：按 node 反查其材料，共享需 `confirmed` 且在可见考试课程内，个人材料需 `session_id=本会话`；不可见一律 404，不暴露存在性，也不接受前端传 quote。

偏好：`prefs.placement ∈ {global, ocean, hidden}`，读取时缺省 `ocean`（老数据 `{"motion":"standard"}` 自动兼容）；`PUT /api/companion` 必须与旧 prefs 合并后再存，现实现是整包覆盖，会丢 `motion`；未知键忽略，`quiet/hidden` 语义不动。考试作答中的临时避让只在前端，不落库，退出恢复。

**反对/风险**
把 feed 写进 companion_events 会污染里程碑列表并无限增长（每节点每天 1 行）：必须同步改过滤与条数上限；若协调者不接受改 `milestones` 语义，宁可不持久化，退回只做客户端按天去重。

**与 Claude 的分歧**
`/api/exams/{eid}/map` 现在并不返回 `evidence_verified`（`planning.py` 只给 `evidence_quote`），必须补；另外 localStorage 去重跨端不共享、清缓存即失效，我主张服务端幂等。其余（不写成绩、默认 ocean、只主动投喂）同意。

**后续文件**
`backend/app/planning.py`（补 evidence_verified）、`backend/app/b_api.py`（feed 端点、prefs 合并、milestones 过滤）、`backend/app/schemas.py`（CompanionFeedIn）、`backend/tests/test_contracts.py`。无表结构迁移。
