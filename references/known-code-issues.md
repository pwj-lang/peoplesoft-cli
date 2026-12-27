# 已知问题与支持边界

**2.1.0** 包含多语言维护、Oracle 索引和视图修复，保留了此前对 XLAT 登录语言、Page 缺省坐标、消息 CI 增删及菜单项目删除的修复。升级直连客户端时请按[搜索编号迁移说明](02-search-defn-api.md#编号迁移2026-11-02)调整请求。

全新环境安装、跨版本升级和目标 UAT 仍需分别验收。8.60 的部分多语言 SVG 在原生导出时可能重复主图，迁移前应核对各语言的实际图像。详见[架构说明](architecture.md)、[SVG 说明](18-image-svg-api.md)和[发布规划](release-roadmap.md)。

主要开发版本为 PeopleTools 8.60，实际验证为 Oracle / 8.60.10。2.0.3 已在 Oracle / 8.55 修复并实测部分读取、Service 长描述保存及版本保护，见 [兼容记录](peopletools-compatibility.md)；尚无整个 8.55 或各补丁认证，8.54 等其他组合仍待实测。按目标原生导入、编译和所需功能继续验收；未验证不等于不支持，也不保证大部分功能可用。不以 8.57 或来源导出版本单独阻断安装，具体失败按功能记录。

2026-10-30 核心范围收敛：电子表格、旧 JSON Core、演示/探针、测试迁移项和原自建翻译定义均已移出。消息翻译复用交付组件/CI，精确单语言删除保留；实现及边界见 [消息目录](15-message-catalog-api.md#独立翻译)。

## 门户安全标志与组件创建修复（2026-11-02）

panwx25 / 8.60.10与jt-dev / 8.57已编译并实测本次修复：原生IsPublic按0公共、1作者权限、2仅许可权处理，拒绝非法数值及非数值JSON；新建默认作者权限并记录当前操作员。CLI修正on/off并增加`--security public|author|permissions`，关闭已有公共访问不会新增作者权限。已有值2对象的非安全属性维护已通过。

组件URI三段可生成URLLogical；显式URL须与URI一致，缺项/冲突提前拒绝。两端各85项检查、合计Postman40请求/126断言、10条CLI命令通过；真实非公共组件创建、标签修改、作者记录、Link引用保护、409及清理已验证。核心原生305/299/100完整导出并恢复238条标记，仅NativeAdapter的源码和编译程序改变。

2.1.0 已包含此修复。旧CLI把off写成原生0（公共），不能继续按旧布尔语义使用；新CLI与服务端需配套部署。接口契约见[门户](16-portal-registry-api.md)，详细证据见维护项目`portal-create-20261102/FIX.md`。

## 2.0.3 安装交付与待验收范围

多环境填写、空白示例跳过、密码缺项、配置原子合并、重复安装和限定环境检查经过69项本地隔离验证；预置两套许可权和角色为原生交付，不含用户授权。干净机器、全新目标环境的完整安装仍待实测；角色跨环境回导已完成下述限定验证。以下 2.0.1 开发能力继续沿用，2.0.3 仅增加本次兼容修复，未重跑全部业务验收。

2.0.3 工程已加入两套类型 19 角色，连同类型 53 许可权统一描述并重新原生导出。panwx25 → hcmdmo / 8.55 直接 Copy 已实测；8.55 跳过角色定义，随后用同批原生 DAT 补导，原用户关联保持不变。两端基础语言不同，角色中文描述按相关语言表核对。此项验证不替代干净机器或全新目标的完整安装验收，稳定版历史附件仍保留原样。

## 2.0.1 开发能力基线

整页 `page structure/apply` 已验证 Grid、Scroll Area、Button、GroupBox、Horizontal Rule 等原生结构回放；修复读取空扩展、编辑基线、逻辑 ID 映射、派生引用和父容器校验。panwx25 / 8.60.10 隔离开发模块完成原生校验/编译、PIA 计算保存及重开、AE→CI 新有效日期同步；自定义开发依赖闭合。该实测不代表所有模块、业务算法、其他平台或空白环境认证。

`page add-control` 的 Grid/Scroll 原型仍停用；不要因解析器列出类型名就认为增量路径可用。SVG 仅支持单一原生定义克隆。Field XLAT 单语言编辑、菜单权限的维护范围、SOAP Validation=Y 和跨环境/首次安装等下列限制继续保留。源测试业务模块的取整公式缺陷不属于工具修复，也不能用复刻一致宣称算法正确。

以下同日及更早段落按当时验收范围保留；当前支持范围见[安装说明](../INSTALL.md)及各对象契约。

## 尚未关闭、未验收与延期项

增量 Grid/Scroll 原型仍停用。需要整页回放时使用 `page apply`，先核对目标版本、依赖和控件支持范围。实际页面的交互及保存事务需要单独验证。

2026-12-16，PANWX25 补丁 `C_META_FIX_20261216B` 修复[新建 Record 省略字段属性和修改描述省略字段列表](06-record-defn-api.md)时的 180,236，以及 [CREF 隐藏状态未持久化](16-portal-registry-api.md)。已核对独立回读、PIA 维护表单和原生 AD 导出。已合入 2026-12-20 完整安装工程。其他环境需单独核对。

2026-12-16，PANWX25 已修复 12 月 14 日反馈的两项创建默认值问题。新建[内容参考](16-portal-registry-api.md)的磁贴 URL 类型为 `NONE`，自动调整大小和禁用主热点均为 `N`，主 URL 类型保留。新建 [Record](06-record-defn-api.md) 省略 `optTrigFlag` 时写入 `N`。已核对原生 AD 导出。已有定义未回填，其他环境未部署这次补丁。

2026-12-16，PANWX25 已验证 [Record Alter](06-record-defn-api.md#alter-故障处理) 的复制失败、切表改名失败、索引改名冲突、列校验失败和中断后保护。新表开放写入后不会自动用备份覆盖它。其他环境先查 `record.alterRecoveryVersion`，无声明时沿用原恢复边界。

2026-12-02，PANWX25 已关闭菜单 F11 的假成功问题。当前 CLI 和服务端均在保存前拒绝菜单项补丁中的 `DisplayOnly`。只读访问按许可权列表、菜单、栏、项目及页面保存在 `PSAUTHITEM.DISPLAYONLY`；菜单结构回读值不能代表某个用户的有效权限。设置入口见[菜单与许可权](14-menu-defn-api.md)。

| 类别 | 项目 | 当前边界 |
|---|---|---|
| 未关闭缺陷 | SOAP Validation=Y 间歇性 119,40 | 已通过调用使用 N，不能据此关闭 Y 的问题 |
| 历史待处理 | jt-dev 错误的 57 类型应用包工程条目 | panwx25 已修复验收，原环境未清理 |
| 验收缺口 | 读写拆分、门户解耦的跨环境实际删除 | 已核对原生导出 Delete 键，未证明目标端删除效果 |
| 验收缺口 | 空白环境首次安装、8.54 及其他平台组合；8.55 完整功能与补丁覆盖 | 8.55 部分实测见兼容记录，其余按所需功能另验 |
| 明确延期 | Fluid、CI 引用与多语言子结构、SOAP Consumer/异步 | 不在当前已交付范围 |
| 持续分批 | Page 控件属性 | 仅已验证的 Edit/DDL 属性；未知属性不实现 |
| 旧网关兼容 | PSTOKEN 登录语言 | 部分 8.55 网关未转发自定义请求头。指定语言时 CLI 同传查询参数，校验实际语言。只发请求头的客户端需验证目标网关，见[认证](01-auth-api.md#认证) |

以下保留各对象的适用限制和历史修复证据；“版本控制”均不提供历史版本库或一键回滚。

2026-10-31 XLAT 已补基准值的全部生效日期读取、新增/修改/精确删除、状态、dry-run、版本与类型 4 迁移键；2026-12-23 在线写类增加 [单语言译文维护](06-record-defn-api.md#单独修改一个语言的-xlat-译文)，2.1.0 的原生安装包已包含此修改。角色、许可权、用户授权、进程定义/进程组/Scheduler 的日常管理按用户确定的边界归后续 ps-admin，不作为 ps-cli 的待补能力；运行验收仍依赖适当授权和环境配置。

2026-10-31 本地维护增加 Component 的 `create/add-page/remove-page` CLI 封装，以及应用根包 `create-root` / 既有 `delete-root` 的完整工作流。panwx25 已实测多页创建、属性保留、根包下类代码编译、整包删除及 428/409。根包创建须同时部署新版服务端；整份 Component 删除仍未开放。这些改动未增加 Grid / Scroll Area 的页面写入支持，也未补齐全部其他控件属性，不能据此认定任意页面可完整复刻。

2026-10-30 Java桥接增补：JSON与电子表格共用`C_COMMONS_PKG:JavaReflect`，热路径使用Java反射分配并复用参数数组，正常和异常均清空引用。panwx25的200个反射数组可回收，40,000次判型与20,000次AddProperty的GC后JVM堆未增长；24,000单元格写出回读通过。该有限观察不等于长期无泄漏或native RSS验证，其他PeopleTools/JDK/POI组合需复验。SXSSF仍不支持LoadFile/CloneSheet，GetRow不能取已刷出窗口的行。用法见[公共Java反射工具](01-auth-api.md#公共java反射工具)。

2026-10-30 JSON兼容层已部署：NativeApi、CustomApi、JavaApi在panwx25各通过20项接口检查、真实代码写入/回读和409验证，JSON专项147项断言通过。8.55.11是本层默认切换门槛，旧目标仍需目标客户端编译及整套元数据API验收，尚无8.54/8.55实机认证。NativeApi保留原生数字精度限制；JSON日期/时间为字符串；自研解析目前拒绝NUL转义并限制64层。配置及依赖见[JSON兼容层](01-auth-api.md#json-兼容层2026-10-30)。

2026-10-30 Service 删除已支持空 SOAP/REST Provider 服务；原有“整份 Service 删除未开放”仅为历史边界。非空服务仍拒绝。原生删除后事务回滚会留下部分进程的删除缓存，已通过恢复行VERSION与服务/系统代数推进修复；失败后应重读快照。实现与适用版本见 [Service 删除](12-service-defn-api.md#删除空-service2026-10-30)。

服务端在 Oracle / PeopleTools 8.60.10 验证。以下 dev.4 / dev.5 / dev.6 记录是 2.0.0 所复用的历史证据，不表示本次重新执行全部流程。SOAP 运行时 Schema 校验仍有下列未解决问题；原生 Copy 不清除缺席翻译，删除迁移须按 CLI 返回参数在目标环境重放，见 [消息目录](15-message-catalog-api.md)。CI 自定义 Methods 程序已实现；引用及 CI 多语言子结构后置。空白环境首次安装核验延期至首次真实部署。180/74“找不到类”先查 Handler 与依赖。历史见 [变更记录](../CHANGELOG.md)，后续安排见 [规划](release-roadmap.md)。

## Menu / CI / HTML / StyleSheet 原始版本（2026-10-29）

Menu 于2026-10-29补齐创建、结构/项目和 ItemSelected 全部写入的原始 expectedVersion、428/409、CLI精确上下文与冲突保稿，以及结构/代码交叉并发拒绝。需配套新版 OperMenuDefn、MenuCodeAdapter 和 CLI；用于并发覆盖检测，不提供历史库。详见 [Menu接口](14-menu-defn-api.md)。

CI于2026-10-29补齐所有写入的原始expectedVersion、428/409、CLI改稿保留及真实并发拒绝。需同时部署新版OperCIDefn、NativeAdapter和CLI；版本控制用于覆盖检测，未开放历史版本库、CI引用或多语言子结构编辑。详见[CI接口](17-ci-html-stylesheet-api.md)。

HTML/StyleSheet于2026-10-29补齐创建/修改的原始expectedVersion、428/409、CLI保稿和上下文快照。已部署panwx25并通过真实并发创建/修改、原生保存后异常回滚及正式端点检查；需配套OperHtmlDefn、OperStylesheetDefn、NativeAdapter编译工程和CLI。用于并发覆盖检测，不提供历史库；本轮未新增AD/PIA或跨环境迁移验收。见[版本范围](17-ci-html-stylesheet-api.md#html-与-stylesheet)。

## Page支持范围（2026-10-27，dev.6）

2026-10-31 已修复 Page 完整结构的扩展对象初始化和串用：C_SI_RULE_BOARD、C_SI_ROLE_SEC_PG、JOB_DATA1 的 NULL/Store 读取错误消失，其他页面非 Edit/DDL 控件不再取得上一控件的扩展行。7 张既有页面、211 控件、6,541 个扩展值与数据库逐项一致；普通模式输出及全部页面版本不变。本次只修复接口读取，未改变页面定义或控件写入范围。

Page原始快照expectedVersion已实现，保护所有写操作；CLI冲突不自动取最新令牌覆盖。仅支持已验证的Edit/DDL控件属性，其他类型只读原始列；类型和条件边界见[Page](07-page-defn-api.md)。新增12属性已对照既有AD证据与数据库结果，本轮未做GUI/PIA运行验收。日期Time Zone仅证明持久化标志，不能推断日期运行时效果。未知位保留，不命名为已支持属性。后续按10–20属性批次收集和实现。

## Field / Record 版本与明确删除（2026-10-24 工作区更新）

新增全局 Field 与 Record 定义删除、Record 直接字段/子记录引用删除；Record delete-code 增加版本保护。所有写入（包括创建和 Build）须先读取 expectedVersion，旧客户端写入会被拒绝。需同步部署两处理类、Utility:DefinitionVersion 和 CLI；详见 [Record / Field](06-record-defn-api.md)。版本涵盖子记录及受影响祖先、程序和视图 SQL，冲突保留原稿，不自动覆盖。

定义删除保留物理表/视图；Field 仍用于 Record、Record 仍作子记录引用时拒绝直接删除。移除子记录字段可重建祖先展开并删除祖先上因此失效的事件程序，dry-run 返回完整影响键。删除整个 Field 时，其基准及语言标签由原生管理器清理；其他外部引用不自动重写。已在 PANWX25 / Oracle / PeopleTools 8.60.10 验证隔离定义删除；Label 父 Field Copy 的同环境回导见下段。跨数据库、空白环境和其他目标环境的完整迁移未验收。Oracle DDL 仍不能整体回滚。

Field Label 已另补 `deleteLabel` / `field delete-label`：精确删除标签、所属翻译及上下文，保留 Field；支持 expectedVersion、dry-run、恢复备份和独立回读。默认 Label 需指定已有替代，最后一个标签及 Record/展开Record/Page 显式引用拒绝删除。单标签删除沿用标签表维护并更新缓存版本，不能把 Label 子键交给整 Field 原生删除管理器。AD 已核验剩余标签与默认勾选；同环境原生回导已验证父 Field Copy 能移除目标多出的 Label，跨环境迁移后仍需回读。详见 [Label 契约](06-record-defn-api.md#field-label-添加修改和删除)。

Label 的新增/修改当前只维护基准标签；不能由单删会清理翻译推断可独立新增/编辑 Field Label 翻译。标签 ID 在外部业务数据或代码中的自定义引用不自动检查或重写。版本令牌用于检测并发覆盖，不提供历史版本库或一键回滚；删除备份用于人工恢复核对。

本次同时修复 Record 读空 Rowset 时的假字段/索引、事件筛选、嵌套子记录展开和无索引 Build 的假空索引循环。末字段删除后空 Record 可读取并修改属性。

## PSCLI-20261023-01：Project 比较报告与 AD 元数据差异（PANWX25 修复）

旧创建入口给 PROJECT:ProjectDefn 封装属性赋值，但 save() 未保存 KEEPTGT/REPORTFILTER，实际为 0/0；AD 基准为 31/16232832。相同 PeopleCode 文件与数据库差异下，仅改变报告过滤值，原生 Compare 分别生成 0/1 条差异项，修复值包含赋值 1→2 的逐行内容。创建现直接使用原生元数据定义保存；描述修改保留其他头属性，支持显式空字符串；历史项目需按其当前设置显式 `project modify NAME --ad-defaults`，不自动批量重置。

重复插入、写后自动登记会恢复 Unknown/Copy/Upgrade on/Done off；显式 Delete 使用 Delete/on/off。直接 API 默认 Upgrade 也为 on。实际成员修改同步维护头版本与时间，同值操作保持不变。取消旧 CopyProp 类型硬限制以匹配 AD 消息目录枚举保存；不扩大其目标复制语义。服务端补充项目名称/长度及键值长度校验；struct 新增 header 和比较状态，CLI 独立验证结果。新处理类与客户端须一起部署，旧客户端/旧服务端的组合不代表此修复已安装。

AD 报告覆盖的 9 种键及全部成员字段对照通过，扩展到 30 种 Project 类型的登记核验；原生代码差异报告已验证。图形界面的交互弹窗本轮未完成核验，不把原生报告通过写成 GUI 弹窗已验收。AD 报告尚无正向样本的项目多语言、ADS 绑定、SEC/WORK 临时数据等保持未验证；不据空表补写推测数据。

## SOAP 运行时 Schema 校验（未关闭）

2026-12-02 在 PANWX25 确认测试操作启用了 `Validation=Y`，请求和响应的原生消息 Schema、WSDL 根元素及命名空间均匹配。当前开发账户使用有效 PeopleSoft 令牌发出的 SOAP 1.1、1.2 合法与非法请求均返回 `158,536`（无权调用测试操作），运行时 Schema 校验未执行。复验 `119,40` 需使用对测试操作已有调用权限的身份。

专用同步 SOAP 接口在 Validation=N 下通过 SOAP 1.1、1.2 的真实请求/响应，用户名密码验证保持开启。Validation=Y 时曾间歇返回 119,40；重新生成独立 namespace 的消息 Schema 后仍复现，根因尚未确定。已通过的实际调用使用 N，不把 N 的成功当成 Y 已通过。需要运行时 XSD 校验的接口须另行验收；不能自动把已有接口切换为 N。SOAP Consumer 和异步不在本版支持范围。

## 应用包在 AD Compare 中显示 Absent

类型 57 的包键依次为包名、根包和父包限定路径。根包的限定路径为 `.`，直接子包为 `:`。类型 58 的程序键按根包、子包和类名分段。已有异常条目先核对完整八项键与原生 Compare，再决定是否修复。保留必要的 Delete 迁移键。详见 [Project](11-oper-project-defn-api.md)。

## 2026-10-11 已关闭的历史 BUG

| 问题 | 修复与验收 |
|---|---|
| 旧 PeopleCode 真正删除 | Page Activate、Record Field、Component/Record/Field 三层事件、AE Action 程序、应用类程序支持明确 delete-code；七个完整原生键删除后不存在，邻居/父定义保留，Project 为 Delete/Upgrade on/Done off。Page 关闭重开 AD 后 Activate 普通字重 |
| Record 属性显示 | C_AI_RF1010.COUNTRY 的 Required、Prompt Table Edit、COUNTRY_TBL 在 AD 属性对话框首次打开及关闭重开后均正确，无需额外服务器改动 |
| 弹出菜单运行 | C_AI_DP1011 的 COUNTRY 字段关联 C_AI_EXT_POPUP，浏览器点击 MAIN/FIRST 实际触发 ItemSelected，NAME 和消息框均显示 POPUP_OK_1011 |
| 查询输入保护 | CLI 与服务端分别限制输入；元数据确认 Record/Field，值及行数绑定；69 项直接 REST、八类字段输出及五项绑定过滤验收通过 |

空正文和仅含空白字符的 modify-code 已拒绝；使用 [明确删除流程](development-standards.md#peoplecode-真正删除)。`programExists` 判断原生程序是否存在，`hasPeopleCode` 仅描述正文，不可互换。

## 部署核验

SQL 定义维护 Handler 为 `C_META_DATA_PKG:MetaData:Read:OperSqlDefn` / `C_META_DATA_PKG:MetaData:Write:OperSqlDefn`；SQL查询Handler为 `MetaData:Read:OperExecSql`，SQL写执行Handler为 `MetaData:Write:OperExecSqlWrite`。180/74“找不到类”先查 Handler/包依赖，明确的 401/403 或未授权才查权限。基本健康检查覆盖 PSTOKEN_GET 与全部 20 个必需操作，写操作可选探测，见 [安装说明](01-auth-api.md)。

## SQL 执行边界

只读 SELECT/WITH 和 SQL 定义执行、独立授权的单条 DML 已验收。SQL 定义写执行、DDL、PL/SQL、FOR UPDATE、多语句、BLOB、数据库级只读、语句级超时、幂等键及跨语句事务不支持。写操作默认关闭；部署须先 Build 审计表及 GUID 唯一索引。

SQL 类无法在零行结果中发现列数；未经 TO_CHAR 的数值 NULL 变成 0，数字/日期的格式和精度依赖 PeopleCode 转换。原生绑定可能去除尾部空格/换行，空字符串绑定为单个空格。WITH 查询需包装子查询，分号在注释/字面量中也禁止，注释里的 meta-SQL 同样拒绝。完整契约和容量限制见 [SQL 执行](10-sql-exec-api.md)；语法检查和直接审计表写入保护不能替代数据库权限，见 [安全说明](../SECURITY.md)。

ObjectKeyResolver、PeopleCodeDeletion 和调用处理类必须一起导入。键解析不加载固定 Project，业务定义无需预先加入核心工程，详见 [开发规范](development-standards.md)。元数据删除与 Project 登记分步执行；登记失败会明确报告程序已删除的部分成功状态。

## 服务与消息目录边界

支持同步 SOAP / REST Provider、消息目录基准消息及按语言独立维护文本/说明，以及已有 Portal 的内容维护。[消息集长短说明译文](15-message-catalog-api.md#消息集说明译文)已在本地 8.55 和 8.60 验证。Consumer 和异步操作后置；八类列表支持前缀和游标分页。整份 Service/Menu/Portal 和所有门户文件夹删除关闭。

PeopleCode delete-code 删除一个程序定义；不删除 Record/Field/Page/Component 或 AE 的 Section/Step/Action。AE 结构另用 delete-section/delete-step/delete-action，全部写入要求原始版本，删除范围、静态引用保护和级联清理见 [AE](05-app-engine-api.md)。应用类/子包/根包定义另用应用包的 delete-class/delete-package/delete-root。菜单 ItemSelected 的删除使用菜单自己的接口。REST 多定义、菜单清理和 Project 登记分步保存，不承诺共同回滚；未知写结果先回读。

PANWX25 的原生 Menu API 未持久保存 Mit.AllowedActions 与 Mit.AddSearchRecName。这两项保留只读输出，CLI 和服务端均拒绝写入，防止假成功；其余受支持属性仍以保存后回读为准，见 [菜单](14-menu-defn-api.md)。

查询 filter.value 须为字符串，数字字段也传 `"104"` 而非 `104`；CLI 和直接 REST 均明确拒绝数字 JSON 值。Oracle 字段类型与输出边界见 [查询接口](09-query-record-api.md)。输入保护不等同于业务行级权限，见 [安全说明](../SECURITY.md)。

门户属性 Values 最多一个字符串，按属性语义容纳逻辑多值；不生成多条原生 AttrValue 行。新建重复 URL 的 CREF 由原生拒绝，第二入口用 Link；被 Link 引用的 CREF 删除受限。dry-run 不替代原生保存；部分 Save=false 可能没有详细 PSMessages，但必须报告失败。

内部批次 2.4.1 已修复服务操作遗漏 Serviceopr 关联，以及门户多条属性值造成导航崩溃。旧缺失关联可通过操作 modify 同值保存触发维护；旧多行属性先核对业务语义再改为单字符串。部署需完整修复包，门户验收使用 validate 加浏览器点击，不能只看 struct。

## 2.0 新定义边界

CI 支持定义属性、标准方法开关、Pit 映射和完整自定义 Methods PeopleCode 程序；删除代码会删除该程序内全部自定义函数，保留父 CI。函数签名解析、CI 引用和多语言子结构编辑未开放；后两项已明确后置。定义维护不执行 CI 业务方法，也不自动扩展业务权限。HTML 固定 ContType=4；StyleSheet 只写 StyleSheetType=2 且无父样式的自由格式定义。三类整份删除未开放。本环境已完成 AD 重开、受控样式效果及原生回导入；原生复制会将文本 LF 规范为 CRLF，迁移后须重新读快照，详见 [接口说明](17-ci-html-stylesheet-api.md)。
