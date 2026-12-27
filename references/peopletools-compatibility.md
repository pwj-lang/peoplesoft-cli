# PeopleTools 旧版本兼容与判定

本页按实测批次记录安装差异。安装稳定版仍须使用同版 CLI 和原生工程。

## 2026-12-22 外部反馈 · 8.54.08 角色导入

外部反馈截图显示，Application Designer 通过 `Copy From File` 导入 `C_META_DATA_PKG` 时，定义类型中有 `Permission Lists`，未列出 `Roles`。该环境由接入方管理员在目标系统手工创建缺失的角色，关联同名许可权列表，再按需分配给接口账号。详见[角色对应表与处理步骤](install-discovery.md#预置许可权和角色)。

本条来自外部反馈，尚未在 8.54.08 实机复测。其他版本以目标端实际导入结果为准。

## 2026-12-21 本地对照

| 核对项 | 8.55.03 | 8.60.10 |
|---|---|---|
| 登录语言 | 仅传自定义头仍会落到账号默认语言。新版处理类可从查询串读语言 | 可见的请求头名按大小写不敏感匹配，拒绝与查询串冲突的请求 |
| CLI 和会话 | 指定语言、续期、切回默认与消息目录回读通过 | 同左 |
| JSON | 目标编译后 AUTO 使用 CustomApi，显式 null 与缺席属性可区分 | AUTO 使用 NativeApi |
| Record | 旧实现为字符串版本。重新导入后为数字版本，已验证过期写入返回 409 | 数字版本，已验证相同流程 |
| Message Catalog | 该机实际存在系统 CI，已补齐 12 条英文基准消息和 12 条中文翻译 | 同组消息以中文为基准，包含英文翻译 |
| 部署验收 | 323 个工程成员中 AD 处理 309 项，另查消息与角色。详细编译日志 89 个工程内程序通过 | 原生导出 323 项，含 278 Copy 和 45 Delete |

两边均已验证 38 个活动绑定和 20 项只读检查。登录切换用 `auth --language ENG` 或 `auth --language ZHS`，默认语言随账号而定。旧版程序可能忽略参数，需核对登录响应和后续会话。8.54 缺少实机，本次未验证 8.57。不同 8.55 实例可有不同的 CI、补丁和自定义定义，部署前按目标重新核验。

## 2026-10-31：8.55 实机修复

同一份源码先在开发端 Oracle / 8.60.10 编译，再在 Oracle / 8.55 目标编译。已实测 Service、Service Operation、Portal Registry、消息目录读取，以及 Service 的长描述保存、dry-run 和原始版本冲突保护。本次结果不代表其他定义写入和全部 8.55 补丁均已验收。

### 结构判断

| 对象 | 8.55 目标实测 | 处理 |
|---|---|---|
| `PSSERVICE.DESCRLONG`、`PSOPERATION.DESCRLONG` | 记录字典和物理列均存在 | 保留完整长描述；修复版本快照中的旧版取值路径 |
| `PSPRSMHIDDEN` | 记录不存在 | 仅在缺少该可选记录时省略其版本数据；保留其余门户数据 |
| `PSIBOPRROOT`、`PSIBURITRAN`、`PSIBURITRNLANG`、`PSOPRURIDATA` | 记录不存在 | 与上项相同，不把缺少新记录误报为整个操作不可用 |
| Service 的应用服务/OpenAPI 属性、Operation URI 的事务属性 | 部分对应字段不存在 | 原生读取只请求目标实际具备的属性；不支持的写入属性明确拒绝 |
| `PSAESTEPDEFN.PTAE_LOGGING_SQL` | 字段不存在 | 遍历目标实际字段，仅存在时设置，避免静态引用的编译警告 |
| `MESSAGE_CATALOG_CI` | CI 不存在 | 动态引用消除编译警告；消息目录可读取，基准及翻译写入明确拒绝 |

`ManagedVersion.Rows` 保留表名白名单，从目标 `PSRECFIELDDB` 取得实际列并用 SQL Fetch 读取。包含完整 CLOB，不用前 4000 字替代长描述，也不把长描述放进 SQL 排序。仅上表五个已知可选记录允许缺席；必需记录缺失、字典与物理结构不一致等错误仍返回失败。

版本快照算法随修复更新，部署前取得的 Service / Operation / Portal / Catalog 编辑快照应重新读取；旧快照可能返回 409，不能自动换成最新版本覆盖保存。

### 引入版本的证据边界

- 这次的两个 `DESCRLONG` 不是“8.55 以后新增”的字段：目标 8.55 实体已直接证实存在。Oracle 的 [8.47→8.48 集成元数据迁移说明](https://docs.oracle.com/cd/E24150_01/pt851h2/eng/psbooks/tibr/htm/tibr27.htm) 还明确描述 8.48 Service 继承 long description；这支持长描述模型早已存在，不能据此断言两个物理列的精确首次交付补丁。
- Oracle [8.60 Search Technology](https://docs.oracle.com/cd/F70250_01/psft/pdf/pt860tpst-b092022.pdf) 明确列出 `PSPRSMHIDDEN`。本次 8.55 没有、8.60 有；尚未从官方版本差异清单或连续版本数据库确认它的首次引入版本。记录更新时间及早期文档搜索无命中都不能证明首次版本。
- 因而本次不写猜测的 `#ToolsRel >= ...` 门槛。按实际记录/字段能力判断，既兼容旧环境，也避免补丁或升级差异造成误判；已验证范围与尚未确认的版本沿革分别记录。

### 消息目录依赖

有交付 CI 时继续复用 `MESSAGE_CATALOG1` / `MESSAGE_CATALOG_CI` 的原生保存与授权检查。缺 CI 时只有元数据读取路径，返回 `messageCatalogWriteAvailable=false`；该标志只说明缺少写入依赖，不能作为当前用户名权限已通过的证明。不会为兼容而伪造系统 CI、跳过写权限或直接改写消息目录数据。

安装流程仍按 [INSTALL.md](../INSTALL.md) 执行。不能把某项尚未验证写成整版不支持，也不能把以上有限验收扩大为整个旧版本认证。
