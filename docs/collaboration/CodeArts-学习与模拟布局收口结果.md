> 协调者后续整合：本报告保留执行方交付时快照。后续严格编译、真实Asset/手机/HTTP验收及最终包以 [当前交付索引](../当前交付索引.md) 和 [整合验收](../安全登录创建幂等与原生布局交付验收.md) 为准；本报告未验证项不表示后续仍全部未做。

# CodeArts 学习与模拟布局收口结果（2026-12-07）

范围：`harmony/entry/src/main/ets/view/` 下 `MockPage.ets`、`PracticeTab.ets`、`StudyPointPage.ets`、`AssistantTab.ets`、`SourceTab.ets`、`NotesTab.ets`、`ReviewPage.ets`。未改公共 `AppStore/StudyApi/EntryAbility/AccountPage`、`OceanCompanion/HomeTabs`、Web/后端/迁移/根文档、签名与构建配置；未操作手机、未部署、未清数据、未读取凭据。

目标截图 `docs/screenshots/delivery-readiness/before/` 本轮尚未提供。用现有原生首页/专注截图和旧 Web 知识点截图做视觉语言核对：蓝白/淡彩、白卡、亮蓝主操作、12–16sp 层级可作为基准；目标学习/复习/模拟页没有当前真机截图，因此本轮视觉判断来自源码与实际 ArkUI 结构，不冒充截图验收。

## 编辑前确认的具体问题

- 练习和模拟选项都用固定 `height(46)` 的 `Button`；长选项文字会被截断，无法随内容增高。
- 知识点页标题与返回/状态挤在同一行并只允许一行，长标题过早省略；四个 Tab 仅 38 高，个人材料纳入按钮 34 高，触达偏小。
- 助手引文的“查看原页/收藏”只有 32 高，并与长引文同排，窄屏会挤压；输入框只有 placeholder，没有可见标签；历史重试 30 高。
- 笔记“编辑/删除”是 12sp 文本点击区，收藏按钮 36 高，保存 42 高；输入只有 placeholder；加载中/加载失败仍可能显示空态。
- 模拟首屏把 `examId`（UUID）直接当作“当前考试”；配置、准备、答题、结果层级弱；进行中固定 46 高选项会截断长选项，计时 24sp 偏弱。
- 复习页 API 已连接但加载失败时 `connected` 仍为 false，会误显示“还没有连接服务”，真实错误被掩盖；没有加载态、重试和正确的空态门控。

## 实际布局改动

### PracticeTab

- 选项改为带自定义内容的 `Button({ type: ButtonType.Normal })`：字母列 + 可换行 `Text`，最小高度 46、上下 padding 11，长选项自动增高，不再固定 46 截断。
- 题干 17/26 保持可读；提示按钮、收藏解析按钮提升到 44。
- 新增 `loadFailed`：首次读取题目失败显示“重新读取已保存题目”，失败时不呈现“生成一题”正常入口，避免把错误页当空页继续操作。

### StudyPointPage

- 头部分层：返回与状态行 → 标题（20sp，最多 2 行）→ 材料/物理页元数据；长标题不再和返回按钮抢同一行。
- 原文依据改为浅底整块，3 行后省略；四个 Tab 44 高、选中加粗/亮蓝、未选中淡蓝，识别更明确。
- 个人材料纳入/移出、首次重试/返回、非阻塞刷新重试均提升到 44。

### AssistantTab

- 增加可见标签“你的问题/你的讲解”，保留 placeholder 作示例。
- 模式切换、历史展开、发送、重试均提升到 44/46。
- 引文条目改为“引文文本 → 操作行”纵向结构；查看原页/收藏各 44 高、窄屏各占一行宽度，不再与长引文抢横向空间；无有效页码仍禁用。
- 回答/小结 15/25，分点与历史 13/20，长内容按宽度换行。

### NotesTab

- 增加“笔记内容/编辑笔记内容”可见标签；收藏本知识点、保存/取消、编辑/删除按钮均 44。
- 笔记正文 13/21；引文用浅底块包裹并换行；收藏/笔记标签改为小型淡彩徽标。
- 新增 `loading/loadFailed` 与请求序号：首次读取不再先显示空态；失败显示“重新读取笔记”；保存成功后刷新列表不清掉成功提示；页面重新出现可恢复加载。

### MockPage

- 新增 `examName`：从已获取的 `exams` 响应匹配当前 `examId`，配置页显示真实考试名；名称缺失时显示“已选择”，不再用 UUID 充当名称。
- 配置页拆为“当前考试卡 → 试卷设置卡（题数/时长分两行）→ 已有模拟卷”；只保留一个主操作“准备模拟卷”，已有卷为空时给明确空态，“打开”按钮 44。
- 状态分层：`preparing` 显示“正在准备试卷 + 已准备 x/y + 补齐按钮”；`ready` 显示“模拟卷已准备好 + 开始考试”；`draft` 显示独立时间卡（剩余时间 34sp、最后 1 分钟红色提示）或时间到重试卡；`submitted` 显示“本次得分”卡。
- 题号/单选题层级移到题干上方；选项改为最小 46、内容自增高的自定义按钮；上一题/下一题 44，交卷/重试 46，返回列表 44。
- 结果区只在 `submitted` 显示得分、对错、正确答案、解析和出处；答题中不提前泄漏正确项。空题卷有明确返回列表提示。
- 保留 `endBusy` 六处接线（`createPaper/openPaper/fillPaper/beginPaper/paperAnswer/submitPaper`）、`guard.endMutation` 六处、`visible` 生命周期、`viewGen` 与迟到响应守卫；未重写网络业务和 `createPaper`。

### ReviewPage

- 用 `hasService` 区分“没有连接服务”和“已连接但加载失败”；加载失败保留真实错误并显示 44 高重试，不再伪装成未连接。
- 增加加载态；空错题只在非加载、非错误时显示。
- 显示真实当前考试名（缺失时“已选择”，绝不显示 UUID）；未选择考试时禁用模拟入口并提示先选考试。
- 错题卡片题干 15/24、元数据 12/19，“练一题巩固”44；入口按钮 48；页面重新出现重置 disposed，迟到响应按序号丢弃。

### SourceTab

本轮保持上一轮已完成的请求守卫、失败重试与 PixelMap 释放逻辑，只纳入本轮七页静态回归，未回退。

## 验证（本机实跑，非设备）

```bash
node scripts/acceptance/study-layout-check.cjs
node scripts/acceptance/study-page-recovery-check.cjs
```

- 布局/不回退静态检查：**46/46 PASS，退出码 0**。覆盖七个 `.ets` 括号配平、逻辑段 TypeScript 语法解析（ArkUI `build()` DSL 排除）、长选项内容高度、44 触达、可见标签、模拟 examName、状态分层、结果不泄漏、Review 错误/空态分离，以及 `endBusy` 6、`guard.endMutation` 6、visible/viewGen/SourceRequestGuard/助手迟到守卫保留。
- 学习/助手恢复回归：**91/91 PASS，退出码 0**，证明本轮布局改动未回退上一轮的引用页码、失败重试与迟到响应行为。
- 目标截图未到；没有做视觉截图核验。没有运行原生编译/打包/签名、没有安装 HAP、没有操作设备或真实 HTTP；`build()` DSL 只做配平/结构断言，仍交由主协调者统一编译与真机验收。

修改文件 SHA256：

| 文件 | 字节 | SHA256 |
|---|---|---|
| MockPage.ets | 35142 | `174cb6f199bc01930eb56122885678209f6cdf5cc334196e84bfd8c2e0feaf44` |
| PracticeTab.ets | 14358 | `209977efcc22295348a09acfc8c09ca224f206a65468df507a683b05d327d5af` |
| StudyPointPage.ets | 12896 | `5cfc1f80c4a7401c2032960bd6f48208d7fc8f39e54be659f35fcc232b4500d9` |
| AssistantTab.ets | 13222 | `b0c013ce6377d3ebf33956361cd9dd3aae61e114167b8a0183969ce71ee90106` |
| SourceTab.ets | 4956 | `a4cca0afdd10fe97661cf08a0eb28eb81dc4fd52aa761d05d3b7cd0112c5d139` |
| NotesTab.ets | 9159 | `1a67bb11bfec3f0b883340c0bd2c4f5984d1780ffd5390cd1e77f485ee52912a` |
| ReviewPage.ets | 5881 | `0e982e99c8a4e336fa9924144fa3026dfa27806b132588f705e37cba8054e0ec` |
| 布局检查脚本 | 8650 | `fd82c7107586f33a02dacf8db026edc04502b0d790c2615184bad2e4c80f4533` |

## 未验证

- 未过 ArkUI 编译器；自定义内容 `Button`、`maxLines`、`constraintSize` 等需协调者编译确认。
- 未在 320/390vp 真机看长题干、长选项、长助手回答、长笔记与最大系统字体；无法证明按钮排布余量和换行后的实际高度。
- 未实际触发模拟准备/开始/交卷/结果、复习页 401/403/404 与无考试数据。
- 目标真机截图未到，不能把本轮表述为视觉验收通过。

## 剩余风险

- MockPage 结果区依赖 `items[itemIndex].correct_index`；已保留既有 `itemIndex` 校正，但异常卷数据仍需真机/后端联调确认。
- 复习页保留未使用的 `connected`/`busy` 状态以避免额外行为改动，后续可单独清理，本轮不扩大范围。
- 真机窄屏按钮文字可能仍因系统字体放大而换行；需协调者用目标截图确认是否再调整高度或文案。