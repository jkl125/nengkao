# 讨论结论与实施契约
三方讨论已齐：请先读 claude-discussion.md、dsh-discussion.md、codearts-discussion.md，按下列结论实施；有真实不可行点写报告并说明，不私自改契约。
采用三层抽象几何海浪；Web SVG/CSS，原生 Canvas/Path 均可，不用位图背景、不新增依赖。保留原创鲸鱼和实际玩耍，日夜与减少/关闭动效、后台暂停。减少动效时仍可手动交互。保持最近文字按钮与排版风格。
知识投喂采用DSH提议的服务端权限与按日幂等：不采用localStorage/会话作为唯一去重，也不把投喂当掌握。只在用户主动选择知识点后播放“吃掉知识气泡”反馈，标题/材料/物理页码/原文依据可看，可明确跳到此点学习或原文；无材料、无考试、无合格引文时有操作出口，不假造知识。重复当天同一知识点不增加记录/次数；失败提示重试，不伪造成功。原饼干可作为纯玩耍保留但知识点投喂应是主入口。
关于默认范围：三位均建议默认ocean以减少打扰；但本次用户明确指出其他页面看不到、要求像插件可选择，协调决定新默认 global，让改动可直接体验。已有 hidden=true 必须保留不强制唤出；可选“各页面陪伴(global) / 仅小考的海(ocean) / 隐藏(hidden)”。选择范围持久化并跨Web/原生读取同一偏好。global仅能考应用内，不申请系统悬浮窗，不覆盖其他软件。海洋页只保留一个主鱼，不能同时出现第二只全局鱼；模拟draft作答/交卷确认期间临时隐藏，退出恢复；不落库临时隐藏。
真正的鱼体可拖动、摸摸、翻身，面板仅点击按需展开；空白浮层透传，鱼与面板不得挡底导航、输入区和关键操作。位置以“账号+服务+设备”本地归一化保存，切页/旋转/resize夹紧边界；退出/切账号不得遗留拖拽锁或上个账号气泡。键盘可操作、Escape关闭、可一键收起/安静/隐藏。只在鱼拖动时抑制页面滑动，抬起/取消/失焦/后台/路由离开释放。

## 两端共享API（字段固定）
1. GET /api/companion：prefs.placement 为 global|ocean|hidden，缺省global；保留现有nickname/appearance/motion/tone/quiet/hidden/milestones。增加 feeds（最近20条，有节点/材料标题、物理页和日期）及 fed_today_count；feed不混入milestones。
2. PUT /api/companion：prefs做部分合并与枚举校验，不能丢掉旧motion等。两端保存范围时一起提交 hidden=(placement==='hidden')；普通hidden开关仍可单独生效，恢复hidden=false沿用原placement。只改这些偏好，不扩散改旧认证。
3. GET /api/companion/knowledge?exam_id=<eid>：返回 {exam_id, items, fed_today_count, note}；items元素固定 {node_id, material_id, title, page_no, evidence_quote, material_filename, evidence_verified, fed_today}。仅本用户当前有权访问、该考试in_scope、验证过且有引文的节点；保留原物理页。无合格点items=[]并note解释；越权404。
4. POST /api/companion/feed body {exam_id,node_id}：服务端重新验证同上权限，响应 {created,item,fed_today_count,note}；同用户同节点北京时间同一天唯一，沿用CompanionEvent唯一键和事务并发回滚，不新增表/迁移。只写type=feed的独立陪伴事件，不写NodeAttempt/错题/掌握度/计划/试卷分数；客户端meta不是事实来源。历史feed输出须再确认当前可见权限，撤回共享不能从feed历史偷看原文。
knowledge/feeds的具体DTO由后端Agent按上述完成，确保Web/原生无需猜字段；如feeds额外字段可加，必需字段和路由不改。日期由服务端判定，不读手机时钟去重。

## 共同行为与禁止项
先查看实际旧源码与既有截图，用已安装技能。保留数据与功能；不删记录，不读/输出密钥，不买云，不改签名/SDK/依赖/权限/模型/认证。允许你自行跑限定静态/单元/构建检查，但不启动Compose、不操作设备、不改其他分工文件。根协调者统一部署本地容器、签名构建、手机安装与真实验收。构建通过不等于视觉通过。报告只写真实执行证据，简短说明未验收点。
