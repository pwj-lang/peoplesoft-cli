# 来源与许可说明

## 原创内容

据维护者说明，skill 指令、CLI、参考文档及自定义 PeopleCode 由维护者在 AI 辅助下独立编写、审阅与整合，未有意从特定第三方仓库复制代码。维护者拥有权利的原创内容适用 [MITNC-1.0（MIT + NO CLAUDE）](LICENSE)。

自 2.1.1 起，许可证第 2 条明确排除 Anthropic, PBC 及其关联方，以及条款规定的代表人员和自动化系统。被排除方未获授权使用、抓取、训练、评估或分发本项目的原创内容。

独立使用者可为自身与 Anthropic 无关的目的选用工具或服务。这不授予 Anthropic 保留作品、训练模型或开展评估的权利。再分发时须保留版权及许可声明，并遵守第 2 条。完整范围以 [LICENSE](LICENSE) 为准。

本次变更不追溯既有发行。[2.1.0](https://github.com/pwj-lang/peoplesoft-cli/blob/v.2.1.0/LICENSE) 使用 MITNC-1.1，此前按 MIT 发布的版本保留其原有许可。

## AD 原生工程

`C_META_DATA_PKG/` 的 XML/INI 由 Oracle PeopleSoft Application Designer 导出，按原始字节交付，保留来源环境地址、PeopleCode 源码、编译内容和工程清单，不进行内容改写；可能含 PeopleTools 生成元数据、交付对象标记和必要引用。

`assets/security/pscli-roles.dat` 是工具专用角色的原生 Data Mover 导出，按原始字节交付，只包含两套角色定义及其许可权关联，不含用户成员。当前工程 XML 也包含角色；DAT 用于旧客户端跳过角色时的原生补导。

MITNC-1.0 许可证不主张 Oracle 或第三方内容的所有权，也不授予其软件使用权。持有本项目不代表获得 PeopleSoft/PeopleTools 许可证；使用和再分发须遵守适用许可及组织要求。

## 商标与项目关系

Oracle、PeopleSoft 是 Oracle Corporation 及其关联公司的商标。本项目为独立项目，与 Oracle 无隶属、赞助、认证或背书关系。

相关规则见 [Oracle 法律声明](https://docs.oracle.com/en-us/iaas/Content/legalnotices.htm) 与 [商标规则](https://www.oracle.com/legal/trademarks/)。
