# 鸿蒙模拟考试恢复修复结果（2026-12-07）

> 以下保留该应用交付时的报告。协调者随后做了实际接线修正、编译与安装；当前源码哈希、验证口径及尚未设备验收的范围，请以 `docs/拖动滚动冲突与协作恢复验收.md` 与 `docs/screenshots/drag-scroll/final-source-hashes.json` 为准。

本轮只处理 `harmony/entry/src/main/ets/view/MockPage.ets` 及其新增的页内辅助模块 `harmony/entry/src/main/ets/view/mockExamGuard.ets`。未修改公共 API（`StudyApi.ets`、`AppStore.ets`）、后端、数据库、迁移、构建与签名；未改动 `OceanCompanion.ets/.vue`、`StudyCompanion.vue`、`HomeTabs.ets`、`App.vue`、`EntryAbility.ets` 与根文档索引；未操作手机、未部署、未读取或输出任何凭据。

## 一、核对到的现状与真实缺陷

先按代码路径核对，再修复真实缺陷；已经满足的部分（服务端校准、到期单次提交骨架、作答自动保存、答案交卷后才返回）保持不动。

1. **迟到 exams 响应回填考试范围。** 原 `load()` 在 `await api.exams()` 之后、`await api.papers()` 之前就写 `examId`，代次校验却放在两次请求之后。触发：身份切换时旧身份的 `load` 较晚返回且当时 `examId` 为空，旧考试的 id 被写进新身份页面，随后“准备模拟卷”可能指向旧身份范围。修复：两次 await 后都校验 `authGen`/`disposed`/`loadSeq`，`examId` 延后赋值；`load` 的失败分支也校验序号，较旧的失败不能覆盖较新的成功（复核项 1）。
2. **校准 GET 覆盖更新的作答。** `resync()` 与 30 秒 `refreshPaper()` 的 GET 可能和作答 POST 并发；若服务端先处理 GET、GET 响应后到，会用旧快照把刚选的 `selected_index` 覆盖回未选。触发：点选答案前后恰有返回页校准或周期刷新。验收脚本用真实转译后的 `MockExamGuard` 复现：无保护时 `selected=null`，有保护时 `selected=0`。修复：写请求记账使旧 GET 失效；写请求在途时不发起/不接受校准；多个 GET 只接受最新一次；写请求结束后若曾请求校准则补一次（避免计时长期停摆）。
3. **到期交卷失败后仍可作答、恢复入口不明确。** 原选项按钮只看 `status === 'draft'`，本地到 0:00 后仍可继续点；自动交卷失败只显示网络错误，没有显式重试入口，仅靠每 30 秒静默刷新。修复：作答入口同时要求 `remaining > 0` 且无请求在途；到期自动交卷只触发一次；0:00 显示“重试交卷”；失败保留 `draft` 与已保存答案，30 秒校准或手动重试均可恢复。
4. **交卷可与在途作答并发。** 交卷确认对话框的 action 未检查 `busy`。修复：`submitPaper()` 入口统一 `busy` 拦截，所有写请求走同一 `busy` + guard 记账。
5. **身份切换遗留状态。** 原 `onAuthChange()` 未复位 `simQuiet`、`busy`、`remaining`、`examId` 与视图代次，旧身份的答题中静默可能残留到新身份。修复：停计时、替换 guard、清卷与列表、`examId` 清空后按新身份重载、`busy=false`、`setSimQuiet(false)`、视图代次前进。
6. **销毁后的迟到响应。** 原创建/打开/补题/开始/作答/交卷只校验 `authGen`，未校验 `disposed`，销毁后仍可能写页面状态。修复：所有异步响应（成功与失败）同时校验 `authGen`、`disposed`，写请求另加视图/卷判定。
7. **返回列表期间的迟到响应把旧卷塞回。** “返回列表”可点，原实现允许作答/交卷响应在返回后重新赋值 `paper`，旧卷又出现在详情/列表视图。修复：引入视图代次 `viewGen`，在返回列表、换卷、创建、身份切换时前进；作答/交卷/补题/开始的成功与失败响应都要求视图代次与卷 id 同时匹配。返回按钮保持可点，不因 `busy` 被禁用，迟到响应直接丢弃（复核项 2）。
8. **列表状态过期。** 非首次 `onShown` 与“返回列表”都不刷新列表，交卷后列表仍显示旧状态。修复：无当前卷时 `onShown` 重载列表；“返回列表”立即刷新。
9. **创建超时可能重复组卷。** `createPaper` 失败（如超时但服务端已落库）后再点会新建第二张。修复：失败后自动刷新列表并提示“先确认是否已创建成功再重试”。彻底解决需要服务端幂等键，属公共 API/后端范围，本轮不改，列为剩余风险。
10. **手动交卷失败文案与入口不一致（复核项 3）。** 原提示“可点重试交卷”但按钮仍叫“交卷并查看结果”。修复：新增 `submitFailed` 状态；手动交卷失败且 `remaining > 0` 时按钮切换为“重试交卷”，与提示一致；成功、换卷、创建、开始、返回列表、身份切换时复位。

## 二、实现位置

`mockExamGuard.ets`（新增，仅服务本页、无外部依赖）：`MockExamGuard`（写请求记账、最新 GET 判定）、`mockCanAnswer`、`mockQuietFor`、`mockShouldAutoSubmit`、`mockSeqCurrent`、`mockViewMatches`。

`MockPage.ets`：接入上述判定；列表加载序号与失败校验；校准失败按 stamp 与卷 id 判定；视图代次；`submitFailed` 与“重试交卷/重试校准/重试加载”入口；到期禁用作答；身份切换与销毁清理；模拟静默统一由 `mockQuietFor` 决定。

## 三、验证（区分真实执行与源码推断）

**真实执行（Node，非设备）：** `scripts/acceptance/mock-exam-recovery/run.mjs` 用项目内 `typescript` 对 `mockExamGuard.ets` 做真实转译（0 语法诊断）后执行，并配合按接口契约实现的往返时序模型与 MockPage 源码静态断言。结果 **65 PASS / 0 FAIL**，输出 `docs/collaboration/Claude-模拟考试恢复-验证结果.json`。覆盖：guard 时序 6 项、作答/静默/自动交卷策略 7 项、乱序加载成功/失败 3 项、校准覆盖作答的复现与修复 2 项、校准失败乱序 2 项、返回列表迟到成功/失败与同视图正常回填 3 项、到期失败重试幂等 4 项、MockPage 接线断言 23 项、11 个受保护文件 SHA256 未变。

**既有回归：** `harmony/scripts/static-check.mjs` **26 PASS / 0 FAIL**。

**源码阅读（非本轮运行验证）：** 后端 `_simulation_payload` 仅在 `submitted` 时返回 `correct_index/correct/explanation`；`GET /api/simulations/{pid}`、`POST /answers` 对过期 `draft` 惰性交卷；`submit`/`start` 幂等。据此确认“交卷前不泄露答案、重复交卷不重复计分”的服务端前提。

## 四、未验证

未运行 hvigor/assembleHap 或任何打包、未在 DevEco 编译，ArkTS 严格编译与 ArkUI 实际渲染未验证；未操作手机/模拟器，后台切换、真实断网重连与设备倒计时未验证；未连接真实后端或真实模型，脚本中的服务端是按接口契约实现的内存模型，不称为真实后端或真实模型效果；未做截图/UI 走查。

## 五、剩余风险

ArkTS 编译风险：新增类与联合类型按现有代码风格书写，但未实际编译；若 DevEco 报严格模式问题，改动范围仅限上述两个文件。创建超时重复卷仅做了客户端提示与列表刷新，彻底修复需服务端幂等键。前后台恢复依赖 ArkUI `onHidden/onShown/aboutToDisappear` 语义，若某些版本切后台不触发 `onShown`，显示层可能暂停，但服务端仍计时，下次可见校准会纠偏。“模拟静默”沿用页面级语义：仅答题中静默，离开本页即解除；若产品要求整场考试跨页静默需另行确认。返回列表后迟到响应被丢弃意味着极端时序下列表可能短暂显示旧状态，下一次加载/返回会刷新。

## 六、改动文件与复现

| 文件 | SHA256 |
|---|---|
| `harmony/entry/src/main/ets/view/MockPage.ets` | `8de576f1ee37c5985a916bd256f752b636515e628cb5f68c8a9cc7e2f8640373` |
| `harmony/entry/src/main/ets/view/mockExamGuard.ets` | `093c442e76d666ff1cc560492c2a7919e0d5ce489aeb54b58d3038e79993094f` |
| `scripts/acceptance/mock-exam-recovery/run.mjs` | `1c4ddeb251debc30e6eab16d15d5d4e8e99468e4577763aa999e39608f1e1416` |

```bash
node scripts/acceptance/mock-exam-recovery/run.mjs
cd harmony && node scripts/static-check.mjs
```
