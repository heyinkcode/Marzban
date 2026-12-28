"""Transport discovery and recovery with no production network, DB or core."""
import socket
import ssl
import types
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import MagicMock, Mock, patch

import requests

import test_device_policy_sync as orchestration
import test_node_device_protocol as protocol


node = protocol.node
operations = orchestration.operations


class DiscoveryTests(unittest.TestCase):
    def setUp(self):
        def replace(obj, name):
            mock = patch.object(obj, name)
            self.addCleanup(mock.stop)
            return mock.start()

        self.sock = replace(node.socket, "socket").return_value.__enter__.return_value
        self.sock.recv.return_value = b""
        self.rest = replace(node, "ReSTXRayNode")
        self.rpc = replace(node, "RPyCXRayNode")

    def discover(self):
        return node.XRayNode("node.example", 62050, 62051, "key", "certificate", 2)

    def test_dns_timeout_refusal_or_reset_during_connect_cannot_select_rpc(self):
        for failure in (socket.gaierror(socket.EAI_AGAIN, "temporary DNS failure"),
                        TimeoutError("connect"), ConnectionRefusedError(), ConnectionResetError()):
            with self.subTest(failure=type(failure).__name__):
                self.sock.connect.side_effect = failure
                with self.assertRaises(type(failure)):
                    self.discover()
                self.rpc.assert_not_called()
                self.rest.assert_not_called()
                self.sock.recv.assert_not_called()

    def test_slow_response_is_inconclusive_then_rest_is_detected(self):
        self.sock.recv.side_effect = [TimeoutError("read"), b""]
        with self.assertRaises(TimeoutError):
            self.discover()
        self.assertIs(self.discover(), self.rest.return_value)
        self.rpc.assert_not_called()
        self.assertEqual(self.rest.call_args.kwargs["usage_coefficient"], 2)

    def test_reset_after_probe_is_still_a_legacy_rpc_hint(self):
        self.sock.recv.side_effect = ConnectionResetError()
        self.assertIs(self.discover(), self.rpc.return_value)
        self.rest.assert_not_called()

    def test_local_certificate_error_is_not_a_protocol_signal(self):
        self.rest.side_effect = ssl.SSLError("client certificate error")
        with self.assertRaises(ssl.SSLError):
            self.discover()
        self.rpc.assert_not_called()


class SessionRecoveryTests(unittest.TestCase):
    connect = orchestration.NodeConnectionOrderTests.connect
    health = orchestration.NodeConnectionOrderTests.health
    start = orchestration.NodeConnectionOrderTests.start

    def setUp(self):
        orchestration.NodeConnectionOrderTests.setUp(self)
        self.profile = None
        self.nodes = self.runtime.nodes
        self.nodes[2] = self.other = Mock()
        self.runtime.operations.add_node.side_effect = operations.add_node
        self.stack.enter_context(patch.object(operations, "get_tls", return_value={
            "key": "key", "certificate": "certificate"}))
        self.factory = self.stack.enter_context(patch.object(operations, "XRayNode", return_value=self.node))
        self.crud.get_node_by_id.return_value = types.SimpleNamespace(
            id=1, address="node.example", port=62050, api_port=62051, usage_coefficient=2, status="error")
        # Keep orchestration isolated from the application's database and core startup.
        access = types.ModuleType("app.xray.node_access")
        access.prepare_config = lambda config, *_: (config, "public", 0)
        access.acknowledge = Mock()
        self.stack.enter_context(patch.dict("sys.modules", {"app.xray.node_access": access}))

    def retry_on_next_tick(self):
        self.assertIsNone(operations.check_node_health(1))
        operations._node_retry_after[1] = 0
        self.assertEqual(operations.check_node_health(1), "connect")
        operations.connect_node(1, self.config, automatic=True)

    def test_dns_failure_then_scheduled_recovery_without_admin_save(self):
        self.factory.side_effect = [socket.gaierror(socket.EAI_AGAIN, "DNS unavailable"), self.node]
        operations.connect_node(1, self.config, automatic=True)
        self.assertNotIn(1, self.nodes)
        self.assertIn("DNS unavailable", self.status.call_args.kwargs["message"])
        self.retry_on_next_tick()
        self.assertEqual(self.events, ["connect", "start"])
        self.assertEqual(self.factory.call_count, 2)
        self.assertNotIn(1, operations._node_retry_after)
        self.assertEqual(self.other.mock_calls, [])

    def test_health_job_recovers_two_failed_nodes_independently_and_leaves_third_running(self):
        rows = {i: types.SimpleNamespace(id=i, address=f"node{i}.example", port=62050,
                api_port=62051, usage_coefficient=1, status="connected") for i in (1, 2, 3)}
        self.crud.get_nodes.return_value = list(rows.values())
        self.crud.get_node_by_id.side_effect = lambda db, node_id: rows[node_id]
        self.runtime.core = Mock(started=True)
        self.runtime.operations = operations
        app = types.ModuleType("app")
        app.app, app.scheduler, app.logger, app.xray = Mock(), Mock(), Mock(), self.runtime
        db = types.ModuleType("app.db")
        db.GetDB, db.crud = MagicMock(), self.crud
        config = types.ModuleType("config")
        config.JOB_CORE_HEALTH_CHECK_INTERVAL = 10
        with patch.dict("sys.modules", {"app": app, "app.db": db, "config": config,
                                        "app.models.node": orchestration.node_models}):
            job = orchestration.load("dns_test_health_job", "app/jobs/0_xray_core.py")

        self.nodes.clear()
        healthy = self.nodes[3] = Mock(started=True)
        healthy.check_control_session.return_value = True
        attempts = {1: 0, 2: 0}

        def new_transport(address, **kwargs):
            node_id = 1 if address == rows[1].address else 2
            attempts[node_id] += 1
            if attempts[node_id] <= (3 if node_id == 1 else 1):
                raise socket.gaierror(socket.EAI_AGAIN, "DNS unavailable")
            client = Mock(started=True)
            client.check_control_session.return_value = False
            client.connect.side_effect = lambda: setattr(client.check_control_session, "return_value", True)
            return client

        self.factory.side_effect = new_transport
        with patch.object(operations, "monotonic") as now:
            for tick, expected in [(0, {3}), (29, {3}), (30, {2, 3}), (59, {2, 3}),
                                   (60, {2, 3}), (89, {2, 3}), (90, {1, 2, 3}), (91, {1, 2, 3})]:
                now.return_value = tick
                job.core_health_check()
                self.assertEqual(set(self.nodes), expected)
        self.assertEqual(attempts, {1: 4, 2: 2})
        self.assertEqual(operations._node_retry_after, {})
        for node_id in (1, 2):
            self.nodes[node_id].connect.assert_called_once()
            self.nodes[node_id].start.assert_called_once()
        healthy.connect.assert_not_called()
        healthy.restart.assert_not_called()
        healthy.disconnect.assert_not_called()
        self.assertEqual(healthy.api.get_sys_stats.call_count, 8)
        app.logger.exception.assert_not_called()

    def test_wrong_unconfirmed_rpc_client_does_not_trap_future_retries(self):
        wrong = self.nodes[1] = object.__new__(node.RPyCXRayNode)
        wrong.connect = Mock(side_effect=EOFError("connection closed by peer"))
        operations.connect_node(1, self.config, automatic=True)
        self.assertIn("closed by peer", self.status.call_args.kwargs["message"])
        self.factory.assert_not_called()
        self.retry_on_next_tick()
        self.assertIs(self.nodes.get(1), self.node)
        self.assertEqual(self.events, ["connect", "start"])
        wrong.connect.assert_called_once()
        self.assertEqual(self.other.mock_calls, [])

    def test_dns_failure_then_real_loopback_probe_without_saving_settings(self):
        self.factory.side_effect = node.XRayNode
        row = self.crud.get_node_by_id.return_value
        with socket.socket() as listener, ThreadPoolExecutor(max_workers=1) as pool:
            listener.bind(("127.0.0.1", 0))
            listener.listen(1)
            listener.settimeout(3)
            row.address, row.port = listener.getsockname()
            with patch.object(node.socket, "socket") as sock, patch.object(node, "RPyCXRayNode") as rpc:
                sock.return_value.__enter__.return_value.connect.side_effect = socket.gaierror(
                    socket.EAI_AGAIN, "temporary DNS failure")
                operations.connect_node(1, self.config, automatic=True)
                rpc.assert_not_called()
            self.assertNotIn(1, self.nodes)

            def accept_probe():
                with listener.accept()[0] as peer:
                    peer.settimeout(3)
                    with peer.makefile("rb") as stream:
                        return stream.readline(256), stream.readline(256)

            probe = pool.submit(accept_probe)
            with patch.object(node, "ReSTXRayNode", return_value=self.node) as rest:
                self.retry_on_next_tick()
                rest.assert_called_once()
            self.assertEqual(probe.result(), (b"HEAD / HTTP/1.0\r\n", b"\r\n"))
        self.assertEqual(self.events, ["connect", "start"])
        self.sync.assert_called_once_with(1)
        self.assertEqual(self.other.mock_calls, [])

    def rest_client(self, session_id):
        client = self.nodes[1] = object.__new__(node.ReSTXRayNode)
        client.address, client.port = "node.example", 62050
        client._rest_api_url = "https://node.example:62050"
        client._session_id = session_id
        client.session = Mock()
        client.disconnect = Mock()
        client.restart = Mock()
        self.stack.enter_context(patch.object(node.ssl, "get_server_certificate", return_value="node-cert"))
        self.stack.enter_context(patch.object(node, "string_to_temp_file", return_value=Mock(name="cert")))
        return client

    def test_authenticated_rest_timeout_never_drops_the_live_client(self):
        client = self.rest_client("existing")
        client.session.post.side_effect = requests.ReadTimeout("slow ping")
        for _ in range(3):
            operations.connect_node(1, self.config)
            self.assertIs(self.nodes[1], client)
        self.assertTrue(client.session.post.called)
        self.assertTrue(all(call.args[0].endswith("/ping") for call in client.session.post.call_args_list))
        self.assertEqual(client._session_id, "existing")
        self.factory.assert_not_called()
        client.disconnect.assert_not_called()
        client.restart.assert_not_called()

    def test_temporary_ping_failure_never_schedules_a_reconnect_or_a_scoped_restart(self):
        client = self.rest_client("existing")
        client.line_scopes = {7: {"sample"}}
        client._api = Mock()
        client.start = Mock()
        ok = Mock(status_code=200)
        ok.json.return_value = {"started": True, "core_version": "26.3.27"}
        client.session.post.side_effect = [requests.ReadTimeout("slow ping"),
                                           requests.ReadTimeout("slow ping"), ok, ok, ok]
        self.assertIsNone(operations.check_node_health(1))
        self.assertIn("slow ping", self.status.call_args.kwargs["message"])
        self.assertIsNone(operations.check_node_health(1))
        self.assertEqual(client.session.post.call_count, 2)
        operations._node_retry_after[1] = 0
        self.assertIsNone(operations.check_node_health(1))
        self.status.assert_called_with(1, "connected", version="26.3.27")
        self.assertNotIn(1, operations._node_retry_after)
        self.assertEqual(client._session_id, "existing")
        client._api.get_sys_stats.assert_called_once_with(timeout=5)
        client.disconnect.assert_not_called()
        client.restart.assert_not_called()
        client.start.assert_not_called()

    def test_only_explicit_session_loss_can_schedule_a_new_session(self):
        client = self.rest_client("existing")
        response = client.session.post.return_value
        response.status_code = 403
        response.json.return_value = {"detail": "Forbidden"}
        self.assertIsNone(operations.check_node_health(1))
        self.assertEqual(client._session_id, "existing")
        operations._node_retry_after[1] = 0
        response.json.return_value = {"detail": "Session ID mismatch."}
        self.assertEqual(operations.check_node_health(1), "connect")
        self.assertFalse(client.has_control_session)
        self.assertEqual(client.session.post.call_count, 2)
        client.disconnect.assert_not_called()

    def test_lost_initial_connect_reply_does_not_replay_or_disconnect(self):
        client = self.rest_client(None)
        client.session.post.side_effect = requests.ReadTimeout("response lost")
        operations.connect_node(1, self.config)
        self.assertNotIn(1, self.nodes)
        self.assertIsNone(operations.check_node_health(1))
        client.session.post.assert_called_once()
        self.assertTrue(client.session.post.call_args.args[0].endswith("/connect"))
        client.disconnect.assert_not_called()
        self.factory.assert_not_called()
        # A deliberate manual retry can bypass the cooldown and re-probe.
        operations.connect_node(1, self.config)
        self.assertEqual(self.events, ["connect", "start"])
        self.assertIs(self.nodes[1], self.node)

    def test_active_rpyc_ping_timeout_preserves_the_authenticated_socket(self):
        client = self.nodes[1] = object.__new__(node.RPyCXRayNode)
        client.connection = Mock()
        client.connection.ping.side_effect = TimeoutError("slow ping")
        operations.connect_node(1, self.config)
        self.assertIs(self.nodes[1], client)
        client.connection.close.assert_not_called()
        self.factory.assert_not_called()

    def test_failure_cannot_discard_a_replacement_transport(self):
        old = self.nodes[1] = object.__new__(node.RPyCXRayNode)

        def replace():
            self.nodes[1] = self.node
            raise EOFError("stale client")

        old.connect = replace
        operations.connect_node(1, self.config)
        self.assertIs(self.nodes[1], self.node)
        self.node.disconnect.assert_not_called()
        self.factory.assert_not_called()
