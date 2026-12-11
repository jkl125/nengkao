# Claude Web 实施结果

## 文件
- 新增 `src/components/OceanWaves.vue`：三层 SVG 几何海浪、昼夜、减少/关闭动效停帧、后台暂停。
- 新增 `src/logic/companionPlacement.ts`：global/ocean/hidden 归一化（旧 hidden 保留）、账号+web+设备位置与边界夹紧。
- 改 `src/components/OceanCompanion.vue`：去位图海；知识泡泡追逐与投喂卡（标题/材料/物理页/原文、去学习/看原文）、空态/权限/失败重试；保留摸摸/翻身/饼干/泡泡/呼吸/安静/隐藏。
- 改 `src/components/StudyCompanion.vue`：全局鲸鱼跨页、手机可见、拖动/方向键/Escape、位置持久、切账号清理、模拟作答/交卷临时隐藏。
- 改 `src/App.vue`、`src/components/LearningRecords.vue`、`src/composables/useLearning.ts`：默认 global、三档范围、hidden 提交、投喂计数/最近投喂、固定 knowledge/feed DTO。
- 新增 `scripts/acceptance/ocean-20261209-web.cjs`；证据在 `docs/screenshots/ocean-20261209-web/`。

## 自查
- `npm run build`（vue-tsc+vite）通过。
- 用新 dist 经临时静态代理连本地 18080 真实后端跑真实 Chrome 验收：85/85 通过，8 张截图，无运行时错误。覆盖三层海浪实际移动/昼夜/减少动效、global/ocean/hidden、手机可见、拖动中阻止滚动且抬起恢复、位置刷新保留、知识投喂权限 404/重复幂等/受控 500 重试/深链、320/390 无横溢。
- 投喂只走固定 API，不写掌握度/成绩；未改后端、鸿蒙、experience.css、依赖。

## 注意
- 官方 18080 前端镜像仍需协调者用本轮源码重建后运行脚本；我方已完成真实 Chrome 自查，未部署容器、未操作手机，最终视觉与原生验收由协调者完成。
- 验收账号保留今日真实知识点投喂事件（陪伴互动，非学习成果）；脚本已尽量恢复原偏好与原当前考试。截图已遮账号名。
