# SQL 定义

读写分离部署：查询使用 `C_META_DATA_READ` 的对应 `AI_READ_*` URI，写入使用 `C_META_DATA_WRITE` 的原 `AI_OPER_*` URI；处理类分别位于 `C_META_DATA_PKG:MetaData:Read`、`:Write`。CLI 在 split 环境自动选择，完整映射及许可权配置见 [安装与读写分离](01-auth-api.md#读写分离2026-10-30)。下文参数/版本契约继续适用；旧混合 URI 的读取示例须改用对应 Read URI。

通过 Integration Broker REST 接口查看、创建和修改 PeopleSoft SQL 定义。

## SQL 定义版本与保存条件

PANWX25 使用 `sqlVersionControl=2`。已有独立 SQL 的 `view` 返回 `PSSQLDEFN` 中该 `SQLID`、`SQLTYPE=0` 行的数字 `VERSION`。各 Statement 用 Market、DBType、生效日定位，保存共用 SQL 定义版本。PeopleTools 8.60.10 实测，另一个会话保存 1900 年语句后，从旧 AD 窗口保存 2020 年语句收到 SRM (3,2)，两条数据库正文均保持在冲突前的值。

创建前先读目标，不存在时返回 `exists=false` 并省略 `version`。创建提交显式 `expectedVersion: null`，修改提交最初读取的数字。缺字段返回 428，旧版本或被抢先创建返回 409，类型错误或修改时传 null 返回 400。SRM 与父行锁覆盖比较和保存，失败回滚。旧环境仍可使用配套的 `sqlVersionControl=1` 与 `sql1:` 字符串。

CLI 保存完整结构快照，下载的每个 `.sql` 旁保存 `.snapshot.json`，绑定环境、服务器、节点、账号、SQL 名称和精确 Statement 键。带正文文件修改时默认使用该文件旁的快照；显式 `--snapshot` 可选先前结构或对应正文快照。缺快照拒绝写入，不能使用保存前的新读取替换基线。409 时另存最新结构及正文，保留原稿和原快照且不自动重试。

```powershell
# 读取不存在名称后创建；statement.json 仅含 statements 业务数组
python scripts/peoplesoft_api.py sql view MY_SQL --output original.json
python scripts/peoplesoft_api.py sql create MY_SQL statement.json --snapshot original.json
# 已存在定义：使用 view 输出的正文文件及其 sidecar
python scripts/peoplesoft_api.py sql view MY_SQL
python scripts/peoplesoft_api.py sql modify MY_SQL --sqltext-file <下载的.sql> --market GBL --dbtype DEFAULT --effdt 1900-01-01
```

`--descr` 修改目标 Statement 描述，`--comment-file` 修改注释。创建和修改成功后独立回读完整 Statement 集合、正文及描述，原快照不自动推进；下一次编辑重新读取。`--dry-run` 在原生保存校验后回滚，不登记工程；此参数仅适用于定义维护，sql exec/run/write 会拒绝，不能用于数据执行。SQL 定义命令沿用手工 `project insert-item` 登记方式，先读取 Project 原始快照。

直接请求创建时增加 `"expectedVersion":null`，修改时增加 `"expectedVersion":769` 等实际读到的数字。成功响应返回已存在的 `beforeVersion` 和已保存的 `version`。`dryRun:true` 返回拟保存语句及原始数据库版本；预演新建时省略版本并返回 `exists=false`。服务端依赖两侧的 OperSqlDefn 和 Utility:DefinitionVersion，CLI 使用 `scripts/sql_project_operations.py`。

执行数据查询使用 [sql exec/run](10-sql-exec-api.md)，单条 DML 使用单独授权的 sql write。本接口维护 SQL 定义，不授予数据执行权限；sql run 首期只读，按当前数据库与 as-of date 原生选择正文后校验。

## 接口地址

```
POST {PSFT_BASE_URL}/PSIGW/RESTListeningConnector/PSFT_HR/AI_OPER_SQL_DEFN.v1/
```

## 请求体公共参数

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `sqlId` | string | **是** | SQL 对象的唯一标识。可通过 SearchDefinition（definitionType=30）获取 |
| `operationType` | string | 否 | 操作类型，默认为 `"view"`。可选值：`"view"`、`"create"`、`"modify"` |
| `expectedVersion` | integer 或 null | 写入必填 | 本 SQL 定义的原始数字版本，首次创建显式传 null |
| `dryRun` | boolean | 否 | 默认false；定义写入执行校验后回滚 |

> 注意：此接口目前仅支持 SQL 类型 0（普通手工创建的 SQL 对象）。sqlType 由后端硬编码，不需要传。

## 各操作详解

### 1. view — 查看 SQL

无额外必填参数。返回 SQL 的基本信息及所有 Statement 行。

#### 响应 data 结构

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "sqlId": "MY_SQL_001",
    "sqlType": "0",
    "lastUpdate": "Last updated by: panwx, 2026/07/03 10:00:00",
    "statements": [
      {
        "market": "GBL",
        "dbType": "32",
        "effdt": "1900-01-01",
        "sqlText": "SELECT EMPLID, NAME FROM PS_EMPLOYEES WHERE EMPLID = :1",
        "descr": "Query employees",
        "comment": "Long description stored in DB (plain text, not encoded)"
      }
    ]
  }
}
```

| 字段 | 类型 | 说明 |
|------|------|------|
| `sqlId` | string | SQL 标识 |
| `sqlType` | string | SQL 类型（固定 `"0"`） |
| `lastUpdate` | string | 最后更新信息 |
| `statements` | array | Statement 行数组 |
| `statements[].market` | string | 市场（如 "GBL"） |
| `statements[].dbType` | number | 元数据字符码（默认 32；Oracle 专用 50；其余 49~55） |
| `statements[].effdt` | string | 生效日期 |
| `statements[].sqlText` | string | SQL 文本（JSON 转义） |
| `statements[].descr` | string | 描述 |
| `statements[].comment` | string | 长注释（JSON 转义） |

### 2. create — 创建 SQL

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `statements` | array | **是** | Statement 数组，至少一个元素。每项包含以下字段 |

每个 Statement 元素：

| 字段 | 类型 | 必填 | 默认值 | 说明 |
|------|------|------|--------|------|
| `market` | string | 否 | "GBL" | 市场 |
| `dbType` | string | 否 | "" (default) | 数据库类型名称（如 "ORACLE"），后端通过 MappingUtil.GetDbTypeCode 转码 |
| `effdt` | string | 否 | "1900-01-01" | 生效日期 |
| `sqlText` | string | **是** | — | SQL 文本（**JSON 转义**后传输） |
| `descr` | string | 否 | — | 描述 |
| `comment` | string | 否 | — | 长注释（JSON 转义后传输） |

### 3. modify — 修改 SQL

修改指定 market/dbType/effdt 匹配的 Statement 行。

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `market` | string | **是** | 市场（定位要修改的 Statement） |
| `dbType` | string | **是** | 数据库类型（定位要修改的 Statement） |
| `effdt` | string | **是** | 生效日期（定位要修改的 Statement） |
| `sqlText` | string | 否 | 新的 SQL 文本（**JSON 转义**后传输） |
| `descr` | string | 否 | 新的描述 |
| `comment` | string | 否 | 新的长注释（**JSON 转义**后传输） |

## 响应格式

公共响应见 [安装说明](01-auth-api.md#公共调用规则)。

## 编码注意事项

- **create / modify 传入**：`sqlText` 和 `comment` 需 **JSON 转义**后传输，后端通过 `UnEscapeJSON` 自动解码
- **view 返回**：`sqlText` 和 `comment` 为 **JSON 转义**（CLOB 类型，特殊字符需转义）
- `descr` 为明文（VARCHAR 类型，无特殊字符风险）
- 未请求下述排版模式时，`view` 的 `preservesSqlText=true` 表示保留解码后的原文。更早的服务端可能合并全部空白。请在实际环境核对回读结果。

## 与 AD 对齐的正文格式

2026-12-29，panwx25 / PeopleTools 8.60.10 在线验证。新版 CLI 在 `sql create`、`sql modify --sqltext-file`、`ae modify-sql`、`record modify-sql` 请求中自动传顶层布尔值 `formatSqlForAD=true`。不需要更改输入文件。只改描述、备注时不传此项，其他 Statement 不重排。该功能不处理 `sql exec`、`sql run` 或 `sql write`。

- 普通文本先将连续半角空格合为一个，再把每个换行和制表符换为一个空格，去掉末尾排版空白。CRLF 只算一次。换行加缩进通常形成两个空格。AD 重开时自行排版，回读文件显示的是存储正文。
- 单引号、Oracle `q` 引号、带引号的名称、块注释、提示和 `--` 行注释结束符保留原文。测试中 AD 手工保存会合并行注释后的换行，可能让下一行失效。这种情况下要核对注释边界。
- 写响应的 `sqlTextFormatVersion=1` 确认服务端采用上述规则。CLI 从原稿计算预期正文，独立回读并逐字核对。独立 SQL 可先用 `--dry-run` 查看事务内正文，不执行语句。直接 API 省略开关或传 `false` 仍按原有协议保存。
- 2.1.2 随包工程已包含此修订。旧服务端不返回格式版本时，CLI 仍按旧协议核对。新行为只在提交正文时生效，已有定义不会自动变更。

## 完整示例

### 查看 SQL

```json
{
  "sqlId": "MY_SQL_001",
  "operationType": "view"
}
```

### 创建 SQL

```json
{
  "sqlId": "MY_SQL_002",
  "operationType": "create",
  "statements": [
    {
      "market": "GBL",
      "sqlText": "SELECT EMPLID, NAME FROM PS_EMPLOYEES"
    }
  ]
}
```

### 修改 SQL

```json
{
  "sqlId": "MY_SQL_001",
  "operationType": "modify",
  "market": "GBL",
  "dbType": "",
  "effdt": "1900-01-01",
  "sqlText": "SELECT EMPLID, NAME FROM PS_EMPLOYEES WHERE EMPLID = :1"
}
```

## 数据库类型选择和保存核验

输入 `""`、`DEFAULT`、`32` 均定位默认 Statement；ORACLE、2、50 均定位 Oracle 专用 Statement，不能用于默认行。其余兼容输入为 DB2/1/49、INFORMIX/3/51、DB2UNIX/4/52、TIMESTEN/5/53、SYBASE/6/54、MICROSOFT/7/55；CLI 还接受 SQLSERVER。未知值会报错。

modify 找不到完整 market/dbType/effdt 时返回错误，不再更新时间或假报成功。先 view 再按实际行定位。CLI 的 sql modify --sqltext-file 会自动回读并核对目标行和正文；仅修改描述/注释或直接调用 REST 时仍需自行回读。

修订后的 create、modify 预演返回事务内原生读取的 statements，调用方可在回滚前核对 SQL 和说明。下一次保存仍须使用独立 view 的版本。

## 单个变体的多语言说明

本地 8.55 和 8.60 已核 `SQLTYPE=0`。每次明确选择 market、dbType 和 effdt。`descr`、`comment` 随登录语言保存，省略保留，传空串清空该列。正文共用，翻译时不要随请求附上别的变体的正文。切换语言后重新取快照。修订后的写类只保留目标变体的新增译文，不再给其他未译语句固化回退值。旧工程需先核对安装清单。
