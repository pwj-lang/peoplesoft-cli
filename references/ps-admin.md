# ps-admin 管理命令

从 ps-cli 目录运行 `python -B scripts/ps_admin.py`。它与原入口使用同一套认证、会话缓存、版本校验、保存和工程登记逻辑。现有 ps-cli 命令仍可用。一次写入只调用一个入口，遇到失败先回读。

| 管理内容 | 命令组 | 写入前的依据 |
|---|---|---|
| [消息集、消息和翻译](15-message-catalog-api.md) | `message-catalog` | 消息集版本。翻译明确指定目标语言，写入还需系统 CI 方法授权 |
| [服务及 WSDL](12-service-defn-api.md) | `service` | 服务快照，删除空服务使用原始 `plan-delete` |
| [操作、版本、处理程序、路由及操作权限](12-service-defn-api.md) | `service-op` | 配置与删除各用独立计划，授权核对许可权列表和操作的原始版本 |

**环境和工程**　将 `ENV_NAME` 换成已配置的读写分离环境名，放在命令组前。写入及写入预演还必须显式提供 `--project`。入口只为当前进程选择环境。处理类的创建、编译与 Project 验证仍用 ps-cli。

```sh
python -B scripts/ps_admin.py --environment ENV_NAME message-catalog view 22026 --number 1
python -B scripts/ps_admin.py --environment ENV_NAME message-catalog struct 32000 --language ENG --output set-original.json
python -B scripts/ps_admin.py --environment ENV_NAME message-catalog translate-set 32000 --language ENG --descr-short Local --snapshot set-original.json --project MY_PROJECT --dry-run
python -B scripts/ps_admin.py --environment ENV_NAME service struct C_META_DATA_READ
python -B scripts/ps_admin.py --environment ENV_NAME service-op view-permission AI_OPER_MESSAGE_CATALOG_POST --permission-list C_PSCLI_READ
```

**配置预演**　先在目标环境核对所属服务、已编译的处理类和工作工程。按[服务配置契约](12-service-defn-api.md)准备 JSON。核对每个目标及 `permissionList`，只有明确获准时才附带授权。

```sh
python -B scripts/ps_admin.py --environment ENV_NAME service-op plan-configure MY_POST --file rest.json --output plan.json
python -B scripts/ps_admin.py --environment ENV_NAME service-op configure-rest MY_POST --file rest.json --snapshot plan.json --project MY_PROJECT --dry-run
```

确认内容后使用同一计划和文件保存。409 时保留原计划并比较当前定义，先处理冲突。提交后独立回读，再用 ps-cli 检查工程完整键。角色、用户及整份许可权列表不随服务操作自动迁移。若配置已保存而登记失败，只补未完成的步骤。

**登录时段和授权**　接口账号需要有效登录时段。只分配随包操作角色时应单独检查这一点。PSTOKEN 成功后仍报 `158,55`，先核对账号、锁定状态和同一账号在 PIA 的登录提示。若明确提示登录时间无效，由管理员按业务时段处理。收到 `158,536` 或明确的操作未授权提示时，核对具体操作和账号有效角色。只读身份应保留写入拒绝。详见[安装前的角色核对](install-discovery.md#预置许可权和角色)。

2.1.0 随包工程已包含完全访问校验修复。部署时用 `peoplesoft_api.py deployment --environment ENV_NAME` 核对目标程序和能力，勿重放历史补丁。
