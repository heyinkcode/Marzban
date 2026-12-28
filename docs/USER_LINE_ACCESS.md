# 账号线路权限与网站对接

[文档中心](README.md) · [网站 API 目录](API.md) · [版本与验证记录](releases/user-line-access-20261228.md)

一个账号只用一条线路时，不需要把公共服务器改成专线。超级管理员可以单独设置该账号的线路范围。其他用户、套餐、到期时间、已用流量、设备数和订阅链接不变。

## 面板操作

在用户列表点盾牌（手机先展开用户行），或在编辑用户弹窗点「线路权限」。

- **默认模式**：按原入站权限提供公共线路和单独开通的专线。老账号升级后保持此模式。新建账号默认也是此模式。
- **仅允许指定线路**：勾选一条或多条，保存后只允许这些线路。新服务器不会自动加入。选本机请看「公共线路」中的「本机」标识。节点新增、删除、改名与原来的主机设置仍是不同操作。
- 专线置灰时先点「管理专线授权」开通，确认节点已同步，再返回选择。只选择线路不会开通专线；取消选择也不会撤销已有授权。普通管理员保留原来的委派入口，不能改账号的完整范围。
- 保存后刷新状态，确认已同步，再让用户更新**原订阅**。恢复默认会重新开放符合条件的公共线路和已有专线。未选线路不能保存为指定模式。
- 已选线路被删除、禁用或撤销授权时，不回退到公共线路。核查失效项后重新选择并保存。若只剩失效项，可能没有任何可用线路。

| 例子 | 范围 | 账号能获取的线路 |
| --- | --- | --- |
| A 已授权专线 1 | 指定：专线 1 | 仅专线 1 |
| B 无专线 | 指定：本机 | 仅本机 |
| C 已授权专线 1、2 | 指定：公共 1、专线 2 | 公共 1、专线 2 |
| D 无专线 | 默认 | 符合入站条件的公共线路 |

## 网站后台 API

[机器可读接口合同](contracts/user-line-access-v1.json) · [专线授权](DEDICATED_NODE_ACCESS.md) · [Python 示例](../examples/dedicated_access_client.py)

整个对接只使用一个资源：`/api/user/{username}/line-access`。用户名按 URL 路径段编码。可在面板开启 OpenAPI 后查看 `LineAccessRequest`、`LineAccessResult` 和 `SubscriptionLine`。检测能力标记 `user-line-access-v1`，不要根据镜像标签猜接口是否可用。

| HTTP | 用途 | 结果 |
| --- | --- | --- |
| GET | 按账号查线路目录、当前选择、版本和确认状态 | 200，读取成功；仍需检查 `sync_state` |
| PUT | 完整替换选择或显式恢复默认 | 200 已同步；202 已保存但未完全确认，继续 GET |

**鉴权**：网站服务端通过 `POST /api/admin/token` 提交表单 `username`、`password`，把响应中的 `access_token` 作为 `Authorization: Bearer <token>`。本资源要求超级管理员；原专线委派令牌没有全局改线权限。固定 HTTPS 面板地址，令牌只放可信后端，不写入订单、前端、URL、公开日志或缓存。不要把面板响应原样转发给客户。

1. 网站用自己的账号关系确定目标用户名，以 GET 结果中 `reason=null` 的线路关联商品。展示名、价格、可售范围、付款与退款由网站决定。不要信任浏览器提交的面板用户名、线路 ID 或付款结果。
2. 如需专线，先在网站后台核实权益，按[专线授权合同](DEDICATED_NODE_ACCESS.md)处理独立授权，再读本接口。先选范围或只写线路不会替代专线授权。
3. 一个账号多笔有效订单要先合并允许的线路，再提交**完整**集合。保存前对照当前版本，避免覆盖管理员手工调整。该接口不负责收款、购买凭证或设备登录。
4. 只在读回的范围与订单一致、无失效项且同步完成时确认配置生效。用户是否可用还取决于账号状态、流量、有效期与客户端连通性。不要把空订单列表自动映射成恢复默认。

### 网站销售一条专线时的操作顺序

以已有账号从公共线路切换到专线为例。需要严格避免过渡期开放时，先按网站的账号管理流程暂停该账号；新账号可先创建为禁用。下面两个写操作不是一个事务。

1. `GET /api/user/{username}/line-access` 找到目标线路，记录它的 `line_id` 和 `node_id`。本机或公共线路不需要第 2 步。
2. 如果 `reason="grant"`，先持久化该笔操作的 UUID，再 `PUT /api/user/{username}/dedicated-nodes/{node_id}`，请求体见[专线授权示例](DEDICATED_NODE_ACCESS.md)。同路径 GET 确认 `granted=true` 和节点同步。账号被禁用或原线路范围排除该节点时，这一步的 `effective` 可以仍为 `false`，不要循环开通。
3. 重新 GET 线路范围，确认目标仍在且 `reason=null`，用最新 `revision` 提交下方 PUT。读回 `mode="selected"`、`line_ids` 恰好等于所购集合、`unavailable_count=0`、`sync_state="synced"` 后，才可按原业务条件启用账号。专线再查 `effective=true`。若中途失败，保留操作编号并人工核对，切勿自动恢复默认或误撤销原有授权。
4. 退款或换线时重算所有有效权益。不再允许的专线若仍留有授权，将来恢复默认时会再开放；应按订单归属单独撤权。若不再有任何可用线路，按业务策略暂停账号，不能用空数组充当“禁止所有线路”。

### 调用示例

环境变量 `PANEL_URL` 为面板来源地址，例如 `https://panel.example.com`（不是 `/dashboard/`），`PANEL_TOKEN` 由网站后端的密钥配置注入。下例使用虚构账号，先只读：

```sh
curl -fsS -H "Authorization: Bearer $PANEL_TOKEN" \
  "$PANEL_URL/api/user/example_user/line-access"
```

示例响应（目录仅列一项）：

```json
{
  "capability": "user-line-access-v1",
  "username": "example_user",
  "revision": "11111111-1111-4111-8111-111111111111",
  "mode": "default",
  "line_ids": [],
  "lines": [
    {
      "line_id": "22222222-2222-5222-8222-222222222222",
      "kind": "public",
      "node_id": 2,
      "label": "Public 02",
      "inbound_tag": "VLESS TCP",
      "reason": null
    }
  ],
  "unavailable_count": 0,
  "sync_state": "synced",
  "pending_targets": [],
  "failed_targets": []
}
```

只允许这一条线路（将两个示例 UUID 分别换成刚才读出的 `revision` 和 `line_id`，不要把 Node 编号当线路 ID）：

```sh
curl -sS --fail-with-body -X PUT "$PANEL_URL/api/user/example_user/line-access" \
  -H "Authorization: Bearer $PANEL_TOKEN" -H "Content-Type: application/json" \
  --data '{"mode":"selected","line_ids":["22222222-2222-5222-8222-222222222222"],"expected_revision":"11111111-1111-4111-8111-111111111111"}'
```

- `line_ids` 是显式选择，不是每个账号最终可用线路的总数。指定模式传 1–512 个不同的 UUID，默认模式必须传空数组。恢复默认使用同一 PUT，传 `{"mode":"default","line_ids":[],"expected_revision":"<最新 revision>"}`。**恢复默认不是停用账号**。
- `kind` 为 `main`（本机，`node_id=null`）、`public`、`restricted`。目录只提供识别和展示字段，不返回主机地址字段、端口、订阅链接或用户凭证；备注和入站名称仍是管理员填写的内容，不要放秘密。
- `reason` 为 `grant`（先授权）、`disabled`（节点已禁用）、`unsupported`（入站未分配或协议不支持）时不可选。未匹配或已停用的主机不会列出。`unavailable_count` 为原选择中当前不可用的项数，不会自动替换成另一条。
- `synced` 表示配置应用已确认，**不代表网络测速通过**。`pending` 表示未确认；`error` 表示有失败。对应数组中 `"main"` 是本机，数字是 Node ID。同步范围为本机及未停用节点，目标离线时旧配置可能仍有效。恢复在线后自动复核；先 GET，勿循环写入。

### Python 后端

仓库根目录可直接导入[标准库客户端](../examples/dedicated_access_client.py)。示例使用可信订单系统已合并的线路数组，不从浏览器接收待开通的用户和线路。

```python
import os
from examples.dedicated_access_client import DedicatedAccessClient

panel = DedicatedAccessClient(os.environ["PANEL_URL"], os.environ["PANEL_TOKEN"])

def apply_lines(username, purchased_ids):
    before = panel.line_access(username)
    available = {item["line_id"] for item in before["lines"] if item["reason"] is None}
    if not purchased_ids or not set(purchased_ids) <= available:
        raise ValueError("Check product mapping, subscription and dedicated grants")
    saved = panel.set_lines(username, before["revision"], sorted(set(purchased_ids)))
    return (saved["http_status"] == 200 and saved["sync_state"] == "synced"
            and saved["mode"] == "selected" and not saved["unavailable_count"]
            and set(saved["line_ids"]) == set(purchased_ids))

# 明确需要恢复默认时，另读当前状态，确认后再调用：
# panel.restore_default_lines(username, current["revision"])
```

### 错误与恢复

| 情况 | 网站处理 |
| --- | --- |
| 401 / 403 | 检查令牌和超管权限；不要向客户返回原始错误 |
| 404 | 核对账号及部署版本，不得默认放行 |
| 409 `LINE_ACCESS_CHANGED` | 账号或版本已变。重读、核实订单与人工变更，不要用新版本覆盖旧意图 |
| 409 `LINE_UNAVAILABLE` | 无效、失效、无权或绑定异常的线路。整份选择不写入 |
| 422 | 检查模式、重复 ID、UUID 格式、空选择、额外字段 |
| 202、超时、断线或 5xx | 结果可能已保存。GET 比对模式、ID 集合、同步状态、失效数量，未确认前不补发订单或重复开通 |

## 开发与部署边界

- 新表 `user_line_access`，迁移 `f678ab90cd12 → a789bc01de23`。升级前备份；不批量改旧账号。保留指定模式时拒绝降级；不能直接回滚到忽略新表的旧镜像。只更新主控，Node、脚本、Xray 版本和线协议不变。沿用单活主控 worker 约束。
- `app/db/line_access.py` 维护目录和版本校验。以节点及其创建时间、入站、协议和原主机连接参数生成不透明 ID；不要自行推导。改备注、排序或重建相同 Host 行不影响 ID；改地址、端口覆盖、绑定、入站等后需重新核对。完全相同的连接只列一次。注意绑定所有子节点的主机和别名；未绑定且未命中已登记节点地址的普通主机按本机处理，不猜 DNS。
- `app/subscription/share.py` 在中转改写前过滤，所有内置订阅格式复用。指定模式支持 VLESS、VMess、Trojan，不支持的协议不自动放行。默认模式保留原规则。范围和专线授权取交集，不改变原入站分配。
- `app/xray/line_access.py` 负责主控、公共与专线 Node 的完整启动配置、按账号调整及定期复核。增量更新同时检查共享账号和设备凭证。限定的是**目标核心和入站**，不是同一入站的不同域名。一个核心同一入站的多个地址可分别控制订阅展示，但共享鉴权，不能按域名阻止手工换地址；需要独立鉴权时请拆分入站或节点。
- 客户端须刷新原订阅，旧配置不会从设备上自动删除。验收要分别检查订阅内容和旧凭证的新连接；不承诺中断已有会话或管控管理员手工配置的独立凭证。新建账号若不能有默认开放窗口，请先创建为禁用，设置并核对权限后再启用。
