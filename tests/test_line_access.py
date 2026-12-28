"""SQLite + actual admin HTTP + controlled Xray transports, no production services."""
import json
from copy import deepcopy
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch
from uuid import uuid4

import test_dedicated_access as fixtures
from examples.dedicated_access_client import DedicatedAccessClient, PanelAPIError
from app import xray
from app.db.models import Node, UserDevice, UserLineAccess
from app.models.user import UserResponse
from app.subscription.share import generate_subscription
from app.xray import line_access, node_access
from test_node_relay import original_host

TAG = fixtures.TAG
PATH = "/api/user/alice/line-access"


class LineAccessTests(TestCase):
    def setUp(self):
        self.f = fixtures.DedicatedAccessTests()
        self.addCleanup(self.f.doCleanups)
        self.f.setUp()
        self.f.hosts[TAG].append(original_host("Main", "home.example.invalid"))
        self.api = Mock()
        for context in (patch.object(xray, "api", self.api),
                        patch.object(xray.core, "process", SimpleNamespace(poll=lambda: None)),
                        patch.object(xray.core, "line_scopes", {}, create=True),
                        patch.object(xray.core, "line_errors", set(), create=True)):
            context.start()
            self.addCleanup(context.stop)
        node_access.acknowledge(self.f.remote, "restricted", 1)
        self.initial = self.get()
        self.ids = {row["kind"]: row["line_id"] for row in self.initial["lines"]}

    def get(self):
        status, result, headers = self.f.http("GET", PATH, actor="root_admin")
        self.assertEqual((status, headers["Cache-Control"]), (200, "no-store"), result)
        return result

    def put(self, ids, code=200, revision=None, actor="root_admin", mode="selected"):
        body = dict(expected_revision=revision or self.initial["revision"], mode=mode, line_ids=ids)
        status, result, _ = self.f.http("PUT", PATH, body, actor=actor)
        self.assertEqual(status, code, result)
        return result

    def links(self, kind="v2ray"):
        return generate_subscription(UserResponse.model_validate(self.f.refresh()), kind, False, False)

    def test_scope_is_not_a_grant_and_writes_are_sudo_and_conditional(self):
        self.assertEqual(self.initial["mode"], "default")
        self.assertNotIn(self.f.public.address, str(self.initial))
        self.assertEqual(self.f.http("GET", PATH)[0], 403)
        self.put([self.ids["public"]], 403, actor="site_admin")
        self.put([self.ids["restricted"]], 409)
        self.put([str(uuid4())], 409)
        self.put([], 422)
        self.put([self.ids["public"]] * 2, 422)
        self.put([self.ids["public"]], 422, mode="default")
        self.assertIsNone(self.f.db.get(UserLineAccess, self.f.user.id))
        result = self.put([self.ids["public"]])
        self.put([self.ids["main"]], 409)
        self.assertEqual(self.get()["revision"], result["revision"])
        self.assertIn(self.f.public.address, self.links())
        self.assertNotIn("home.example.invalid", self.links())

    def test_website_contract_matches_openapi(self):
        schema = self.f.server.config.app.openapi()
        contract = json.loads((fixtures.ROOT / "docs/contracts/user-line-access-v1.json").read_text(encoding="utf-8"))
        for method, route in contract["endpoints"]:
            self.assertIn(method.lower(), schema["paths"][route])
            if method == "PUT":
                self.assertLessEqual(set(contract["write_status"]), set(schema["paths"][route]["put"]["responses"]))
        models = schema["components"]["schemas"]
        self.assertCountEqual(contract["result"], models["LineAccessResult"]["properties"])
        self.assertCountEqual(contract["line"], models["SubscriptionLine"]["properties"])
        self.assertCountEqual(contract["request"]["required"], models["LineAccessRequest"]["required"])

    def test_revocation_and_disabled_nodes_do_not_reopen_public_lines(self):
        self.f.access()
        first = self.put([self.ids["restricted"]])
        self.assertFalse(self.f.access("DELETE")[1]["granted"])
        self.assertEqual(self.links(), "")
        self.assertEqual(self.get()["unavailable_count"], 1)
        self.put([self.ids["public"]], revision=first["revision"])
        self.f.public.status = "disabled"
        self.f.db.commit()
        self.assertEqual(self.links(), "")
        self.assertEqual(self.get()["unavailable_count"], 1)
        self.assertFalse(line_access.scopes(self.f.db, self.f.public.id)[self.f.user.id])

    def test_server_side_website_example_with_real_http_and_bearer(self):
        token = fixtures.jwt.create_admin_token("root_admin", True)
        client = DedicatedAccessClient(self.f.base, token, allow_loopback_http=True)
        first = client.line_access("alice")
        self.assertEqual(first["capability"], "user-line-access-v1")
        choices = [line["line_id"] for line in first["lines"] if line["reason"] is None]
        self.assertEqual(len(choices), 2)
        with self.assertRaises(ValueError):
            client.set_lines("alice", first["revision"], [])
        saved = client.set_lines("alice", first["revision"], choices[:1])
        self.assertEqual((saved["http_status"], saved["mode"]), (200, "selected"))
        with self.assertRaises(PanelAPIError) as conflict:
            client.restore_default_lines("alice", first["revision"])
        self.assertEqual(conflict.exception.status, 409)
        current = client.line_access("alice")
        self.assertEqual(current["line_ids"], choices[:1])
        self.assertEqual(client.restore_default_lines("alice", current["revision"])["mode"], "default")

    def test_dedicated_only_then_multiple_and_restore_preserves_accounts(self):
        self.f.access()
        first = self.put([self.ids["restricted"]])
        self.assertEqual(first["sync_state"], "synced")
        for kind in ("v2ray", "v2ray-json", "clash-meta", "sing-box"):
            links = self.links(kind)
            self.assertIn(self.f.private.address, links, kind)
            self.assertNotIn("home.example.invalid", links, kind)
            self.assertNotIn(self.f.public.address, links, kind)
        other = UserResponse.model_validate(self.f.other_user)
        self.assertIn(self.f.public.address, str(other.links))
        self.assertNotIn(self.f.private.address, str(other.links))
        extra = Node(name="Later", address="later.example.invalid", port=62050, api_port=62051,
                     status="disabled")
        self.f.db.add(extra)
        self.f.db.commit()
        self.f.hosts[TAG].append(original_host("Later", extra.address, node_id=extra.id))
        self.assertNotIn(extra.address, self.links())
        second = self.put([self.ids["main"], self.ids["public"]], revision=first["revision"])
        self.assertNotIn(self.f.private.address, self.links())
        self.assertIn("home.example.invalid", self.links())
        self.assertIn(self.f.public.address, self.links())
        state = self.f.access("GET")[1]
        self.assertTrue(state["granted"])
        self.assertFalse(state["effective"])
        self.put([], revision=second["revision"], mode="default")
        self.assertIn(self.f.private.address, self.links())
        self.assertIn(self.f.public.address, self.links())
        self.assertEqual((self.f.user.data_limit, self.f.user.used_traffic), (100000, 123))

    def test_snapshot_and_queued_updates_filter_shared_and_device_credentials(self):
        f = self.f
        f.db.add(UserDevice(user_id=f.user.id, hwid_hash="a" * 64,
                            credentials={"vless": {"id": str(uuid4())}}))
        f.db.commit()
        self.put([self.ids["main"]])
        base = f.config.include_db_users()
        public = node_access.prepare_config(base, f.public.id, f.public)[0]
        local = line_access.scope_config(base, None)
        def clients(config):
            return [x["email"] for x in config.get_inbound(TAG)["settings"]["clients"]]
        self.assertEqual(clients(public), [f"{f.other_user.id}.bob"])
        self.assertEqual(len(clients(local)), 3)
        self.assertEqual(clients(local), clients(base))
        guard = node_access.guard_api(f.public.id, f.public_remote)
        f.public_remote.api.reset_mock()
        for suffix in ["", ".device-" + "a" * 16]:
            guard.add_inbound_user(TAG, SimpleNamespace(email=f"{f.user.id}.alice{suffix}"))
        f.public_remote.api.add_inbound_user.assert_not_called()
        self.assertEqual(f.public_remote.api.remove_inbound_user.call_count, 2)
        self.assertIn("home.example.invalid", self.links())
        self.assertNotIn(f.public.address, self.links())

    def test_unconfirmed_delivery_and_offline_retry(self):
        self.f.public_remote.connected = False
        self.api.remove_inbound_user.side_effect = TimeoutError()
        result = self.put([self.ids["public"]], 202)
        self.assertIn("main", result["failed_targets"])
        self.assertIn(self.f.public.id, result["pending_targets"])
        self.f.public_remote.connected = True
        self.api.remove_inbound_user.side_effect = None
        line_access.reconcile()
        self.assertEqual(self.get()["sync_state"], "synced")

    def test_two_writers_on_the_same_revision_never_replace_each_other(self):
        revision = self.initial["revision"]
        for round_no in range(4):
            gate = Barrier(2)
            def write(ids):
                gate.wait(timeout=5)
                return self.f.http("PUT", PATH, dict(mode="selected", line_ids=ids,
                                   expected_revision=revision), actor="root_admin")[:2]
            # Test both insertion and replacement. Neither candidate is the current scope.
            a, b = self.ids["public"], self.ids["main"]
            candidates = [ids for ids in ([a], [b], sorted([a, b])) if ids != self.get()["line_ids"]]
            with ThreadPoolExecutor(max_workers=2) as pool:
                results = list(pool.map(write, candidates[:2]))
            self.assertCountEqual([code for code, _ in results], [200, 409], (round_no, results))
            saved = self.get()
            self.assertEqual(saved["line_ids"], candidates[next(i for i, r in enumerate(results) if r[0] == 200)])
            self.assertNotEqual(saved["revision"], revision)
            revision = saved["revision"]

    def test_two_accounts_different_lines_and_new_live_node(self):
        f = self.f
        self.put([self.ids["public"]])
        bob_path = "/api/user/bob/line-access"
        bob = f.http("GET", bob_path, actor="root_admin")[1]
        body = dict(mode="selected", line_ids=[self.ids["main"]], expected_revision=bob["revision"])
        self.assertEqual(f.http("PUT", bob_path, body, actor="root_admin")[0], 200)
        later = Node(name="New", address="new.example.invalid", port=62050, api_port=62051,
                     status="connected")
        f.db.add(later)
        f.db.commit()
        f.hosts[TAG].append(original_host("Later", later.address, node_id=later.id))
        f.nodes[later.id] = fixtures.FakeNode()
        f.nodes[later.id].access_mode = "public"
        base = f.config.include_db_users()
        fresh = node_access.prepare_config(base, later.id, later)[0]
        self.assertEqual(fresh.get_inbound(TAG)["settings"]["clients"], [])
        self.assertIn(later.id, self.get()["pending_targets"])
        line_access.reconcile()
        self.assertEqual(self.get()["sync_state"], "synced")
        f.nodes[later.id].api.add_inbound_user.assert_not_called()
        self.assertNotIn(later.address, self.links())
        self.assertIn(f.public.address, self.links())
        self.assertNotIn("home.example.invalid", self.links())
        bob_links = str(UserResponse.model_validate(f.other_user).links)
        self.assertIn("home.example.invalid", bob_links)
        self.assertNotIn(f.public.address, bob_links)
        self.assertNotIn(later.address, bob_links)
        self.api.reset_mock()
        main = node_access.GuardedNodeAPI(None, self.api)
        main.add_inbound_user(TAG, SimpleNamespace(email=f"{f.user.id}.alice"))
        self.api.add_inbound_user.assert_not_called()
        main.add_inbound_user(TAG, SimpleNamespace(email=f"{f.other_user.id}.bob"))
        self.api.add_inbound_user.assert_called_once()

    def test_renaming_and_removing_last_line_do_not_reopen_public_access(self):
        self.put([self.ids["main"]])
        self.f.hosts[TAG][-1]["remark"] = "Renamed"
        self.assertIn("Renamed", self.links())
        self.f.hosts[TAG].pop()
        self.assertEqual(self.links(), "")
        self.assertEqual(self.get()["unavailable_count"], 1)
        line_access.reconcile()
        self.assertEqual(xray.core.line_scopes[self.f.user.id], frozenset())

    def test_alias_visibility_and_two_inbounds_on_one_node(self):
        f = self.f
        second = "Second-vless"
        inbound = deepcopy(f.config.get_inbound(TAG))
        inbound.update(tag=second, port=18444)
        f.config["inbounds"].append(inbound)
        settings = dict(f.config.inbounds_by_tag[TAG], tag=second, port=18444)
        f.config.inbounds_by_tag[second] = settings
        f.config.inbounds_by_protocol["vless"].append(settings)
        alias = original_host("Alias", "alias.example.invalid", node_id=f.public.id)
        f.hosts[TAG].extend([alias, dict(alias, remark="Duplicate")])
        f.hosts[second] = [original_host("Other", "second.example.invalid", node_id=f.public.id)]
        public = [row for row in self.get()["lines"] if row["kind"] == "public"]
        self.assertEqual(len(public), 3)
        key = next(row["line_id"] for row in public if row["label"] == "Alias")
        self.put([key])
        f.hosts[TAG].reverse()
        links = self.links()
        self.assertEqual(links.count("alias.example.invalid"), 1)
        self.assertNotIn("second.example.invalid", links)
        self.assertNotIn(f.public.address, links)
        config = node_access.prepare_config(f.config.include_db_users(), f.public.id, f.public)[0]
        for tag in (TAG, second):
            clients = [c["email"] for c in config.get_inbound(tag)["settings"]["clients"]]
            self.assertEqual(f"{f.user.id}.alice" in clients, tag == TAG)
            self.assertIn(f"{f.other_user.id}.bob", clients)
        for row in f.hosts[TAG]:
            if row["address"] == alias["address"]:
                row["port"] = 8441
        self.assertEqual(self.links(), "")
        self.assertEqual(self.get()["unavailable_count"], 1)
