"""
Tests for node reachability checking functions in bin/asl-node-auth-check.

Coverage:
  - get_node_probe()
  - check_node_reachability()
"""

import importlib.machinery
import importlib.util
import os
import unittest
from unittest.mock import patch, MagicMock
import requests

# ---------------------------------------------------------------------------
# Load bin/asl-node-auth-check as a module (no .py extension)
# ---------------------------------------------------------------------------
_SCRIPT_PATH = os.path.join(
    os.path.dirname(__file__), "..", "..", "bin", "asl-node-auth-check"
)


def _load_script():
    loader = importlib.machinery.SourceFileLoader("asl_node_auth_check", _SCRIPT_PATH)
    spec = importlib.util.spec_from_loader("asl_node_auth_check", loader)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


_mod = _load_script()
check_node_reachability = _mod.check_node_reachability
get_node_probe = _mod.get_node_probe

V4 = "203.0.113.5"
V6 = "2001:db8::5"


def family(status="reachable", address=V4, rtt_ms=12.5, reason=None):
    return {"status": status, "address": address, "addresses_found": 1 if address else 0,
            "rtt_ms": rtt_ms, "attempts": 1, "reason": reason}


def no_address():
    return family("no_address", None, None)


def probe(ipv4=None, ipv6=None, dns_status="found"):
    """ a completed nodeprobe check, as GET /v1/nodes/{node} returns it """
    found = dns_status == "found"
    return {
        "schema": 1, "node": 12345, "checked_at": "2026-12-18T00:00:00Z", "cached": False,
        "result": "reachable",
        "dns": {"status": dns_status,
                "srv_target": "12345.nodes.allstarlink.org" if found else None,
                "port": 4569 if found else None},
        "ipv4": ipv4 if ipv4 is not None else family(),
        "ipv6": ipv6 if ipv6 is not None else no_address(),
        "probe": {"version": "1.0.0", "attempts_max": 3, "attempt_timeout_ms": 1000},
    }


def http_response(status_code, body=None, headers=None, bad_json=False):
    response = MagicMock()
    response.status_code = status_code
    response.headers = headers or {}
    if bad_json:
        response.json.side_effect = ValueError("Invalid JSON")
    else:
        response.json.return_value = body
    return response


class TestGetNodeProbe(unittest.TestCase):
    """Tests for get_node_probe()."""

    def test_success(self):
        body = probe()
        with patch.object(_mod.requests, "get", return_value=http_response(200, body)):
            self.assertEqual(get_node_probe("12345"), (body, None, None))

    def test_uses_expected_url_and_timeout(self):
        with patch.object(_mod.requests, "get", return_value=http_response(200, probe())) as mock_get:
            get_node_probe("12345")
            mock_get.assert_called_once_with(
                "https://nodeprobe.allstarlink.org/v1/nodes/12345", timeout=8)

    def test_timeout(self):
        with patch.object(_mod.requests, "get", side_effect=requests.Timeout("timeout")):
            self.assertEqual(get_node_probe("12345"), (None, "no_response", None))

    def test_connection_error(self):
        with patch.object(_mod.requests, "get", side_effect=requests.ConnectionError("down")):
            self.assertEqual(get_node_probe("12345"), (None, "no_response", None))

    def test_invalid_json(self):
        with patch.object(_mod.requests, "get", return_value=http_response(200, bad_json=True)):
            self.assertEqual(get_node_probe("12345"), (None, "no_response", None))

    def test_non_object_json(self):
        with patch.object(_mod.requests, "get", return_value=http_response(200, ["x"])):
            self.assertEqual(get_node_probe("12345"), (None, "no_response", None))

    def test_rate_limited_uses_body_retry_after(self):
        body = {"error": {"code": "rate_limited", "message": "slow down", "retry_after": 7}}
        resp = http_response(429, body, {"Retry-After": "30"})
        with patch.object(_mod.requests, "get", return_value=resp):
            self.assertEqual(get_node_probe("12345"), (None, "rate_limited", 7))

    def test_rate_limited_falls_back_to_header(self):
        body = {"error": {"code": "rate_limited", "message": "slow down", "retry_after": None}}
        resp = http_response(429, body, {"Retry-After": "30"})
        with patch.object(_mod.requests, "get", return_value=resp):
            self.assertEqual(get_node_probe("12345"), (None, "rate_limited", 30))

    def test_dns_unavailable(self):
        body = {"error": {"code": "dns_unavailable", "message": "dns", "retry_after": 10}}
        with patch.object(_mod.requests, "get", return_value=http_response(503, body)):
            self.assertEqual(get_node_probe("12345"), (None, "dns_unavailable", 10))

    def test_bad_node(self):
        body = {"error": {"code": "bad_node", "message": "bad", "retry_after": None}}
        with patch.object(_mod.requests, "get", return_value=http_response(400, body)):
            self.assertEqual(get_node_probe("12345"), (None, "bad_node", None))

    def test_other_http_error_without_body(self):
        """A proxy error page (no JSON) is no_response."""
        with patch.object(_mod.requests, "get", return_value=http_response(502, bad_json=True)):
            self.assertEqual(get_node_probe("12345"), (None, "no_response", None))

    def test_unknown_error_code(self):
        body = {"error": {"code": "something_new", "message": "?", "retry_after": None}}
        with patch.object(_mod.requests, "get", return_value=http_response(500, body)):
            self.assertEqual(get_node_probe("12345"), (None, "no_response", None))


class ReachabilityTestCase(unittest.TestCase):
    """ runs check_node_reachability() with a fixed get_node_probe() result """

    def setUp(self):
        self._saved_report = _mod._report
        _mod._report = _mod.Report()

    def tearDown(self):
        _mod._report = self._saved_report

    def run_check(self, result, problem=None, retry_after=None):
        with patch.object(_mod, "get_node_probe", return_value=(result, problem, retry_after)), \
             patch.object(_mod, "print_element_msg") as mock_print:
            counts = check_node_reachability("12345")
        self.printed = [c.args for c in mock_print.call_args_list]
        self.findings = {f["id"]: f for f in _mod._report.sections[0]["findings"]}
        return counts

    def finding(self, fid="node.inbound_reachability"):
        return self.findings[fid]

    def info_lines(self):
        return [msg for msg, kind in self.printed if kind == "Info"]


class TestServiceProblems(ReachabilityTestCase):

    def test_no_response(self):
        self.assertEqual(self.run_check(None, "no_response"), (0, 1))
        f = self.finding()
        self.assertEqual(f["level"], "warning")
        self.assertIn("not responding", f["message"])
        self.assertEqual(f["data"]["status"], "nodeping_unavailable")
        self.assertEqual(f["data"]["reason"], "no_response")
        self.assertNotIn("node.inbound_reachability_ipv6", self.findings)

    def test_rate_limited_message_uses_retry_after(self):
        self.assertEqual(self.run_check(None, "rate_limited", 42), (0, 1))
        f = self.finding()
        self.assertEqual(f["level"], "warning")
        self.assertIn("42 seconds", f["message"])
        self.assertEqual(f["data"]["status"], "nodeping_unavailable")
        self.assertEqual(f["data"]["reason"], "rate_limited")
        self.assertEqual(f["data"]["retry_after"], 42)

    def test_rate_limited_one_second(self):
        self.run_check(None, "rate_limited", 1)
        self.assertIn("1 second;", self.finding()["message"] + ";")

    def test_rate_limited_without_retry_after(self):
        self.run_check(None, "rate_limited", None)
        self.assertIn("a minute", self.finding()["message"])

    def test_dns_unavailable(self):
        self.assertEqual(self.run_check(None, "dns_unavailable", 10), (0, 1))
        self.assertEqual(self.finding()["data"]["reason"], "dns_unavailable")


class TestRegistrationAndShape(ReachabilityTestCase):

    def test_not_registered(self):
        result = probe(family("not_tested", None, None), family("not_tested", None, None),
                       dns_status="not_found")
        self.assertEqual(self.run_check(result), (0, 1))
        f = self.finding()
        self.assertEqual(f["level"], "warning")
        self.assertEqual(f["message"], "Node is not perceived as registered; not tested")
        self.assertEqual(f["data"]["status"], "not_registered")
        self.assertNotIn("node.inbound_reachability_ipv6", self.findings)

    def test_malformed_response(self):
        """A response without the expected objects warns instead of crashing."""
        self.assertEqual(self.run_check({"version": "1.6"}), (0, 1))
        f = self.finding()
        self.assertEqual(f["data"]["status"], "unknown")
        self.assertIn("don't understand", f["message"])

    def test_old_nodeping_shape_is_not_understood(self):
        self.run_check({"ipv4": {"status": "ok", "rc": 0, "pingms": 45}})
        self.assertEqual(self.finding()["data"]["status"], "unknown")

    def test_unknown_family_status(self):
        self.assertEqual(self.run_check(probe(family("something_new"))), (0, 1))
        f = self.finding()
        self.assertEqual(f["level"], "warning")
        self.assertEqual(f["data"]["status"], "unknown")


class TestIPv4(ReachabilityTestCase):

    def test_reachable(self):
        self.assertEqual(self.run_check(probe()), (0, 0))
        f = self.finding()
        self.assertEqual(f["level"], "ok")
        self.assertTrue(f["message"].startswith(
            "Incoming connections to IAX from other nodes is successful"))
        self.assertIn(V4, f["message"])
        self.assertEqual(f["data"], {"status": "ok", "address": V4, "port": 4569,
                                     "rtt_ms": 12.5, "reason": None, "retry_after": None})
        self.assertIn("IAX ping test has a roundtrip time of 12.5ms over IPv4", self.info_lines())

    def test_timeout_is_error_with_port_forwarding_advice(self):
        result = probe(family("unreachable", rtt_ms=None, reason="timeout"))
        self.assertEqual(self.run_check(result), (1, 0))
        f = self.finding()
        self.assertEqual(f["level"], "error")
        self.assertTrue(f["message"].startswith(
            "Incoming connections to IAX from other nodes failed"))
        self.assertIn(V4, f["message"])
        self.assertEqual(f["data"]["status"], "unreachable")
        self.assertEqual(f["data"]["reason"], "timeout")
        self.assertIsNone(f["data"]["rtt_ms"])
        info = " ".join(self.info_lines())
        self.assertIn("forwards UDP port 4569", info)
        self.assertIn("proxy", info)

    def test_refused_says_nothing_listening(self):
        self.assertEqual(self.run_check(probe(family("unreachable", rtt_ms=None, reason="refused"))), (1, 0))
        self.assertIn("nothing is listening", self.finding()["message"])
        self.assertIn("nothing listens", " ".join(self.info_lines()))

    def test_no_route(self):
        self.assertEqual(self.run_check(probe(family("unreachable", rtt_ms=None, reason="no_route"))), (1, 0))
        self.assertIn("unreachable", self.finding()["message"])

    def test_bad_reply(self):
        self.assertEqual(self.run_check(probe(family("unreachable", rtt_ms=None, reason="bad_reply"))), (1, 0))
        self.assertEqual(self.finding()["data"]["reason"], "bad_reply")

    def test_unreachable_unknown_reason(self):
        self.assertEqual(self.run_check(probe(family("unreachable", rtt_ms=None, reason=None))), (1, 0))

    def test_unreachable_uses_published_port(self):
        result = probe(family("unreachable", rtt_ms=None, reason="timeout"))
        result["dns"]["port"] = 4570
        self.run_check(result)
        self.assertIn("UDP port 4570", " ".join(self.info_lines()))
        self.assertEqual(self.finding()["data"]["port"], 4570)

    def test_ipv6_only_node_has_ipv4_info(self):
        result = probe(no_address(), family(address=V6))
        self.assertEqual(self.run_check(result), (0, 0))
        self.assertEqual(self.finding()["level"], "info")
        self.assertEqual(self.finding()["data"]["status"], "no_address")
        self.assertEqual(self.finding("node.inbound_reachability_ipv6")["level"], "ok")

    def test_prober_error_is_warning_not_tested(self):
        result = probe(family("error", None, None, reason="prober_no_route"))
        self.assertEqual(self.run_check(result), (0, 1))
        f = self.finding()
        self.assertEqual(f["level"], "warning")
        self.assertEqual(f["data"]["status"], "not_tested")
        self.assertEqual(f["data"]["reason"], "prober_no_route")


class TestIPv6(ReachabilityTestCase):
    fid = "node.inbound_reachability_ipv6"

    def test_reachable(self):
        self.assertEqual(self.run_check(probe(ipv6=family(address=V6, rtt_ms=9.0))), (0, 0))
        f = self.finding(self.fid)
        self.assertEqual(f["level"], "ok")
        self.assertIn(V6, f["message"])
        self.assertEqual(f["data"]["rtt_ms"], 9.0)

    def test_unreachable_is_error(self):
        """A published AAAA that does not answer is an error, like IPv4."""
        result = probe(ipv6=family("unreachable", V6, None, "timeout"))
        self.assertEqual(self.run_check(result), (1, 0))
        f = self.finding(self.fid)
        self.assertEqual(f["level"], "error")
        self.assertIn("IPv6", f["message"])
        self.assertEqual(f["data"]["status"], "unreachable")
        self.assertEqual(f["data"]["address"], V6)

    def test_both_unreachable_count_two_errors(self):
        result = probe(family("unreachable", rtt_ms=None, reason="timeout"),
                       family("unreachable", V6, None, "refused"))
        self.assertEqual(self.run_check(result), (2, 0))

    def test_no_address_is_info(self):
        self.assertEqual(self.run_check(probe()), (0, 0))
        f = self.finding(self.fid)
        self.assertEqual(f["level"], "info")
        self.assertEqual(f["data"]["status"], "no_address")

    def test_not_tested_is_warning(self):
        result = probe(ipv6=family("not_tested", V6, None, None))
        self.assertEqual(self.run_check(result), (0, 1))
        f = self.finding(self.fid)
        self.assertEqual(f["level"], "warning")
        self.assertEqual(f["data"]["status"], "not_tested")

    def test_no_addresses_at_all_warns_for_both(self):
        """SRV record but neither A nor AAAA: nothing could be tested."""
        result = probe(no_address(), no_address())
        result["result"] = "error"
        self.assertEqual(self.run_check(result), (0, 2))
        self.assertEqual(self.finding()["level"], "warning")
        self.assertEqual(self.finding(self.fid)["level"], "warning")


if __name__ == "__main__":
    unittest.main()
