# CI、HTML 与 StyleSheet 定义维护

各动作的版本归属、空值和冲突码见[数据库版本与保存判定](native-definition-versions.md)。

读写分离部署：查询使用 `C_META_DATA_READ` 的对应 `AI_READ_*` URI，写入使用 `C_META_DATA_WRITE` 的原 `AI_OPER_*` URI；处理类分别位于 `C_META_DATA_PKG:MetaData:Read`、`:Write`。CLI 在 split 环境自动选择，完整映射及许可权配置见 [安装与读写分离](01-auth-api.md#读写分离2026-10-30)。下文参数/版本契约继续适用；旧混合 URI 的读取示例须改用对应 Read URI。

`2.0.0-dev.3` 开发范围，在 panwx25 / Oracle / PeopleTools 8.60.10 完成 REST 保存、独立回读、AD 关闭重开及同环境原生文件回导入；自由格式样式通过受控 PIA 页面验收。这些结果不代表正式 2.0 全范围已经完成。

## 公共约定

| 命令 | URI | kind | Project 类型与值 |
|---|---|---|---|
| html | AI_OPER_HTML_DEFN.v1/ | html | 51：名称 / 4 |
| stylesheet | AI_OPER_STYLESHEET_DEFN.v1/ | stylesheet | 50：名称 |
| ci | AI_OPER_CI_DEFN.v1/ | ci | 32：名称 |
| ci 的 Methods 程序 | AI_OPER_CI_DEFN.v1/ | ci | 42：CI 名称 / Methods（ObjectID 74 / 12） |

三条操作分别为 `AI_OPER_HTML_DEFN_POST`、`AI_OPER_STYLESHEET_DEFN_POST`、`AI_OPER_CI_DEFN_POST`，Handler 为 `C_META_DATA_PKG:MetaData:Read:OperHtmlDefn` / `C_META_DATA_PKG:MetaData:Write:OperHtmlDefn`、`OperStylesheetDefn`、`OperCIDefn`；共同依赖 `Utility:NativeAdapter`。安装和授权见 [安装说明](01-auth-api.md)。

支持 list、struct、exists、create、modify；CI 另有 delete-item、view-code、modify-code、delete-code。list 的前缀、游标与页容量见 [定义查找](02-search-defn-api.md#八类定义列表)。整份定义删除未开放。

直接 REST 使用 `kind/name/operationType`；属性放在 `properties`，子项放在 `collections`。HTML、StyleSheet和CI的创建与修改均须使用最初读取的 `expectedVersion`；CLI不会在写入时自动更换编辑基线。HTML/StyleSheet仍返回 `stateToken`，`expectedState`只作为可选附加条件。省略属性保持原值，不用 null 表示清空。

写入明确指定确认过的 `--project`，或沿用已确认的活动工程。先保存，再独立回读并验证所提交的属性和子项，最后登记 Project；任一阶段失败均返回错误，不把 HTTP 成功等同于全部完成。`--dry-run` 不保存、不登记；它不能替代 AD 和实际保存验收。

## HTML 与 StyleSheet

### 正文和属性的数据库版本

需要同时部署新版编译后的 OperHtmlDefn、OperStylesheetDefn、NativeAdapter 和 `scripts/content_operations.py`，继续依赖 Utility:DefinitionVersion。已在panwx25 / Oracle / PeopleTools 8.60.10编译部署并通过正式入口真实验证；REST URI、操作和权限不变。旧服务端不能供新CLI绕过版本保护，旧客户端无版本写入会被新服务端拒绝。

HTML 使用 PSCONTDEFN.VERSION（CONTTYPE=4，ALTCONTNUM=1），StyleSheet 使用 PSSTYLSHEETDEFN.VERSION。读取返回 htmlVersionControl=2 或 stylesheetVersionControl=2。创建提交 null，修改提交原始数字版本。

AD 实测，单改样式表说明会推进样式表头，底层 Content 版本可保持原值。旧窗口再保存正文时，AD 报 SSM (3,1)。

CLI先 `struct` 缓存绑定环境、服务器、节点、账号、类型和名称的结构快照；已有定义另输出 UTF-8 `.html/.css` 工作副本 `cachePath` 和文件旁的 `contentSnapshotPath`。修改下载文件使用其 `.snapshot.json`；任意自有文件使用先前结构缓存或显式 `--snapshot`。创建前同样读取不存在名称。写入不会使用保存前的新读取替换编辑基线，也不会在成功后自动刷新原快照。下一次编辑须重新 `struct`。

```powershell
# 创建前读取不存在名称；修改前读取当前结构
python scripts/peoplesoft_api.py html struct MY_HTML --output D:\work\html-original.json
python scripts/peoplesoft_api.py html create MY_HTML --content-file D:\work\page.html --snapshot D:\work\html-original.json --project MY_PROJECT
python scripts/peoplesoft_api.py stylesheet struct MY_CSS --output D:\work\css-original.json
python scripts/peoplesoft_api.py stylesheet modify MY_CSS --content-file D:\work\style.css --snapshot D:\work\css-original.json --project MY_PROJECT
```

409 时将最新结构和正文另存为唯一文件，保留本地稿件与原快照，不重试写入。保存后版本或内容回读不符、工程登记失败均报告已完成阶段；确认实际状态后再恢复。HTML 使用完整51类型名称/4键，CSS使用50类型名称键登记 Copy/Upgrade on/Done off。此版本控制用于并发覆盖检测，不提供历史版本库。

隔离入口及正式入口各通过71项真实服务端和44项真实CLI检查；另通过真实并发创建、原生保存后故障回滚和正式端点Postman18请求/26断言。临时定义、处理类、接口、路由及权限已清理；本轮未新增AD/PIA或跨环境迁移验收。以下历史AD/PIA结果属于此前实现，不作为本轮并发验收依据。

```powershell
python scripts/peoplesoft_api.py html struct MY_HTML
python scripts/peoplesoft_api.py html create MY_HTML --content-file D:\work\page.html --descr "页面片段" --project MY_PROJECT
python scripts/peoplesoft_api.py html struct MY_HTML
python scripts/peoplesoft_api.py html modify MY_HTML --content-file D:\work\page.html --project MY_PROJECT
python scripts/peoplesoft_api.py stylesheet struct MY_CSS
python scripts/peoplesoft_api.py stylesheet create MY_CSS --content-file D:\work\style.css --project MY_PROJECT
python scripts/peoplesoft_api.py stylesheet struct MY_CSS --output D:\work\css-snapshot.json
```

`--content-file` 读取 UTF-8（可带 BOM）；显式空文件表示清空正文。`--file` 则读取属性补丁 JSON，两者不能重复指定同一正文字段。

| 对象 | 可维护属性 | 边界 |
|---|---|---|
| HTML | Descr、LanguageCd、ObjectOwnerId、ContStrData | 原生 ContentDefn，ContType 固定为 4；ContName 不可更名 |
| StyleSheet | Descr、LanguageCd、ObjectOwnerId、ExtStyleSheetStr | 只写独立自由格式样式：StyleSheetType=2、ParentStyleSheet 为空；StyleSheetName 不可更名 |

StyleSheet 可读取原生类型信息；其他样式类型和父样式关系的写入明确拒绝。不要把对 CSS 文件的本地修改当成 PeopleTools 定义已保存。

本次 PIA 验收通过 HTML Area 中的 `%StyleSheet(C_AI_V2_CSS1017)` 引用实际 PeopleSoft 样式缓存，浏览器计算颜色为 `rgb(20, 80, 160)`，中文及反斜杠伪元素正确；验收后已移除临时控件，未保存业务数据。该检查中的 HTML 正文从定义读取后复制到常量 HTML Area，不声称验证了 GetHTMLText 动态绑定。

原生 Copy From File 会将文本 LF 规范为 CRLF。本环境 HTML/CSS 正文和 CI 长说明仅出现这一变化；迁移内容核对允许 LF/CRLF 等价，迁移后的编辑使用目标库重新读取的原始数字版本。

## Component Interface

这里维护 **CI 定义**，不执行 CI.Get/Create/Save，不写业务数据。

```powershell
python scripts/peoplesoft_api.py ci struct MY_CI --output D:\work\ci.json
python scripts/peoplesoft_api.py ci create MY_CI --file D:\work\ci-definition.json --snapshot D:\work\ci.json --project MY_PROJECT
python scripts/peoplesoft_api.py ci struct MY_CI --output D:\work\ci-existing.json
python scripts/peoplesoft_api.py ci modify MY_CI --file D:\work\ci-patch.json --snapshot D:\work\ci-existing.json --project MY_PROJECT
# 删除映射前再次读取并审查结构
python scripts/peoplesoft_api.py ci struct MY_CI --output D:\work\ci-delete.json
python scripts/peoplesoft_api.py ci delete-item MY_CI --file D:\work\ci-delete-item.json --snapshot D:\work\ci-delete.json --project MY_PROJECT --dry-run
```

定义属性：BcDisplayName、BcDescr、BcPanelGroup、BcMarket、BcMenuName、BcSearchRec、BcAddSearchRec、StandardMethods、Descrlong、LanguageCd、ObjectOwnerId。BcName 为不可变名称。StandardMethods 是原生标准方法的 0..31 位掩码；各位含义以 AD 当前定义为准。

`Pit` 是原生的扁平键、集合和属性映射，按正整数 `Seq` 定位；未出现的项保持不变。可维护的原生字段为 PropertyType、ParentCollection、BcItemName、Seq、Access、ScrollLevel、ScrollNum、ScrollName、RecName、SubRecName、FieldName、ShortComment、DevicePersistence。PropertyType 仅接受已验证的 1..5；名称和滚动定位应从当前定义或 AD 基准读取，不猜编码。原生自动生成的 SyncId 不作为可编辑字段。

局部修改映射说明：

```json
{"collections":{"Pit":[{"Seq":50,"ShortComment":"维护说明"}]}}
```

删除精确项：

```json
{"collections":{"Pit":[{"Seq":50}]}}
```

新增映射需提供完整的原生字段及正确滚动定位。服务端检查组件/Market、Record/Field、搜索键所属 Record、组件页面及子页面中的 Record、父集合存在性与集合环；删除集合前先处理其子项。保存使用原生 ValidateDefn 和 SaveNewDefn/UpdateDefn。

### CI 的数据库版本与保存条件

PANWX25 的 CI 读写接口返回 `ciVersionControl=2`。先读取所要修改的对象，保存时提交该次读取的版本。

| 操作 | 读取和保存的条件 |
|---|---|
| `struct/view/exists` → `modify/deleteChild` | CI 已存在时，`version` 为该 `BCNAME` 的 `PSBCDEFN.VERSION`。属性和 Pit 映射共用此版本。提交原始数字，通过校验后才执行原生保存。 |
| `struct/exists` → `create` | 不存在时返回 `exists=false` 并省略 `version`。创建显式传 `expectedVersion: null`。同名 CI 已被抢先创建时返回 409。 |
| `viewCode` → `modifyCode/deleteCode` | 父 CI 必须存在。已有 Methods 的 `version` 取该程序在 `PSPCMPROG` 的 `PROGSEQ=0` 行。提交原始数字和整段原文 `expectedCode`。成功保存返回新的数据库版本，成功删除后省略 `version`。 |
| 首次保存 Methods | `viewCode` 返回 `programExists=false`、空正文并省略 `version`。提交显式 `expectedVersion: null` 和 `expectedCode: ""`。同一程序已被抢先创建时返回 409。 |

缺少 `expectedVersion` 返回业务码 428。旧版本返回 409。字符串、布尔值、负数、带小数部分的数字，以及普通结构修改或删除程序时使用 null，均返回 400。Methods 原文不符或编译失败也返回 400。服务端持 PCM、BCM 及已有父定义行锁完成比较和保存，失败回滚。结构仍可附带 `expectedState`。`--dry-run` 验证后回滚。

PeopleTools 8.60.10 同一账号的两个 AD 会话实测，保存 CI 映射与保存 Methods 可以交叉进行，两处改动均保留。两个窗口改同一个 Methods 时，AD 允许后保存的正文覆盖先前的正文。API 校验编辑时的原始版本，同一基线并发提交仅一次成功，另一次返回 409。

CLI 的结构快照和 Methods 快照分别绑定环境、服务器、节点、账号及 CI 名称。结构写入使用先前 `struct` 的快照，代码写入使用 `view-code` 保存的文件旁快照或显式 `--snapshot`。冲突时保留改稿和原快照，并将当前状态另存。人工比较并合并后，方可用新基线提交。尚使用 `ciVersionControl=1` 的环境沿用其配套 `ci1:` 字符串契约，切换服务端后须重新读取并核对原改稿。

### 自定义方法 PeopleCode

用户已明确将自定义方法 PeopleCode 纳入 2.0，CI 引用和多语言子结构后置。自定义方法以一个 CI 的完整 `Methods` 程序维护；先读取并保留所有函数，再修改整段正文。不能把某一个函数的正文直接覆盖整个程序，也不通过 Pit 类型 6 创建方法。

```powershell
python scripts/peoplesoft_api.py ci view-code MY_CI --output D:\work\ci-methods.json
python scripts/peoplesoft_api.py ci modify-code MY_CI --file D:\work\ci-methods.pcode --snapshot D:\work\ci-methods.json --project MY_PROJECT
# 删除整个 Methods 前重新读取并审查
python scripts/peoplesoft_api.py ci view-code MY_CI --output D:\work\ci-methods-delete.json
python scripts/peoplesoft_api.py ci delete-code MY_CI --snapshot D:\work\ci-methods-delete.json --project MY_PROJECT --output D:\work\deleted.json
```

正文文件为 UTF-8，可带 BOM。`view-code` 输出 `cachePath` 和 `snapshotPath`；编辑下载文件后，CLI 提交原快照的 `expectedVersion` 和 `expectedCode`，也可用 `--snapshot` 指定先前 view-code 的 JSON。服务端要求父 CI 存在，并拒绝缺失或过期快照、空白正文和编译错误。原生 UpdateProgram 编译后保存，CLI 独立回读整段代码并核对 Project 42 的 Copy/Upgrade on/Done off。`--dry-run` 可以编译检查，但不保存或登记。

直接 REST 使用 `viewCode/modifyCode/deleteCode`，字段为 `kind="ci"`、`name`、`operationType`、`expectedVersion`、`expectedCode`、`peoplecode`、`dryRun`。正文和快照是普通 JSON 字符串，不能套用旧接口的 CommonUtil 入参编码。viewCode 返回 `programExists`、整段 `peoplecode`、版本和完整 `projectItem`；不提供函数签名解析。

`delete-code` 真正删除完整 Methods 程序及其中所有自定义函数，保留 CI 定义、标准方法开关和映射。CLI 删除前保存唯一 UTF-8 备份，结果的 `snapshotPath` 指向该文件；删除后核对原生不存在，登记 42 类型 Delete/Upgrade on/Done off。重复删除报不存在；失败后的恢复记录包含备份路径和已完成写入阶段。备份、快照和迁移后的正文均须重新核实，不能盲目重试。

定义维护不会调用自定义业务方法，也不自动扩展 CI 运行权限。代码编译与 AD 展示检查不代表业务方法已通过运行验收；方法执行和业务授权由使用方另行验证。

## CI 属性和普通 HTML 正文

在本地两版中，CI 的 Pit 按 `Seq` 指定要修改的 `ShortComment`，写入后还要核对父集合和属性名。其他未译属性应继续回退。Methods 正文与普通 HTML 正文在中英文会话共享，翻译 CI 属性时不要随带程序改动。

### Methods 写后结果

正式修改和删除通过验证后，CLI 的 beforeProgramExists、beforeCode 保存原始状态，exists、programExists、peoplecode、afterCode 来自程序的独立回读。此处 exists 指 Methods 程序。直接调用写接口时，peoplecode 和 programExists 为保存前内容和状态。请用 viewCode 复核保存结果。预演不提交。
