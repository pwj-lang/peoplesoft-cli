# 门户注册表

显式传入 CREF 的 `properties.IsVisible`（包括 false）时，CLI 查询[服务端能力](01-auth-api.md#服务端能力)。声明协议下要求 `portal.crefVisibility=true`，缺失或为 false 均在请求写入前停止。旧版列表接口沿用原流程，实际保存后仍需独立回读。磁贴默认值查看 `portal.crefGroupletDefaults`。

各动作的版本归属、空值和冲突码见[数据库版本与保存判定](native-definition-versions.md)。

读写分离部署：查询使用 `C_META_DATA_READ` 的对应 `AI_READ_*` URI，写入使用 `C_META_DATA_WRITE` 的原 `AI_OPER_*` URI；处理类分别位于 `C_META_DATA_PKG:MetaData:Read`、`:Write`。CLI 在 split 环境自动选择，完整映射及许可权配置见 [安装与读写分离](01-auth-api.md#读写分离2026-10-30)。下文参数/版本契约继续适用；旧混合 URI 的读取示例须改用对应 Read URI。

## 门户定义的数据库版本

Folder、CREF 和 Link 按 PortalName、RefType、对象名读取 PSPRSMDEFN.VERSION。Portal Link 与 CREF 使用 RefType=C。新对象缺席时提交显式 null，修改和删除使用原始数字。协议标记为 managedVersionControl=2。

移动时 expectedRelatedVersions 携带源和目标 Folder 的原始版本，创建提供目标父目录，Link 编辑还提供链接目标版本。Folder 权限写入对整棵受影响子树核对 expectedDescendantVersions。先读取目标父目录或 CREF，CLI 直接写入会使用原有快照。

CLI 先 struct/view，创建也先读取不存在名称；原始快照绑定环境、服务器、节点、账号和完整门户键。写入仅使用此前缓存或 --snapshot，exists 不刷新编辑缓存。409 保留原稿与快照、另存最新结构，不自动换基线重试；保存后独立回读，再登记完整55类型工程键。

```powershell
python scripts/peoplesoft_api.py portal struct C_MY_FOLDER --portal EMPLOYEE --type folder --output original.json
python scripts/peoplesoft_api.py portal create C_MY_FOLDER --portal EMPLOYEE --parent PORTAL_ROOT_OBJECT --label '自定义目录' --snapshot original.json --project MY_PROJECT
```

须配套新版编译后的 OperPortalRegistry、Utility:ManagedVersion 和 scripts/managed_operations.py。URI和权限不变，旧客户端无版本写入会拒绝；此功能不提供历史版本库。原有属性单值规则、CREF引用保护、文件夹删除边界和运行时validate继续保留。


REST：`AI_OPER_PORTAL_REGISTRY.v1/`；Operation：`AI_OPER_PORTAL_REGISTRY_POST`；kind=`portal`。操作已有 Portal 内的 Folder、CREF、CREF Link。Portal 实例创建、整份门户删除、文件夹删除（含空文件夹）、递归删除、专用 Fluid/主页/Pagelet 向导不开放。

精确键：PortalName、RefType（F=文件夹，C=内容；Link 也用 C）、name=ObjName。`--type folder/cref/link` 必须匹配现有内容类型。标签不能作为键。写前/读取现有对象检查 Portal API 的 Authorized；创建和移动检查目标父文件夹权限及循环。

```powershell
python scripts/peoplesoft_api.py portal struct PORTAL_ROOT_OBJECT --portal EMPLOYEE --type folder
python scripts/peoplesoft_api.py portal tree C_MY_FOLDER --portal EMPLOYEE
python scripts/peoplesoft_api.py portal validate C_MY_FOLDER --portal EMPLOYEE --type folder
python scripts/peoplesoft_api.py portal create C_MY_FOLDER --parent PORTAL_ROOT_OBJECT --label '自定义目录' --sequence 1000 --project MY_PROJECT
python scripts/peoplesoft_api.py portal create C_MY_DOCS --type cref --parent C_MY_FOLDER --label '文档' --url https://docs.oracle.com/ --public off --project MY_PROJECT
python scripts/peoplesoft_api.py portal move C_MY_DOCS --type cref --parent C_OTHER_FOLDER --project MY_PROJECT
python scripts/peoplesoft_api.py portal modify C_MY_DOCS --type cref --label '新标签' --sequence 20 --project MY_PROJECT
python scripts/peoplesoft_api.py portal set-attribute C_MY_DOCS --type cref --attribute C_NOTE --values '["第一项;第二项"]' --project MY_PROJECT
python scripts/peoplesoft_api.py portal delete-attribute C_MY_DOCS --type cref --attribute C_NOTE --project MY_PROJECT
python scripts/peoplesoft_api.py portal set-permission C_MY_DOCS --type cref --permission-list MY_PERMISSION --project MY_PROJECT
python scripts/peoplesoft_api.py portal set-permission C_MY_FOLDER --role MY_ROLE --cascade off --project MY_PROJECT
python scripts/peoplesoft_api.py portal delete-permission C_MY_DOCS --type cref --permission-list MY_PERMISSION --project MY_PROJECT
python scripts/peoplesoft_api.py portal delete C_MY_DOCS --type cref --project MY_PROJECT
```

复杂结构用 --file；通用规则见 [通用规则](12-service-defn-api.md#通用规则)。主要可写属性：PrntObjName（父目录）、SeqNum（顺序）、LabelName、Descr、IsPublic（原生三态：0公共、1作者权限、2仅许可权）、IsVisible（boolean）、URLLogical、CntPrvName（节点）、CrefUsageType、CrefURLType、CrefTemplateType、CrefStorageType、TemplateName、StorageName、URISeg1~4、EffectiveDate/CreationDate/ExpirationDate（字符串）、Product、Fluid、SmallFFOpt。IsLink 为派生类型，不用它作为创建 Link 的开关；键和根目录只读。

### 内容参考在导航中的可见性

PANWX25 的 `C_META_FIX_20261216B` 已验证 CREF 创建和修改的 `properties.IsVisible`。传 JSON 布尔值 `false` 勾选 PIA 中的导航隐藏项，传 `true` 恢复可见。新建省略时默认可见，修改省略时保留原值。可见性与 `IsPublic` 访问权限分别维护，隐藏不会撤销访问权限。

2.1.0 支持 Folder 的 IsVisible，已在本地 8.55 和 8.60 验证。旧版可能只支持 CREF，写入后务必独立读取并重开文件夹管理页面。排序号 `SeqNum` 只接受 0 至 9999 的整数，包含 ChildFldr 和 ChildCref。超过 4 位即使能落库，也可能导致整个结构和内容列表报 (2,119)。文件夹删除仍未开放。

系统保留属性 `PORTAL_HIDE_FROM_NAV` 由服务端维护，调用方使用 `IsVisible`，不要将其作为普通 Attr 写入。旧环境可能在预演时显示隐藏，保存后仍可见。保存后独立执行 `portal struct` 核对。

### 创建内容参考的磁贴默认值

在 8.54.08 兼容工程上实际创建了隐藏的普通 CREF。独立回读得到 `IsVisible=false`，PSPRSMNUI.PORTAL_CREF_URLT 为 `NONE`。这个库没有 GROUPLET_AUTOSIZE 和 GROUPLET_HS_DISABL，因此 `crefGroupletDefaults=false`，后两项不写入。导航可见性由 `crefVisibility` 单独判断。

PANWX25 自 2026-12-16 起，新建普通 CREF 同时初始化 `NuiData`。AD 在“产品”下方显示的第二个“URL 类型”默认为 `NONE`，“自动调整大小”和“禁用主热点”均为 `N`。主 URL 类型仍取 `CrefURLType`，已验证 `USCR` 和 `UPGE`。Folder、Link 及已有定义的修改不触发此初始化。

### 安全状态与组件URL（2026-11-02修复）

原生`IsPublic`不是布尔值：0为公共访问，1为作者权限，2为关闭公共和作者权限、按既有许可权控制。API只接受JSON数值整数0/1/2，拒绝布尔、字符串、null、数组/对象及其他值。新建默认1，作者记录为当前操作员；未指定安全属性的已有对象修改保持原状态，不批量迁移旧配置。

CLI可用`--security public|author|permissions`明确选择三态，与`--public`互斥。`--public on`设置0；`--public off`对已有作者权限对象保留1，对已有公共/仅许可权对象设置2，不因关闭公共而新增作者权限；新建时off沿用作者默认1。JSON中显式IsPublic不能与CLI安全开关混用。旧CLI的on/off映射有误，必须随本次服务端同步更新；不能用原来的0/1布尔理解迁移。

组件CREF（RMTE/UPGE）允许只传CntPrvName、URISeg1=Menu、URISeg2=Component、URISeg3=Market，由API生成`c/Menu.Component.Market`。只传匹配的组件URLLogical时可解析三个URI段；同时传URL与URI段时必须一致。组件只使用三个URI段，URISeg4留空，查询参数/片段放在URLLogical；改变URI而未显式传URL时重新生成路径并保留原查询参数/片段。普通非URL属性修改不重写现有URL。外部URL、脚本和Link不套组件拼接规则；远程目标CREF的空URL会在保存前明确拒绝。缺字段、不一致及非法安全值的dry-run同样拒绝。

组件创建例子：

```json
{"properties":{"PrntObjName":"C_MY_FOLDER","LabelName":"功能配置","CntPrvName":"HRMS","CrefURLType":"UPGE","URISeg1":"MY_MENU","URISeg2":"MY_COMPONENT","URISeg3":"GBL","IsPublic":2}}
```

外部 URL CREF 使用 CrefUsageType=TARG、CrefURLType=UEXT、CrefStorageType=RMTE、URLLogical；不套门户模板时 CrefTemplateType=NONE。创建 CREF 默认初始化 TARG/RMTE/HTML，按实际展示需要覆盖模板类型。完全限定的外部 URL 不必填 PeopleSoft 节点。PeopleSoft Component URL 等复杂 CREF 应先读取同类定义，按当前环境节点和 URI 段明确配置；不能把菜单项保存当作门户注册完成。

panwx25 原生保存会拒绝同一门户中重复 URL 的 CREF 创建；需要第二个导航入口时应创建指向原 CREF 的 Link。原生 SaveNewDefn 返回失败不能按成功登记。被 Link 引用的 CREF 也不能直接删除，须先精确处理引用链接；不会自动连带删除其他导航对象。

Link 创建示例：

```json
{"properties":{"PrntObjName":"C_MY_FOLDER","LabelName":"文档链接","CrefUsageType":"LINK","LinksPortalName":"EMPLOYEE","LinksObjectName":"C_MY_DOCS"},"collections":{"Permission":[{"PermType":"P","PermName":"MY_PERMISSION","IsCascade":false}]}}
```

使用 `portal create C_MY_LINK --type link --file ... --project ...`；目标必须为存在的 CREF，不能链接另一个 Link。保存同步目标的 URL 类型、模板类型、存储类型和节点；URL 在片段标记之前加入 pslnkid=链接名称，避免重复 URL 校验造成 Link 更新失败。显式权限需按需要设置，不把目标权限自动当作链接权限。

| 集合 | 键 | 内容/语义 |
|---|---|---|
| Attr | AttrName | AttrNameDsply、Values（最多一个字符串的数组）；只替换该属性值，省略其他属性保留；[] 清空为 [""]，保留一个原生值行 |
| Permission | PermType + PermName | P=Permission List、R=Role，IsCascade；主体需存在，仅 Folder 可 cascade |
| InheritPermission | PermType + PermName | 只读继承权限，不可通过 delete-permission 清除 |
| ChildFldr/ChildCref | ObjName | 只读导航列表及 SeqNum；通过对应对象创建/移动/排序维护 |

`delete-attribute` 和 `delete-permission` 只删除完整键匹配的一项，拒绝缺失项。默认保留其他属性、角色、许可权和继承权限。不要全量复制 Permission 数组来暗中清除权限；新增/删除用局部操作。

**属性在 PIA 中是一个字符串**，多个逻辑值按需要以分号分隔，例如 `["第一项;第二项"]`。不能写成 `["第一项","第二项"]`：2.4.0 曾写入两条原生 AttrValue 行，单独读取 CREF 正常，但 PIA 展开它的 CREF Link 会导致应用服务器崩溃。2.4.1 的 CLI 和 PeopleCode 都在保存前拒绝多行值；清空保留一个空值行，删除整个属性用 delete-attribute。不要自动拼接所有业务属性；分号含义由使用该属性的代码决定。

`validate` 只读检查：先检查原生属性行和链接目标，再调用 PIA 使用的 Portal Registry API 读取 QualifiedURL 和 Links。文件夹检查直接包含的 CREF/Link，不递归证明整个门户有效；子目录要分别检查。返回 valid=false 时 CLI 以失败退出，并展示错误，不登记工程，也不修改权限。它补充 struct 的元数据回读，不能替代浏览器点击和目标系统部署验收。

底层使用已在 panwx25 验证的 `%metadata:PortalRegStructDefn` 管理器维护定义和导航，并用 Portal Registry API 检查访问权限。**普通 Folder/CREF 的 Portal API ParentName 是只读的**；不能赋值后宣称移动成功，更不能用删文件夹再重建代替移动。当前实现原生保存后回读对象和父导航，循环移动拒绝。dry-run 不调用具有立即写入效果的 InsertItem/DeleteItem。

Project=55，value1=PortalName、value2=F/C、value3=ObjName。tree 按 SeqNum/名称排序，递归最多 1000 个文件夹；遇到无权读取或循环报错。迁移门户权限及引用依赖仍应检查原生导出和目标环境，不因 API 保存成功宣称完整运行已验证。

[Oracle 8.60 Folder Properties](https://docs.oracle.com/cd/F70249_01/pt860pbr1/eng/pt/tpcr/FolderClassProperties-c07ff7.html)、[Portal Registry 示例](https://docs.oracle.com/cd/F70249_01/pt860pbr1/eng/pt/tpcr/PortalRegistryClassesExample-c07e73.html)。

属性单值字符串与分号示例见 [Oracle Portal AttributeValue.Value](https://docs.oracle.com/cd/E24150_01/pt851h2/eng/psbooks/tpcr/htm/tpcr31.htm)。

### 关联对象快照

新建、修改、移动及删除单个对象时，可为相关父目录或目标 CREF 显式传入其 struct 返回的 `--related-snapshot FILE`。多个关联对象各传一次。主对象仍使用 `--snapshot`。例如移动链接前读取源链接与目标目录，源链接快照已含原父目录版本，另传目标目录的结构快照。创建链接时可同时传父目录和目标 CREF 两份快照。子项变更可能推进父目录版本，不能沿用创建子项之前的旧父目录快照。

若已记录关联版本，新文件必须与它一致。传错环境、账号、对象类型、完整键，或重复传入、传入缺失对象时均拒绝。未传的关联项沿用原有版本保护，不自动重取最新版本代替原稿。

### 安全性页的可编辑范围

PORTAL_CREF_ADM 的 IsPermEditable 在本地节点 UPGE、USCR、WRKL 上返回否。内容引用链接也不允许直接维护权限。服务端拒绝这些对象的 Permission 集合补丁，包含命令行参数和 JSON 文件的单项写入。请按实际维护页检查对应对象的访问控制。目录上的权限变动需要独立检查是否级联，查看继承项不能代替核对直接授权。
