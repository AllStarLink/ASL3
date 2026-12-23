"""
Tests for the per-node DNS registration checks in bin/asl-node-auth-check.

Coverage:
  - dig()
  - get_node_dns()
  - check_node_addresses()
  - check_remote_ip_perception() return value (the public addresses compared)
"""

import importlib.machinery
import importlib.util
import os
import subprocess
import unittest
from unittest.mock import patch, MagicMock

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

V4 = "203.0.113.5"
V6 = "2001:db8::5"
TARGET = "12345.nodes.allstarlink.org"


def completed(stdout="", returncode=0):
    return subprocess.CompletedProcess(args=[], returncode=returncode, stdout=stdout, stderr="")


class TestDig(unittest.TestCase):

    def test_answers(self):
        with patch.object(_mod.subprocess, "run", return_value=completed("1.2.3.4\n\n5.6.7.8\n")) as mock_run:
            self.assertEqual(_mod.dig("A", "x.example"), ["1.2.3.4", "5.6.7.8"])
            args = mock_run.call_args.args[0]
            self.assertEqual(args[0], "dig")
            self.assertIn("+short", args)
            self.assertEqual(args[-2:], ["A", "x.example"])

    def test_no_answer_is_empty_list(self):
        """NXDOMAIN or no records: empty output, exit 0."""
        with patch.object(_mod.subprocess, "run", return_value=completed("")):
            self.assertEqual(_mod.dig("SRV", "x.example"), [])

    def test_failure_exit_status(self):
        out = ";; communications error to 192.0.2.1#53: timed out\n;; no servers could be reached\n"
        with patch.object(_mod.subprocess, "run", return_value=completed(out, 9)):
            self.assertIsNone(_mod.dig("SRV", "x.example"))

    def test_failure_comment_with_exit_0(self):
        with patch.object(_mod.subprocess, "run", return_value=completed(";; something went wrong\n")):
            self.assertIsNone(_mod.dig("SRV", "x.example"))

    def test_dig_missing(self):
        with patch.object(_mod.subprocess, "run", side_effect=FileNotFoundError("dig")):
            self.assertIsNone(_mod.dig("SRV", "x.example"))

    def test_dig_hangs(self):
        with patch.object(_mod.subprocess, "run", side_effect=subprocess.TimeoutExpired("dig", 15)):
            self.assertIsNone(_mod.dig("SRV", "x.example"))


def fake_dig(srv, a=(), aaaa=()):
    """ a dig() stand-in; pass None for a lookup that fails """
    answers = {"SRV": srv, "A": None if a is None else list(a), "AAAA": None if aaaa is None else list(aaaa)}

    def _dig(rtype, name):
        return answers[rtype]
    return _dig


class TestGetNodeDns(unittest.TestCase):

    def test_found_dual_stack(self):
        with patch.object(_mod, "dig", side_effect=fake_dig([f"10 10 4569 {TARGET}."], [V4], [V6])) as mock_dig:
            dns = _mod.get_node_dns("12345")
        self.assertEqual(dns, {"status": "found", "target": TARGET, "port": 4569,
                               "ipv4": [V4], "ipv6": [V6]})
        self.assertEqual(mock_dig.call_args_list[0].args,
                         ("SRV", "_iax._udp.12345.nodes.allstarlink.org"))
        self.assertEqual([c.args for c in mock_dig.call_args_list[1:]], [("A", TARGET), ("AAAA", TARGET)])

    def test_not_found(self):
        with patch.object(_mod, "dig", side_effect=fake_dig([])):
            self.assertEqual(_mod.get_node_dns("12345")["status"], "not_found")

    def test_srv_lookup_failed(self):
        with patch.object(_mod, "dig", side_effect=fake_dig(None)):
            dns = _mod.get_node_dns("12345")
        self.assertEqual(dns["status"], "failed")
        self.assertIsNone(dns["ipv4"])

    def test_garbage_srv_is_not_found(self):
        with patch.object(_mod, "dig", side_effect=fake_dig(["not an srv record", "a b c d"])):
            self.assertEqual(_mod.get_node_dns("12345")["status"], "not_found")

    def test_lowest_priority_then_highest_weight(self):
        srv = ["20 50 4000 c.example.", "10 5 4001 b.example.", "10 50 4002 a.example."]
        with patch.object(_mod, "dig", side_effect=fake_dig(srv, [V4])):
            dns = _mod.get_node_dns("12345")
        self.assertEqual((dns["target"], dns["port"]), ("a.example", 4002))

    def test_cname_lines_skipped(self):
        """dig +short lists a CNAME target before the address."""
        with patch.object(_mod, "dig", side_effect=fake_dig([f"10 10 4569 {TARGET}."],
                                                            ["alias.example.", V4], ["alias.example.", V6])):
            dns = _mod.get_node_dns("12345")
        self.assertEqual((dns["ipv4"], dns["ipv6"]), ([V4], [V6]))

    def test_address_lookup_failure_is_none(self):
        with patch.object(_mod, "dig", side_effect=fake_dig([f"10 10 4569 {TARGET}."], [V4], None)):
            dns = _mod.get_node_dns("12345")
        self.assertEqual(dns["status"], "found")
        self.assertIsNone(dns["ipv6"])


def dns(ipv4=(V4,), ipv6=(), status="found"):
    found = status == "found"
    return {"status": status, "target": TARGET if found else None, "port": 4569 if found else None,
            "ipv4": None if ipv4 is None else list(ipv4), "ipv6": None if ipv6 is None else list(ipv6)}


class TestCheckNodeAddresses(unittest.TestCase):

    def setUp(self):
        self._saved = _mod._report
        _mod._report = _mod.Report()

    def tearDown(self):
        _mod._report = self._saved

    def run_check(self, record, ipv4=V4, ipv6=None):
        with patch.object(_mod, "get_node_dns", return_value=record), \
             patch.object(_mod, "print_element_msg"):
            counts = _mod.check_node_addresses("12345", {"ipv4": ipv4, "ipv6": ipv6})
        self.findings = {f["id"]: f for f in _mod._report.sections[0]["findings"]}
        return counts

    def level(self, fid):
        return self.findings[fid]["level"]

    def test_dual_stack_match(self):
        self.assertEqual(self.run_check(dns([V4], [V6]), V4, V6), (0, 0))
        self.assertEqual(self.level("node.dns_registration"), "ok")
        self.assertEqual(self.findings["node.dns_registration"]["data"], {"target": TARGET, "port": 4569})
        self.assertEqual(self.level("node.dns_ipv4"), "ok")
        self.assertEqual(self.level("node.dns_ipv6"), "ok")
        self.assertEqual(self.findings["node.dns_ipv6"]["data"], {"published": [V6], "public_ip": V6})

    def test_ipv6_compare_is_by_address_not_text(self):
        self.assertEqual(self.run_check(dns([V4], ["2001:DB8:0::5"]), V4, V6), (0, 0))

    def test_ipv4_only_node(self):
        self.assertEqual(self.run_check(dns([V4], []), V4, None), (0, 0))
        self.assertEqual(self.level("node.dns_ipv6"), "info")
        self.assertIn("no IPv6", self.findings["node.dns_ipv6"]["message"])

    def test_registered_over_ipv4_only_with_ipv6_available(self):
        """No AAAA while this server has IPv6 is normal (e.g. register.allstarlink.org)."""
        self.assertEqual(self.run_check(dns([V4], []), V4, V6), (0, 0))
        self.assertEqual(self.level("node.dns_ipv6"), "info")
        self.assertIn("IPv4 only", self.findings["node.dns_ipv6"]["message"])

    def test_ipv4_mismatch_warns(self):
        self.assertEqual(self.run_check(dns(["198.51.100.9"], []), V4, None), (0, 1))
        f = self.findings["node.dns_ipv4"]
        self.assertEqual(f["level"], "warning")
        self.assertIn("198.51.100.9", f["message"])
        self.assertIn(V4, f["message"])
        self.assertIn("proxy", f["message"])

    def test_ipv6_mismatch_warns(self):
        self.assertEqual(self.run_check(dns([V4], ["2001:db8::99"]), V4, V6), (0, 1))
        f = self.findings["node.dns_ipv6"]
        self.assertEqual(f["level"], "warning")
        self.assertIn("temporary", f["message"])

    def test_match_against_any_published_address(self):
        self.assertEqual(self.run_check(dns(["198.51.100.9", V4], []), V4, None), (0, 0))

    def test_aaaa_published_but_no_ipv6_here(self):
        self.assertEqual(self.run_check(dns([V4], [V6]), V4, None), (0, 1))
        f = self.findings["node.dns_ipv6"]
        self.assertEqual(f["level"], "warning")
        self.assertEqual(f["data"], {"published": [V6], "public_ip": None})

    def test_no_a_record_with_ipv4_here_warns(self):
        self.assertEqual(self.run_check(dns([], [V6]), V4, V6), (0, 1))
        self.assertEqual(self.level("node.dns_ipv4"), "warning")
        self.assertIn("IPv4-only nodes cannot connect", self.findings["node.dns_ipv4"]["message"])

    def test_ipv6_only_server(self):
        self.assertEqual(self.run_check(dns([], [V6]), None, V6), (0, 0))
        self.assertEqual(self.level("node.dns_ipv4"), "info")
        self.assertEqual(self.level("node.dns_ipv6"), "ok")

    def test_address_lookup_failure_warns(self):
        self.assertEqual(self.run_check(dns([V4], None), V4, V6), (0, 1))
        self.assertEqual(self.level("node.dns_ipv6"), "warning")
        self.assertIn("failed", self.findings["node.dns_ipv6"]["message"])

    def test_not_registered(self):
        self.assertEqual(self.run_check(dns(status="not_found", ipv4=None, ipv6=None)), (0, 1))
        self.assertEqual(self.level("node.dns_registration"), "warning")
        self.assertNotIn("node.dns_ipv4", self.findings)
        self.assertNotIn("node.dns_ipv6", self.findings)

    def test_lookup_failed(self):
        self.assertEqual(self.run_check(dns(status="failed", ipv4=None, ipv6=None)), (0, 1))
        self.assertIn("failed", self.findings["node.dns_registration"]["message"])
        self.assertNotIn("node.dns_ipv4", self.findings)


class TestPerceptionReturnsPublicAddresses(unittest.TestCase):
    """check_remote_ip_perception() gives check_node_addresses() its public addresses."""

    def run_perception(self, http, udp):
        _mod._report = _mod.Report()
        _mod._report.begin_section("public_ip")
        with patch.object(_mod, "get_remote_ip_http", side_effect=http), \
             patch.object(_mod, "udp_ping", side_effect=udp), \
             patch.object(_mod, "print_element_msg"):
            return _mod.check_remote_ip_perception()

    def test_dual_stack(self):
        self.assertEqual(self.run_perception([V4] * 3 + [V6] * 2, [V4] * 3 + [V6] * 2),
                         {"ipv4": V4, "ipv6": V6})

    def test_iax_preferred_over_http(self):
        """Behind a NAT that maps UDP differently, the IAX address is what other nodes see."""
        self.assertEqual(self.run_perception(["198.51.100.1"] * 3 + [None] * 2, [V4] * 3 + [None] * 2),
                         {"ipv4": V4, "ipv6": None})

    def test_http_used_when_udp_blocked(self):
        self.assertEqual(self.run_perception([V4] * 3 + [None] * 2, [None] * 5),
                         {"ipv4": V4, "ipv6": None})

    def test_no_consensus_is_none(self):
        self.assertEqual(self.run_perception([V4, "198.51.100.1", V4] + [V6, "2001:db8::6"],
                                             [V4, "198.51.100.1", V4] + [None] * 2),
                         {"ipv4": None, "ipv6": None})


if __name__ == "__main__":
    unittest.main()
