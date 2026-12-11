正式主工程 C:/Users/jkl/Downloads/nengkao，DevEco 工程 harmony。先读 docs/当前交付索引.md、PRODUCT.md、DESIGN.md 与适用规则；保留用户所有数据和现有修改。用户已授权继续开发，本轮目标是可稳定交付，不扩 OCR/社区/主观题。禁止创建云资源/部署/Terraform、发布仓库、清库/删除用户数据、修改签名/构建配置。禁止读取/输出真实凭据、Cookie、API Key；纯测试使用明确假数据。不要操作设备、重启容器、构建/签名，由主协调者统一执行。
实际修改后写结果与复现步骤到下列结果文件；测试区分源码/受控行为/实际 HTTP/真机，不冒称已完成设备验收。脚本保存 scripts/acceptance/。不得覆盖其他执行方文件，公共范围冲突先报告。完成即停止。

你的任务：鸿蒙安全登录恢复。
允许：harmony/entry/src/main/ets/common/AppStore.ets、StudyApi.ets、entryability/EntryAbility.ets、view/AccountPage.ets，以及只服务登录恢复的新模块。禁止改 MockPage/其它 UI、Web/后端/迁移/根文档。主协调者做后端模拟卷幂等，CodeArts 做其余学习页 UI。
要求：
1. 用系统安全存储保存有效登录 Cookie/token，不保存密码、不把凭据放 Preferences/PersistentStorage 明文、不用硬编码密钥“加密”。先核对本机 DevEco SDK d.ts 与华为官方 Asset Store Kit 文档：https://developer.huawei.com/consumer/cn/doc/harmonyOS-guides/asset-store-kit-overview/ 。采用 API17 可用能力，解锁时可访问、不跨设备同步、不卸载保留，不额外索要生物识别权限。安全存储不可用时明确仅本次会话生效，不偷偷降级明文。
2. 启动恢复同服务地址会话，向服务端 auth/status 和需要凭据的接口核验后再公布登录身份；不得仅凭本地昵称假装登录。Cookie 严格绑定规范化服务 origin；切地址、退出、账号切换、恢复在途时新操作均不能被旧结果覆盖。
3. 网络暂不可用应保留安全凭据，显示“连接未恢复/重试”，不假称登录成功，也不把暂时断网误作已过期清除凭据。过期/撤销确证后清本地凭据，提示重新登录。退出无论网络结果都清本机安全凭据与个人状态，不能重启后自动登录回已退出账号。
4. 服务端换发 Cookie 后安全更新；关注退出/切服同时存储在途的竞态。启动加载与页面懒加载避免重复并行恢复。不输出敏感日志。
5. 用可注入安全存储/受控 API 测试成功恢复、断网重试、过期清除、logout离线、换服、旧响应/旧保存不得复活登录，尽可能测试实际 AppStore 方法接线而非只测孤立 helper。不要为了测试关闭安全校验。
注意 StudyApi.createPaper 的业务方法由协调者随后适配幂等参数；你尽量不改该方法签名与实现。
结果：docs/collaboration/Claude-安全登录恢复结果.md。
