# Web 视觉与交互讨论

**推荐方案**
- 海浪：OceanCompanion 内拆出 OceanWaves.vue，三层 SVG path（远/中/近）用 CSS 错相平移，叠长周期昼夜渐变；静止时仍有层叠轮廓，不靠粒子装饰。减少动效或偏好关闭时停帧，只保留静态波面与明暗层级；不用全屏 canvas/模糊，移动端阴影降级。
- 知识投喂：仅用户主动点“投喂”时，从当前考试 map 的 in_scope 且 evidence_verified 节点抽一条。卡面＝考点标题＋原文摘录（≤80 字，可展开）＋材料名/页＋“去学会”。不自动弹、不按时间刷新；同一节点 24 小时只出现一次；点击只导航到 study 原文，不写作答/掌握度，也不发 companion 事件，避免刷假成果。
- 全局鲸鱼：prefs.placement 三档 global/ocean/hidden，默认 ocean（保守、少打扰）。App 传给 StudyCompanion；global 时各页显示，考试 draft 自动隐藏（沿用 focused），退出恢复。拖拽沿用 dragScrollGuard，只拦截拖拽过程中的滚动；位置按视口归一化存储，resize 重夹；上边 70、手机下边 84 避导航。键盘：Tab 聚焦、方向键微移、Enter 摸摸、Esc 收面板，仅鲸鱼聚焦时接管方向键。
- 设置：LearningRecords“小考设置”加三选一 radio 与一句说明，复用 PUT /api/companion，不新增页面。

**反对/风险**
真实海底换成抽象波浪后，画面可能显空、与原创鲸鱼割裂；知识气泡若主动推送会打断学习，并让投喂看起来像刷学习量。缓解：卡片只在主动投喂时出现、按节点去重、只读引用；波浪保留景深与昼夜对比，不做无意义闪烁。

**最小数据/接口契约**
只读复用 GET /api/exams/{eid}/map 的 node 字段：id、title、page_no、evidence_quote、evidence_verified、material_id、status、in_scope。前端 localStorage `nengkao:knowledge-fed:{eid}:{nid}` 存时间戳做 24h 去重。PUT /api/companion 扩展 prefs.placement 枚举，后端无迁移，无新增接口与成绩写入。

**后续文件范围**
新增 src/components/OceanWaves.vue、src/logic/companionPlacement.ts；修改 OceanCompanion.vue、StudyCompanion.vue、App.vue、LearningRecords.vue。不改后端表与既有学习数据。
