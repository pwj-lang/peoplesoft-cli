# 消息目录

可从 [ps-admin](ps-admin.md) 调用本页的 `message-catalog` 命令，显式选择环境。保留原始快照、目标语言和工作工程。

各动作的版本归属、空值和冲突码见[数据库版本与保存判定](native-definition-versions.md)。

2.1.0 中，基准消息写入自动使用基准语言事务并恢复调用方语言，不再要求调用方另取基准语言 Token。交付 CI 缺少 Methods 程序时使用标准集合 InsertItem/DeleteItem 和 Save，且额外检查当前用户有效 AddMessage/DeleteMessage Full 授权；有 Methods 程序时保留其原生调用，不在方法失败后自动降级。不复制或修改系统 CI。空消息集的默认占位行不作为真实消息返回；末条删除在 CI Save 权限检查后精确删除基准及翻译，更新 PPC 缓存版本并保留集头。

2.0.2 发布后的兼容维护：旧目标缺少交付 `MESSAGE_CATALOG_CI` 时，消息目录仍可读取并返回 `messageCatalogWriteAvailable=false`，基准及翻译写入明确拒绝。有 CI 时继续执行下文的原生保存和授权检查；不会复制或伪造系统 CI。Oracle / 8.55 的实测范围见 [PeopleTools 兼容记录](peopletools-compatibility.md)。

读写分离部署：查询使用 `C_META_DATA_READ` 的对应 `AI_READ_*` URI，写入使用 `C_META_DATA_WRITE` 的原 `AI_OPER_*` URI；处理类分别位于 `C_META_DATA_PKG:MetaData:Read`、`:Write`。CLI 在 split 环境自动选择，完整映射及许可权配置见 [安装与读写分离](01-auth-api.md#读写分离2026-10-30)。下文参数/版本契约继续适用；旧混合 URI 的读取示例须改用对应 Read URI。

## 消息目录的数据库版本

消息集、基准消息和翻译的并发版本统一来自 PSMSGSETDEFN.VERSION。createSet 在集合缺席时提交显式 null。往已有集合添加消息或翻译时提交消息集的原始数字版本。同一集的相邻消息或其他语言保存后，原稿会返回 409。协议标记为 managedVersionControl=2。

先 view/struct（创建也先读不存在名称），CLI 保存绑定环境、服务器、节点、账号和集合键的原始快照，独立翻译另绑定语言/消息号。写入使用此前缓存或 --snapshot；exists 不刷新缓存。409 保留文本文件和原快照，另存最新内容，不自动换基线或重试。缓存保存完整集合，--number 可限定显示；成功后重新读取再开始下一次编辑。

```powershell
python scripts/peoplesoft_api.py message-catalog view 32000 --output original.json
python scripts/peoplesoft_api.py message-catalog create-set 32000 --number 1 --text '第一条 %1' --snapshot original.json --project MY_PROJECT
python scripts/peoplesoft_api.py message-catalog view 32000 --language ENG --number 1
python scripts/peoplesoft_api.py message-catalog create 32000 --language ENG --number 1 --text 'First %1' --project MY_PROJECT
```

expectedState 只能作附加检查，不能替代 expectedVersion。需要新版编译后的 OperMessageCatalog、Utility:ManagedVersion、CatalogLanguageAdapter 及 scripts/managed_operations.py；当前使用系统 MESSAGE_CATALOG1 / MESSAGE_CATALOG_CI，复用标准 CI Get/Save 权限；原 C_META_MSG_LANG 自建定义不再需要。版本控制不提供历史库，整份消息集删除仍未开放。


REST：`AI_OPER_MESSAGE_CATALOG.v1/`；Operation：`AI_OPER_MESSAGE_CATALOG_POST`；kind=`catalog`，name 为消息集号字符串。基准消息和独立翻译均使用标准 MESSAGE_CATALOG_CI（系统组件 MESSAGE_CATALOG1），不再依赖随包自建组件。

支持消息集/消息读取、创建带首条消息的新集合、新增消息、局部修改、精确删除单条消息，以及消息正文和说明的独立多语言维护。删除整份消息集后置。PeopleTools 消息集 **1–999 只读**；号码均为 1–32767 整数。基准消息写入由适配器使用基准语言事务；翻译使用明确的 `--language`。

```powershell
python scripts/peoplesoft_api.py message-catalog view 32000 --output D:\work\catalog-before.json
python scripts/peoplesoft_api.py message-catalog view 32000 --number 10
python scripts/peoplesoft_api.py message-catalog create-set 32000 --number 1 --text '第一条消息：%1' --descr '自定义消息' --descr-short '自定义' --project MY_PROJECT
python scripts/peoplesoft_api.py message-catalog create 32000 --number 10 --text '处理失败：%1' --severity Error --explanation-file D:\work\explanation.txt --project MY_PROJECT
python scripts/peoplesoft_api.py message-catalog modify 32000 --number 10 --text-file D:\work\message.txt --severity Warning --project MY_PROJECT
python scripts/peoplesoft_api.py message-catalog delete 32000 --number 10 --project MY_PROJECT
```

API operationType：exists/view/struct/createSet/create/modify/delete。messageNumber 可指定；新增省略时由 CI 分配，响应返回**实际保存的 messageNumber**。createSet 要求 text，并填充 CI.Create 自带的首行，避免重复创建消息 1。

properties：text、explanation、severity（Message/Warning/Error/Cancel）、descr、descrShort。响应严重级别为 M/W/E/C。正文最多 100 字符，说明可含多行；保留 `%1` 等替换符。省略字段保持原值。仅修改消息集说明可以省略 --number；修改 text/explanation/severity 必须指定消息号。新接口文本是普通 JSON 字符串，CLI 已正确处理中文、引号、反斜杠、真实换行和字面量 `\n`。

保存依次经过 CI 方法和 Save，保留 CI PSMessages 错误。dry-run Cancel，不保存。并发检查使用该消息集的 PSMSGSETDEFN.VERSION。同一集合内的其他消息或翻译保存后，旧版本会返回 409。

Project 登记 Message Catalog Entry=25，value1=消息集号、value2=消息号；修改集合说明登记现有消息。不能把登记成功视为数据已经迁移，具体文件导出能力需按目标 PeopleTools 的原生日志核验。

## 消息集说明译文

本地 8.55、8.60 已验证。需要含该功能的 `Utility:CatalogLanguageAdapter` 和配套 CLI。2.1.0 已随包交付。对旧环境先核对部署。维护已有自定义消息集的 `DESCR` 和 `DESCRSHORT` 时显式传非基准 `--language`，省略 `--number`。集内至少有一条消息可登记。用 `ps_admin.py --environment ENV_NAME` 也可运行相同子命令。

```powershell
python -B scripts/peoplesoft_api.py message-catalog struct 32000 --language ENG --output set-original.json
python -B scripts/peoplesoft_api.py message-catalog translate-set 32000 --language ENG --descr "Local messages" --snapshot set-original.json --project MY_PROJECT --dry-run
python -B scripts/peoplesoft_api.py message-catalog translate-set 32000 --language ENG --descr "Local messages" --snapshot set-original.json --project MY_PROJECT
python -B scripts/peoplesoft_api.py message-catalog struct 32000 --language ENG --output set-current.json
python -B scripts/peoplesoft_api.py message-catalog translate-set 32000 --language ENG --descr-short "Local" --snapshot set-current.json --project MY_PROJECT
```

- `translate-set` 和 `modify --language ENG` 不带消息号时都对应 `operationType=modify`。正文只能是 `properties.descr`（最多 30 字符）和 `properties.descrShort`（最多 10 字符），至少一项，不能空白或带尾随空白。首译缺列取基准，重改缺列保留已有译文。预演的 `targetDescr`、`targetDescrShort` 为拟保存值，`after` 仍为实际未变内容。无 `--language` 的 `modify` 仍维护基准说明。
- 指定语言的 `struct/view` 快照中 `descr`、`descrShort` 仍为基准。`setTranslationExists` 表示目标行实际存在，存在时 `translatedDescr`、`translatedDescrShort` 为相应值，`setTranslations` 按语言列出整集的说明翻译。未显式指定语言的普通读取仍显示当前登录语言，并按系统规则回退。
- 撤回整行说明译文使用 `message-catalog delete-set-translation 32000 --language ENG --snapshot fresh.json --project MY_PROJECT`，先用新读取的目标语言快照预演，再去掉 `--dry-run` 提交。接口为 `operationType=deleteChild`、`child=setTranslation`，必须显式指定非基准 `language`。删除仅影响 `PSMSGSETLANG` 的这一个键。不要用单条消息的 `delete` 命令。
- 两个动作复用集合版本，不能带消息号、严重性、消息正文或解释。切换目标语言或任一保存后重新取原始快照。CLI 核对服务器与原快照的独立译文能力，写后比较基准、其他语言、所有消息及其翻译。集说明变更登记现有消息的类型 25 Copy 键。撤回译文应在目标端重新核对并执行，不能依靠复制工程清除目标端已有译文。

## 独立翻译

```powershell
python scripts/peoplesoft_api.py message-catalog view 32000 --number 10 --language ENG --output D:\work\translation.json
python scripts/peoplesoft_api.py message-catalog create 32000 --number 10 --language ENG --text 'Processing failed: %1' --project MY_PROJECT
python scripts/peoplesoft_api.py message-catalog modify 32000 --number 10 --language ENG --explanation-file D:\work\explanation-en.txt --project MY_PROJECT
python scripts/peoplesoft_api.py message-catalog delete 32000 --number 10 --language ENG --project MY_PROJECT
```

API 沿用 view/struct/exists/create/modify/delete，增加普通字符串 `language`，使用 PeopleSoft 语言代码（ENG、FRA 等）。必须是已定义的非基准语言。单条消息的翻译写入及 exists 要求精确 messageNumber，基准消息必须先存在。该路径只允许 text 和 explanation，severity 由基准消息维护。消息集说明走上节的无消息号路径。

读取返回 `translationExists`；缺失翻译不会以基准文本冒充已存在翻译。`baseText/baseExplanation` 用于对照；`allTranslations` 用于核对已保存的译文。其他语言或相邻消息的改动会推进同一消息集的数据库版本。翻译写入要求原始 expectedVersion，CLI 使用此前精确读取的快照；正文为 1–100 字符，必须保留基准正文的数字占位符及重复次数。

新增/修改将 `%Session.RegionalSettings.LanguageCd` 设为显式语言，再通过交付的 `MESSAGE_CATALOG_CI` Get/Save；正常、校验失败和异常路径均恢复原语言。panwx25 已实测法语/英语创建和局部修改不会覆盖基准及其他语言。本地 8.55、8.60 的消息集说明经同一系统 CI 单独核验。

标准 CI 的 DeleteMessage 会删除整条基准消息和全部翻译，不能直接用于单语言删除。删除先通过标准 CI Get/Save 权限检查，再以 MESSAGE_SET_NBR / MESSAGE_NBR / LANGUAGE_CD 完整键执行原生 Record.Delete，并调用交付 TRANSLATE_WRK.VERSION 的 PPC 缓存版本函数。显式新翻译的文本/说明与基准完全相同时，标准 CI 可能不保存语言行；同一版本锁和事务内用精确 Record.Insert 保留显式存在语义。这些是元数据接口内部路径，不依赖通用 SQL DML 操作，也不改变其单独授权要求。

原始 expectedVersion、消息集锁、占位符、dry-run 和外层失败回滚保持。20 项真实检查覆盖多语言创建/局部修改、精确及末翻译删除、相同文本、基准/邻语保护、缓存版本、失败不写和 409；原 C_META_MSG_LANG 四项定义已移到辅助工程，不随核心部署。

删除翻译保留基准消息和其他语言，类型 25 工程条目保持 **Copy**；不能标记 Delete，否则原生迁移会删除基准消息。panwx25 原生 Copy From File 实测可恢复文件中的翻译，**不会清除文件中缺席的目标翻译**，即使显式选择全部语言也是如此。因此迁移删除时须保留源端删除结果，在目标环境先读取并核对消息及语言，再按结果中的 `translationMigration.replayArguments` 重放删除命令；每次仍使用目标库的新鲜快照。仅导入工程不代表翻译删除已迁移。CLI 删除结果包含这份重放提示，可用 `--output` 保存。

复制翻译时明确核对语言选择；`-LNG ALL` 可选择全部语言，但会改变该 Project 后续默认的语言选项，只对已确认的迁移工程使用。参数语义见 [Oracle 原生复制参数](https://docs.oracle.com/cd/F86650_01/pt859pbr5/eng/pt/tlcm/CommandLineParameters.html)。需同步部署新版编译后的 CatalogLanguageAdapter，并具备交付 MESSAGE_CATALOG_CI 的 Get/Save 权限；目标系统须已具备交付 MESSAGE_CATALOG1 组件。

CLI 在任何翻译写入前核对服务器返回的语言、基准语言、真实翻译标志和完整翻译快照；旧服务器若忽略 language，命令会在写请求前拒绝，防止把翻译正文写成基准消息。

[Oracle Message Catalog Methods](https://docs.oracle.com/cd/G10810_01/pt860pbr4/eng/pt/tpcr/MessageCatalogMethods.html?pli=ul_d625e740_tpcr)说明 AddMessage 的自动分配、Save 与 DeleteMessage；多语言维护必须另行验证，不能把当前会话的更新当作独立翻译保存。
