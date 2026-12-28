# 文档中心 / Documentation

| 我想做什么 | 从这里开始 |
| --- | --- |
| 查命令、看日志、备份或更新 | [SSH 命令菜单：主控、Node、管理员 CLI](COMMANDS.md) |
| 配置网站调用面板 | [API 目录：认证、账号、专线、流量和订阅周期](API.md) |
| 只给某个账号一条线路 | [账号线路权限](USER_LINE_ACCESS.md) · [专线授权与主机绑定](DEDICATED_NODE_ACCESS.md) |
| 安装或调整配置 | [安装指南](../README-zh-cn.md#安装指南) · [环境变量](CONFIGURATION.md) · [旧仓库迁移](GITHUB_NAMESPACE_MIGRATION.md) |
| 查看版本和升级要求 | [更新摘要](../CHANGELOG.md) · [发布与验证记录](releases/README.md) |

## 账号、订阅与计费

- [扩展功能概览](../FORK_FEATURES.md) · [账号线路权限](USER_LINE_ACCESS.md) · [专线授权与主机绑定](DEDICATED_NODE_ACCESS.md)
- [用户时间与流量](NATIVE_USER_ENTITLEMENT.md) · [网站延期和增额](WEBSITE_ENTITLEMENT_API.md) · [按订阅管理周期](WEBSITE_SUBSCRIPTION_PERIODS.md)
- [外部控制到期与重置](EXTERNAL_SUBSCRIPTION_CONTROL.md) · [用量连续性](USAGE_CONTINUITY.md) · [首次付款期恢复](USAGE_CONTINUITY_V2.md)

## 节点、出口与中转

- [节点 HTTP/SOCKS5 出口、DNS 和 UDP 模式](NODE_EGRESS_UDP.md)
- [出口连接检测、失败原因与安全应用](EGRESS_PROBE.md)
- [Marzban 或 Node 中转到目标 Node](NODE_RELAY_SOURCES.md)
- [中转设置步骤](NODE_RELAY.md)、[订阅显示规则](NODE_RELAY_SUBSCRIPTION.md)、[链路检测与测速](NODE_RELAY_TESTING.md)
- [主面板本机使用系数](MAIN_USAGE_COEFFICIENT.md)
- [主面板本机独立出口与连接检测](MAIN_EGRESS.md)
- [设备登记、在线用户与策略边界](NODE_ACTIVITY_AND_POLICY.md)
- [节点控制连接超时与恢复](NODE_CONTROL_RESILIENCE.md)

## 面板显示

- [浏览器翻译兼容](BROWSER_TRANSLATION.md)
- [多语言与手机页面](DASHBOARD_I18N_MOBILE.md)

## 开发与维护

- [网站 API 目录](API.md) · [主控与 Node 接口索引](../MR_SHAW_API_AND_RELEASE.md) · [机读合同](contracts/) · [接入示例](../examples/)
- [升级与回退检查](USAGE_CONTINUITY_DEPLOYMENT.md) · [跨仓库流程](REPOSITORY_UPDATE_FLOW.md) · [发布清单](../RELEASE_CHECKLIST.md)
- [旧版首页存档](README_RELEASE_HISTORY.md) · [按功能查历史证据](releases/README.md) · [主控本机出口发布记录](MAIN_EGRESS_RELEASE.md)

## 原项目资料

- [Marzban 上游文档](https://gozargah.github.io/marzban)
- [原作者仓库与贡献者](https://github.com/Gozargah/Marzban)
- [许可证](../LICENSE)
