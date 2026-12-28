"""Per-account allowlists. The same entries feed subscriptions and Xray scopes."""
import json
from datetime import datetime
from uuid import NAMESPACE_URL, uuid4, uuid5

from sqlalchemy import update
from sqlalchemy.exc import IntegrityError

from app.db.dedicated_access import (AccessError, HostBindings, SUPPORTED_PROTOCOLS,
                                     address_key, authorized_user, has_grant)
from app.db.models import User, UserLineAccess


def line_id(bindings, tag, protocol, host):
    """Host rows are replaced on save. Never key access by row ID, order or display name."""
    node_id = host.get("node_id")
    addresses = sorted(address_key(a) for a in host["address"])
    if (not tag or not addresses or bindings.error(node_id, addresses)
            or any(bindings.destinations.get(a, {node_id}) != {node_id} for a in addresses)):
        return None
    parts = [node_id, bindings.created.get(node_id), tag, protocol, addresses, host.get("port"),
             host.get("path"), host.get("sni"), host.get("host")]
    return str(uuid5(NAMESPACE_URL, "marzban:line:" + json.dumps(parts, separators=(",", ":"))))


def selection(row, created_at):
    # Missing or broken references in selected mode do not restore default access.
    if row is None or row.mode == "default":
        return None
    if row.user_created_at != created_at:
        return frozenset()
    return frozenset(row.line_ids or ()) if row.mode == "selected" else frozenset()


def catalog(db, user):
    from app import xray
    bindings = HostBindings(db)
    inbounds = user.inbounds
    lines = {}
    for tag, inbound in xray.config.inbounds_by_tag.items():
        protocol = inbound["protocol"]
        for host in xray.hosts.get(tag, []):
            key = line_id(bindings, tag, protocol, host)
            if not key or key in lines:
                continue
            node_id = host.get("node_id")
            kind = bindings.modes[node_id] if node_id is not None else "main"
            reason = None
            if node_id in bindings.disabled:
                reason = "disabled"
            elif tag not in inbounds.get(protocol, []) or protocol not in SUPPORTED_PROTOCOLS:
                reason = "unsupported"
            elif kind == "restricted" and not has_grant(db, node_id, user):
                reason = "grant"
            lines[key] = dict(line_id=key, kind=kind, node_id=node_id,
                              label=host["remark"], inbound_tag=tag, reason=reason)
    return lines


def scopes(db, node_id, user_id=None):
    """Per-target Xray authorization is per inbound, not per DNS alias."""
    from app import xray
    rows = db.query(UserLineAccess, User.created_at).join(User, User.id == UserLineAccess.user_id).filter(
        UserLineAccess.mode != "default")
    if user_id is not None:
        rows = rows.filter(UserLineAccess.user_id == user_id)
    selected = {row.user_id: selection(row, created) for row, created in rows}
    if not selected:
        return {}
    bindings = HostBindings(db)
    tags = {}
    for tag, inbound in xray.config.inbounds_by_tag.items():
        if inbound["protocol"] not in SUPPORTED_PROTOCOLS:
            continue
        for host in xray.hosts.get(tag, []):
            if host.get("node_id") == node_id and node_id not in bindings.disabled:
                key = line_id(bindings, tag, inbound["protocol"], host)
                if key:
                    tags[key] = tag
    return {uid: frozenset(tags[key] for key in ids if key in tags) for uid, ids in selected.items()}


def revision(user, row):
    if row is not None and row.user_created_at == user.created_at:
        return row.revision
    return str(uuid5(NAMESPACE_URL, f"marzban:account:{user.id}:{user.username}:{user.created_at}"))


def read(db, actor, username):
    from app.xray.line_access import sync_state
    user = authorized_user(db, actor, username)
    row = db.get(UserLineAccess, user.id)
    lines = catalog(db, user)
    selected = selection(row, user.created_at)
    available = {key for key, line in lines.items() if not line["reason"]}
    return {"capability": "user-line-access-v1", "username": user.username,
            "mode": "default" if selected is None else "selected",
            "line_ids": sorted(selected or ()), "revision": revision(user, row),
            "unavailable_count": len((selected or set()) - available),
            "lines": list(lines.values()), **sync_state(db, user.id)}


def save(db, actor, username, request):
    user = authorized_user(db, actor, username)
    row = db.get(UserLineAccess, user.id)
    if revision(user, row) != request.expected_revision:
        raise AccessError("LINE_ACCESS_CHANGED")
    chosen = sorted(request.line_ids)
    if chosen:
        lines = catalog(db, user)
        if any(key not in lines or lines[key]["reason"] for key in chosen):
            raise AccessError("LINE_UNAVAILABLE")
    if selection(row, user.created_at) == (frozenset(chosen) if chosen else None):
        return
    values = dict(mode=request.mode, line_ids=chosen, user_created_at=user.created_at,
                  revision=str(uuid4()), updated_by=actor.username, updated_at=datetime.utcnow())
    try:
        if row is None:
            db.add(UserLineAccess(user_id=user.id, **values))
        else:
            changed = db.execute(update(UserLineAccess).where(
                UserLineAccess.user_id == user.id,
                UserLineAccess.revision == row.revision).values(**values))
            if changed.rowcount != 1:
                raise AccessError("LINE_ACCESS_CHANGED")
        db.commit()
    except IntegrityError:
        db.rollback()
        raise AccessError("LINE_ACCESS_CHANGED") from None
