# 文字操作 · DSH 分工：原生地图 / 资料

日期：2026-12-09 · 执行者：DSH（lead）· 白名单：`MapPage.ets`、`LibraryPage.ets`

## 1. 范围与结论

- 只改了 2 个文件，均为整文件重写（同文件内不再有旧胶囊写法残留）：
  - `harmony/entry/src/main/ets/view/MapPage.ets`（492 → 672 行）
  - `harmony/entry/src/main/ets/view/LibraryPage.ets`（309 → 516 行）
- 未改：`mapRelations.ets` 及任何算法、`AppStore`/`StudyApi`/公共 Store/API、后端、数据、共享与掌握度规则、签名配置、依赖、权限；未读 `.env*`/credentials/Cookie；未构建、未安装、未做设备操作、未用 Git、未碰云资源。
- 目标达成：次要动作全部改为**真实 Button + 透明底文字**（44vp 触达），Tab 改为**文字 + 2px 短底线**，页面边距统一 20，标题层次按 26 / 19 / 16 / 13–14 / 12 分角色；保留按材料分组 + 当前考点直接先修/后续、实线/虚线建议语义、开关、稳定 `nodeId` 跳转与返回焦点；未退回全图毛线团。

## 2. 设计判断（为什么这样改）

旧版的问题不是缺样式，而是**每条动作都被做成同权重的彩色块**：返回、目录/关系图、搜索、状态筛选、纳入考试、查看关系、展开全部、进入学习——8 处蓝色胶囊/浅蓝色满宽块并列，视线没有落点，且卡片套卡片（外层浅灰面板 + 内层浅蓝卡 + 白色关系卡）把“当前考点是什么、下一步点哪里”埋掉了。

本轮按 Operate（完成任务）模式收敛：

- **一个状态只留一个视觉主动作**：地图页只有当前考点的「进入学习」是实心主按钮（46 高、圆角 10）；资料页只有「选择 PDF 并导入」是实心主按钮。其余动作一律透明底，靠字色（`#365FC1` / `#45659A`）、44vp 高度和按下反馈保持可点感，不做成裸文本。
- **层次靠字号角色 + 留白，不靠加框**：列表改用“白卡内多行 + `Divider` 1px `#EDEFF4`”的目录结构，行内标题 16 medium、元信息 12、原文 12 单行省略；组标题 14 medium 只做分组键，不再给每组套一张卡。
- **语义色只留给状态与建议**：状态仍用 `statusColor()`（较熟练 `#157F63`、正在掌握 `#2F7E9A`、待加强 `#AF5B4A`、待独立验证 `#B07A2A`、未测 `#748B7A`）；AI 建议保持暖色 `#87621E` + 虚线边框 `#C7AE80`，已确认关系用实线 `#C3CDDB`——线型 + 文案 + 颜色三重区分，不靠颜色单通道。
- **保留资料色**：PDF 角标 `#EDE7F6` 底 + `#5B4B85` 字，资料卡不全白化。

Token 全部取自 `DESIGN.md` 既有值：primary `#365FC1`、canvas `#F6F7FB`、ink `#26344B`、secondary `#626F84`、divider `#E2E6EE`（列表内分隔用更浅的 `#EDEFF4`）、control 圆角 10、主按钮 46 高。

## 3. MapPage.ets 逐项改动

**头部与导航**

- `Button('← 返回')`：默认实心胶囊 → 透明底、14 号、`#45659A`、44 高、左内边距 0，与右上的元信息（12 号 `#626F84`：`N 个考点 · 真实数据` / 加载时 `正在读取…`）同行，靠 `Blank()` 分开。
- 标题：18 号单行 → 26/34 Bold `#26344B`、可两行省略（长考试名/课程名不再被截成一行中的一小段）。
- 目录 / 关系图：两个 `layoutWeight(1)` 蓝色胶囊 → `Button(){Column{Text 15 + 20×2 底线}}`，`ButtonType.Normal`、透明、`stateEffect(true)`、高 44；选中 Bold `#26344B` + `#365FC1` 底线，未选 `#6B7789` 无底线。点击仍只写 `this.view`。

**筛选区**

- 搜索框：默认灰胶囊 → 白底 44 高、圆角 10、14 号、`#7C8798` placeholder；`Select` 固定 120 宽、13 号，与搜索框同高白底，避免“灰胶囊 + 灰胶囊”双块。
- 搜索行现在只在无错误（`!this.msg`）时出现，错误态不再和筛选器叠在一起。

**按材料分组的目录（view 0）**

- 仍是“按材料分组 + 组内全部节点”，但每组从“标题 + 多张独立白卡”变成“组标题行（材料名 14 medium `#4D5A70` + `N 个` 12 `#6B7789`）+ 一张白卡内多行”。
- 节点行：标题 16/23 medium 可两行；第二行 `状态 · 第 N 页`（12 号，状态用状态色）；第三行原文 12 单行省略 `#7C8798`；行尾 `›`。整行可点，`stateStyles` 按下 `#F2F4F9`；关系卡 / 当前卡 / 材料行各自保留 `map-relation-*` / `map-current-point` / `map-material-*` 节点 id。
- 组间距 28，页内边距 20 / 上下 16 / 32。

**关系图（view 1）**

- 未选材料时：`按材料浏览关系`（19 Bold）+ 13 号说明（“先选择一份材料，展开后只看当前考点的直接关系。”），材料行 = 材料名 16 + `N 个考点 · N 个已导入页` 12 + 右侧透明 `Button('查看关系')`；整行按下 `#F2F4F9`。
- 选中后：`← 全部材料` 由浅蓝满宽块改为透明文字 Button；材料名 16 + 12 号 meta。
- 「当前考点」由“小标签 + 21 号标题 + 满宽主按钮”改为：12 号 Select label + 全宽 44 高 Select（14 号）+ 当前考点卡（`#EAF0FD`，标题 21/30 Bold、13 号 `状态 · PDF 第 N 页`、`进入学习` 46 高 / 圆角 10 主按钮，不再是默认胶囊）。小标签删除，避免与 Select 上方的“当前考点”重复出现两次。
- `显示 AI 建议（未确认）` 保持原生 Switch（`selectedColor #365FC1`），说明 13 号 `#4D5A70`，无外框。
- 先修 / 后续关系：仍逐条列出直接关系（不做全图），每条 = 置信标签（12 号）/ 标题 16 medium / `状态 · 第 N 页`（12）/ 跨材料时补材料名（12）；卡片白底圆角 10，实线 `#C3CDDB` 或虚线 `#C7AE80`。箭头 `Path` 现在用 `justifyContent(FlexAlign.Center)` 真正居中（旧版靠内层 Column 默认居中，视觉上偏左一列）。
- 「展开/收起本材料全部知识点」由浅蓝满宽块改为透明文字 Button（14 号 `#365FC1`，44 高），展开后的节点列表复用目录行样式。
- 底部说明 12 号 `#6B7789` 保留原句。

**四态**：加载 14 号文本；错误列（`无法打开这个目录` 19 Bold + 原因 13 红 + 透明 `返回`）；空态 14 号说明；正常两视图。`Scroll` 的 `onScroll` 回写 `scrollY`、`onShown` 重取（`fetch(true)` 保位）全部保留。

## 4. LibraryPage.ets 逐项改动

- 标题 `资料与课程` 26/34 固定（旧版用 `fontWeight` 缺省），副标题 13 号两行内；页面边距 20 / 上下 16 / 32。
- 三个分段（我的资料 / 课程 / 考试地图）：三个 `layoutWeight(1)` 蓝灰胶囊 → 与地图页同构的文字 Tab（15 号 + 2px 短底线），`Row({ space: 20 })` 左对齐。
- **新增加载态**：`busy && !connected` 时显示“正在读取资料…”，避免首次进入把“正在加载”误读成“未连接”。`!connected` 的引导句保留。
- 我的资料：搜索框改白底 44 高；`收起 / 导入资料` 由实心按钮改透明文字；上传面板改为单张白卡（16 padding，`导入 PDF` 15 medium + 12 号说明 + 两个 40 高页码输入 + 46 高 / 圆角 10 主按钮），不再“面板套输入框套按钮”。
- 「当前考试：X」与“个人材料纳入后与当前考试共用预算，无需共享给他人。”降到 12 号说明层；`enrollMsg` 12 号，成功绿 `#4F7A5C`、失败红 `#AF5B4A`（旧的恒绿已修正）。
- 资料卡：从“色块 + 标题 + 底部整条实心按钮”改为“48×62 PDF 角标（`PDF` 12 medium + `N 页` 12）+ 标题 16 两行 + `N 个考点 · N 页` 12 + `›`”，底部独立行只放状态 12 号 + 透明 `移出/纳入当前考试`（44 高，`enabled(!busy && !!currentExamId)`）；整卡按下 `#F7F8FC`，`›` 与行点击区域一致。
- 课程 / 考试地图：`已确认共享 N 门课程`、`N 个考试` 作为 13 号组标题，下面是白卡内分隔行（`courseRow` 为 16 号课程名 + 13 号简介；`examRow` 为 16 号考试名 + 12 号 `关系图 · 目录` meta），末尾 `›`。去掉了行内独立的蓝色“关系图 / 目录 ›”文本和底部常用操作行。
- 底部全局 `msg` 12 号：`导入完成…` 绿、其他红（旧的恒绿已修正）。

## 5. 保留项（逐条对照）

- 所有 `onClick` 源动作：返回、两个 Tab、纳入当前考试、查看关系、全部材料、关系行聚焦、进入学习、错误返回、展开/收起、三个分段、导入资料、选择 PDF、资料卡、移出/纳入、课程行、考试行——共 17 处 `.onClick(`（地图 10 / 资料 7），无删减。
- route 参数：`openNode` 仍走 `pushPathByName('study', p)`，`p` 含 `nodeId`/`nodeTitle`/`pageNo`/`materialId`/`courseId`/`examId`/`tab: 'practice'`/`source`，并保持 `personal: this.param.source === 'personal'`（个人材料默认私密口径不变）。
- 守卫与幂等：`AppStore.authGen` 代次校验、`disposed`、`loading`/`busy`/`enrolling` 与 `enabled` 联动、`fetch(preserveScroll)` 保位、`chooseGraphMaterial`/`focusRelation` 状态收敛、`MapNode`/`Node` 到 `UNode` 的映射（`material_filename`/`legacy_point_id` 兜底）均未改。
- 稳定跳转与聚焦：`graphFocus`/`graphLinks`/`graphOptions`/`graphIndex` 的计算不变；`id('map-current-point')`、`id('map-material-*')`、`id('map-relation-*')` 全部保留。
- 建议线型、AI 建议开关、先修/后续方向箭头、按材料分组——语义与顺序完全不变，只换了呈现。

## 6. 运行过的检查

在 `C:\Users\jkl\Downloads\nengkao\harmony` 下执行（纯 `node:fs` 字符串断言，不触发构建）：

| 命令 | 结果 |
| --- | --- |
| `node scripts/static-check.mjs` | 26 PASS / 0 FAIL，exit 0 |
| `node scripts/c-extra-static.mjs` | 20 PASS / 0 FAIL，exit 0 |

其中与本分工直接相关的断言：`MapPage 绑定 onShown`、`LibraryPage 有纳入/移出入口`、`MapPage 关联考点聚焦并有明确学习入口`、`MapPage 材料分组与直接关系替代全量网格`、`MapPage 打开节点携带稳定 id 与 personal`。注意两个脚本按 `harmony/` 为 cwd 解析路径，在仓根直接跑会 ENOENT。

另外做了三项静态自检（脚本未入库，仅本轮使用）：

1. 括号平衡：MapPage 672 行、LibraryPage 516 行，`{}`/`()`/`[]` 均为 0 差值。
2. `this.<name>` 引用 vs 声明：两文件分别 48 / 33 处引用，除组件基类自带 `this.getUIContext()` 外无未声明标识符（即无重命名遗留）。
3. 成员使用：MapPage 39、LibraryPage 26 个字段/方法全部仍被引用，无“删了界面留下死状态”的孤儿。

## 7. 未验证项 / 风险（请协调者构建时确认）

1. **未做 ArkTS 编译**（本轮禁止构建），以下写法是按 `hmos-arkui-develop-skill` 的 API 规则手写的，需一次真编译确认：
   - `Button(){ ... }` 带子组件的透明按钮 + `.type(ButtonType.Normal)` + `.padding()` 组合（MapPage `viewTab`、LibraryPage `segTab`）。
   - 行级 `.stateStyles({ normal: {...}, pressed: {...} })` 内联块：共 5 处（MapPage `nodeRow`、`materialPickRow`；LibraryPage `materialCard`、`courseRow`、`examRow`）。
   - `Select(...).font({ size: 13–14 }).fontColor(...)`：`.font` 为 Select 既有属性；`.fontColor` 在部分 API 版本上只影响按钮文本，若编译器报不支持，删除 `.fontColor` 即可（不影响布局）。
2. **未截图**。`docs/screenshots/map-clarity/` 里的 `native-focus/overview/all-points.jpeg` 是**旧版**真机截图（巨大蓝胶囊、满宽浅蓝按钮），本轮没有新截图，不能拿来当本轮证据。建议构建后用同一入口重拍三张对照：资料 tab、地图-目录、地图-关系图（含展开）。
3. **视觉量化未实测**：本轮已把小号灰字统一提到 AA 线以上（说明/计数 12–13 号 `#6B7789` ≈4.6:1，原文行与 placeholder `#7C8798` ≈4.4:1，行尾 `›` `#94A0B2` ≈3.0:1），但未在真机上量对比度与行高；另需确认 `Select` 在 120 宽下最长选项“待独立验证”是否被裁。若被裁，建议 120 → 132，或把状态筛选改成底部 sheet（本轮不做）。
4. **窄屏 320vp** 未验证：搜索框 `layoutWeight(1)` + Select 120 后剩约 150，placeholder 仍可显示，但 320 屏建议 Select 改 108。
5. 只覆盖这两个页面，其他页面仍在其他 Agent 白名单内；本轮未与其他页面做交叉一致性核对（字号/间距口径已按同一套 token，但没有整链路截图对比）。

## 8. 建议的下一步（不属本轮）

构建通过后按第 7.2 节重拍对照图；若 `Select` 裁字，按 7.3 处理；地图页 Tab 与资料页 Tab 现在同为“文字 + 短底线”，可作为其余页面 Tab 的统一口径。
