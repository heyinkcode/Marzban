# SSH 命令菜单

[文档中心](README.md) · [网站 API 目录](API.md) · [配置说明](CONFIGURATION.md) · [一键脚本仓库](https://github.com/heyinkcode/Marzban-scripts)

先确认登录的是**主控服务器**还是**节点服务器**。以下命令适用于已安装本项目脚本的默认实例；自定义实例用安装时的命令名。帮助页列出可用命令，不是数字选择菜单。请按需逐条执行。

## 查看帮助

主控服务器：

```bash
sudo marzban help
```

节点服务器（不带参数显示帮助）：

```bash
sudo marzban-node
```

提示找不到命令？先确认是否为脚本安装、自定义命令名或仅手动运行 Docker。脚本缺失、旧版命令或旧仓库地址的处理见[迁移与更新](GITHUB_NAMESPACE_MIGRATION.md)。不要为补命令重装服务。

## 常用操作

| 用途 | 主控服务器 | 节点服务器 |
| --- | --- | --- |
| 查看运行状态 | `sudo marzban status` | `sudo marzban-node status` |
| 跟踪日志，Ctrl+C 退出查看 | `sudo marzban logs` | `sudo marzban-node logs` |
| 启动 | `sudo marzban up` | `sudo marzban-node up` |
| 重启，会短暂断开 | `sudo marzban restart` | `sudo marzban-node restart` |
| 停止服务 | `sudo marzban down` | `sudo marzban-node down` |
| 编辑 Compose 文件 | `sudo marzban edit` | `sudo marzban-node edit` |
| 编辑主控环境变量 | `sudo marzban edit-env` | 不适用 |
| 主控手动备份 | `sudo marzban backup` | 不适用 |
| 配置主控定时备份及 Telegram 发送 | `sudo marzban backup-service` | 不适用 |
| 刷新现有脚本，不等于更新镜像 | `sudo marzban install-script` | `sudo marzban-node install-script` |

主控默认配置为 `/opt/marzban/.env`。编辑命令仅打开文件，保存后按[配置说明](CONFIGURATION.md)使变更生效。备份可能含用户数据、证书和密钥，启用外部发送前核实接收方；不要公开原始日志或备份。

## 安装、切换与更新

- **全新机器**：按[脚本仓库安装说明](https://github.com/heyinkcode/Marzban-scripts#readme)获取脚本，再使用对应的 `install`。已有数据不要执行安装或卸载。
- **首次从官方版切换**：先备份，按[部署说明](https://github.com/heyinkcode/Marzban-scripts#readme)安装本 Fork 脚本并核对现有路径，再在相应服务器执行 `sudo marzban adopt` 或 `sudo marzban-node adopt`。不是日常更新命令。
- **已运行本 Fork**：确认目标版本镜像已发布、有可恢复备份，且 SSH 不依赖将要停止的代理。更新会短暂停服。主控和节点独立更新，只执行需要的一组；外部数据库需单独备份。

主控：

```bash
sudo marzban update && sudo marzban status
```

节点：

```bash
sudo marzban-node update && sudo marzban-node status
```

若拉取镜像后在刷新脚本时报错，先单独查 `status` 和实际运行版本，不要反复停服更新。默认主控容器可只读核对版本：

```bash
sudo docker inspect marzban-marzban-1 --format 'status={{.State.Status}} revision={{index .Config.Labels "org.opencontainers.image.revision"}}'
```

`running` 只代表容器正在运行。还需检查迁移、面板登录、原用户、节点和订阅。升级前核对[发布与回退要求](REPOSITORY_UPDATE_FLOW.md)。`core-update` 是单独的 Xray 维护操作，不用于更新面板。两种脚本的 `uninstall` 涉及卸载，Node 的 `uninstall-script` 移除脚本，不属于升级步骤。

## 主控管理员 CLI

仅在主控运行。第一行查看 CLI 帮助，后两行查询管理员与用户；输出包含账号信息，请勿公开。

```bash
sudo marzban cli --help
sudo marzban cli admin list
sudo marzban cli user list
```

首次安装需要创建超级管理员时，单独运行 `sudo marzban cli admin create --sudo` 并按提示操作。更多选项见 [CLI 参数手册](../cli/README.md)。网站集成使用[管理 API](API.md)，不应让网站访客执行 SSH 命令。
