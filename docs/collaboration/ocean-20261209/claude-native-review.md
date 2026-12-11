# 原生真机全局鱼不显示复核（只读，2026-12-09 18:10）

结论：`GlobalCompanionLayer` 的可见分支在冷启动时被永久“冻结”，根因是 ArkUI 依赖收集失败，不是服务端 placement/hidden。

## 决定性根因

1. `visible()` 首项是 `AppStore.ensureApi()`，读的是普通对象字段，不是可观察状态；`api` 由 undefined 变为实例时不会通知 UI。
2. 更关键的是 `&&` 短路：首项初始为 false，后面的 `placement/hidden/simQuiet/appForeground/oceanPageActive/navDepth` 一次都不会被读取，ArkUI 的 If 元素因此没有登记任何状态依赖。之后 authGen 的 `@Watch` 会执行 `load()/apply()`，但写回的恰是与默认值相同的 `global/false/小考/calm/standard`，不产生脏标记；进出海洋页触发的 `onEnv` 也只会把 `panelOpen/dragging` 设为原本的 false。于是 If 永不重算，整个会话都不显示鱼，切海洋再回今日也相同。这也解释了“今日数据正常、只有鱼没有”：TodayPage 的 `onAuthChange` 会改 `@State connected` 等，触发了自身刷新。

## 建议修复（供 CodeArts）

- 推荐在 AppStore 增加显式可观察 `apiReady`：所有 `this.api = ...` 与置空处同步 `AppStorage.setOrCreate('apiReady', api !== undefined)`；GlobalCompanionLayer 增加 `@StorageLink('apiReady') apiReady` 并作为 `visible()` 首项。
- 最小改法：`visible()` 先无条件把所有依赖读入局部变量（authGen/placement/hidden/simQuiet/appForeground/oceanPageActive/navDepth），再计算布尔；并在 `onAuth` 中赋一个 `@State ready = AppStore.ensureApi() !== undefined` 触发首次刷新。不能只修 AppStore 读取却保留短路顺序。
- 验证：force-stop 冷启动→等“已恢复登录”→不切页直接查 `global-companion-fish`；再查今日/资料/学习三个 NavDestination；最后海洋往返。临时日志只打 `(ready, placement, hidden, simQuiet, fg, ocean, depth)`，验收后删除。

## 次要风险

- `Index.aboutToAppear` 每次创建都重置 `companionPlacement/companionHidden` 为 global/false，页面重建时会在 GET 返回前覆盖已有偏好，可能闪鱼或短暂违背 hidden；建议删除这类业务初始化，交给恢复结果/本地缓存单一来源。
- `load()` 失败时保留当前显示，而初始 placement=global：用户本已 hidden 但网络失败仍会显示鱼；失败时宜按最近持久化偏好或暂不显示。
- `loadPosition` 的旧 x/y 兼容分支若在真实 `onAreaChange` 前执行，会拿默认 390×844 做 `rememberNormalized`，随后按真实尺寸比例重算，旧绝对位置会漂移；建议加 `sizeKnown`，拿到真实 area 后才归一化。
- `navDepth` 靠 300ms 轮询，海洋页 push NavDestination 时全局鱼会延迟出现，验收时注意。

## 海浪/投喂生命周期

- 真实阻塞：呼吸休息中投喂知识点时，`onKnowledgeFed` 不结束休息，而 `tick` 在 `restUntil > 0` 时提前 return；标准动效下鱼不会追气泡，最长阻塞 3 分钟。若期间离开海洋页，timer 停止，返回后还要先走 endRest，反馈可能永远看不到。建议 `onKnowledgeFed` 先 `endRest()`，或让 `tick` 在休息分支前处理 food/knowledgeBubble。
- 投喂面板在舞台下方，Scroll 未绑定 Scroller，成功后不会滚回海舞台；用户停在面板处时追逐/气泡在屏幕外，只能看到面板内文案。建议成功后滚回舞台顶部，或在面板内提供可见的追逐/结果区。
- reduce/off 下 `target()` 立即 eat，反馈即时；AbstractWaveSea 的 start/stop 在切页/前后台均有清理，未见阻塞。

## 备注

本报告写入时 CodeArts 正在修改 GlobalCompanionLayer、CompanionPrefsStore、KnowledgeFeedPanel（18:07–18:08 有新版本），以上以 18:10 左右源码为准；未改任何产品源码、未构建、未操作设备。
