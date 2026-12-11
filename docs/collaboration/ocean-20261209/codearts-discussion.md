# 鸿蒙方案讨论（CodeArts）

建议：新增 `AbstractWaveSea`，用 API17 Canvas 绘制三层正弦贝塞尔填充波浪，日夜两套色，`motion=standard|reduce|off` 控制帧率与振幅，`active/foreground` 启停；仅海洋页使用，避免全页面 Canvas 常驻耗电。知识气泡只取当前用户可访问节点 `{materialId,nodeId,title,pageNo,evidenceQuote}`，点击复用 study 路由；同一 nodeId 本次会话去重，不写作答、掌握度或成绩，重复投喂不计数。

全局伙伴：在 `Index` 的 Navigation 外再包一层 Stack 挂 `GlobalCompanionLayer`，鱼体与气泡命中，空白区域透传；通用化现有 `CompanionView`，保留摸摸、翻身、泡泡、呼吸、安静/隐藏与拖拽滚动互斥。设置 `companionScope=ocean|global|hidden` 存 AppStorage，考试/作答路由临时隐藏、退出恢复；`simQuiet` 继续复用。推荐默认 `ocean`，全局由用户显式开启。

风险：全局浮层可能与页面滚动/作答争抢触摸，三波浪持续动画也耗电；故 Canvas 仅海洋页、全局用轻量绘制，后台与减少动效停动画，鱼体只保留小面积命中。

最小契约：本轮不改后端与公共 API，只加 `AppStorage('companionScope')`、`AppStorage('companionPos')`；知识节点来自现有 `exams/map` 响应，如需 `companionEvent('knowledge_feed',{nodeId})` 必须幂等且不计掌握度，待后端确认。文件：`OceanCompanion.ets`、`CompanionView.ets`、`Index.ets`、`CompanionPage.ets`，新增 `AbstractWaveSea.ets`、`GlobalCompanionLayer.ets`、知识气泡视图；不改 SourceTab、AppStore/StudyApi/EntryAbility/AccountPage/HomeTabs/后端。