# 能考 HarmonyOS 原生客户端

当前版本（2026-12-07）：ArkUI/ArkTS 原生应用、五个主导航（今日/资料/复习/小考/我的），无WebView，与Web共用后端。使用Asset Store Kit加密保存登录会话并在启动核验，Preferences只存非敏感地址、UI偏好、退出标记和创建意图；密码不保存。

已用现有本机签名编译并在自有手机覆盖安装，实际验证学习/原页/助手/笔记、模拟前后台/交卷、安全登录重启恢复及服务不可用重试。当前仍为本地USB转发，不等于云环境。当前包哈希、测试分类及剩余范围见 [交付索引](../docs/当前交付索引.md)、[本轮验收](../docs/安全登录创建幂等与原生布局交付验收.md)。DevEco打开本目录；构建用既有 `scripts/build.ps1` 或IDE，不复制其他应用签名。

## 早期 C 阶段记录（历史，非当前状态）

以下保留较早版本构建/验收记录；其中四Tab、内存登录、无设备/未签名等描述已被上方当前版本取代，数字不作为本轮重跑。


ArkTS / ArkUI Stage 工程，调用与 Web 相同的 FastAPI 后端，不使用 WebView，不在客户端放置 MaaS Key，不复制其他应用的证书/签名配置。

## 架构（Navigation + NavPathStack，分页面组件）

根页面 `pages/Index.ets` 使用 `Navigation` + `NavPathStack`；底部四 Tab 为根内容：今日 / 资料·课程 / 复习·模拟 / 我的。压栈目的页各自以 `NavDestination` 为根（组件内根，官方允许），绑定 `onShown/onHidden`：`MapPage`、`StudyPointPage`、`RecordsPage`、`CompanionPage`、`MockPage`、`CreateExamPage`；未知路由由 `Index.NotReady` 提供可操作空状态。

## 关键行为（含本轮 C 收口修复）

- 练习页打开只 GET 已有题目，仅“生成一题/换一题”才 POST；`rejected/needs_review` 明确标注质量状态、不作正常新练习，历史可看。
- 稳定 `materialId`/`nodeId` 定位；异步用 `seq` + 全局认证代次 `authGen` 隔离，隐藏页/旧身份迟到响应被丢弃。
- 退出：`StudyApi.logout` 失败会清除本机 Cookie（旧实例不能继续带账号 Cookie 请求）；`AppStore.logout` 失败时明确“本机已清、服务端尚未确认撤销”、丢弃旧实例、清身份并推进代次（不谎称已撤销），不提供不存在的“改密码/退出全部设备”恢复指引。连接失败同样清实例/缓存。
- 考试选择显式调用 `/api/exams/{id}/select` 再拉 `plan`；无考试清分钟/预算；mock 传 `MockParam`。
- 个人材料“纳入/移出当前考试”有真实页面入口（资料页每个个人材料、知识点页 personal 来源），显示已纳入/未纳入与结果反馈，使用同一当前考试（`enroll`/`unenroll`）。
- 关系图：3 列网格布局（最小间距、字号 11vp），画布**点击命中**就近圆点直接打开稳定 id 知识点；目录仍为默认可读替代。
- 笔记编辑：`StudyApi.updateNote` 使用 `PUT /api/notes/{id}`（后端同一处理器增设 PUT 兼容别名，规避 API17 的 since26 PATCH 枚举），原位更新同 id、保留创建时间/页码/来源、失败不产生重复/半编辑；笔记页与记录页编辑均走此路径。
- 收藏：练习“收藏解析”快照含题干/全部选项/正确答案/解析/原页引用；助手逐条引用收藏按对应 `citation.page_no`（无引用时明确无引用，不假绑）。
- 学习纪念：笔记保存成功触发 `first_note`、作答成功触发 `first_answer`/`learning_event`（真实动作成功后调用服务端确认；失败不伪造成长）。
- 原创小考：触摸/投喂动效、以明确 `restUntil` 截止时间的休息（模拟开始暂停、模拟结束/唤回按截止时间恢复或结束，不卡倒计时）、安静/收起/唤回；`tone` 配色、`motion` 控动效、模拟中安静；与 Web 同账号同接口；不写成绩/掌握度。
- 兼容 API17：不使用 HTTP PATCH（原生更新用 PUT 别名）；`Preferences` 仅存非敏感服务地址/UI 偏好；登录凭据仅进程内，重启需重新登录。

## 构建（未签名 HAP）

DevEco Studio（SDK 26.0.1，兼容 API17）真实编译通过。PowerShell 5.1 读取 UTF-8 脚本会乱码，故用等价 hvigor 命令（`scripts/build.ps1` 保留供 PS7/IDE）：

```
hvigorw --mode module -p module=entry@default -p product=default -p buildMode=debug assembleHap --no-daemon
# DEVECO_SDK_HOME=<DevEco>/sdk  JAVA_HOME=<DevEco>/jbr  PATH 加入 <DevEco>/tools/node 与 <DevEco>/jbr/bin
```

本轮产物：`entry/build/default/outputs/default/entry-default-unsigned.hap`，**839309 bytes**，2026-12-06 11:01，SHA256 `dc08c5fc715cc004c288b8db38202e14e2caeadf97ba0b41ffa462fa166374a9`；构建日志 `scripts/build-final.log`。

## 验证证据与边界

- 静态/逻辑：`scripts/static-check.mjs` **26/26**；`scripts/c-extra-static.mjs` **20/20**（NavDestination=7、无 PATCH/WebView/Key、无 `/activate`、画布命中/网格、enroll、updateNote PUT、纪念、restUntil 等）。
- 无设备逻辑（实际转译并执行原生 common 模块 + NetworkKit 适配真实 PostgreSQL）：`native-runtime-check.cjs` **14/14**（原 8 项含退出失败清 cookie/AppStore 脱离旧实例，新增 updateNote/PUT/同 id/跨身份 404 等 6 项）。scope 明示：非原生 UI/设备测试。
- 真实登录态 HTTP 契约：`scripts/contract-loggedin.mjs` **13 PASS/0 FAIL/1 INFO**（探针账号）；`scripts/contract-extra.mjs` **10 PASS/0 FAIL**（演示账号：enroll→考试地图可见→unenroll；新建笔记→PUT 同 id→保留 created/page/ref→记录数不增→清理）。
- 同步：源码/配置/README/脚本已同步到 `C:/Users/jkl/Downloads/nengkao/harmony`，`scripts/sync-report.mjs` 相对路径 SHA256 **52 文件 0 mismatch**；未触碰 DshPhone 根工程其他部分，排除 build/.hvigor/oh_modules/签名/local。
- 后端：`backend/app/b_api.py` 为笔记更新同一处理器增设 `PUT /api/notes/{id}` 兼容别名；本地后端镜像已重建，`PUT` 由 405 变为 422（路由存在）。
- **限制**：hdc 无设备、未提供型号/系统、无本应用签名；未做真机/云手机安装、原生截图、后台/断网联调。未签名 HAP 不是可安装正式包；接口/逻辑通过不代表模型准确率或学习效果，也不等于设备 UI 验收通过。详见 `docs/鸿蒙原生知识学习链路-C阶段验收.md`。