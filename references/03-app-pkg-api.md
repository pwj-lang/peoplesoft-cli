# 应用包与类代码

读写分离部署：查询使用 `C_META_DATA_READ` 的对应 `AI_READ_*` URI，写入使用 `C_META_DATA_WRITE` 的原 `AI_OPER_*` URI；处理类分别位于 `C_META_DATA_PKG:MetaData:Read`、`:Write`。CLI 在 split 环境自动选择，完整映射及许可权配置见 [安装与读写分离](01-auth-api.md#读写分离2026-10-30)。下文参数/版本契约继续适用；旧混合 URI 的读取示例须改用对应 Read URI。

REST：`AI_OPER_APP_PKG_POST.v1/`。接口支持读取目录、创建应用根包、修改根包描述与备注、维护类代码、新增类/子包，以及删除类、子包和整个应用包。认证和响应见 [安装说明](01-auth-api.md#公共调用规则)。

## 版本快照与写入契约

写入使用原始读取快照的版本。panwx25 的读接口返回原生数字，CLI 通过 JSON 数字传递，写接口在 APM、PCM 锁内核对再保存。

| 写入对象 | 原始快照与 expectedVersion |
|---|---|
| 修改或删除类程序 | 传精确类的 `viewPeopleCode.version`。删除程序也可从结构快照中取该类的 `programVersion`。 |
| 新增类、子包，或删除类、子包、根包 | 传 `default.version`，对应根包的结构版本。单独编辑同包程序未必改变该版本。 |
| 修改已有根包描述或备注 | 传 `default.version`，所有语言共用根包 `PSPACKAGEDEFN.VERSION`。 |
| 新建根包或向空类壳首次写代码 | 读取确认 `exists=false` 或 `programExists=false` 且没有版本时，显式传 JSON `null`。写接口持锁重查对象是否仍处于该状态。 |

缺少 `expectedVersion` 返回 428，版本不符返回 409。数字写入响应返回同一作用域的最新数字版本，对象或程序不存在时省略版本。调用方应保留编辑前的快照。panwx25 写接口只接收上述数字或明确的空状态。CLI 仍可向旧版读写配套部署传回其原始字符串令牌；升级写端后，旧字符串快照需要重新读取并核对改稿。

| 响应 JSON code | 客户端处理 |
|---|---|
| 428 | 缺少 expectedVersion，先获取快照 |
| 409 | 版本冲突，拒绝本次写入；重新读取结构和目标代码，保留本地改稿，合并后显式提交 |
| 403 | 正在执行的 OperAppPackage 不能通过自身接口修改、删除，包含它的祖先包也不能删除；使用 AD |
| 404 | 除结构读取/创建外，所需根包不存在 |
| 400 | 路径、操作、编译或其他请求校验失败，检查 message |

这些是响应体的 code，不保证对应 HTTP 状态。冲突不自动重试写入。元数据保存与 Project 登记分步执行，登记失败须补登记，不能重复删除。

## 请求参数与操作

| 参数 | 说明 |
|---|---|
| packageRoot | 必填精确根包名，搜索 definitionType=57（PSPROJECTITEM.OBJECTTYPE） |
| operationType | 省略/空/default=结构；其他操作见下表 |
| classPath | 除结构查询外必填，从根包开始、用冒号分隔；创建、修改或删除根包时等于 packageRoot |
| expectedVersion | 所有写操作必填，按上表传入原始数字版本或明确的 null；旧版读写配套部署沿用其原始令牌 |
| peoplecode | modifyPeopleCode 必填；insertClass 可选，完整正文按 CommonUtil EscapeJSON 编码，CLI 自动处理 |
| expectedCode | deletePeopleCode 还须提供新鲜代码快照，编码同 peoplecode |
| dryRun | 根包文本修改与四种删除可选。预演只返回计划，定义、版本和工程不变 |
| descr / comment | createApplicationPackage 可选，modifyApplicationPackage 至少传一个。descr 最长 30 字符，comment 按 CommonUtil EscapeJSON 编码，CLI 直接传原文 |

| operationType | 行为 |
|---|---|
| default | 返回 exists/packageTree/version；存在时另有 descr/comment/lastUpdate |
| createApplicationPackage | 从不存在名称快照新建空根包；classPath 等于 packageRoot；拒绝覆盖已有根包和残留的包/类行 |
| modifyApplicationPackage | 仅修改已有根包的当次登录语言文本，classPath 等于 packageRoot |
| viewPeopleCode | 获取精确类程序及版本，空类壳仍可读取 |
| modifyPeopleCode | 原生编译保存；类必须存在，允许在空类壳上创建程序；拒绝空白正文 |
| insertClass | 新增一个类，可附代码；代码编译失败时不保留新类壳 |
| insertPackage | 新增一级或二级子包，父包须已存在 |
| deletePeopleCode | 删除程序，保留类壳；沿用 expectedCode 和完整 Project 键校验 |
| deleteClass | 删除一个精确类的程序及类定义，也支持空类壳 |
| deletePackage | 删除一个子包及其全部后代，保留父包和其他分支；Foo 不匹配 Foo2 |
| deleteApplicationPackage | 删除整个 packageRoot 的类、程序、子包、语言数据及根包 |

名称以字母开头，后续只含字母、数字和下划线，每段最多 30 个字符；根包下最多两级子包。结构删除返回 `targets` 和 `projectItems`；每个工程条目含 objectType、objectId1～4、objectValue1～4、deleted。被删除程序登记 58/Delete，被删除包登记 57/Delete；保留的直接父包登记 57/Copy，以迁移类清单变化。删除调用不修改外部引用它的业务定义。

**PeopleTools 8.60.10 实测限制**：AppPackageDefn_Manager.DeleteDefn 收到子包键也会按 PACKAGEROOT 删除整包，不能用于子包删除。处理类仅在整包删除中调用此入口；子包精确清理 PSPACKAGEDEFN/PSPACKAGELANG、写入 PSPACKAGEDEL，并同步 APM/SYS 缓存版本。程序删除仍走 PeopleCodeProgram_Manager.DeleteDefn。其他 PeopleTools/数据库尚未验证。

下例的 123 表示本次结构读取返回的数字版本，调用时使用原始快照值。

```json
{"packageRoot":"MY_ROOT","operationType":"deletePackage","classPath":"MY_ROOT:App","expectedVersion":123,"dryRun":true}
```

## 修改已有根包

```powershell
$s = python scripts/peoplesoft_api.py app-pkg struct MY_ROOT --json | ConvertFrom-Json
python scripts/peoplesoft_api.py app-pkg modify-root MY_ROOT --comment "月末核对工具" --snapshot $s.snapshotPath --project MY_PROJECT --dry-run --json
```

预演核对 `language`、`descr`、`comment` 和工程键。用原快照去掉 `--dry-run` 提交。CLI 自动填充 `classPath`，不接受路径或正文文件。直接调用 `modifyApplicationPackage` 要传 `packageRoot`、同名 `classPath`、原始数字 `expectedVersion`、至少一列文本及可选布尔 `dryRun`。不能另传语言或 JSON null。

基准会话修改根包主行。其他会话按根包、点号路径、包名与登录语言写 `PSPACKAGELANG`。首次补译时省略的列继承基准值，以后省略表示保留现有译文。空字符串表示清空，双机 AD 实测 `--comment=` 对应的空备注显示为空白。实际写入只推进根包版本，子包和类程序各自的版本保持独立。CLI 回读后登记类型 57 的根包键，返回 `structureSnapshotPath`。2.1.0 随包工程已包含此入口。

## CLI 工作流

```powershell
$first = python scripts/peoplesoft_api.py app-pkg struct MY_ROOT --json | ConvertFrom-Json
$root = python scripts/peoplesoft_api.py app-pkg create-root MY_ROOT --descr "应用根包" --project MY_PROJECT --snapshot $first.snapshotPath | ConvertFrom-Json
$child = python scripts/peoplesoft_api.py app-pkg insert-package MY_ROOT 'MY_ROOT:App' --project MY_PROJECT --snapshot $root.structureSnapshotPath | ConvertFrom-Json
python scripts/peoplesoft_api.py app-pkg insert-class MY_ROOT 'MY_ROOT:App:TestClass' --project MY_PROJECT --snapshot $child.structureSnapshotPath
python scripts/peoplesoft_api.py app-pkg view-code MY_ROOT 'MY_ROOT:App:TestClass'
# 编辑 Cached 所指文件，保留旁边的 .snapshot.json。将下方路径替换为该文件。
$saved = python scripts/peoplesoft_api.py app-pkg modify-code MY_ROOT 'MY_ROOT:App:TestClass' D:\work\class.pcode --project MY_PROJECT | ConvertFrom-Json
python scripts/peoplesoft_api.py app-pkg delete-code MY_ROOT 'MY_ROOT:App:TestClass' --snapshot $saved.savedSnapshotPath --project MY_PROJECT --dry-run
python scripts/peoplesoft_api.py app-pkg delete-class MY_ROOT 'MY_ROOT:App:TestClass' --snapshot $saved.structureSnapshotPath --project MY_PROJECT --dry-run
python scripts/peoplesoft_api.py app-pkg delete-package MY_ROOT 'MY_ROOT:App' --snapshot $saved.structureSnapshotPath --project MY_PROJECT --dry-run
python scripts/peoplesoft_api.py app-pkg delete-root MY_ROOT --snapshot $saved.structureSnapshotPath --project MY_PROJECT --dry-run
```

省略 `--dry-run` 才执行删除。所有写命令要求 `--project` 或当前工程，独立回读后按完整键登记并校验迁移标记。支持 `--output` 保存结果。重复读取另存文件，多份结构有差异时使用 `--snapshot` 指定编辑时的快照。写后 `structureSnapshotPath` 对应包结构。`modify-code` 使用类程序工作副本旁的原始快照，独立核对程序版本，成功后从 `savedFilePath` 和 `savedSnapshotPath` 继续编辑。409 时保留本地改稿，目标仍可读取时另存逐行差异。

`create-root` 只接受新版不存在名称快照，支持 `--descr`、`--comment`，不接受代码文件或 `--dry-run`。成功后回读根包属性及版本，按服务端完整键登记 57/Copy（Package=Root、Qualify Path=`.`）。`delete-root` 会删除该根下全部类程序、子包及根包；先预演并核对范围，真正删除后回读不存在、独立搜索，并将全部返回键登记 Delete。删除前的原结构和程序备份保留，不能用作新建同名根包的快照。

CLI 遇到 409 会另存 `conflict_*` 最新结构、受影响类的代码及版本快照，保留原改稿和原快照。人工合并后使用新下载文件或显式 --snapshot 再提交。目标被其他人删除时报告读取失败，不当成成功写入。若写入已确认而后续回读发生并发变化，报告已确认写入，不能误称为“写入被拒绝”。

结构删除前保存受影响子树及代码 JSON；delete-code 另存唯一 UTF-8 正文。删除后的完整 Project 键见 [Project 管理](11-oper-project-defn-api.md)。包处理类、CLI 和快照协议须一起更新；旧客户端写入被拒绝，旧服务端返回值不能作为新版校验已部署的证据。

## 新增带代码的类

`app-pkg insert-class` 在完整类路径后可以传 UTF-8 文件。省略文件只建类壳，传空文件会拒绝。跨子包同名的类按完整路径区分。

```powershell
python scripts/peoplesoft_api.py app-pkg insert-class MY_ROOT 'MY_ROOT:App:Sub:MyClass' MyClass.pcode --project MY_PROJECT --snapshot package-before.json
```

使用包结构原始快照。保存后核对结构版本、类节点的 `programVersion`、`viewPeopleCode.version` 和源码签名。返回的 `version` 是包版本，`programVersion` 是类程序版本，后续改代码用程序快照。父包登记类型 57，带程序另登记完整类型 58。保存后回读失败时先查现状，不要重建。

## 以 JSON 读取类程序

`app-pkg view-code MY_ROOT MY_ROOT:Example --json` 返回单个 JSON 对象，保留原有 peoplecode、programExists、version 等字段，并附带 cachePath 和 snapshotPath。编辑 cachePath 指向的文件，保存时使用对应的 snapshotPath。省略 --json 继续输出代码和路径文本。
