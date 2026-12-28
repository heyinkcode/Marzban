"""Reconcile one user's line changes without restarting unrelated accounts."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy

from app import xray, logger
from app.db import GetDB
from app.db.models import Node, User
from app.db.line_access import scopes
from app.db.dedicated_access import SUPPORTED_PROTOCOLS, has_grant, is_usable
from app.models.proxy import ProxyTypes, XTLSFlows


def account_id(email):
    prefix, dot, _ = str(email).partition(".")
    return int(prefix) if dot and prefix.isascii() and prefix.isdigit() else None


def scope_config(base, node_id):
    """Always start from the common, unscoped config. Never mutate another core's snapshot."""
    if not base.get("inbounds"):
        return base
    with GetDB() as db:
        masks = scopes(db, node_id)
    if not masks:
        return base
    result = deepcopy(base)
    for item in result.get("inbounds", []):
        settings = item.get("settings", {})
        if "clients" not in settings:
            continue
        def allowed(client):
            uid = account_id(client.get("email"))
            return uid not in masks or item.get("tag") in masks[uid]
        settings["clients"] = [client for client in settings["clients"] if allowed(client)]
    # Python-only metadata, not an Xray config setting or a Node wire change.
    result.line_scopes = masks
    return result


def acknowledge(core, config):
    core.line_scopes = dict(getattr(config, "line_scopes", {}))
    core.line_errors = set()


def targets(db):
    yield None, xray.core
    for row in db.query(Node.id).filter(Node.status != "disabled"):
        yield row.id, xray.nodes.get(row.id)


def ready(core, node_id):
    return core is not None and (node_id is None or core.connected) and core.started


def sync_state(db, user_id):
    pending, errors = [], []
    for node_id, core in targets(db):
        target = node_id if node_id is not None else "main"
        expected = scopes(db, node_id, user_id).get(user_id)
        if user_id in getattr(core, "line_errors", set()):
            errors.append(target)
            continue
        if getattr(core, "line_scopes", {}).get(user_id) != expected:
            pending.append(target)
            continue
        try:
            if not ready(core, node_id):
                pending.append(target)
                continue
            if node_id is not None:
                node = db.get(Node, node_id)
                if (node.access_mode == "restricted" and
                        getattr(core, "access_applied_revision", None) != node.access_revision):
                    pending.append(target)
        except Exception:
            pending.append(target)
    return {"sync_state": "error" if errors else "pending" if pending else "synced",
            "pending_targets": pending, "failed_targets": errors}


def _replace_accounts(api, db, user, node, tags):
    """Remove denied credentials before restoring any allowed inbound."""
    restricted = node is not None and node.access_mode == "restricted"
    can_use = is_usable(user) and (not restricted or has_grant(db, node.id, user))
    email = f"{user.id}.{user.username}"
    devices = {f"{email}.device-{d.hwid_hash[:16]}": d for d in user.devices}
    inbounds = user.inbounds
    proxies = {p.type: p.settings for p in user.proxies}
    additions = []
    for tag, inbound in xray.config.inbounds_by_tag.items():
        protocol = ProxyTypes(inbound["protocol"])
        if restricted and protocol not in SUPPORTED_PROTOCOLS:
            continue
        for label in [email, *devices]:
            try:
                if not api.remove_inbound_user(tag=tag, email=label, timeout=5):
                    raise RuntimeError("Removal not acknowledged")
            except xray.exc.EmailNotFoundError:
                pass
        if (not can_use or (tags is not None and tag not in tags)
                or tag not in inbounds.get(protocol, ())):
            continue
        credentials = {email: proxies[protocol]}
        if user.device_limit_action == "reject_new":
            for label, device in devices.items():
                fields = (device.credentials or {}).get(protocol.value)
                if not device.revoked_at and fields:
                    credentials[label] = {**proxies[protocol], **fields}
        for label, settings in credentials.items():
            account = protocol.account_model(email=label, **settings)
            if getattr(account, "flow", None) and (
                    inbound.get("network", "tcp") not in ("tcp", "raw", "kcp")
                    or inbound.get("tls") not in ("tls", "reality")
                    or inbound.get("header_type") == "http"):
                account.flow = XTLSFlows.NONE
            additions.append((tag, account))
    for tag, account in additions:
        if not api.add_inbound_user(tag=tag, user=account, timeout=5):
            raise RuntimeError("Addition not acknowledged")


def _reconcile_target(node_id, user_id=None):
    lock = xray.core.lifecycle_lock if node_id is None else xray.operations.node_lifecycle_lock(node_id)
    if not lock.acquire(blocking=False):
        return
    try:
        core = xray.core if node_id is None else xray.nodes.get(node_id)
        if core is None:
            return
        with GetDB() as db:
            masks = scopes(db, node_id, user_id)
            if not hasattr(core, "line_scopes"):
                acknowledge(core, None)
            candidates = ({user_id} if user_id is not None
                          else masks.keys() | core.line_scopes.keys() | core.line_errors)
            changed = [uid for uid in candidates if uid in core.line_errors
                       or masks.get(uid) != core.line_scopes.get(uid)]
            if not changed or not ready(core, node_id):
                return
            node = db.get(Node, node_id) if node_id is not None else None
            if node_id is not None and (not node or node.status == "disabled"):
                return
            api = xray.api if node_id is None else core.api
            for uid in changed:
                user = db.get(User, uid)
                if user is not None:
                    core.line_errors.add(uid)  # a partial failure must be recovered even on a policy reversal
                    try:
                        _replace_accounts(api, db, user, node, masks.get(uid))
                    except Exception:
                        logger.warning("Line scope unconfirmed for user %s on target %s", uid, node_id)
                        continue
                if uid in masks:
                    core.line_scopes[uid] = masks[uid]
                else:
                    core.line_scopes.pop(uid, None)
                core.line_errors.discard(uid)
    except Exception:
        logger.warning("Could not reconcile line scopes on target %s", node_id)
    finally:
        lock.release()


def reconcile(user_id=None):
    """Run on write and periodically; never hold more than one lifecycle lock."""
    with GetDB() as db:
        ids = [key for key, core in targets(db) if core is not None]
    with ThreadPoolExecutor(max_workers=6) as pool:
        list(pool.map(lambda target: _reconcile_target(target, user_id), ids))
