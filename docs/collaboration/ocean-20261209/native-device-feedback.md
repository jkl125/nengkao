# 鸿蒙真实设备验收退回（第二次）

协调者已将 dcc829b3 / 3870254 字节 HAP install -r 到真实设备，保留数据；账号已恢复、今日计划正常可读。服务端 prefs.placement=global, hidden=false, quiet=false，但首页没有 global-companion-fish；切到海洋页后只有主鱼（这项正确），再回今日仍没有全局鱼。是真机问题，不以构建成功代替。

请优先定位并修复 GlobalCompanionLayer 未显示。检查 ensureApi() 非响应式读、首次恢复时序/StorageLink 初始创建/active条件、布局尺寸与层级等；不能靠用户手动重开设置才出现。不改认证代码。必要时加仅用于测试的非敏感状态 id 或有限日志，修好移除。要求登录恢复后的今日/资料/学习 NavDestination 都有一条全局鱼；海洋页只有主鱼。

同次小范围修正：
1. KnowledgeFeedPanel.feed 成功后未更新 items[].fed_today，按钮仍可点，计数为0时用三元表达式也可能保留旧值。按服务端真实结果刷新当前点状态/计数；重复不假成功。items.slice(0,3) 没有更多入口，后续点永远不可选择：提供“更多知识点/收起”或可访问完整列表，不阻断已有入口。
2. CompanionPrefsStore 注释写归一化，实际保存绝对vp x/y；请真正按可用边界归一化存储、加载/resize夹紧，兼容现有本地位置（旧值不当比例）。切账号异步loadPosition需要代次防串号，保留本地身份+服务隔离。
3. onKnowledgeFed 已有气泡追逐；请确认投喂列表在海下方滚动时用户能看见反馈，可自动回到海舞台或提供可见追逐区，不能在屏幕外悄悄完成。减少动效依旧立即反馈。

仅改既有原生分工文件/必要helper，不改后端Web/签名SDK依赖权限/认证，不操作手机。自行构建成功后更新 codearts-result.md 记录真实修复、最终HAP大小hash、未验证点；停下供协调者安装验收。
