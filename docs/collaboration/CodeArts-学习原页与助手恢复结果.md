# CodeArts 学习原页与助手恢复结果（2026-12-07）

> 以下保留该应用交付时的报告。协调者随后做了实际接线修正、编译与安装；当前源码哈希、验证口径及尚未设备验收的范围，请以 `docs/拖动滚动冲突与协作恢复验收.md` 与 `docs/screenshots/drag-scroll/final-source-hashes.json` 为准。

范围：`StudyPointPage.ets`、`AssistantTab.ets`、`SourceTab.ets`（复核后追加授权），以及仅服务这些页面的 `StudyPageRecovery.ets`、`SourcePageRecovery.ets`。未改 `StudyApi.ets`、`AppStore.ets`、OceanCompanion/HomeTabs/App.vue 等受保护文件，未改 API 路径、后端、迁移、构建与签名，未改 Root 负责的鱼文件与 Claude 的 `MockPage`；未部署、未操作手机、未启动容器、未读取或输出凭据。

## 实际改动

### `SourceTab.ets`（复核追加）

- 失败后显示具体原因，并保留当前 `materialId/pageNo`；只要不在加载中且没有图片，就显示“重试加载原页”或“加载原页图片”，不再失败后把重试入口藏掉。
- `materialId`、`pageNo`、`authGen` 均加 `@Watch`；任一变化先递增请求序号、释放旧 `PixelMap`、清旧提示，再按当前身份/页重新加载。
- `active=false` 与 `aboutToDisappear` 使请求失效并释放 `PixelMap`；`aboutToAppear` 重置 `disposed`，重新出现且无图片时恢复加载。
- 成功、像素图创建、catch、finally 全部通过 `SourceRequestGuard` 判定；旧页/旧材料/旧账号/隐藏页的迟到结果被丢弃，旧请求的 catch/finally 不会改新页的消息或加载态。
- 首次加载无服务时显示可恢复提示，不留在假加载中。

### 新增 `view/SourcePageRecovery.ets`

- `SourceRequestToken` 固定请求的 `seq/materialId/pageNo/authGen`。
- `SourceRequestGuard.begin/invalidate/isCurrent` 管理原文请求生命周期；`sourceResultCurrent` 由成功、失败和收尾共用，避免三处判定不一致。

### `AssistantTab.ets`

- 复核补充：引用无有效物理页码时“收藏”按钮同样禁用（此前只有“查看原页”禁用），并保留原有 `favCitation` 内部的页码复核。

### 上一轮已完成（仍有效）

- `StudyPointPage.ets`：路由/服务端页码归一；首次失败“重试 + 返回目录”、刷新失败非阻塞提示与重试；换账号清旧引用；隐藏失效旧请求、返回重置状态。
- `AssistantTab.ets`：忙态防重复发送；发送/历史/收藏校验账号、材料+节点与请求序号；失败保留输入与模式可重试；空回答、`supported === false`、历史失败明确提示；无有效引用页码不打开/不收藏。

## 验证（本机实跑）

命令：`node scripts/acceptance/study-page-recovery-check.cjs`

- 结果：**91/91 PASS，退出码 0**（2026-12-07）。
- 行为测试使用真实转译后的 `SourceRequestGuard` / `sourceResultCurrent` 驱动乱序 Promise，覆盖：
  - 原文失败后应用错误、保持无图；原页原页码重试成功后应用图片并清错误。
  - 旧页慢响应 + 新页快响应：新页先应用，旧页迟到结果被丢弃，像素保持新页。
  - 换账号迟到响应被丢弃，新账号结果生效。
  - `active=false` 失效后在途请求被丢弃，不产生图片、不残留加载态。
  - 旧页迟到失败不污染新页消息。
- 辅助模块经 esbuild 真实转译；`StudyPointPage`、`AssistantTab`、`SourceTab` 逻辑剔除 ArkUI `build()` DSL 后用 TypeScript 解析无语法错误；`SourcePageRecovery` 直接解析通过；全部 `.ets` 通过括号/字符串/注释配平。
- 源码结构与行为断言覆盖：三个页面的身份/页码守卫、原文页重试入口、原文失败/隐藏释放 PixelMap、收藏按钮页码条件、未改 API 路径。

修改文件 SHA256：

| 文件 | 字节 | SHA256 |
|---|---|---|
| StudyPointPage.ets | 12241 | `68df62a203ec61f46e88990a13dbefae8c5f3c22a82df0572185e0dcda406f66` |
| AssistantTab.ets | 12673 | `ae7a42038929e1e089144c9a70a1bc1269475c3c8dbb63d1bad58078159c354b` |
| SourceTab.ets | 4956 | `a4cca0afdd10fe97661cf08a0eb28eb81dc4fd52aa761d05d3b7cd0112c5d139` |
| StudyPageRecovery.ets | 2546 | `61215f54833406eb189f789f0c23cacc84eda2848b9d73af5fe587b14e6511dd` |
| SourcePageRecovery.ets | 1835 | `bc269103f2d406ad20494693f95f41affbf45b63db3cccf2704b111b944e0045` |
| 验收脚本 | 18535 | `7c21c4c1d7f155f16343c3789dac0e9048fab136ae89fff3d8a44deb8ca78ce6` |

## 未验证

- 未运行原生编译/打包/签名，未安装 HAP，未做真机/模拟器与视觉核验；`build()` DSL 只做配平检查，未过 ArkUI 编译器。
- 未对真实服务触发 401/403/404、无原件、共享页码越界和模拟考试关闭提问；行为测试是真实守卫逻辑 + 模拟 Promise，不是设备或真实 HTTP 验收。
- 长引用换行、窄屏按钮排布、最大系统字体未看截图。

## 剩余风险

- `StudyApi.preview` 仍把非 200 原页失败统一为“原页不可用或不在共享范围（状态码）”，未细分 401；本轮按要求未改公共 API，建议后续由协调者决定是否在公共层细分文案。
- 原页是否真正遵守共享页码仍由服务端现有权限校验决定；客户端未绕过，也未伪造放行。
- 页面复用/可见性切换依赖 ArkUI 实际生命周期；代码已覆盖 `active`、`dispose`、身份与页码变化，但仍需原生运行复核。