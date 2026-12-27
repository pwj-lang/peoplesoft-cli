# 数据库版本与保存判定

PANWX25 的定义读写接口返回所编辑对象的数据库 `VERSION`。先读取结构或具体正文，再使用该次读取的数字作为 `expectedVersion`。数字 0 有效。发生 409 时，保留本地改稿，比较新状态，合并后再保存。

| 原始状态与动作 | 保存结果 |
|---|---|
| 数字版本相符，完整对象键、依赖及原生校验通过 | 保存，返回数据库实际版本。预演返回原版本。 |
| 原始记录已改变或消失，或新建时发现同名目标已存在 | 409，放弃此次写入。 |
| 读取时所属版本行缺席 | 读响应省略 `version`。新建、合法宿主上首次保存 PeopleCode、首次写视图或 AE SQL、首次添加 XLAT 时，显式提交 `expectedVersion: null`。已有消息集新增消息使用集合的数字版本。 |
| 省略必需的原始版本或依赖版本表 | 428。原始依赖集合为空时，按动作提交空对象。 |
| 字符串、布尔值、负数、非整数，或在普通修改和删除时提交 null | 400。权限、编译、宿主不存在以及动作本身的限制仍单独检查。 |

## 选择编辑基线

每次读取结构、正文或完整计划均使用独立文件名。新快照含 `_snapshotSha256`，读取时检查内容是否改变。校验用于发现意外编辑，不提供签名认证。旧格式仍按原上下文、精确子键、版本和存在状态校验。快照放在受控临时目录，包含运行上下文或定义正文，勿归档为业务样例。

- 有工作副本时让 CLI 读取旁边的 `.snapshot.json`。同时指定 `--snapshot` 时必须与该文件绑定的基线相符。下载另一份正文不会覆盖本地改稿。
- 仅凭对象键查找时，候选结构、代码索引或计划内容必须一致，包括关联版本。存在不同基线时显式传首次读取的 `--snapshot`。保留旧文件，不用删除旧快照来选择新版本。
- [Record 与 Field](06-record-defn-api.md#三方比较与合并)支持三方比较和另存补丁。正文冲突仅提供差异供审核。删除、Build、Alter 和多目标流程需要人工核对整个作用域。原有 409 和 428 均不会自动重发写入。

## 按编辑内容取版本

| 入口与动作 | 数据库保存单位 |
|---|---|
| AppPackage 包结构 / 类程序 | PSPACKAGEDEFN / 该类的 PSPCMPROG |
| Field 和 Label / XLAT | PSDBFIELD / 按 FIELDNAME 的 PSXLATDEFN。XLAT 同一字段的各值共用头版本。批量 Field 逐项校验全部基线后写入。 |
| Record 结构、字段和 Build / 事件 / 视图 SQL | PSRECDEFN / 完整事件键的 PSPCMPROG / PSSQLDEFN 的 SQLTYPE=2。删除 Record、删除字段和 Build 从结构的 dependentVersions 提取受影响的依赖。Build 在执行 DDL 前检查。 |
| Page 属性、控件、结构文件 / Activate | PSPNLDEFN / PSPCMPROG 的 Page + Activate |
| Component 属性与页面关联 / 各层级事件 | PSPNLGRPDEFN 的组件名及 Market / PSPCMPROG 的组件、Record 或字段事件完整键 |
| AE 应用及关联 / Section 明细和 Step、Action / 正文 | PSAEAPPLDEFN / PSAESECTDEFN 的应用与 Section 名 / PSPCMPROG 或实际绑定的 PSSQLDEFN（SQLTYPE=1）。同一 SQL 定义的 Market、DBType、生效日共享一个版本。 |
| 独立 SQL | PSSQLDEFN 的 SQLID 和 SQLTYPE=0，所有语句变体共用版本。 |
| 菜单结构 / 弹出菜单项目 PeopleCode | PSMENUDEFN / PSPCMPROG 的 Menu、Bar、Item、ItemSelected |
| CI 映射 / Methods | PSBCDEFN / 该 CI 的 Methods 程序。Methods 另校验原文。 |
| HTML / SVG Image / StyleSheet | PSCONTDEFN 的 (名称,4,1) / PSCONTDEFN 的 (名称,1,1) / PSSTYLSHEETDEFN。SVG 克隆同时检查源版本和目标缺席。 |
| Project 成员、描述及迁移标志 | PSPROJECTDEFN 的工程名。成员自己的定义或程序用各自的版本。 |
| Service / Operation / 业务版本 / Handler / Routing | PSSERVICE / PSOPERATION / PSOPRVERDFN / PSOPRHDLR / PSIBRTNGDEFN。业务版本以 Operation 和 Versionname 定位，Handler 以 Operation 和 Handlername 定位，Routing 以名称和生效日定位。 |
| 操作授权 | PSCLASSDEFN 的许可权列表，另核对操作版本。列表存在而授权缺席时仍返回列表版本。 |
| 消息集、消息、翻译 | PSMSGSETDEFN 的消息集号。集合内任意一条消息或翻译保存后，其他编辑者须重新核对集合。 |
| Portal Folder、CREF、Link | PSPRSMDEFN 的 PortalName、RefType、对象名。移动核对两个父目录，链接写入核对实际目标，目录权限变化核对受影响后代。 |

程序一律按完整 PSPCMPROG 对象键取 PROGSEQ=0。各非 AppPackage 写入口的数值协议标记为 2。客户端支持声明旧协议的服务器，已有草稿和原始快照继续绑定当时的环境、对象和正文。切换部署后重新读取并核对原稿。

## 复合操作

| 写动作 | 请求带入的原始快照 |
|---|---|
| 删除 Record、删除 Record 字段、Build | `expectedDependentVersions` 传原始结构中的 `dependentVersions`，服务端按动作选择会受影响的键。 |
| 删除菜单项目 | `expectedCodeVersions` 传所删项目的 `BarName|ItemName` 及其程序版本。 |
| 新增命名 Section | `expectedVersion` 传应用版本，`expectedSectionVersion` 传原 Section 版本或显式 null。 |
| 删除 AE Section、Step、Action | `expectedVersion` 传 Section 版本，`expectedBodyVersions` 传该精确变体所删正文的 `Step|ActionType` 和版本。 |
| 删除 Service Operation、执行整套配置 | 逐个提交原始步骤版本。删除 Operation 还核对原始 `dependentVersions` 中的业务版本、Handler、Routing 和许可权列表。 |
| 操作换所属服务、写授权、移动门户或编辑链接 | `expectedRelatedVersions` 传该动作涉及的服务、操作、父目录或链接目标的原始版本。新目标的基线从编辑前的对应 `struct` 取得。 |
| 修改 Folder 权限 | `expectedDescendantVersions` 传原始目录结构中的 `descendantVersions`。 |
| 克隆 SVG | `expectedSourceVersion` 传源图数字，`expectedVersion` 传目标缺席时的 null。 |
