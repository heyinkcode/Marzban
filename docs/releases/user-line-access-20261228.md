# 账号线路权限：发布与验证

[功能与 API](../USER_LINE_ACCESS.md) · [命令菜单](../COMMANDS.md) · [历史索引](README.md)

## 适用范围

仅改主控 Marzban。基于 `455545f03bc657233cbd25a24ec2a54812439468`。配对参考：Marzban-node `4a923f4cbed260296444e4e2a78ffa9fc1774996`、Marzban-scripts `4202e34b1992aff8dfebad3efd747753dfe6f14a`。Node、脚本、内部协议和固定 Xray v26.3.27 不变。

## 本地验证

- 隔离 SQLite、HTTP Bearer、Xray 26.3.27 回环：395 项通过，无跳过。另补同节点多入站及别名用例后，11 项专项连续四轮通过。VLESS 验证旧共享与设备凭证，VMess、Trojan 验证重新连接后的权限；没有接触生产账号。
- 前端 78 项、TypeScript 与 Vite 构建通过；真实面板组件配模拟接口完成中文桌面及两种手机宽度、英俄波斯语手机检查。中文场景验证 202 读回及 409 冲突不重写。
- Windows 使用合成数据库检查迁移和受限账号拒绝降级；Linux 全历史迁移与镜像以正式构建结果为准。

## 发布状态

- [PR #38](https://github.com/heyinkcode/Marzban/pull/38) 合并至 `master`：`67078f4e2ece841a4e35731d73df5886cc8e9fc6`。[正式构建 52213807446](https://github.com/heyinkcode/Marzban/actions/runs/52213807446) 已成功，包含 Linux 后端、前端、真实 Xray 中转、隔离容器迁移与失败保护检查。
- 2026-12-28 匿名读回 `ghcr.io/heyinkcode/marzban:latest` 的镜像索引 `sha256:dc39d2eb6faf8bd7a129652bf3d87da4b8ea4ce84468813ed73768d20dd0982c`。两个平台的 OCI revision 均与上述提交相同。此为发布时快照，`latest` 会随后续发布变动。
  - linux/amd64：`sha256:d45c65f30c9e13049855090148837f10085f7d2b46d4a32fb1d7b30d909c51a4`
  - linux/arm64：`sha256:597317c2d6ac0f18258b679d6f4959ea7925f52e8e4837cc38dd5a8da933d87c`
- 镜像发布不代表任何现有实例已更新。请按下方清单独立验收。

## 升级检查

升级前备份数据库、配置、证书和当前镜像摘要。主控迁移 `f678ab90cd12 → a789bc01de23`，不回填存量账号。保留指定模式时不能切回忽略新表的镜像。若必须回退，先暂停受影响账号、核对权益并准备匹配的数据恢复方案。

升级后以独立测试账号检查：原默认订阅不变；只选一条后刷新原订阅并核对新连接；检查未选节点拒绝旧凭证、对照账号仍可用；离线目标恢复后读回同步状态。网站应先确认 `user-line-access-v1`，不能把容器启动当成业务验收。
