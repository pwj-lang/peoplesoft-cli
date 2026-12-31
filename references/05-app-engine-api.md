# AE 定义

各动作的版本归属、空值和冲突码见[数据库版本与保存判定](native-definition-versions.md)。

读写分离部署：查询使用 `C_META_DATA_READ` 的对应 `AI_READ_*` URI，写入使用 `C_META_DATA_WRITE` 的原 `AI_OPER_*` URI；处理类分别位于 `C_META_DATA_PKG:MetaData:Read`、`:Write`。CLI 在 split 环境自动选择，完整映射及许可权配置见 [安装与读写分离](01-auth-api.md#读写分离2026-10-30)。下文参数/版本契约继续适用；旧混合 URI 的读取示例须改用对应 Read URI。

公共认证与响应见 [安装说明](01-auth-api.md#公共调用规则)。

通过 Integration Broker REST 接口查看和操作 PeopleSoft Application Engine 定义。

## 结构读取与登录语言

动作读取依赖视图 `PS_C_AE_ACTION_SEQ`。若双语均报 400，先检查当前属主是否有有效视图，再对照 `C_AE_ACTION_SEQ` 的视图 SQL 和实际结果。两台本地机中 H、W、D、P、S、C、M、N 顺序为 1 至 8。导入 Record 和 SQL 定义后仍需核对数据库对象。仅缺失时按已核对的定义单独创建。

本地 8.55 和 8.60 已更新读取类。程序头按 `AE_APPLID` 读取，`descr` 和 `comment` 分别来自 `DESCR` 和 `DESCRLONG`。登录非基准语言时由原生 Record 解析 `PSAEAPPLLANG`，无语言行回退基准值。Section、Step、Action 的描述需单独核对。新建使用 `ae create`。2.1.0 随包工程已包含读取修订和下面的修改入口。

## 修改已有程序头

```powershell
$s = python scripts/peoplesoft_api.py ae struct MY_AE --json | ConvertFrom-Json
python scripts/peoplesoft_api.py ae modify MY_AE --descr "月末核对" --snapshot $s.snapshotPath --project MY_PROJECT --dry-run --json
```

确认 `language`、`descr`、`comment` 和工程键后，用相同快照去掉 `--dry-run` 提交。预演不改版本或登记工程。实际保存后 CLI 回读并登记类型 33 的程序键，新快照见 `structureSnapshotPath`。所有语言共用 `PSAEAPPLDEFN.VERSION`，Section 版本保持不变。

直接调用 `modifyApplicationEngine` 传 `aeId`、原始数字 `expectedVersion`、可选布尔 `dryRun`，以及至少一个文本字段。`descr` 最长 30 个字符，`comment` 需先按 CommonUtil EscapeJSON 转义，CLI 直接接收原文。操作限定程序头，不能传语言、Section、正文文件或 JSON null。缺版本返回 428，旧版本返回 409，需先核对原稿。

基准语言更新主行，非基准语言只写当前 `PSAEAPPLLANG`。首次补译时未传列继承基准文本，以后省略保留该译文。显式传空字符串会清空该列。双机 AD 实测清空译文描述后显示空白。命令行需保留空参数，可用 `--descr=`。

## 数据库版本与 CLI 快照

AE 结构的 `version` 来自 PSAEAPPLDEFN。按名插入 Section 还需原始 `expectedSectionVersion`，新名称传 null。修改 Section 下的 Step 或 Action 用该 Section 的 PSAESECTDEFN.VERSION，Market、DBType 和生效日共同确定明细。

SQL 正文按实际绑定的 PSSQLDEFN（SQLTYPE=1）校验。PeopleCode 单独校验该 Action 的 PSPCMPROG.VERSION。删除 Section、Step 或 Action 同时提交该范围原始正文版本表 `expectedBodyVersions`，键为 Step|ActionType，无正文时传空对象。结构改动同时推进 AE 主版本，已打开的旧 AD 窗口会收到 AEM (3,1)。

CLI 结构快照绑定环境、服务器、节点、账号和 AE；代码/SQL 快照再绑定 Section、Market、DBType、EffDt、Step，SQL 还绑定 Action。`modify-code` / `modify-sql` 使用输入文件旁的 `.snapshot.json`，也可显式 `--snapshot`；`delete-code` 使用对应代码快照。409 另存最新结构，保留原稿及原快照，不自动取新版本重试。写后独立回读并登记完整工程键；登记失败只补登记。

```powershell
python scripts/peoplesoft_api.py ae struct MY_AE --json
python scripts/peoplesoft_api.py ae view-code MY_AE --sectionid WORK --stepid First --output D:\work\original-code.json
python scripts/peoplesoft_api.py ae modify-code MY_AE --sectionid WORK --stepid First --file D:\work\edited.pcode --snapshot D:\work\original-code.json --project MY_PROJECT
python scripts/peoplesoft_api.py ae view-sql MY_AE --sectionid WORK --stepid First --actiontype S --json
```

`view-code` / `view-sql` 输出正文缓存与快照路径。结构写入使用前次 `struct` 快照，成功后刷新结构快照；正文编辑须重新读取正文快照。旧客户端不能绕过服务端版本要求，须同时部署新版 CLI 和原生编译工程。下文直接 API 的写入示例均须补充原始 `expectedVersion`。

## 删除 Section、Step、Action

| CLI / operationType | 精确范围 |
|---|---|
| `delete-section` / `deleteSection` | `sectionId + market + dbType + effdt` 的一个版本，级联其 Step/Action；最后一个版本才移除 Section 头；拒绝 MAIN 和仍被其他静态 Call Section 引用的 Section |
| `delete-step` / `deleteStep` | 上述完整版本加 `stepId`，级联其 Action；保留相邻 Step 和其他版本 |
| `delete-action` / `deleteAction` | 上述完整键再加 `actionType`；支持 S/P/M/W/C/H/N/X/D，保留父 Step 和其他 Action |

三个命令都使用结构快照，支持 `--dry-run`、`--snapshot`、`--output`、`--json` 和 `--project`。Market 默认 GBL、DBType 默认空、EffDt 默认 1900-01-01；其他版本应显式指定。`delete-section` 不接受 Step/Action 参数，`delete-step` 不接受 Action 参数，防止误扩大删除范围。不存在目标返回错误，不当作成功。

```powershell
python scripts/peoplesoft_api.py ae struct MY_AE --output D:\work\original-ae.json
python scripts/peoplesoft_api.py ae delete-action MY_AE --sectionid WORK --stepid First --actiontype P --snapshot D:\work\original-ae.json --project MY_PROJECT --dry-run
python scripts/peoplesoft_api.py ae delete-action MY_AE --sectionid WORK --stepid First --actiontype P --snapshot D:\work\original-ae.json --project MY_PROJECT
python scripts/peoplesoft_api.py ae delete-step MY_AE --sectionid WORK --stepid Other --project MY_PROJECT
python scripts/peoplesoft_api.py ae delete-section MY_AE --sectionid WORK --market GBL --dbtype 2 --effdt 2026-01-01 --project MY_PROJECT
```

删除 PeopleCode Action 时原生删除其程序；仅删程序、保留 Action 仍用 `delete-code`。SQL Action 删除仅清理其精确 Market/DBType/EffDt SQL 段，保留仍被其他 Action 引用的段；末段移除后原生删除 SQL 定义。Log Message 清理消息参数及 Step 消息属性；Call Section 清除调用属性；不删除共享消息或被调用的 AE。空 Step 可以保留，之后可继续添加 Action。

响应 `projectItems` 包含完整四位置 ID/Value 和 `deleted`：父 AE（33）Copy；存续 Section（34）Copy、末版本删除后 Delete；移除的程序（43）Delete；SQL（30，子类型1）按定义是否存续选择 Copy/Delete。均设 Upgrade=on、Done=off。dry-run 仅返回计划，不修改定义、版本或工程；不能证明实际删除成功。

`struct.sections` 列出全部 Section，含未被 MAIN 调用的分支；原 `program` 继续保留 MAIN。Call Section 的嵌套展示最多八层，完整本地结构以 `sections` 为准。整份 AE 删除没有新增 CLI 命令；动态业务引用及其他环境迁移须按实际使用独立核验。

## 接口地址

```
POST {PSFT_BASE_URL}/PSIGW/RESTListeningConnector/PSFT_HR/AI_OPER_APP_ENGINE.v1/
```

## 请求体公共参数

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| aeId | string | **是** | Application Engine 的唯一标识 |
| operationType | string | **否** | 操作类型，默认为 `struct` |
| expectedVersion | integer / null | 写入必填 | 对应保存单位的原始数据库版本，新建或首次保存正文传 null |

## operationType 参数说明

| operationType | 说明 |
|---------------|------|
| struct | **默认**，返回 AE 的完整结构（基本信息 + Main Section + 所有 Step 和 Action） |
| createApplicationEngine | 创建一个新的 AE |
| modifyApplicationEngine | 按会话语言修改已有程序头，使用程序版本，支持 dryRun |
| insertSection | 添加一个 Section |
| insertStep | 添加一个 Step，可附带插入 Actions |
| insertAction | 添加一个 Action |
| viewSQL | 查看 Step 中 Action 绑定的 SQL 语句 |
| modifySQL | 修改 Step 中 Action 绑定的 SQL 语句 |
| viewPeopleCode | 查看 Step 中 PeopleCode Action 的代码 |
| modifyPeopleCode | 修改 Step 中 PeopleCode Action 的代码；拒绝空白正文 |
| deletePeopleCode | 删除指定 Action 的程序，保留 Section/Step/Action；定位参数同 viewPeopleCode，并需 expectedCode，可选 dryRun |
| deleteSection | 删除精确 Section 版本及其 Step/Action；见上方删除契约 |
| deleteStep | 删除精确 Step 及其 Action |
| deleteAction | 删除精确 Action 和所属程序/SQL 段/消息参数 |
| insertStateRecord | 插入 SQL Table / Derived/Work State Record（记录需含有 PROCESS_INSTANCE Key；Derived 的跨提交保留取决于 Restart 设置） |
| insertTempTable | 插入 Temp Table（记录名需含有 PROCESS_INSTANCE 字段且为 Key） |

---

## 各操作请求体详解

CLI 的 `ae create/insert-section/insert-step/insert-action --file definition.json` 接受对应操作的业务属性对象，包括 `Sections/steps/actions` 及重启选项。文件不能覆盖 `aeId/operationType/expectedVersion/dryRun` 或命令行定位键；重复提供 `descr/comment` 会拒绝。代码/SQL 命令的 `--file` 仍读取 UTF-8 正文。创建后独立检查头属性、Section/Step/Action 结构和工程登记；Process Definition 与调度配置不在此命令范围。

### 1. struct — 查看 AE 结构

无需额外参数。返回 AE 的基本信息、所有 Section 的 Step 和 Action 详情。

### 2. createApplicationEngine — 创建 AE

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| descr | string | 否 | AE 描述，不传则默认与 aeId 相同 |
| programType | string | 否 | 程序类型 |
| tempTblInstance | number | 否 | 临时表实例数 |
| recordUse | number | 否 | 记录使用 |
| comment | string | 否 | 注释（需 JSON 转义后传） |
| disableRestart | string | 否 | 是否禁用重启（Y/N） |
| appLibrary | string | 否 | Application Library（属性区分大小写） |
| Sections | array | 否 | Section 数组，用于批量创建 Section |

### 3. insertSection — 插入 Section

| 参数 | 类型 | 必填 | 默认值 | 说明 |
|------|------|------|--------|------|
| sectionId | string | 否 | 自动生成（Section1 / Section2 ...） | Section 名称 |
| market | string | 否 | GBL | 市场 |
| dbType | string | 否 | — | 数据库类型 |
| effdt | date | 否 | 1901-01-01 | 生效日期 |
| descr | string | 否 | "{sectionId} description" | 描述 |
| autoCommit | string | 否 | N | 是否自动提交（Y/N） |
| sectionType | string | 否 | P | Section 类型 |
| publicAccess | string | 否 | N | 是否公共访问（Y/N） |
| steps | array | 否 | — | 要同时创建的 Step 数组 |

### 4. insertStep — 插入 Step

| 参数 | 类型 | 必填 | 默认值 | 说明 |
|------|------|------|--------|------|
| sectionId | string | **是** | — | 所属 Section |
| market | string | **是** | — | 市场 |
| dbType | string | **是** | — | 数据库类型 |
| effdt | date | **是** | — | 生效日期 |
| stepId | string | 否 | 自动生成（Step01 / Step02 ...） | Step 名称 |
| descr | string | 否 | "{stepId} description" | 描述 |
| afterStepId | string | 否 | Section 最后一个 Step | 在哪个 Step 之后插入 |
| commitAfter | string | 否 | D | 提交策略 |
| abendAction | string | 否 | A | 异常处理：A=Abort, I=Ignore, S=Suppress |
| actions | array | 否 | 插入一个默认 SQL Action | 要同时插入的 Action 列表 |

### 5. insertAction — 插入 Action

| 参数 | 类型 | 必填 | 默认值 | 说明 |
|------|------|------|--------|------|
| sectionId | string | **是** | — | 所属 Section |
| market | string | **是** | — | 市场 |
| dbType | string | **是** | — | 数据库类型 |
| effdt | date | **是** | — | 生效日期 |
| stepId | string | **是** | — | 所属 Step |
| actionType | string | **是** | — | Action 类型（见下方 actionType 取值） |
| descr | string | 否 | 根据 actionType 自动生成 | 描述 |
| reuseStatement | string | 否 | N | 是否复用 SQL Statement（Y/N/S），仅 SQL 相关类型有效 |
| doSelectType | string | 否 | 空 | Do Select 类型：空=Select/Fetch, F=Re-Select, R=Restartable |
| callSectionAeId | string | 否 | — | Call Section 的目标 AE ID（actionType=C 时） |
| callSectionId | string | 否 | — | Call Section 的目标 Section（actionType=C 时） |
| messageSetNbr | int | 否 | — | Log Message 的消息集编号（actionType=M 时） |
| messageNbr | int | 否 | — | Log Message 的消息编号（actionType=M 时） |
| messageParameter | string | 否 | — | Log Message 的参数（actionType=M 时） |
| peoplecodeOnReturn | string | 否 | S | PeopleCode 返回行为（actionType=P 时）：S=Skip, E=Error, B=Break |

### actionType 取值

| 值 | 说明 | 默认描述 |
|----|------|----------|
| S | SQL | SQL |
| P | PeopleCode | PeopleCode |
| M | Log Message | Log Message |
| W | Do While | Do While |
| C | Call Section | Call Section |
| H | Do When | Do When |
| N | Do Util | Do Util |
| X | XSLT | XSLT |
| D | Do Select | Do Select |

### 6. viewSQL — 查看 SQL

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| sectionId | string | **是** | — |
| market | string | **是** | — |
| dbType | string | **是** | — |
| effdt | date | **是** | — |
| stepId | string | **是** | — |
| actionType | string | **是** | 哪个 Action 的 SQL |

返回 `sqlText`（JSON 转义）、`sqlId`、`sqlType`、`stmtCount`、`lastUpdate`。

### 7. modifySQL — 修改 SQL

`ae modify-sql` 对 SQL 正文自动请求[与 AD 对齐的格式](04-sql-defn-api.md#与-ad-对齐的正文格式)。服务端确认 `sqlTextFormatVersion=1` 时，按格式处理后的预期正文逐字回读核对。保留 Meta-SQL、字面量和行注释结束符，原始文件及版本快照不变。

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| sectionId | string | **是** | — |
| market | string | **是** | — |
| dbType | string | **是** | — |
| effdt | date | **是** | — |
| stepId | string | **是** | — |
| actionType | string | **是** | 哪个 Action 的 SQL |
| sqlText | string | **是** | SQL 文本（需 JSON 转义后传） |

### 8. viewPeopleCode — 查看 PeopleCode

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| sectionId | string | **是** | — |
| market | string | **是** | — |
| dbType | string | **是** | — |
| effdt | date | **是** | — |
| stepId | string | **是** | — |

返回 `peoplecode`（JSON 转义）、`lastUpdate`。

### 9. modifyPeopleCode — 修改 PeopleCode

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| sectionId | string | **是** | — |
| market | string | **是** | — |
| dbType | string | **是** | — |
| effdt | date | **是** | — |
| stepId | string | **是** | — |
| peopleCode | string | **是** | PeopleCode 代码（需 JSON 转义后传） |

修改时会自动编译，编译失败则返回错误信息及位置。

### 10. insertStateRecord — 插入 State Record

| 参数 | 类型 | 必填 | 默认值 | 说明 |
|------|------|------|--------|------|
| recName | string | **是** | — | 记录名，需在 PSRECDEFN 中存在 |
| isDefault | string | 否 | N | 是否为默认 State Record（Y/N） |

插入前校验：

- 记录在 PSRECDEFN 中存在（RECTYPE=0）
- 记录有 PROCESS_INSTANCE 字段且该字段是 Key（PSRECFIELD.USEEDIT 的 Key 位）
- 该 State Record 未在 PSAEAPPLSTATE 中已存在

### 11. insertTempTable — 插入 Temp Table

| 参数 | 类型 | 必填 | 默认值 | 说明 |
|------|------|------|--------|------|
| recName | string | **是** | — | 记录名，需在 PSRECDEFN 中存在 |

插入前校验：

- 记录在 PSRECDEFN 中存在且为真实 Temp Table（RECTYPE=7）
- 记录有 PROCESS_INSTANCE 字段且该字段是 Key（PSRECFIELD.USEEDIT 的 Key 位）
- 该 Temp Table 未在 PSAEAPPLTEMPTBL 中已存在

> Temp Table 的实例数（TEMPTBLINSTANCES）属于 AE 级属性，新增 Temp Table 时不需传此参数。

---

## 响应格式

所有操作返回统一格式：

### struct 操作返回的 data 结构

| 字段 | 说明 |
|------|------|
| descr | AE 的简短描述 |
| comment | AE 的详细描述（JSON 转义） |
| lastUpdate | 最后修改人及时间 |
| program | AE 执行的入口 Section |

### program 结构

| 字段 | 说明 |
|------|------|
| sectionType | Section 类型 |
| publicAccess | 是否公共访问 |
| detail | Section 明细数组 |

### detail 中的每个元素

| 字段 | 说明 |
|------|------|
| market | 市场 |
| dbType | 数据库类型 |
| descr | 描述 |
| effdt | 生效日期 |
| effStatus | 生效状态（A/I） |
| autoCommit | 是否自动提交（Y/N） |
| steps | Step 数组（已按 SEQ_NUM 排序） |

### Step 结构

| 字段 | 说明 |
|------|------|
| stepId | Step 标识 |
| activeStatus | 有效状态（A=有效, I=无效） |
| abendAction | 异常处理：A=Abort, I=Ignore, S=Suppress |
| commitAfter | 提交策略 |
| descr | 描述 |
| actions | Action 数组 |

### Action 结构

| 字段 | 说明 | 适用类型 |
|------|------|----------|
| actionType | Action 类型（S/P/M/W/C/H/N/X/D） | 全部 |
| reuseStatement | 是否复用 SQL Statement（Y/N/S） | 仅 H/W/N/D/S |
| sqlId | SQL ID | 仅 H/W/N/D/S |
| doSelectType | Do Select 类型（空/F/R） | 仅 D |
| descr | 描述 | 全部 |
| callSectionAeId | Call Section 的目标 AE ID | 仅 C |
| callSectionId | Call Section 的目标 Section | 仅 C |
| section | Call Section 的目标 Section 结构（递归） | 仅 C |
| messageSetNumber | 消息集编号 | 仅 M |
| messageNumber | 消息编号 | 仅 M |
| messageParameters | 消息参数 | 仅 M |

### viewSQL 返回的 data 结构

| 字段 | 说明 |
|------|------|
| sqlId | SQL 标识 |
| sqlType | SQL 类型 |
| sqlText | SQL 文本（JSON 转义） |
| stmtCount | 语句数 |
| lastUpdate | 最后修改人及时间 |

### viewPeopleCode 返回的 data 结构

| 字段 | 说明 |
|------|------|
| peoplecode | PeopleCode 代码（JSON 转义）；无程序时为空字符串或 null |
| programExists | 原生程序是否存在；不表示 AE Action 是否存在 |
| lastUpdate | 最后修改人及时间 |

---

## 请求示例

```json
{
  "aeId": "HPS_AE_SAL_CAL",
  "operationType": "struct"
}
```

```json
{
  "aeId": "HPS_AE_SAL_CAL",
  "operationType": "insertStep",
  "sectionId": "MAIN",
  "market": "GBL",
  "dbType": " ",
  "effdt": "1901-01-01",
  "stepId": "Step03",
  "descr": "Step03 description",
  "afterStepId": "Step02",
  "commitAfter": "D",
  "abendAction": "A"
}
```

```json
{
  "aeId": "HPS_AE_SAL_CAL",
  "operationType": "insertStateRecord",
  "recName": "PS_HPS_AE_AUDIT"
}
```

```json
{
  "aeId": "HPS_AE_SAL_CAL",
  "operationType": "insertTempTable",
  "recName": "PS_HPS_TMP_SALARY"
}
```

> 所有代码类参数（SQL 文本、PeopleCode、comment）在传输时需经过 JSON 转义。PS_TOKEN 过期后需重新登录获取。

## 删除 Action 程序

```powershell
python scripts/peoplesoft_api.py ae delete-code MY_AE --sectionid MAIN --market GBL --dbtype '' --effdt 1900-01-01 --stepid Step01 --project MY_PROJECT --dry-run
```

必须核对完整 Section 版本；本命令保留 PeopleCode Action。省略 `--dry-run` 执行删除；支持 `--output`。原生七项键与四位置 Project 复合键不同，使用 [删除流程](development-standards.md#peoplecode-真正删除)，不要直接手工登记。

## 新建后的工程核对

程序头为 33，逐个实际 Section 还应有类型 34 的 `AE_APPLID + AE_SECTION`。核对 `struct` 和工程清单，原生导出应同时出现 AEM 与相应的 AES。只有程序头时先核实写类版本并补登记遗漏的节，避免重复创建程序。两版实测 Section、Step、Action 的结构说明在切换语言后相同。

### 空节回读

读类按实际 Fill 行数返回节明细与步骤。没有步骤时 steps 是空数组。新建空节及删除最后一步后的结果均按此检查。若收到没有 stepId 的空对象，请核对读类部署。
