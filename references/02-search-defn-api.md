# 定义搜索

REST：`AI_SEARCH_DEFN.v1/`。认证与公共响应见 [安装说明](01-auth-api.md#公共调用规则)。`definitionType` 与官方定义类型表及 `PSPROJECTITEM.OBJECTTYPE` 一致；`OBJECTID1～4` 是键类型，不能用作对象类型。当前只开放下表四类定义搜索，并非官方类型表的全部类型均已支持。

## 请求参数

| 参数 | 类型 | 用途 |
|---|---|---|
| definitionType | JSON 整数，与 definitionKind 二选一 | 0=Record，2=Field，30=SQL，57=应用包；含 0 的请求必须按属性存在性判断，不可按真假判断 |
| definitionKind | 字符串，与 definitionType 二选一 | 仅支持 `project`；Project 是工程容器，没有对应的工程成员 OBJECTTYPE |
| definitionName | 字符串 | 名称搜索，服务端追加 `%` 通配符；省略时按页返回匹配项 |
| recordType / recordDescr | 整数 / 字符串 | Record 类型 / 描述过滤 |
| fieldType | 整数 | Field 类型过滤 |
| appPackageDescr | 字符串 | 应用包描述过滤 |
| sqlType / sqlDescr | 整数 / 字符串 | SQL 子类型 / 正文搜索；0=普通 SQL，1=AE SQL，2=视图 SQL，6=AE XSLT |
| projectDescr | 字符串 | Project 描述过滤 |
| limit / offset | 整数 | 每页 1–200 条，默认 200；offset 从 0 开始 |

```powershell
python scripts/peoplesoft_api.py search record ABSV
python scripts/peoplesoft_api.py search field EMPLID
python scripts/peoplesoft_api.py search sql MY_SQL
python scripts/peoplesoft_api.py search project MY_PROJECT
```

```json
{"definitionType":0,"definitionName":"ABSV","recordType":0,"recordDescr":"假期"}
```

```json
{"definitionType":30,"definitionName":"MY_SQL","sqlType":0}
```

```json
{"definitionKind":"project","definitionName":"MY_PROJECT"}
```

## 编号迁移（2026-11-02）

这是接口参数的破坏性调整，CLI 和服务端须同步部署；`search record/field/sql/apppkg/project` 命令本身不变。原 Record=1 改为0、SQL=65改为30、应用包=104改为57、Project=105改用 `definitionKind=project`；Field=2保持。旧编号不做别名，因为官方1/65/104/105分别表示 Index/Relationships/Test Definitions/Test Framework Test Cases，返回业务 code=400 并说明迁移方式。字符串、空值、小数、未支持类型、同时传两种定位参数同样拒绝；数据库查询异常仍为999。

成功响应的 `data.definitionTypeScheme` 固定为 `PSPROJECTITEM.OBJECTTYPE`。CLI 验证此标识，拒绝把旧接口的结果当成新契约成功。该标识也在无匹配结果时返回，`list` 仍可能被 JSON 层省略；调用方按空列表处理。

## 类型编码

Record：0=表，1=视图，2=子记录，3=派生/工作记录，5=自定义 SQL 表，6=动态视图，7=临时表。

Field：0=字符，1=长字符，2=数字，3=有符号数字，4=日期，5=时间，6=日期时间，8=图片/附件，9=图片引用。

## 搜索结果

成功返回 `data.list`，各类型条目如下；无结果时 `data` 可为空对象，不等于请求失败。

| 类型 | 返回字段 |
|---|---|
| Record | recordName、recordDescr |
| Field | fieldName、fieldType、length |
| 应用包 | packageId、descr |
| SQL | sqlId、sqlType |
| Project | projectName、projectDescr |

搜索不证明定义所有依赖有效；修改前再用对应 struct/view 读取完整定义。字段标签和属性批量查询见 [Record 与 Field](06-record-defn-api.md#精确读取与批量查询)。

## 八类定义列表

这八类 `list` 的说明使用当前登录语言。服务、操作、菜单、消息集、HTML、样式表、CI 取 DESCR，门户取 PORTAL_LABEL。未翻译时回退到基准行。过滤、排序和翻页均使用原始名称。登录语言切换后请从第一页重新读取。

同一只读操作可用 `{"kind":"capabilities"}` 单独[查询服务端能力](01-auth-api.md#服务端能力)，不接受前缀或分页参数。

`2.0.0-dev.2` 新增 `AI_LIST_DEFN_POST`（URI `AI_LIST_DEFN.v1/`），独立授权；支持 service、operation、menu、catalog、portal、html、stylesheet、ci，不改变原有 search 的五类契约。

```powershell
python scripts/peoplesoft_api.py service list C_AI_ --limit 50
python scripts/peoplesoft_api.py service-op list AI_ --after AI_OPER_SQL_DEFN_POST --limit 50
python scripts/peoplesoft_api.py message-catalog list 325
python scripts/peoplesoft_api.py portal list C_AI_ --portal EMPLOYEE --type link
python scripts/peoplesoft_api.py ci list
```

名称参数是字面前缀，省略则列出全部；`%`、`_`、反斜杠均按字面处理，自动转大写。每页 `--limit` 为 1..200，默认 50；结果为 `list[{name,descr}]`、`hasMore`、`nextAfter`。仅在 hasMore=true 时，以 nextAfter 作为下一次 `--after`，保持前缀、门户和类型一致。无结果为空数组。消息集编号按字符串排序。

直接 REST 示例：`{"kind":"html","prefix":"C_AI_","after":"","limit":50}`。门户另传 PortalName 和 RefType=F/C；C 可用 IsLink=true/false 筛选 Link/CREF。CLI 的 folder/cref/link 会设置对应筛选。列表包含可读取的原生定义类型，写入范围仍受各维护接口限制；它不证明依赖有效，也不保证并发修改期间形成一致快照。

分页服务端按完整键排序，返回 `hasMore`，有后续页时将 `nextOffset` 作为下一次的 `offset` 并沿用原筛选条件。各页独立读取，期间修改定义可能改变位置。CLI 自动翻页。应用包行含 `packageRoot` 和 `qualifyPath`，可区分同名子包。
