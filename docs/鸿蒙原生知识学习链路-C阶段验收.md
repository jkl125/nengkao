# 鸿蒙原生知识学习链路（C 阶段）验收

> 中文交付文档；当前总索引见 `docs/当前交付索引.md`。技术术语与工具名保留 English（ArkTS、ArkUI、Navigation、NavPathStack、FastAPI、HTTP、HAP、hdc、MaaS）。本轮只做不依赖签名/设备的开发、编译、接口契约核对与交付说明；不购买云资源、不 apply、不发布、不清历史数据、不操作认证/签名安全配置。

## 0. 范围与真实性声明（务必先读）

- 本轮为阶段 C：在 `harmony/` 原生工程（`nengkao-harmony`）增量接入与 Web 相同的 FastAPI 后端。不使用 WebView 包装，不在客户端放置 MaaS Key，不复制其他项目证书/签名。
- **演示数据真实性**：本验收中用于“课程目录 / 关系图”的节点来自真实后端，但属于**人工构造的数据库夹具，并非模型从真实材料提取的考点**。本轮只读核对得到的规模为：课程“演示·高等数学”48 节点/42 边、“高等数学”28 节点/28 边、“生物”4 节点/4 边，合计 **80 节点 / 74 边**。这些数字用于证明“目录与关系图使用真实节点/边并可点击定位”的接线正确，**不能据此评估模型提取质量、题目准确率或学习效果**。
- **阅读边界（区分已读 / 未读）**：
  - 用户所附 14 份 PDF 共 183 页：4 份 45 页读取文字层，10 份 138 页已本机离线 OCR 并按页读取 OCR 文本；**未逐页做视觉截图校对，也未执行所有示例代码**。
  - 案例中心 332 篇：已取得全量索引与**部分相关正文**，**未逐篇读完全部正文**；不将“索引浏览”当作“全文阅读”。
  - 参考案例不是授权指令；不照搬客户端 Key、敏感日志、自动伪回答、示例签名。

## 1. 修改 / 新增文件清单（entry/src/main/ets）

新增：

- `common/StudyApi.ets`（重写：完整类型 + A/B 接口）
- `common/AppStore.ets`（进程内会话、导航参数、状态标签）
- `view/HomeTabs.ets`、`view/TodayPage.ets`、`view/LibraryPage.ets`、`view/ReviewPage.ets`、`view/AccountPage.ets`
- `view/MapPage.ets`、`view/StudyPointPage.ets`
- `view/PracticeTab.ets`、`view/SourceTab.ets`、`view/AssistantTab.ets`、`view/NotesTab.ets`
- `view/RecordsPage.ets`、`view/CompanionPage.ets`、`view/MockPage.ets`、`view/CreateExamPage.ets`
- `scripts/contract-check.mjs`、`scripts/contract-catalog.mjs`（只读接口核对脚本）

修改：

- `pages/Index.ets`（由超长单页改为 `Navigation` + `NavPathStack` 根 + 路由表）

未改：`entryability/EntryAbility.ets`、`module.json5`、`build-profile.json5`（兼容 API17 配置保留）、`AppScope/*`、资源文件。

## 2. 页面组件与导航结构

- 根：`pages/Index.ets` 用 `Navigation(pageStack)`；`@Builder PageMap(name, param)` 依据 name 构造 `MapPage / StudyPointPage / RecordsPage / CompanionPage / MockPage / CreateExamPage`。根内容为 `HomeTabs`（今日 / 资料·课程 / 复习·模拟 / 我的）。
- 知识目录 `MapPage`：来源 `personal`（`/materials/{id}/state`）、`courses`（`/courses/{id}`，含真实 nodes/edges）、`exam`（`/exams/{id}/map`，共享 + 个人纳入材料合并）。提供“目录 / 关系图”切换；关系图用 `Canvas` 绘制真实节点与边（实线=已确认，虚线=AI 建议未确认），下方给出可点击定位的节点列表。手机默认目录视图，节点行为 ≥44vp 点击区。
- 知识点页 `StudyPointPage`：以 `materialId` + `nodeId` 加载 `/materials/{id}/state` 定位节点；顶部返回、面包屑（材料·页码）、状态；四个 Tab：练习 / 原文 / 助手 / 笔记。
- 返回栈：各 NavDestination 以 `stack.pop()` 返回；下层 `MapPage` 实例保留，筛选/搜索/列表与课程/材料来源自动恢复。原文/助手/笔记为知识点页内 Tab，不破坏页面栈。

## 3. 关键交互修复（逐条对应本轮重点）

1. **practice 打开即自动出题 → 已修复**：`PracticeTab.aboutToAppear` 只 `GET` 已有题目（`/api/materials/{id}/nodes/{nid}/questions`），无题时展示空状态与“生成一题”按钮；仅点击“生成一题 / 换一题”才 `POST` 生成。请求以 `seq` 序号隔离，过期/后台返回不写入其它节点。
2. **返回按钮直接回屏 → 已修复**：改用 `NavPathStack` 页面栈，不再依赖 `screen='main'`；PDF 原文改为知识点页内 Tab，返回不再固定跳某页。
3. **超长单页 → 已拆分**：`Index.ets` + 15 个 `view` 组件 + 2 个 `common` 模块；保留今日、资料/课程、复习/模拟、我的四级层级。
4. **共享只读鉴权**：原生全程不调用所有者专用 `/activate`；共享读取用 `/materials/{id}/state` 与 `/pages/{page}/preview.png`（后端校验共享页范围），课程/考试地图由后端合并“已确认共享 + 个人纳入”材料；模拟期间禁提示/讲解由后端规则保证。
5. **接入 B**：学习记录/结束小结（`RecordsPage`）、个人笔记/收藏（`NotesTab` + `RecordsPage` 检索，仅本人不公开）、伙伴设置（`CompanionPage`）；陪伴成长不写成绩/掌握度。无 MaaS Key；`Preferences` 只存服务地址与 UI 偏好；登录凭据仅进程内，重启需重登。

## 4. 构建命令与结果（真实编译证据）

- 环境：`D:/Program Files/Huawei/DevEco Studio`，SDK 26.0.1，兼容 API17（`build-profile.json5` 未改）。
- 说明：本机 PowerShell 5.1 直接 `-File scripts/build.ps1` 会因 UTF-8 中文注释被按本地代码页解析而报语法错（编码问题，非工程问题）。故使用与 `scripts/build.ps1` 等价的 hvigor 命令构建：

```
hvigorw --mode module -p module=entry@default -p product=default -p buildMode=debug assembleHap --no-daemon
```

- 结果：`BUILD SUCCESSFUL`（ArkTS 编译 + 未签名打包）。
- 产物：`entry/build/default/outputs/default/entry-default-unsigned.hap`
- 构建历史：首次 675400 bytes（02:07）；交付复核 690545 bytes（02:18:22）；阻塞复审修复 804541 bytes（10:47，SHA256 `f74aacd3…`）；**C 收口补充修复最终未签名 HAP 839309 bytes（2026-12-06 11:01），SHA256 `dc08c5fc715cc004c288b8db38202e14e2caeadf97ba0b41ffa462fa166374a9`**；未签名。构建通过 ≠ 可安装/设备渲染。
- 编译警告（非错误）：`EntryAbility.ets` / `StudyApi.ets` 有 “Function may throw exceptions. Special handling is required.” 提示（网络请求可能抛异常，已在调用点 try/catch）。无 ArkTS 语法错误。
- API17 兼容历史：早期 C 版本曾移除 HTTP `PATCH`、笔记编辑暂用“新建 + 删除旧条”；**2026-12-06 收口已改为 `PUT /api/notes/{id}` 兼容别名同 id 原位更新**（见第 11 节）。`animateTo` 弃用调用已随 Index 重写移除。
- 过程中真实出现并已修复的编译错误（保留以示真实）：`tabIndex` 与 `CustomComponent` 基类属性冲突（改名 `currentIndex`）、对象字面量需显式类型（补 `CompanionUpdate` 接口）、旧 Index 引用已删除方法（重写后消除）。

## 5. 接口契约核对（真实后端 127.0.0.1:18080，只读）

脚本：`scripts/contract-check.mjs`、`scripts/contract-catalog.mjs`（只读，**不 POST 出题，不触发模型生成**）。

`contract-check.mjs` 结果（本轮重新运行）：**8 PASS / 0 FAIL / 2 INFO**

| 端点 | 结果 | 说明 |
| --- | --- | --- |
| POST /api/session | PASS | HTTP 200 |
| GET /api/materials | PASS | HTTP 200，materials 数组 |
| GET /api/courses | PASS | HTTP 200，courses=6 |
| GET /api/exams | PASS | HTTP 200，exams=5，含 current_exam_id |
| GET /api/learning/records?days=7 | PASS | HTTP 200，today + days=7 |
| GET /api/notes | PASS | HTTP 200，notes 数组 |
| GET /api/companion | PASS | HTTP 200，含 nickname/quiet/hidden |
| GET /api/learning/end-summary | INFO | HTTP 409（当前无学习窗口，属可操作提示的预期分支） |
| GET /api/materials/{id}/state | INFO | guest 无本人材料，跳过（登录账号后可读） |
| GET /api/exams/{id}/map | PASS | HTTP 200，nodes/edges 数组 |

`contract-catalog.mjs` 结果（课程/考试真实节点边）：

- course 演示·高等数学：nodes=48 edges=42 materials=6
- course 高等数学：nodes=28 edges=28 materials=7
- course 生物：nodes=4 edges=4 materials=1
- 其余课程（地图空状态验收课程 / 演示·生物 / 线性代数）：nodes=0（空状态样例）
- 合计：courses=6，有数据课程=3，**nodes=80 edges=74**
- exams=5，mapNodes=108 mapEdges=102（多考试共享同一课程材料导致重复计数）

字段一致性：`StudyApi.ets` 中 `Material` / `MaterialState(nodes,edges)` / `Course` / `ExamMap` / `LearningRecords(today,days)` / `Notes` / `Companion` 的类型与后端响应字段一致。

**错误可复现与脱敏**：`StudyApi.request` 对非 2xx 仅读取后端 `{detail}` 文本（并保留 HTTP 语义，401 统一提示“登录已过期…”），不打印/回显 Cookie、token 或任何 Key；网络异常统一提示“网络不可用或服务地址无法访问，请检查服务地址与网络后重试”，**不静默回退到样例结果**。

> 注意：以上为接口连通性与字段契约核对，**不涉及模型出题**；接口通过率不等于模型准确率，也不等于学习效果提升。

## 6. 验证性质区分（避免混淆）

- 自动检查（2026-12-06 最新）：hvigor ArkTS 编译与未签名打包（`BUILD SUCCESSFUL`）；`static-check` 26/26、`c-extra-static` 20/20、`native-runtime-check` 14/14、`contract-loggedin` 13/0/1、`contract-extra` 10/0。早期 `contract-check` 的 8 PASS/2 INFO 只读核对为历史记录（见第 11 节）。
- 开发代理核对（本轮人工）：导航栈、接口路径、权限分支（不 `/activate`、共享页、模拟禁提示）、API17 兼容取舍（去 PATCH）之代码级检查。
- 真人复核：**未做**（无设备，无法设备端真机复核）。
- 历史验证 vs 本轮最新：80 节点/74 边是 A 阶段验收夹具 + 课程聚合口径，不是模型全部提取；本轮最新重新执行的是静态、无设备逻辑运行与登录态 HTTP 契约，未重新生成夹具、未在原生触发模型内容。
- 明确禁止：不得把接口通过率当作模型准确率或学习效果提升率。

## 7. 未完成 / 阻塞项（设备 / 系统 / 签名 / 网络）

- hdc（DevEco SDK 自带，Ver 3.2.0f）执行 `list targets` 返回 `[Empty]`，当前无连接设备；用户未提供选择设备型号与系统版本。
- 无本应用签名（未配置 `signingConfigs`，未复制 DshPhone 或其他项目证书）。
- 未做：真机/云手机安装、原生截图、后台/断网/上传/Cookie 的真机联调、原生视觉走查。
- Web 截图不能当作原生截图；未签名 HAP 不能当作可直接安装的正式包。
- 原生端未实测 MaaS 出题：后端 `/api/config` 显示 MaaS 已配置（base_url/api_key/model 均 true），但按授权本轮未在原生触发模型生成（且无设备）。

## 8. 待用户连接设备 / 配置签名后的准确步骤

1. 在 DevEco Studio 用本应用自己的 AGC 调试证书/Profile 配置 `signingConfigs`（或 `hap-sign-tool` 命令行签名）；不复制其他应用证书。
2. 连接鸿蒙手机/平板或云手机，确认 `hdc list targets` 有目标（或提供设备型号与系统版本）。
3. 安装并启动：`hdc install <signed.hap>` 后启动 bundle（或用项目设备工具执行 install/launch）。
4. 设备端验收清单：登录/访客迁移；共享课程与个人目录；节点跳转与返回栈恢复（课程/材料/筛选/列表位置）；PDF 共享页权限；笔记跨端恢复（materialId/nodeId/page/quote）；练习与助手；模拟期间禁提示；后台/断网恢复；伙伴安静模式。保存真实原生截图与执行日志。
5. 如做端到端模型验证：在原生点击“生成一题”触发后端 MaaS，如实记录真实响应/错误（含 HTTP 状态与脱敏原因），不做样例回退，不把单次结果当模型准确率。

## 9. 引用资料

- HarmonyOS Navigation / NavPathStack 官方文档：`https://developer.huawei.com/consumer/en/doc/harmonyos-references/ts-basic-components-navigation/`
- HarmonyOS Preferences 官方文档：`https://developer.huawei.com/consumer/cn/doc/harmonyOS-guides/data-persistence-by-preferences/`
- 阅读笔记与补读：`redesign-research/case-reading-notes.txt`、`redesign-research/related-case-addendum.txt`（含阅读边界）
- 代码内错误处理与不静默回退：`entry/src/main/ets/common/StudyApi.ets`

## 9. C 交付复核（c-delivery-review 10 项）

1. **主项目同步**：已将 `nengkao-harmony` 工作副本的源码/配置/README/构建脚本同步到 `C:/Users/jkl/Downloads/nengkao/harmony`；复制 `AppScope`、`entry/src`、`hvigor`、`scripts`、各 `build-profile.json5/oh-package/hvigorfile`，排除 `build/.hvigor/oh_modules/node_modules/local.properties/签名私钥证书`。相对路径 SHA256 对照 **41 文件，0 不一致**；未触碰 DshPhone 根工程、其 entry/build-profile 或签名。报告：`docs/screenshots/c-native-sync-report.json`。
2. **产物关联**（本轮最新）：未签名 HAP `C:/Users/jkl/Documents/deepseek-harness/default-workspace/harmony/DshPhone/nengkao-harmony/entry/build/default/outputs/default/entry-default-unsigned.hap`，839309 bytes，SHA256 `dc08c5fc715cc004c288b8db38202e14e2caeadf97ba0b41ffa462fa166374a9`；构建日期 2026-12-06 11:01；源目录同工作副本；DevEco SDK 26.0.1/API17 兼容；日志 `scripts/build-final.log`。此前 690545 / 804541 bytes 为更早历史产物，已被本轮取代。构建通过 ≠ 已安装/设备渲染，未签名 HAP 不等同可安装正式包。
3. **导航与出题动作**：原生 `PracticeTab` 打开只 `GET` 已有题，点击“生成一题/换一题”才 `POST`；`NavPathStack` 返回，原页/助手/笔记为知识点页内 Tab；`seq` 防旧请求串节点；共享只读走 `/materials/{id}/state`/预览，不走所有者 `/activate`。
4. **B 独立结果**：协调者最新 **b-ui-independent 9/9**（原 8 项 + SVG 实际停动画检查）、**b-independent 28/28**；CodeArts 历史 8/8 仅作历史，不替代最新 9/9。
5. **纪念中文标签**：Web `LearningRecords` 与原生 `CompanionPage` 均映射为“第一次整理笔记/第一次完成作答/继续学习/主动休息/回来继续”，未知类型显示“学习纪念”，并带本地日期；不直接暴露 `first_note` 等枚举，不写成绩/掌握度。
6. **设备/签名限制**：hdc 无目标，用户未提供型号/系统；未做真机/云手机安装、原生截图、后台/断网联调；未复制其他项目证书，未操作系统认证或签名弹窗。
7. **版本口径**：当前 SQLite/PostgreSQL **0015**、pytest **43**；不把旧 0013/40 当当前版本；云部署仍仅准备，未购买/未 apply/未发布。
8. **既有原生入口**：核对 `StudyApi.ets` 仍有 PDF 上传（multipart/页码 152–161）、创建考试/材料纳入（129/128）、模拟列表/创建/补题/开始/答题/交卷（175–181）及相关页面；本轮新重构未静默删除这些入口。
9. **上下文收藏**：Web `NodePractice` 可收藏本题解析（ref_type=explanation）、`MaterialAssistant` 可收藏助手回答（ref_type=assistant）、原文页可收藏引文（ref_type=quote）；原生 `PracticeTab`/`AssistantTab` 同步提供收藏。后端收藏去重纳入 `ref_type+body` 快照，避免不同回答同引文误判；模拟交卷前不展示解析收藏；不增加模型调用。
10. **A 并发/笔记错误**：`StudyPointPage.refreshPoint` 增加 `seq` 与当前 materialId/nodeId 双校验，旧请求不写回新节点；`NotesPanel` 读取失败显示错误与“重试”，删除失败可见，表单输入保留。

最新复跑：`pytest` **43 passed**；`npm run build` 成功；A `full-check.cjs` **18/18**；B `b-ui-independent.cjs` **9/9**、`b-independent.cjs` **28/28**；原生 `BUILD SUCCESSFUL` 并生成上述未签名 HAP。
## 10. C 阻塞复审修复（本轮，对应 c-blocking-review.txt）

> 同一原生工程内的增量修复；以下为源码 / 静态 / HTTP 契约层面的证据。当前无设备，**不冒充真机复现或原生截图**。

1. **P0 导航根容器**：`NavDestination()` 共 7 处——MapPage / StudyPointPage / RecordsPage / CompanionPage / MockPage / CreateExamPage 六个目的页各自以 NavDestination 为根（“组件内根”，官方允许），另 Index.NotReady 提供未知路由空状态；均绑定 onShown/onHidden。静态检查确认 `count=7`，不再以“编译成功”当作可显示证明（未设备验证，见限制）。
2. **P0 登出/身份**：`AppStore.logout()` 不再吞错——服务端撤销失败时 `api=undefined`、清身份、`authGen++` 并抛出明确错误（明确“本机已清、服务端尚未确认撤销”；当前没有可撤销旧断网 token 的 Web 会话管理功能，旧 token 不因重新登录再退出而被撤销；联网后可重试退出，但不假称已撤销）；成功时保留服务端换发的新访客 Cookie。连接失败 `failConnect()` 同样清实例/身份/缓存。全局 `authGen` 广播：页面据此清考试/材料/笔记/伙伴缓存并按新身份重载；隐藏页旧请求用代次比对丢弃。
3. **P1 考试选择与参数**：`TodayPage.chooseExam` 调用 `/api/exams/{id}/select` 后再拉 `/plan`，不再被 `current_exam_id` 覆盖；无考试清 `minutes/budget`；`Index.PageMap('mock')` 传 `MockParam`；MapPage 个人材料“纳入当前考试”使用当前考试。
4. **P1 生命周期/草稿**：MapPage `onShown` 刷新但保留筛选/视图/滚动；StudyPointPage 四 Tab 常驻（Visibility）保留未提交选项/助手输入/笔记草稿；头部 status 由练习作答回调 `refreshStatus` 重读服务端 state；SourceTab 按 active 按需加载并在异步前后校验 `seq/gen/disposed`、`release` PixelMap；练习 hint/发送/加载加代次与销毁校验。
5. **P1 陪伴**：新增 `CompanionView` 浮层——摸摸/投喂动效、可结束的 3 分钟休息、安静陪伴、收起/唤回；tone 配色、motion 控制动效、模拟中安静；CompanionPage 保存后 `bumpCompanion` 首页即时刷新；两个 Select 用索引保留已加载值；与 Web 同账号同 `/api/companion`；不写成绩/掌握度、不自造宠物/不复制上游素材。
6. **P1 引用/题目质量**：AssistantTab 逐条引用收藏使用对应 `citation.page_no`（跨页不错绑）；Question 识别 `quality_status/quality_note`，rejected/needs_review 明确标注且不当作正常新练习、历史可看；PracticeTab“收藏解析”快照含题干/正确项/解析。
7. **P1 模拟后台/返回**：MockPage 为 NavDestination，onShown 先请求服务端剩余与状态再启停计时、onHidden/销毁清理计时器；到期仅尝试一次提交（离线不无限重试）；保留未答/交卷二次确认与准备不计时；模拟中 `setSimQuiet(true)`。

**本轮验证证据（与设备 UI 分开记录）**

- 构建：`BUILD SUCCESSFUL`；HAP 839309 bytes / 2026-12-06 11:01 / SHA256 `dc08c5fc…74a9`（见第 4 节）。
- 静态/逻辑检查：`scripts/static-check.mjs` **26 PASS / 0 FAIL**（NavDestination=7、无 PATCH/WebView/Key、无 `/activate`、考试选择、退出清实例、引用页码、模拟校准等）。结果 `scripts/static-check-result.txt`。
- 真实登录态 HTTP 契约：`scripts/contract-loggedin.mjs` **13 PASS / 0 FAIL / 1 INFO**。覆盖 auth/status 已认证、`POST /exams/{eid}/select` 后 `current_exam_id` 生效、同考试 plan、课程“演示·高等数学”真实 48 节点/42 边、`learning/records(days=7)`、`notes`、`companion` PUT/GET 同账号持久；`end-summary` 409 为预期分支。结果 `scripts/contract-loggedin-result.txt`。
- **探针账号说明**：未提供既有账号凭据，脚本在本地后端注册探针账号 `contract_probe`（密码不回显、不写入文档）用于登录态契约；未删除历史数据、未影响其他账号。接口通过率不代表模型准确率或学习效果。
- 同步：源码已同步到 `C:/Users/jkl/Downloads/nengkao/harmony`，`entry/src`、`scripts`、`README`、`build-profile.json5` 经 `diff -r` 逐字节一致；未触及 DshPhone 根工程其他部分。

**仍存在的限制**：hdc 无设备、未提供型号/系统、无本应用签名；未做真机安装、原生截图、后台/断网、上传与 Cookie 的真机联调。未签名 HAP 不是可安装正式包。以上为源码/静态/HTTP 契约层面的验证，不等于设备端 UI 验收通过。
## 11. C 收口补充修复（c-extra-checks；native-runtime 5/8 → 14/14 全通过）

1. **A 退出清凭据**：`StudyApi.logout` 失败时清除本机 Cookie 并抛错，当前实例不能再携带旧账号 Cookie 请求（native-runtime “Failed remote logout cannot retain the active local account credential” 由 fail→pass）；`AppStore.logout` 失败文案改为“本机已清除、服务端尚未确认撤销”，移除不存在的“Web 修改密码/退出全部设备”指引；成功保留服务端换发的新访客 Cookie。连接/账号切换经 `authGen` 清考试/材料/笔记/伙伴缓存，隐藏页旧请求按代次丢弃。
2. **B 材料纳入真实入口**：资料页每个个人材料、知识点页（personal 来源）均有“纳入/移出当前考试”与已纳入/未纳入及结果反馈，使用同一当前考试；保留 MapPage 入口。`contract-extra` 实测 enroll=200、考试地图可见、unenroll=200。
3. **C 画布命中**：MapPage 关系图改为 3 列网格（最小间距、字号 11vp、80 节点不重叠），Canvas `onClick` 命中就近圆点 `handleTap` 直接打开稳定 `materialId/nodeId`；目录仍为默认。下方列表仅作辅助，不再作为“图上可点”的唯一证据。
4. **D 原位编辑**：`StudyApi.updateNote` 使用 `PUT /api/notes/{id}`；`backend/app/b_api.py` 为同一更新处理器增设 PUT 兼容别名（本地后端镜像重建，`PUT` 由 405→422 表示路由存在），规避 API17 的 since26 PATCH 枚举；NotesTab / RecordsPage 改为原位更新，失败不产生重复/半编辑。`contract-extra` 实测：PUT 同 id、保留 created_at/page_no/ref_type、正文更新、记录数 before=0→after=1（不新增）。
5. **E 收藏快照/引用**：PracticeTab 收藏解析含题干/全部选项/正确答案/解析/原页引用；AssistantTab 逐条引用收藏按对应 `citation.page_no`，无引用时明确“无引用”，不假绑当前页。
6. **F 纪念与休息**：笔记保存成功触发 `first_note`、作答成功触发 `first_answer`/`learning_event`（真实成功后调用服务端确认，失败不伪造成长）；CompanionView 以明确 `restUntil` 截止时间计时，模拟开始暂停、模拟结束/唤回按截止时间恢复或结束，不卡倒计时；hidden/tone/motion/安静即时生效。
7. **G 既有入口**：PDF 选择/页码上传、创建考试、材料纳入/移出、模拟准备/开始/交卷/计时入口与历史数据保留，未静默删除。

**本轮复跑证据（与设备 UI 分开记录）**

- 构建：`BUILD SUCCESSFUL`；HAP 839309 bytes / 2026-12-06 11:01 / SHA256 `dc08c5fc715cc004c288b8db38202e14e2caeadf97ba0b41ffa462fa166374a9`；日志 `scripts/build-final.log`。
- 无设备逻辑（实际转译执行原生 common 模块 + NetworkKit 适配真实 PostgreSQL）：`native-runtime-check.cjs` **14 PASS / 0 FAIL**（原 8 项 + 新增 updateNote/PUT/同 id/跨身份 404 等 6 项；scope 明示“Not native UI/device testing”）。结果 `native-runtime-results.json`。
- 静态/逻辑：`scripts/static-check.mjs` **26/26**；`scripts/c-extra-static.mjs` **20/20**（画布命中/网格、enroll、updateNote PUT、纪念、restUntil、无 PATCH/WebView/Key 等）。
- 真实登录态 HTTP 契约：`scripts/contract-loggedin.mjs` **13 PASS/0 FAIL/1 INFO**（探针账号 `contract_probe`）；`scripts/contract-extra.mjs` **10 PASS/0 FAIL**（演示账号 enroll/inMap/unenroll、PUT 同 id、created/page/ref 保留、记录不增）。结果 `scripts/*-result.txt`。
- 同步：`scripts/sync-report.mjs` 相对路径 SHA256 **52 文件 0 mismatch**；README 等逐字节一致；未触碰 DshPhone 根工程其他部分。

**仍存在的限制**：hdc 无设备、未提供型号/系统、无本应用签名；未做真机/云手机安装、原生截图、后台/断网联调。未签名 HAP 不是可安装正式包；以上为源码/静态/无设备逻辑/HTTP 契约验证，不等于设备端 UI 验收通过，也不代表模型准确率或学习效果。
