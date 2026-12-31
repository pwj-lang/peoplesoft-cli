# 发布规划

当前正式版为 [2.1.2](https://github.com/pwj-lang/peoplesoft-cli/releases/tag/v.2.1.2)。原生工程包含 325 项和 90 个编译程序。**2.1.2 是唯一兼容 PeopleTools 8.54 的版本。后续版本不再进行 8.54 兼容性验证。** 8.54 请固定使用此版本的 CLI 和工程。详见[变更记录](../CHANGELOG.md)和[架构与交付边界](architecture.md)。

2.0.3 工程已包含两套原生角色成员及统一描述，核心为 305 成员 / 299 实例 / 100 程序。8.55 原生 Copy 跳过角色时用配套原生 DAT 补导的路径已跨环境实测，保留目标用户关联；不再把角色只能走独立 DAT 当成所有版本的限制。

## 当前交付状态

| 范围 | 当前结果 | 参考 |
|---|---|---|
| 1.5 五类能力 | Service、Service Operation、Menu、Message Catalog、Portal 初版及历史工具修复已发行 | [已知问题](known-code-issues.md) |
| SQL 执行 | 文本/定义只读查询；DML 独立权限、外层 WHERE 保护、审计和事务处理 | [SQL 执行](10-sql-exec-api.md) |
| CI / HTML / StyleSheet | 定义维护、CI 自定义 Methods、明确类型限制；已有 AD/PIA 和同环境回导证据 | [三类定义](17-ci-html-stylesheet-api.md) |
| SOAP / 消息多语言 | 同步 SOAP Provider、WSDL/XSD；消息翻译独立维护 | [服务](12-service-defn-api.md)、[消息目录](15-message-catalog-api.md) |
| Project / Field / Record / AE | 原生键、比较/迁移标记；原始版本及已开放删除单位 | [Project](11-oper-project-defn-api.md)、[Record](06-record-defn-api.md)、[AE](05-app-engine-api.md) |
| Page / Component | Page 原始版本、整页结构回放及已验属性；Component 创建/页面关联及 Internet / Toolbar / Pagebar | [Page / Component](07-page-defn-api.md) |
| 各定义并发保护 | 已开放写入口携带原始 expectedVersion、428/409、冲突保稿 | [开发规范](development-standards.md) |
| 读写拆分、公共依赖 | 两个 Service；JSON 三后端和必要 JavaReflect；电子表格、测试/演示和旧 Core 已移出；门户包解耦 | [架构](architecture.md) |
| 空 Service 删除 | 只删空 SOAP/REST Provider，原始计划、dry-run、失败恢复及工程 Delete 标记 | [Service 删除](12-service-defn-api.md#删除空-service2026-10-30) |

消息翻译当前复用交付 MESSAGE_CATALOG1 / MESSAGE_CATALOG_CI；原自建组件、CI、Page 及程序已移出核心工程。核心范围为接口及真实运行依赖。

主要开发基线为 Oracle / PeopleTools 8.60.10。2.1.2 在 8.54.08 的已安装环境实测了 38 个服务操作。历史包及验收记录保留原样。

## 后续安排与边界

- **开发/管理分工**：角色、许可权、用户授权及 Process Definition/进程组/Scheduler 管理归将来的 ps-admin skill，不纳入元数据开发范围；AE 程序、Field XLAT 和 AD Project 迁移仍在 ps-cli 范围。已有配置及权限是运行验收前置条件，不因边界调整而绕过校验。

- **Page 小批次交付**：沿用用户 2026-10-27 确认的每批 10–20 属性安排；先收集原生/AD 证据，再实现并验收。没有依据的属性暂不支持，不自动穷举。Fluid 当前覆盖范围见 [Page 说明](07-page-defn-api.md)。
- **SOAP 未关闭问题**：Validation=Y 间歇性 119,40 仍需定位；已通过的 SOAP 1.1/1.2 调用使用 Validation=N。该问题保留并在后续小版本跟进，不能擅自关闭现有业务接口的校验。
- **已明确后置**：SOAP Consumer/异步、CI 引用和 CI 多语言子结构；后者不包括已完成的 Message Catalog 翻译。未开放的整份定义或门户文件夹删除见对象文档，不再将空 Service 删除列为待实现。
- **迁移验收**：当前门户解耦和读写拆分的跨环境实际删除尚未证明；检查导出保留 Delete 键只证明清单完整。
- 8.54 的验证止于 2.1.2。其他版本按目标编译和功能核验，范围详见[兼容记录](peopletools-compatibility.md)。
- **首次安装**：1.5.0 空白环境首次安装已因无可用环境延期至首次真实部署；同环境比较/回导、依赖检查和健康检查保留为已有证据。
- **安装体验（2.0.2）**：根目录install.example.json以environments容纳多个环境，各自填写登录地址、用户名/密码，active_environment选择当前环境或留空保留。Agent对全部输入校验后一次合并正式配置，按环境分别部署验收，并发现AD与目标版本；节点固定默认PSFT_HR，已有自定义配置保留。填写副本排除于Git/同步/打包。panwx25已原生生成C_PSCLI_READ / C_PSCLI_WRITE许可权及配套角色，许可权随核心工程、角色DAT配套交付。安装仅提醒用户或管理员自行分配角色，不从配置选择角色或自行授权。2.0.3 已包含原生工程角色及 8.55 同批 DAT 补导路径的跨环境验证，保留原有用户关联；不把交付检查视为当前用户授权验证。
- **安装续装（2.0.2）**：完全空白示例自动跳过、已填写环境严格检查；重复准备/合并保留用户输入及未变化的配置。安装助手 run 使用限定环境的私有临时配置执行有时限的验收，不切换正式当前环境。下载/运行环境/部署工具缺失及阶段恢复纳入 Agent 流程。当前验证为本地隔离行为，干净机器及全新 PeopleSoft 环境的端到端安装仍待实测。
- **历史环境**：jt-dev 的错误应用包工程条目未清理，不能据 panwx25 修复宣布原环境已解决。

## 后续版本的检查

1. 按最终承诺范围核对功能矩阵：查找/分页、属性与子对象、关联/权限、错误及部分成功处理、删除与迁移语义；对遗留问题明确关闭或经用户调整范围。
2. 对最终改动运行相应 CLI/API 回归；影响界面/行为的内容补 AD/PIA 验收，报告具体环境和未验证范围。
3. 原生导出完整工程及编译内容，检查依赖、Handler、TOOLSREL 与日志；XML/INI 包括来源地址在内的全部字节保持原样，交付前与 AD 原文件核对哈希，不做内容替换。在可恢复的验收环境执行适用的比较/回导和工作流。不能把导入成功等同于接口已授权。
4. CLI、文档、原生工程、release 镜像、安装副本与新发行包保持同一基线；保留历史包，区分已修复、已验证和后置事项。

## 编号规则

2.0.0 为前一正式基线，2.0.1 汇总其后已验证的修复和开发工作流；后续兼容性修复按 2.0.x 修订号发行，后续功能按范围使用 2.x 小版本。需要候选验证时使用对应的 rc 编号。接口不兼容调整须说明迁移方式；新增对象本身不必改变既有契约。

1.5.0 沿用已有标签 `v.1.5.0`；本地旧 `2.0.0～2.4.2` 为未公开内部实施编号，不是已发布版本。当前 GitHub 状态以实际 Release 为准，本地工作区和 zip 文件名不能替代发行记录。
