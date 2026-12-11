# 能考 UI 布局精修 · 2026-12-09
用户明确要求：次要按钮改成透明底文字，减少圆角胶囊/色块堆叠，改善排版。保持现有蓝白身份、五项原生导航、真实数据与全部业务行为。本轮是精修，不新增功能。
先读 PRODUCT.md、DESIGN.md、现有目标源码。使用本机已安装 impeccable、ui-ux-pro-max；原生须先读 hmos-arkui-develop-skill 及 Button/Row/Column/Scroll 对应 API/规则。按技能查 craft-floor 和 layout/typeset。看 docs/screenshots/map-clarity 及 delivery-readiness 已有真实截图，不能冒充本轮新截图。
统一方向：普通导航/返回/刷新/展开/编辑/设置/取消/收藏/重试用真实 Button 透明底（不是缩小成难点的裸文本）；触达至少44vp/px，字号14-16，文字深蓝或灰，按下/焦点/禁用可识别。每个状态只留一个视觉主动作（如开始、提交、保存），主按钮46高、圆角8-10，禁止默认巨大胶囊。Tab 透明文字，选中用字重/简短底线，不填满一排蓝胶囊。危险文字红色但保留原确认。答题选项是选项，不应去掉选中/对错区分。不要透明化所有容器。
排版：页面边距20vp（Web移动20、桌面32），标题26/28、区块18-19、正文15-16、次要12-14；相关内容8-12间距，区块24-28；正文左对齐，长名可换行；元信息在标题下，操作靠右/在独立行，不挤正文。用留白和浅分隔组织，减少卡片套卡片。保留适当资料/分类色，不把一切做成白块。
严格：只编辑各自白名单；不得改后端、模型、数据、共享/掌握度规则、公共 Store/API、签名配置、SDK、依赖、权限、密钥；不读 .env*、.tmp*、credentials、Cookie、密钥。不得构建/安装/设备操作/删除/云资源/发布/Git。本轮由协调者统一构建与验收。保留所有 onClick、route参数、auth/view epoch、busy/guard/重试/幂等/答案保护。不要为了通过静态断言删测试或改变行为。
输出：直接落实文件修改，在本分工指定报告写清改动、是否运行检查、未验证项；不能只建议。结束后停止等待，不越界补功能。

## 你的分工
负责原生学习与模拟：只改 StudyPointPage、PracticeTab、AssistantTab、NotesTab、MockPage、ReviewPage 共6个.ets（都在 harmony/entry/src/main/ets/view）。学习Tab、助手模式、原页/收藏/笔记编辑删除/重试等改透明文字，保留主提交/发送；模拟题号/上一下一/返回等次要动作减重，保留开始考试/交卷清晰。结果选项已改静态可读Row，不得改回disabled灰按钮或提前泄露答案。不要改 SourceTab、公共Store/API、EntryAbility、AccountPage、MapPage。保留全部业务守卫。报告 docs/collaboration/文字操作-CodeArts-学习模拟.md。

项目绝对根目录：C:\Users\jkl\Downloads\nengkao
