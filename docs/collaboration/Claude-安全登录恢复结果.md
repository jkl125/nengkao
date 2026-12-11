> 协调者后续整合：本报告保留执行方交付时快照。后续严格编译、真实Asset/手机/HTTP验收及最终包以 [当前交付索引](../当前交付索引.md) 和 [整合验收](../安全登录创建幂等与原生布局交付验收.md) 为准；本报告未验证项不表示后续仍全部未做。

# 鸿蒙安全登录恢复结果（2026-12-07）

本轮只处理安全登录恢复：`harmony/entry/src/main/ets/common/AppStore.ets`、`StudyApi.ets`、`entryability/EntryAbility.ets`、`view/AccountPage.ets`，以及新增的专用模块 `common/SecureSessionStore.ets`。未修改 MockPage、其它学习页 UI、Web、后端、迁移、构建与签名；未操作手机、未部署、未读取或输出真实凭据。测试只使用明确假数据（测试账号 alice/bob 与假 Cookie）。

## 一、API 核对

按华为官方《@ohos.security.asset（关键资产存储服务）》API 参考核对：模块从 API 11 起支持，`add/query/update/remove` 为 Promise 接口（API 12 起另有同步版，本模块未用）；`Tag.SECRET/ALIAS/ACCESSIBILITY/AUTH_TYPE/SYNC_TYPE/RETURN_TYPE/CONFLICT_RESOLUTION`、`Accessibility.DEVICE_UNLOCKED`、`AuthType.NONE`、`SyncType.NEVER`、`ConflictResolution.OVERWRITE`、错误码 `24000001/24000002/24000003/24000005` 均与实现一致；设置 `IS_PERSISTENT` 需要 `ohos.permission.STORE_PERSISTENT_DATA`，因此未设置（默认卸载即清除）。

协调者已在本机 SDK 复核 `DEVICE_UNLOCKED`、`NEVER`、`OVERWRITE`、`add`、`query` 存在，编译由协调者执行。本会话的工具仍无法直接读取 `D:\Program Files\Huawei\DevEco Studio\sdk` 下的 d.ts，故本轮以官方 API 参考与本机 SDK 复核结论为准，未直接读取 d.ts。

## 二、实现

**安全存储（新增 `SecureSessionStore.ets`）**：只保存一条关键资产，内容为 `{origin, cookie}` 的 JSON（均为 ASCII）；别名固定 `nengkao.session.v1`；属性为 `ACCESSIBILITY=DEVICE_UNLOCKED`（解锁时可访问）、`AUTH_TYPE=NONE`（不额外索要生物识别/PIN）、`SYNC_TYPE=NEVER`（不跨设备同步）、`CONFLICT_RESOLUTION=OVERWRITE`（同别名原子覆盖），不设置 `IS_PERSISTENT`（卸载不保留），因此也未申请 `STORE_PERSISTENT_DATA` 权限。读/删只按别名进行，避免属性漂移导致找不到。模块通过 `SecureAssetBackend` 接口注入后端，默认实现调用 Asset Store Kit；所有读写在一条队列上串行，`clear()` 同步推进代次，使此前发起但未执行的保存失效。安全存储失败返回明确结果，调用方降级为“仅本次会话有效”，任何路径都不写 Preferences/PersistentStorage 明文，也不用硬编码密钥“加密”。

**origin 绑定与校验**：`normalizeHttpOrigin` 统一为 `scheme://host[:port]`（小写、去默认端口、去路径/查询、拒绝内嵌凭据/非法协议/端口）；`isValidSessionCookie` 只接受 `nengkao_sid=...` 且字符受限。恢复与连接都要求保存的 origin 与当前规范化服务地址一致，否则不使用并清除。

**StudyApi**：新增 `ApiError`（`kind=auth|network|http`），401 与会话过期归为 `auth`，NetworkKit/连接失败归为 `network`，消息文本保持不变；新增 `setCookieObserver`、`sessionCookie()`、`restoreSessionCookie()`，服务端换发 Cookie 时通知 AppStore。

**AppStore**：新增 `restoreSession`（启动恢复，按会话代次去重、同步捕获代次）、`connect`（同源先恢复，断网不改走访客）、`markLoggedIn`（异步）、`sessionStill`、`sessionEpoch`、`restoreState/restoreMessage` 广播。

- 恢复流程：读取安全凭据 → 校验 origin/Cookie 格式 → `auth/status` 确认 `authenticated` → 再用需要凭据的 `exams` 接口确认服务可达 → 才设置 api/identity 并 `bumpAuth`。网络失败保留凭据并显示“连接未恢复/重试”；`authenticated=false` 或 401 才清除凭据并提示重新登录。
- 同源已登录连接：核对 `authenticated` 字段并调用 `exams`，成功后按新的会话代次重绑 Cookie 观察者，保证重连后的换发 Cookie 仍被安全保存；200/false 或 401 按退出处理，清凭据后落到访客连接。
- 每次 `await` 后（尤其 `secure.clear()`、写“已退出”标记、发布恢复状态之前）都核对 `sessionEpoch`/服务地址；旧恢复迟到的 false/401 不会清掉刚保存的新凭据，也不会改写新会话状态。
- 退出：进入时同步捕获旧 `api` 与代次，立即解除旧身份/实例并 `bumpAuth` 广播；随后写标记、清凭据、撤销旧会话。若退出期间建立了新登录，旧清理被代次拦下，旧撤销只作用于捕获的旧 API，不会把新账号改回访客。
- `markLoggedIn` 在安全保存返回后再次核对捕获代次；安全存储不可用时明确“仅本次会话有效”。
- 切换地址先清旧凭据再连接；同一时刻只跑一个恢复任务，页面懒加载复用同一任务。

**EntryAbility / AccountPage**：启动先渲染页面，再后台加载服务地址并尝试恢复；AccountPage 显示“正在核验”“连接未恢复/重试恢复登录”“已过期/安全存储不可用”等状态，登录请求返回后先用 `sessionStill(api, epoch)` 与 `authenticated` 校验再调用 `markLoggedIn`，并更新说明“密码不保存；登录会话加密保存在系统安全存储中，重启可恢复；退出清除”。

## 三、验证（分类如实）

**受控行为（真实执行）**：`scripts/acceptance/secure-login/run.mjs` 用项目内 TypeScript 真实转译并执行 `AppStore.ets`、`StudyApi.ets`、`SecureSessionStore.ets`，注入按官方接口语义实现的假 Asset Store Kit、NetworkKit 与 Preferences。结果 **78 PASS / 0 FAIL**，输出 `docs/collaboration/Claude-安全登录恢复-验证结果.json`。覆盖：origin/Cookie 校验；可注入存储的存取与 clear 时序；安全属性与“无密码/Preferences 无 Cookie”；启动恢复成功与服务端换发 Cookie 后安全更新；断网保留凭据并可重试；`authenticated=false` 与 401 清除；在线/离线退出与重启不自动登录；安全存储删除失败时退出标记保护与下次补清；同源断网连接不改走访客；同源已登录连接遇 200/false 按过期处理；同源重连重绑观察者并保存换发 Cookie；切服清凭据、新地址重新登录绑定新 origin；退出时在途保存、切服后迟到响应、恢复在途切服、**旧恢复迟到 false 不清新凭据**、**退出期间新登录不被旧退出撤销或改回访客**、`sessionStill` 返回守卫等竞态；安全存储不可用仅本次会话且不降级明文；并行恢复去重；源码接线（含 doAuth 守卫、logout 同步捕获、clear 前后代次校验）、权限与未改动文件哈希断言。

**原生静态回归**：`harmony/scripts/static-check.mjs` **26 PASS / 0 FAIL**（未运行打包）。

**源码检查（非运行）**：Security 属性、无 `PersistentStorage` 登录态、Preferences 只写 `server` 与 `sessionRevoked`、模块权限仍只有 `INTERNET`、修改文件无 `console` 输出。

**未验证**：本机 DevEco SDK d.ts 直接读取（路径不可访问，已由协调者复核能力、由协调者编译）；ArkTS 严格编译与 ArkUI 渲染（本轮按要求不构建）；真机/模拟器；真实 Asset Store Kit 服务；真实后端 HTTP（尝试连接 `127.0.0.1:18080/api/auth/status` 从执行沙箱被拒绝，未连接真实服务，也未使用真实凭据）；真实账号登录、跨设备与卸载重装行为。

## 四、剩余风险

1. **编译风险**：新增 `ApiError`/`SecureStoreError` 继承 Error、`asset.AssetMap` 类型、函数类型观察者等按 ArkTS 常规写法实现并通过 TypeScript 转译，本机 SDK 编译由协调者执行；若报告严格模式差异，改动仅在上述五个文件。
2. **双失败边界**：退出时若 Asset 删除与 Preferences 退出标记同时失败，理论上下次启动仍可能读到未清除的旧 Cookie；实现已尽量独立写入并明确提示，但无法在系统服务不可用时给出绝对保证。
3. **锁屏访问语义**：选择 `DEVICE_UNLOCKED`，开机未解锁前无法恢复；此时仅本次会话/重试，待解锁后下次启动恢复。
4. **服务端撤销**：离线退出时服务端会话可能仍有效直至自身到期（原有语义），本机已不可再用旧凭据发起请求。
5. **安全存储格式**：固定别名与单条会话，后续若支持多账号/多地址需迁移策略。
6. **外部文件变化**：MockPage、`backend/app/main.py`、`docs/当前交付索引.md` 由其他执行方本轮修改，本任务未写入；验证脚本记录当时哈希（MockPage `174cb6f1…`、backend `33177fae…`、索引 `12a324ab…`），仅作快照，不作本任务断言。

## 五、改动文件与复现

| 文件 | SHA256 |
|---|---|
| `harmony/entry/src/main/ets/common/AppStore.ets` | `d20fe9a40a0a627e66dc25f5927dab3b9626d5500ab1eeff95b69ceb9c3d62a2` |
| `harmony/entry/src/main/ets/common/StudyApi.ets` | `8d8d42e8ef849511fc605898fa2fb7ffc6294d60d7c627e11ae23ccae690ec2b` |
| `harmony/entry/src/main/ets/common/SecureSessionStore.ets` | `802e3ffb10656749db179138ba3d1a3e11dfe7ee2f78083458f3d1a42d39cd44` |
| `harmony/entry/src/main/ets/entryability/EntryAbility.ets` | `782d83b42f1571358effc257ef1ad438eda1a8b548193c898cd0fb802212c1d0` |
| `harmony/entry/src/main/ets/view/AccountPage.ets` | `56fb3b7dbd60ecc7f1a37b089452ab5d8078becbb97b937cb20c7d1955a017c4` |
| `scripts/acceptance/secure-login/run.mjs` | `d3392e9732dde372a12c0a9b0059b4b43dbdc40dbd3187471c4de1512fcd9584` |

```bash
node scripts/acceptance/secure-login/run.mjs
cd harmony && node scripts/static-check.mjs
```
