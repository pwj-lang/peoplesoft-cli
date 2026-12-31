---
name: ps-cli
description: "查询、比较和维护 PeopleSoft 元数据。适用于 Application Designer 定义、PeopleCode、Integration Broker 服务、Project 迁移、部署核验及保存冲突排查。"
license: "原创内容采用 MITNC-1.0（MIT + NO CLAUDE），明确排除 Anthropic。适用范围见 LICENSE 和 NOTICE.md"
metadata:
  version: 2.1.2
  tags: [ps, peoplesoft, peoplecode, app-designer]
---

# PeopleSoft 元数据维护

**ps-cli 2.1.2 是唯一兼容 PeopleTools 8.54 的版本。后续版本不再进行 8.54 兼容性验证。** 目标为 8.54 时，固定使用 [v.2.1.2](https://github.com/pwj-lang/peoplesoft-cli/releases/tag/v.2.1.2) 的 CLI 和原生工程。

通过 Integration Broker REST API 读取和维护 PeopleSoft 定义。先读[开发规范](references/development-standards.md)，再按任务查阅下方参考。命令从本目录执行，文件使用 UTF-8。参数以对应子命令的 `--help` 为准。

## 确认环境与范围

首次部署按[安装与验收](INSTALL.md)操作。使用同一交付目录的 CLI 和原生工程，先核对文件与权限清单，再用 Application Designer 导入。仅安装本地工具时无需连接或修改服务器。

```sh
python -B scripts/peoplesoft_api.py deployment --offline
python -B scripts/verify_install_security.py
```

已有环境先确认目标和工作工程。沿用明确指定的环境与 Project，`active_project` 只记录上次选择。只读任务不登记工程。

```sh
python -B scripts/peoplesoft_api.py env current
python -B scripts/peoplesoft_api.py project current
python -B scripts/peoplesoft_api.py preflight --refresh
```

- `preflight` 用于检查读取和服务端能力。用 `deployment --environment ENV_NAME --json` 核对已部署程序。遇到 `review` 时先比较差异，保留目标上的独有改动。
- 需要切换会话语言时用 `auth --language ZHS` 或 `auth --language ENG`。选择保存在当前环境的会话缓存内，刷新时沿用。`auth --language DEFAULT` 恢复默认语言。登录后用只读消息目录核对实际语言，见[认证说明](references/01-auth-api.md#认证)。
- 修改 Record 的 `descr` 或 `comment` 前确认目标语言。非基准语言只更新当前语言的翻译。切换语言后重新读取结构并核对原稿，所有语言共用一个 Record 版本。详见[Record 文本](references/06-record-defn-api.md#record-文本与登录语言)。
- 修改已有 [AE 程序头](references/05-app-engine-api.md#修改已有程序头)用 `ae modify`，修改[应用根包](references/03-app-pkg-api.md#修改已有根包)用 `app-pkg modify-root`。在目标语言用 `struct` 取原始结构快照，按需传 `--descr` 和 `--comment`，先用 `--dry-run --json` 核对语言和两列。省略表示保留，显式空串表示清空。
- [消息集说明译文](references/15-message-catalog-api.md#消息集说明译文)使用 `message-catalog translate-set` 和非基准 `--language`，不传 `--number`。先用同语言 `struct` 取快照，预演并保存 `--descr` 或 `--descr-short`。只撤回该语言的集说明用 `delete-set-translation`。
- 只改 XLAT 译文用 [field translate-xlat](references/06-record-defn-api.md#单独修改一个语言的-xlat-译文)。先取 `list-xlat` 的原始快照，指定值、生效日和非基准 `--language`，预演再保存。`modify-xlat` 修改基准值，`delete-xlat` 删除该日期的所有译文和基准值。
- 路由缺失时核对部署和活动绑定。401/403 时核对认证与授权。180/74 时检查 Handler 和包依赖。安装后执行 `healthcheck --refresh`，再单独验证任务所需写权限。
- 凭据只保存在本机安全配置中。不得将密码、Token 或认证头写进文件示例、日志和交付物。外部系统接入 MetaData 时，由目标管理员[手工创建缺失的角色并关联许可权列表](references/install-discovery.md#预置许可权和角色)，再按需分配给接口账号。业务 SQL 写入需独立授权及审计，禁止用 SQL 直接改 PeopleTools 定义表。

## 管理入口

维护消息目录、服务及服务操作可用 [ps-admin](references/ps-admin.md)。先指定 `--environment`，写入和预演再指定 `--project`。原有 ps-cli 命令仍可用，每次保存只选一个入口。核对账号权限时同时检查有效登录时段和操作授权。

## 读取、预览与保存

1. 按完整对象键读取结构或正文，保留最初的 `snapshotPath`、`version` 和工作副本。创建前先确认同名对象不存在。再次读取产生独立快照，多份基线并存时用原始 `--snapshot` 或已绑定的文件。
2. Record 和 Field 可通过 `struct 名称 --draft edit.json` 生成绑定基线的补丁。正文使用 `view-code` 或 `view-sql` 返回的工作副本，按对象文档指定的编码提交。不要把缓存当成当前服务器状态。
3. 用 `record diff` 或 `page diff` 核对范围和依赖。Record 默认保留未列字段。Page 遗漏已有控件会阻止同步。需要验证服务端回放时再用 `page apply --dry-run`。
4. 写入使用原始 `expectedVersion`。应用包结构对应 `PSPACKAGEDEFN.VERSION`，类 PeopleCode 对应该程序的 `PSPCMPROG.VERSION`。同一包内不同程序的版本分别读取。
5. 保存后独立回读，按返回的完整键核对 Project。普通 Copy 成员应为 Unknown、Upgrade on、Done off。删除保留相应 Delete 迁移键。交付前用 `project validate` 检查成员和源定义。
6. 用户已授权清理的本轮临时工程，先清测试定义和译文，核对成员范围，再用 [project delete](references/11-oper-project-defn-api.md#删除工程容器) 预演、删除并回读。无需对每个临时工程重复请求确认。该命令只移除工程及成员关系。保留正式工程和仍需迁移的键。

```sh
python -B scripts/peoplesoft_api.py record struct MY_RECORD --draft edit.json
python -B scripts/peoplesoft_api.py record diff MY_RECORD edit.json --json
python -B scripts/peoplesoft_api.py page structure MY_PAGE --output page.json
python -B scripts/peoplesoft_api.py page diff MY_PAGE page.json --json
python -B scripts/peoplesoft_api.py project validate MY_PROJECT --json
```

修改 [Oracle 视图 SQL](references/06-record-defn-api.md#oracle-视图修改与重建) 时，用 `record view-sql --json` 找到 `usedForBuild=true` 的文件。没有任何 SQL 时使用默认空文件。保存后核对 `buildStatement`，确认需要重建时用返回的 `structureSnapshotPath` 执行 `record create-view`。仅改默认 SQL 可能不会改变 AD 选中的 Oracle 专用语句。

## 处理失败与删除

- 428 表示缺少版本，409 表示基线已变化。保留原稿与快照，按[三方比较与合并](references/06-record-defn-api.md#三方比较与合并)核对当前定义，确认新稿后再提交。禁止刷新版本自动重试。
- 分别报告保存、回读、工程登记结果。返回结果不明时先查服务器。`page apply` 返回 `partial_success` 时页面已保存，按[页面保存结果](references/07-page-defn-api.md#page-apply-结果与恢复)只补未完成的步骤，避免重复提交。
- 删除程序使用 `delete-code`。类、包、Label、字段、AE 子对象和整份定义使用各自的删除命令。先核对影响范围并在支持时预演，完成后验证定义已不存在及迁移键正确。服务配置和删除分别保留 `plan-configure` 和 `plan-delete` 生成的原始计划。

## 核对迁移工程

`C_META_DATA_PKG` 同时是 AD Project 名和应用根包名。部署需要完整 Project，包含实际接口、JSON 与公共运行依赖。仅引用的系统 Field 不单独登记。Key、RequiredField 等属于 Record 上的字段属性。消息翻译复用系统 `MESSAGE_CATALOG1` 和 `MESSAGE_CATALOG_CI`。

日常维护在 PeopleSoft 编译、回读并验证。需要交付时用 AD 原生导出，检查日志、成员、依赖、TOOLSREL 及编译块。XML 和 INI 包括来源地址在内的全部字节保持原样，复制或打包后与原文件逐一核对 SHA-256。

## 按任务读取

| 任务 | 参考 |
|---|---|
| 安装、部署与验收 | [安装与验收](INSTALL.md) |
| 认证、读写权限、原生导入导出参数 | [安装与授权](references/01-auth-api.md) |
| 维护工具、理解入口和公共依赖 | [架构与交付边界](references/architecture.md) |
| 搜索定义 | [搜索](references/02-search-defn-api.md) |
| 应用包、类与类代码 | [应用包](references/03-app-pkg-api.md) |
| SQL 定义与正文 | [SQL](references/04-sql-defn-api.md) |
| AE、Section、Step、Action | [AE](references/05-app-engine-api.md) |
| Field、Label、XLAT、Record、Build | [Record / Field](references/06-record-defn-api.md) |
| Page、控件、Component 创建/页面关联/属性及代码 | [Page / Component](references/07-page-defn-api.md) |
| 业务数据查询 | [Query Record](references/09-query-record-api.md) |
| SQL 查询、DML、审计和独立权限 | [SQL 执行](references/10-sql-exec-api.md) |
| Project、完整键和迁移标记 | [Project](references/11-oper-project-defn-api.md) |
| Service、Operation、Handler、Routing、WSDL | [服务](references/12-service-defn-api.md) |
| Menu、栏/项目与 ItemSelected | [Menu](references/14-menu-defn-api.md) |
| 消息目录、独立翻译 | [消息目录](references/15-message-catalog-api.md) |
| 门户 Folder、CREF、Link、权限 | [Portal](references/16-portal-registry-api.md) |
| CI / Methods、HTML、自由格式 StyleSheet | [CI / HTML / StyleSheet](references/17-ci-html-stylesheet-api.md) |
| 单一 SVG Image 定义 | [SVG Image](references/18-image-svg-api.md) |
| 未解决问题、未验收和延期范围 | [已知问题](references/known-code-issues.md) |
| 版本、分批交付与发行条件 | [发布规划](references/release-roadmap.md) |

主要验证环境为 Oracle / PeopleTools 8.60.10。其他版本按[兼容记录](references/peopletools-compatibility.md)和目标端的编译、授权、运行结果说明可用范围。
