# 考试关系图验收

在项目根目录运行；依赖本地18080真实PostgreSQL服务、专用验收账号的已忽略临时凭据、本机Chrome与已授权自有鸿蒙手机。

1. `python scripts/acceptance/map-clarity/inventory.py` 只读查询考试地图，生成忽略的本地actual-map.json供浏览器验证，不能提交或当作官方测试集。不会打印密码、Cookie或Key。
2. `node scripts/acceptance/map-clarity/test_relations.cjs` 转译两端真实关系辅助模块，用受控数据验证方向、过滤、确认优先、缺失端点和环，不验证AI关系正确性。
3. `node scripts/acceptance/map-clarity/web_acceptance.cjs` 真实48节点地图的分组/焦点关系/路由返回/刷新/390px筛选与目录。fixture由前一步本地查询产生，预期数量取真实数据；仅测试布局和操作。
4. `python scripts/acceptance/map-clarity/native_acceptance.py` 需在用户当前专用31考点考试地图，包含团队原创一次函数材料。会正常点按、切换建议、进入/返回学习页，不作答不确认关系；此脚本针对当前样本，并非通用无人值守或所有设备验收。

本轮Web测试会切换账号的当前考试；验收结束应恢复原选择。设备原始布局使用delivery-readiness/device-local忽略目录。不会解锁设备或改系统设置。最新结果/范围见docs/考试关系图清晰化验收.md。
