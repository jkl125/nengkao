# CompanionPage 设置当前值修复（2026-12-09）

## 实际修改

仅修改产品源码 `harmony/entry/src/main/ets/view/CompanionPage.ets`。

- 外观语气、动效偏好、显示范围三个 Select 均增加 `.value(...)`，显示文字直接读取现有 `@State tone/motion/placement`，不另存一份标签状态。保留索引绑定和 onSelect 状态更新，非法索引保守回退到既有默认值。
- 原有 `aboutToAppear → load → getCompanion`、身份变化加载、保存字段、hidden 与 placement 联动、AppStorage 通知及阶段纪念逻辑保留。异步 GET 给同一状态赋值后，显示标签与选中索引使用同一数据源。
- 返回与一起休息一下使用透明 `TEXTUAL` Button，44vp 高；保存为内容宽度的主 Button，46vp 高、10vp 圆角。保留 Button 的按下效果与保存禁用状态，未增加全宽胶囊。

## 已做检查

- 读取指定真机旧截图，确认三个 Select 当前文字空白、原按钮为大蓝色胶囊。
- 已读取适用技能、现有 PRODUCT/DESIGN；未发现适用目录中的 AGENTS.md。
- 已复读修改后的完整文件；源级检查确认恰好 3 处 Select 当前值绑定、2 个次要文字动作。核对各档标签与原业务枚举一致。
- 当前项目配置保持最低 `5.0.5(17)`、目标 `26.0.1`，未修改 SDK、签名、配置、权限、依赖或其它产品源码。
- 最高验证层级仅为静态源码/API 核对；按并行分工未运行构建、未操作设备，未宣称真机已通过。

## 官方依据

已阅读华为 [Select 文档](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/ts-basic-components-select) 的 selected/value 说明：selected 指定索引，value 指定下拉按钮文字；使用现有 V1 原始状态驱动两者。本地官方文档归档未配置，因此采用在线官方页与本机技能 API 卡片核对。

## 交接验收

主协调者统一构建安装后，检查三个当前标签首开非空；各档选择后即时更新；保存退出重进及异步 GET 恢复后标签/索引一致；显示范围与临时隐藏仍按原契约生效；返回/休息透明、保存小圆角、三按钮可触达。此处均为待执行项，不计为通过。