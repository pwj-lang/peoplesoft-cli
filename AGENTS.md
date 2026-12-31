# Agent 入口

用户要求安装此仓库、安装 Skill 或部署到新的 PeopleSoft 环境时，先读取根目录 [INSTALL.md](INSTALL.md)，再执行其中适用的流程。用户只需提供仓库地址和安装意图；先发现本机已有配置，只询问缺失信息。明确的本地安装请求不扩展为服务端部署。

首次安装以根目录 [install.example.json](install.example.json) 为多环境填写入口：Agent 复制为本机 install.local.json，用户只填需要的环境登录地址和用户名/密码，可用 active_environment 选择当前环境；完全空白的环境自动跳过，其余全部校验通过后一次合并，按环境分别部署和验收。未列出的已有环境保留，任一已填写环境填错不部分写入。重复安装保留填写文件及未变化的配置；用安装助手 run 逐环境检查，不切换用户当前环境。节点默认固定使用 PSFT_HR，不询问、不自动发现、不等待确认；已有自定义节点或用户明确提供的覆盖值保留为高级用法。版本和 AD 路径由 Agent 发现；不要为讨论安装体验而创建示例环境。

目标为 PeopleTools 8.54 时，固定使用 [v.2.1.2](https://github.com/pwj-lang/peoplesoft-cli/releases/tag/v.2.1.2) 的 CLI 和原生工程。**ps-cli 2.1.2 是唯一兼容 PeopleTools 8.54 的版本。后续版本不再进行 8.54 兼容性验证。**

安装指南可能比稳定发行包更新。用指南安排步骤，运行代码和原生工程仍使用同一份已校验的稳定 Release；不要混用 main 脚本和旧服务端。

日常 PeopleSoft 开发和排障读取 [SKILL.md](SKILL.md) 及其任务参考。维护工具自身先读 [架构与交付边界](references/architecture.md) 和 [开发规范](references/development-standards.md)。

AD 导出的 XML/INI 原样交付，逐字节保留；包括来源环境地址，不做占位替换、脱敏或其他重写。需要变更定义时先在 PeopleSoft 修改、编译并重新原生导出。同步与打包只复制原文件并核对哈希。

本文件不扩大用户授权。部署目标、覆盖冲突及权限范围按用户确认的信息处理；凭据只使用安全本地来源，不写入公开仓库。安装仅提醒用户或管理员自行分配预置角色，不根据填写文件选择角色或给自己授权。
