正式主工程 C:/Users/jkl/Downloads/nengkao，DevEco 工程 harmony。先读 docs/当前交付索引.md、PRODUCT.md、DESIGN.md 与适用规则；保留用户所有数据和现有修改。用户已授权继续开发，本轮目标是可稳定交付，不扩 OCR/社区/主观题。禁止创建云资源/部署/Terraform、发布仓库、清库/删除用户数据、修改签名/构建配置。禁止读取/输出真实凭据、Cookie、API Key；纯测试使用明确假数据。不要操作设备、重启容器、构建/签名，由主协调者统一执行。
实际修改后写结果与复现步骤到下列结果文件；测试区分源码/受控行为/实际 HTTP/真机，不冒称已完成设备验收。脚本保存 scripts/acceptance/。不得覆盖其他执行方文件，公共范围冲突先报告。完成即停止。

你的任务：把鸿蒙剩余学习/复习/模拟页面按已建立的能考视觉规范真正收口，不只是改颜色。
允许 view/MockPage.ets、PracticeTab.ets、StudyPointPage.ets、AssistantTab.ets、SourceTab.ets、NotesTab.ets、ReviewPage.ets 及只服务这些页面的新 UI 模块。禁止公共 AppStore/StudyApi/EntryAbility/AccountPage、任何 OceanCompanion/HomeTabs、Web/后端/迁移/根文档。Claude 正在改安全登录恢复，协调者改服务端幂等，之后会在 MockPage.createPaper 内补参数，避免你重写网络业务。
使用项目已安装的 impeccable、ui-ux-pro-max skills，按各自 SKILL 读取必要资料；保持 DESIGN.md 蓝白/淡彩任务语言，不做新的视觉体系。目标属 Operate：清晰任务、阅读与作答优先。
在 UI 编辑前阅读目标源文件、当前真实截图，说明看到的具体问题。最新学习/模拟真机截图由协调者稍后放 docs/screenshots/delivery-readiness/before/，先做源文件与已有截图核对，若截图未到可先列具体改动，不用等待无关工作。
重点：
- 知识点标题/页码/状态层级明确；四个 Tab 导航可识别；长题干和长选项自适应换行，不能固定46高把文字切掉。
- 模拟配置、准备、进行中、结果不同状态各自清晰；不首屏堆满管理入口；题号/上一下一/交卷的操作层级和触达合理；当前考试显示真实名称（可利用已拿到 exams 响应新增 name 状态，不能以UUID充当名称），剩余时间可读；结果不泄漏到交卷前。
- 助手长回答/引文/收藏/查看原页在窄屏能换行，按钮目标>=44vp；输入可见标签，忙态/失败/重试保留原有行为；笔记同样处理。真机显示有余量但不靠超长说明撑页面。
- ReviewPage 错题/模拟入口、空态明确，已实现功能保留；不可顺手删恢复、权限、质量状态、独立/辅助证据和防迟到逻辑。
- 专门保留刚修好的 MockPage.endBusy 六处接线、visible生命周期、guard与viewGen、SourceRequestGuard、所有重试/错误处理，不回退到旧版本。
验证 UI 编译/真机由协调者统一做；你可以执行纯逻辑/源码/静态测试，提供实际布局变化清单、未验证边界，不把其冒充视觉验收。
结果：docs/collaboration/CodeArts-学习与模拟布局收口结果.md。
