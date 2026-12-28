# 网站 API 目录

[文档中心](README.md) · [SSH 命令菜单](COMMANDS.md) · [节点管理、出口与中转接口](../MR_SHAW_API_AND_RELEASE.md) · [Python 接入示例](../examples/dedicated_access_client.py)

网站后端只需对接主控 HTTPS 地址，例如 `https://panel.example.com`，不要加 `/dashboard/`，也不要直接连接 Node 控制端口。以下路径已含 `/api`。部署实例启用 `DOCS` 时，可在 `/docs` 或 `/redoc` 查看实际版本的请求模型。仓库已有代码不代表服务器已升级。

## 登录和权限

1. 后端调用 `POST /api/admin/token`，使用 `application/x-www-form-urlencoded` 表单提交 `username`、`password`，读取 `access_token`。
2. 后续请求携带 `Authorization: Bearer <access_token>`。先用 `GET /api/admin` 核对当前身份与 `is_sudo`。仅在明确要求的接口使用超管权限。
3. 网站端验证登录、订单归属与实际权益，按绑定关系确定用户名，对路径参数分别进行 URL 编码。密码、令牌、完整订阅和协议凭证都不写入公开日志，不把管理员响应原样返回浏览器。

## 按业务选接口

| 要做什么 | 方法与路径 | 权限与说明 |
| --- | --- | --- |
| 创建账号 | `POST /api/user` | 管理员；只允许指定线路的新账号可先建为禁用，配置完成再启用 |
| 查询或更新账号 | `GET /api/user/{username}`、`PUT /api/user/{username}` | 归属管理员或超管；[到期时间与重置规则](EXTERNAL_SUBSCRIPTION_CONTROL.md) |
| 看本期用量或历史统计 | `GET /api/user/{username}/entitlement`、`GET /api/user/{username}/usage` | [账号用量与到期](WEBSITE_ENTITLEMENT_API.md)；本期与累计不可混用 |
| 查可分配专线 | `GET /api/dedicated-nodes`、`GET /api/user/{username}/dedicated-nodes` | [可分配目录与账号授权](DEDICATED_NODE_ACCESS.md)，普通管理员需同时满足归属和委派条件 |
| 开通、查询、撤销一条专线 | `PUT /api/user/{username}/dedicated-nodes/{node_id}`、同路径 GET / DELETE | 写入前保存操作 UUID，核对 `granted`、`effective` 和同步状态 |
| 核对专线操作回执 | `GET /api/dedicated-node-operations/{operation_id}` | [专线操作合同](contracts/dedicated-node-access-v1.json) |
| 只给一条或多条线路、恢复默认 | `GET /api/user/{username}/line-access`、`PUT /api/user/{username}/line-access` | 仅超管；[目录、版本校验及读回](USER_LINE_ACCESS.md) · [接口合同](contracts/user-line-access-v1.json) |
| 延长到期、增额、显式重置 | `POST /api/user/{username}/entitlement/preview` → `POST /api/user/{username}/entitlement/operations` | [先预览再提交](WEBSITE_ENTITLEMENT_API.md)；只延期不清零 |
| 接管当前期、补偿、开启下期 | 同上，使用对应周期指令 | 仅超管；先查 [周期能力与当前期](WEBSITE_SUBSCRIPTION_PERIODS.md) |
| 查询时间与流量操作回执 | `GET /api/user/{username}/entitlement/operations/{operation_id}` | 使用原操作 UUID，超时不要换号重试 |
| 处理误重置 | [用量恢复 v1](USAGE_CONTINUITY.md) · [首次付费期 v2](USAGE_CONTINUITY_V2.md) | 仅超管按证据处理，不是充值或日常续期接口 |

## 购买一条线路的例子

**只卖一条公共线路**：查询 `line-access` → 找到可选线路 → 使用当前 `revision` 和该条 `line_id` 写入指定模式 → GET 核对 → 客户更新原订阅。不要把节点编号当作线路 ID。

**只卖一条专线**：先检查并开通独立专线授权，再设置线路范围。只开通专线不会隐藏公共线路；只修改范围不会授予专线。多笔订单先合并有效权益，不能简单用最后一笔覆盖。参见[完整调用顺序、请求和返回示例](USER_LINE_ACCESS.md#网站销售一条专线时的操作顺序)。

## 同步与异常

- 线路范围返回 200 后仍要核对选择、失效数量和同步状态。202 代表已保存但未确认；用 GET 读回，不能把它当成已交付。409 先核对最新状态、绑定或版本，再决定是否变更。
- 401 / 403 核对身份和权限，404 核对账号、路径与部署版本，422 核对字段及格式。超时、断线或 5xx 不表示一定没有写入。
- 专线与流量操作使用各自的操作编号回查；线路范围使用 `expected_revision`，没有操作编号。清空商品不等于恢复默认：默认模式会重新开放符合条件的公共线路。
