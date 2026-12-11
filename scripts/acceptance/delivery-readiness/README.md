# 本地交付收口验收

在项目根目录运行。需要已有本地 Compose PostgreSQL/Nginx（18080）、Python httpx、本机 Chrome、DevEco SDK 与已授权的单台自有鸿蒙设备。不得以测试通过数替代模型准确率、学习效果或公网部署验收。

- `pg_acceptance.py`：首次创建独立验收账号、导入团队原创 PDF 第 2 页，并真实调用 MaaS 出一道题；之后复用数据。凭据只保存至根目录忽略的 `.tmp_readiness_credentials.json`，不输出。6 个并发创建请求必须只产生一张卷。
- `web_retry_acceptance.cjs`：真实 Chrome 先把请求送达后端，再丢弃响应；刷新后用同一创建标识重试，检查不重复建卷。需要前项的本地临时数据。
- `creation-intent-check.cjs`：真实转译原生创建意图模块，注入 Preferences/UUID，验证串行持久化与旧请求清理隔离；不等于设备存储实测。
- `native_secure_session.py`：当前需在“我的学习空间”，只操作专用验收账号，正常登录/退出与停止启动验证实际安全存储；不会解锁或改系统设置。
- `native_offline_session.py`：短暂停止本地 frontend 容器制造实际端点不可用，finally 恢复，检查重试与离线退出。当前需已登录专用账号的“我的”页。
- `native_learning_continue.py` / `native_learning_finish.py`：前者需位于专用考点的空助手页并发起真实模型请求；后者检查已有的真实回答，不能独立代替前者。引用可能位于滚动区域下方。
- `native_mock_finish.py`：当前需在专用账号的一张试卷详情；创建独立新卷，经原生界面开始、答题、Home 切后台/返回、确认交卷，最后真实 HTTP 重复交卷验证幂等。不会删除旧卷。最终结果选项为静态内容。
- `pg_persistence.py`：实际重启 backend（不清卷），检查账号、创建回执当前状态、PDF、原生笔记以及真实 PostgreSQL 0017。需先完成手机笔记与模拟验收数据。

设备原始布局仅写 `device-local/`，目录自身忽略；不提交输入框、凭据或系统无关内容。HDC SDK 路径可在 native_helpers/device_surface.py 按本机修改。脚本会修改专用测试账号数据，保留失败和已有历史，不用于生产数据库。
