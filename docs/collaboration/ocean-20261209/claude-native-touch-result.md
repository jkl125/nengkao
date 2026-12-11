# 全局陪伴层触摸/点击穿透修复结果

时间：2026-12-09 18:38（本机）
范围：只改 `harmony/entry/src/main/ets/view/GlobalCompanionLayer.ets`。未改 Web、后端、签名、SDK、依赖、权限、认证；未操作手机。

## 根因（按当前 SDK 语义）

1. 根节点全屏 `HitTestMode.Transparent` 是“空白透传”的必要条件，但它同时让本层与下层的 Navigation 进入同一次触摸测试；面板/鱼被点中时，下层卡片也会被收集并响应。
2. 面板原来的 `HitTestMode.Default` 只阻塞**同父兄弟节点**，不会阻塞跨层级、优先级更低的下层页面，因此不足以拦住“学习记录/专注统计”。
3. 当前 SDK 的 `ClickEvent` **没有 `stopPropagation()`**（`preventDefault()` 也仅支持 RichEditor/Hyperlink，其他组件调用会抛异常），所以不能靠 `onClick` 终止跨层命中；能终止冒泡的是 `TouchEvent.stopPropagation()`。
4. 精确匹配“自身+子节点响应、阻止低优先级兄弟/父节点”的 `HitTestMode.BLOCK_HIERARCHY` 自 API 20 起提供，而工程 `compatibleSdkVersion` 为 `5.0.5(17)`，故未使用，避免抬高最低 API。改用 API 11 的 `monopolizeEvents(true)`：本次交互只有先响应的组件可响应，窗口内其他组件（含下层卡片）不再响应。

## 实际改动

- 新增 `sealTouch(event: TouchEvent)`：局部调用 `event.stopPropagation()`（第 207–211 行）。
- 面板 7 个按钮（收起/摸摸/翻身/泡泡/呼吸/安静或恢复回应/隐藏）逐个增加：
  - `hitTestBehavior(HitTestMode.Block)`：自身响应，阻塞子节点/兄弟/祖先，形成按钮级局部拦截；
  - `monopolizeEvents(true)`：按钮先响应时，下层页面不再同时响应；
  - `onTouch(... this.sealTouch(event))`：终止触摸冒泡。
- 面板根 Column：保留 `HitTestMode.Default`（不能改 Block，否则会把内部按钮一起挡掉），增加 `monopolizeEvents(true)` 与 `onTouch(... sealTouch ...)`；面板空白处也在本层吃掉触摸，但作用域仅限 292vp 面板本身。
- 鱼体 Stack：增加 `hitTestBehavior(HitTestMode.Block)` 与 `monopolizeEvents(true)`；原有 `onTouch` 已 `stopPropagation`，拖动/单击/双击逻辑不变。
- 全屏根 Stack 仍为 `HitTestMode.Transparent`，未加任何全屏 `Block`/蒙层/`onTouch`；空白区域继续透传给下层滚动与点击。
- 拖动释放路径保持并确认：`TouchType.Up`、`TouchType.Cancel`、`onBlur`、`aboutToDisappear`、`onEnv`（后台/海洋页）均调用 `setDragging(false)`，同步清除 `oceanDragActive`。
- 未触碰 `visible()` 的 `ready/prefsLoaded` 读取、海洋页单鱼条件、位置归一化/夹紧/持久化逻辑。

## 构建与包

命令：
`powershell -NoProfile -ExecutionPolicy Bypass -File harmony/scripts/build.ps1`

结果：`BUILD SUCCESSFUL in 11 s 757 ms`（33 tasks，17 executed）。
仅保留两条既有告警：`EntryAbility.ets:11` 可能抛异常、`MapPage.ets:655 onScroll 已废弃`；无本次改动新增告警/错误。

最终签名包：
- 文件：`harmony/entry/build/default/outputs/default/entry-default-signed.hap`
- 大小：`3,894,213` 字节（2026-12-09 18:38:19）
- SHA-256：`9b769e550d2eb75138e09b64f3e52ed64dda60a9fd0948b940b6b59a2a9f19af`

未签名包（备用核对）：
- `entry-default-unsigned.hap`，`3,843,946` 字节
- SHA-256：`86873b469ee8afcf237b1735ff05b4e7a128eca0aa4d71bbb4375967721edeac`

已复读编译产物确认合入：7 处 `Button.hitTestBehavior(HitTestMode.Block)`，面板 `Column.monopolizeEvents(true)` + `Column.onTouch(...)`，鱼 `Stack.hitTestBehavior(HitTestMode.Block)` + `Stack.monopolizeEvents(true)`。

## 验证层级与未验证范围

已达到：源码静态复核 + ArkTS 编译 + HAP 打包/签名。**未达到真机运行验证**（按要求未操作手机）。

真机 eb4edf3c 待验收：
1. 今日页拖鱼后展开面板 → 点“摸摸”：应有摸摸反馈，且不再跳到 RecordsPage。
2. 7 个按钮逐个：收起/摸摸/翻身/泡泡/呼吸/安静(恢复回应)/隐藏，均只触发自身，不触发下层“学习记录/专注统计”等卡片。
3. 鱼单击展开、双击翻身、拖动换位；拖动中页面不滚动，抬起/取消/失焦后 `oceanDragActive` 释放。
4. 鱼与面板之外的空白区域仍能滚动和点击下层页面。
5. 面板空白/文字区域的点击不透传；多指触控未单独验证。
6. `compatibleSdkVersion` 17 设备上的运行行为未验证（当前实现只用了 API 11 的 `monopolizeEvents` 与 API 9 的 `HitTestMode.Block`，未使用 API 20 的 `BLOCK_HIERARCHY`）。

如真机仍有个别路径穿透，建议下一步仅在对应命中节点增加局部 `monopolizeEvents`/`Block`，不要改全屏根节点，也不要引入全屏挡滚层。

## 文件

- 修改：`harmony/entry/src/main/ets/view/GlobalCompanionLayer.ets`（唯一产品源码改动）
- 产物：`harmony/entry/build/default/outputs/default/entry-default-signed.hap`

到此停止，供协调者真机安装验收。
