"""
Tests for remote IP perception checking functions in bin/asl-node-auth-check.

Coverage:
  - check_remote_ip_perception()
  - get_remote_ip_http()
  - udp_ping()
"""

import importlib.machinery
import importlib.util
import os
import socket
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
check_remote_ip_perception = _mod.check_remote_ip_perception
get_remote_ip_http = _mod.get_remote_ip_http
udp_ping = _mod.udp_ping


class TestGetRemoteIpHttp(unittest.TestCase):
    """Tests for get_remote_ip_http() function."""

    def test_get_remote_ip_http_success(self):
        """Valid HTTP response returns IP address."""
        with patch.object(_mod.requests, 'get') as mock_get:
            mock_response = MagicMock()
            mock_response.text = "44.15.4.13\n"
            mock_response.status_code = 200
            mock_get.return_value = mock_response
            
            result = get_remote_ip_http("https://example.com/ip")
            self.assertEqual(result, "44.15.4.13")

    def test_get_remote_ip_http_strips_whitespace(self):
        """Whitespace in response is stripped."""
        with patch.object(_mod.requests, 'get') as mock_get:
            mock_response = MagicMock()
            mock_response.text = "  44.15.4.13  \n"
            mock_response.status_code = 200
            mock_get.return_value = mock_response
            
            result = get_remote_ip_http("https://example.com/ip")
            self.assertEqual(result, "44.15.4.13")

    def test_get_remote_ip_http_timeout(self):
        """Request timeout returns None."""
        with patch.object(_mod.requests, 'get', side_effect=requests.Timeout("Connection timeout")):
            result = get_remote_ip_http("https://example.com/ip")
            self.assertIsNone(result)

    def test_get_remote_ip_http_connection_error(self):
        """Connection error returns None."""
        with patch.object(_mod.requests, 'get', side_effect=requests.ConnectionError("Connection refused")):
            result = get_remote_ip_http("https://example.com/ip")
            self.assertIsNone(result)

    def test_get_remote_ip_http_http_error(self):
        """HTTP error (4xx/5xx) returns None."""
        with patch.object(_mod.requests, 'get') as mock_get:
            mock_response = MagicMock()
            mock_response.raise_for_status.side_effect = requests.HTTPError("404 Not Found")
            mock_get.return_value = mock_response
            
            result = get_remote_ip_http("https://example.com/ip")
            self.assertIsNone(result)


class TestUdpPing(unittest.TestCase):
    """Tests for udp_ping() function."""

    def test_udp_ping_success(self):
        """Valid UDP ping returns IP."""
        with patch.object(_mod.socket, 'getaddrinfo') as mock_getaddrinfo, \
             patch.object(_mod.socket, 'socket') as mock_socket_class:
            # Mock address info
            mock_getaddrinfo.return_value = [
                (socket.AF_INET, socket.SOCK_DGRAM, 0, '', ('192.0.2.1', 4569))
            ]
            
            # Mock socket
            mock_sock = MagicMock()
            mock_sock.recvfrom.return_value = (b"44.15.4.13", ('192.0.2.1', 4569))
            mock_socket_class.return_value = mock_sock
            
            result = udp_ping("udp://example.com:4569")
            self.assertEqual(result, "44.15.4.13")

    def test_udp_ping_invalid_scheme(self):
        """Non-UDP scheme raises ValueError."""
        with self.assertRaises(ValueError) as ctx:
            udp_ping("http://example.com:4569")
        self.assertIn("udp://", str(ctx.exception))

    def test_udp_ping_missing_host(self):
        """Missing host in URL raises ValueError."""
        with self.assertRaises(ValueError):
            udp_ping("udp://:4569")

    def test_udp_ping_missing_port(self):
        """Missing port in URL raises ValueError."""
        with self.assertRaises(ValueError):
            udp_ping("udp://example.com")

    def test_udp_ping_timeout(self):
        """UDP timeout returns None."""
        with patch.object(_mod.socket, 'getaddrinfo') as mock_getaddrinfo, \
             patch.object(_mod.socket, 'socket') as mock_socket_class:
            mock_getaddrinfo.return_value = [
                (socket.AF_INET, socket.SOCK_DGRAM, 0, '', ('192.0.2.1', 4569))
            ]
            
            mock_sock = MagicMock()
            mock_sock.recvfrom.side_effect = socket.timeout()
            mock_socket_class.return_value = mock_sock
            
            result = udp_ping("udp://example.com:4569", timeout=1.0)
            self.assertIsNone(result)

    def test_udp_ping_dns_lookup_fails(self):
        """DNS lookup failure returns None."""
        with patch.object(_mod.socket, 'getaddrinfo', side_effect=socket.gaierror("Name resolution failed")):
            result = udp_ping("udp://nonexistent.invalid:4569")
            self.assertIsNone(result)

    def test_udp_ping_custom_message(self):
        """Custom message is sent."""
        custom_msg = "hello"
        with patch.object(_mod.socket, 'getaddrinfo') as mock_getaddrinfo, \
             patch.object(_mod.socket, 'socket') as mock_socket_class:
            mock_getaddrinfo.return_value = [
                (socket.AF_INET, socket.SOCK_DGRAM, 0, '', ('192.0.2.1', 4569))
            ]
            
            mock_sock = MagicMock()
            mock_sock.recvfrom.return_value = (b"44.15.4.13", ('192.0.2.1', 4569))
            mock_socket_class.return_value = mock_sock
            
            udp_ping("udp://example.com:4569", message=custom_msg)
            
            # Verify message was sent
            mock_sock.sendto.assert_called_once()
            sent_data = mock_sock.sendto.call_args[0][0]
            self.assertIn(custom_msg.encode(), sent_data)

    def test_udp_ping_closes_socket(self):
        """Socket is closed after communication."""
        with patch.object(_mod.socket, 'getaddrinfo') as mock_getaddrinfo, \
             patch.object(_mod.socket, 'socket') as mock_socket_class:
            mock_getaddrinfo.return_value = [
                (socket.AF_INET, socket.SOCK_DGRAM, 0, '', ('192.0.2.1', 4569))
            ]
            
            mock_sock = MagicMock()
            mock_sock.recvfrom.return_value = (b"44.15.4.13", ('192.0.2.1', 4569))
            mock_socket_class.return_value = mock_sock
            
            udp_ping("udp://example.com:4569")
            
            # Verify socket was closed
            mock_sock.close.assert_called_once()

    def test_udp_ping_extracts_ip_from_colon_format(self):
        """IP:Port format is split to extract just the IP."""
        with patch.object(_mod.socket, 'getaddrinfo') as mock_getaddrinfo, \
             patch.object(_mod.socket, 'socket') as mock_socket_class:
            mock_getaddrinfo.return_value = [
                (socket.AF_INET, socket.SOCK_DGRAM, 0, '', ('192.0.2.1', 4569))
            ]
            
            mock_sock = MagicMock()
            # Response contains IP:port
            mock_sock.recvfrom.return_value = (b"44.15.4.13:4569", ('192.0.2.1', 4569))
            mock_socket_class.return_value = mock_sock
            
            result = udp_ping("udp://example.com:4569")
            # Should extract just the IP
            self.assertEqual(result, "44.15.4.13")


# results of the two IPv6 probes on a host with no IPv6 connectivity
NO_V6 = [None, None]
V4 = "203.0.113.5"
V6 = "2001:db8::5"


class TestCheckRemoteIpPerception(unittest.TestCase):
    """Tests for check_remote_ip_perception() function."""

    def test_check_remote_ip_perception_http_consensus(self):
        """HTTP probes with consensus print OK message."""
        with patch.object(_mod, 'get_remote_ip_http') as mock_http, \
             patch.object(_mod, 'udp_ping') as mock_udp, \
             patch.object(_mod, 'print_ok') as mock_ok, \
             patch.object(_mod, 'print_info'), \
             patch.object(_mod, 'print_error') as mock_err:
            
            # All HTTP probes return same IP
            mock_http.side_effect = ["44.15.4.13", "44.15.4.13", "44.15.4.13"] + NO_V6
            # All UDP probes return same IP
            mock_udp.side_effect = ["44.15.4.13", "44.15.4.13", "44.15.4.13"] + NO_V6
            
            check_remote_ip_perception()
            
            # Should have OK messages for both HTTP and IAX consensus
            ok_calls = [call[0][0] for call in mock_ok.call_args_list]
            self.assertTrue(any("HTTP" in msg for msg in ok_calls))
            self.assertTrue(any("IAX" in msg for msg in ok_calls))

    def test_check_remote_ip_perception_http_no_consensus(self):
        """HTTP probes without consensus print error message."""
        with patch.object(_mod, 'get_remote_ip_http') as mock_http, \
             patch.object(_mod, 'udp_ping') as mock_udp, \
             patch.object(_mod, 'print_error') as mock_err, \
             patch.object(_mod, 'print_ok'), \
             patch.object(_mod, 'print_info'):
            
            # Different IPs from HTTP probes
            mock_http.side_effect = ["44.15.4.13", "44.15.4.14", "44.15.4.15"] + NO_V6
            # All UDP probes return same IP
            mock_udp.side_effect = ["44.15.4.13", "44.15.4.13", "44.15.4.13"] + NO_V6
            
            check_remote_ip_perception()
            
            # Should have error about HTTP no consensus
            error_calls = [call[0][0] for call in mock_err.call_args_list]
            self.assertTrue(any("HTTP" in msg and "DO NOT" in msg for msg in error_calls))

    def test_check_remote_ip_perception_iax_no_consensus(self):
        """IAX probes without consensus print error message."""
        with patch.object(_mod, 'get_remote_ip_http') as mock_http, \
             patch.object(_mod, 'udp_ping') as mock_udp, \
             patch.object(_mod, 'print_error') as mock_err, \
             patch.object(_mod, 'print_ok'), \
             patch.object(_mod, 'print_info'):
            
            # All HTTP probes return same IP
            mock_http.side_effect = ["44.15.4.13", "44.15.4.13", "44.15.4.13"] + NO_V6
            # Different IPs from IAX probes
            mock_udp.side_effect = ["44.15.4.13", "44.15.4.14", "44.15.4.15"] + NO_V6
            
            check_remote_ip_perception()
            
            # Should have error about IAX no consensus
            error_calls = [call[0][0] for call in mock_err.call_args_list]
            self.assertTrue(any("IAX" in msg and "DO NOT" in msg for msg in error_calls))

    def test_check_remote_ip_perception_failed_probes_ignored(self):
        """Failed probes (None results) are ignored."""
        with patch.object(_mod, 'get_remote_ip_http') as mock_http, \
             patch.object(_mod, 'udp_ping') as mock_udp, \
             patch.object(_mod, 'print_ok') as mock_ok, \
             patch.object(_mod, 'print_warning'), \
             patch.object(_mod, 'print_info'):
            
            # Some probes fail, some succeed
            mock_http.side_effect = ["44.15.4.13", None, "44.15.4.13"] + NO_V6
            mock_udp.side_effect = [None, "44.15.4.13", "44.15.4.13"] + NO_V6
            
            check_remote_ip_perception()
            
            # Should still detect consensus from successful probes
            ok_calls = [call[0][0] for call in mock_ok.call_args_list]
            self.assertTrue(any("consensus" in msg for msg in ok_calls))


class TestUdpReplyAddress(unittest.TestCase):
    """udp_ping() over IPv6 and the reply formats."""

    def _ping(self, reply, family=4, sockaddr=('192.0.2.1', 4569)):
        with patch.object(_mod.socket, 'getaddrinfo') as mock_gai, \
             patch.object(_mod.socket, 'socket') as mock_socket_class:
            af = socket.AF_INET6 if family == 6 else socket.AF_INET
            mock_gai.return_value = [(af, socket.SOCK_DGRAM, 0, '', sockaddr)]
            mock_sock = MagicMock()
            mock_sock.recvfrom.return_value = (reply, sockaddr)
            mock_socket_class.return_value = mock_sock
            result = udp_ping("udp://example.com:4569", family=family)
        return result, mock_gai, mock_sock

    def test_ipv6_bracketed_reply(self):
        result, mock_gai, _ = self._ping(b"[2602:fed2:7305:a::d2e4]:50119", 6,
                                         ('2001:db8::1', 4569, 0, 0))
        self.assertEqual(result, "2602:fed2:7305:a::d2e4")
        self.assertEqual(mock_gai.call_args.kwargs["family"], socket.AF_INET6)

    def test_ipv4_is_default_family(self):
        _, mock_gai, _ = self._ping(b"44.15.4.13:4569")
        self.assertEqual(mock_gai.call_args.kwargs["family"], socket.AF_INET)

    def test_bare_ipv6_reply(self):
        result, _, _ = self._ping(b"2001:db8::7", 6, ('2001:db8::1', 4569, 0, 0))
        self.assertEqual(result, "2001:db8::7")

    def test_unterminated_bracket(self):
        result, _, _ = self._ping(b"[2001:db8::7", 6, ('2001:db8::1', 4569, 0, 0))
        self.assertIsNone(result)

    def test_network_unreachable_returns_none(self):
        """No IPv6 route raises OSError on sendto; that is a failed probe, not a crash."""
        with patch.object(_mod.socket, 'getaddrinfo') as mock_gai, \
             patch.object(_mod.socket, 'socket') as mock_socket_class:
            mock_gai.return_value = [(socket.AF_INET6, socket.SOCK_DGRAM, 0, '', ('2001:db8::1', 4569, 0, 0))]
            mock_sock = MagicMock()
            mock_sock.sendto.side_effect = OSError(101, "Network is unreachable")
            mock_socket_class.return_value = mock_sock
            self.assertIsNone(udp_ping("udp://example.com:4569", family=6))
            mock_sock.close.assert_called_once()

    def test_socket_creation_failure_returns_none(self):
        """A kernel without IPv6 cannot create the socket."""
        with patch.object(_mod.socket, 'getaddrinfo') as mock_gai, \
             patch.object(_mod.socket, 'socket', side_effect=OSError(97, "Address family not supported")):
            mock_gai.return_value = [(socket.AF_INET6, socket.SOCK_DGRAM, 0, '', ('2001:db8::1', 4569, 0, 0))]
            self.assertIsNone(udp_ping("udp://example.com:4569", family=6))


class TestIPv6Perception(unittest.TestCase):
    """The -v6 conntest hosts: probes, and IPv6 consensus."""

    def _run(self, http_ips, udp_ips):
        _mod._report = _mod.Report()
        _mod._report.begin_section("public_ip")
        with patch.object(_mod, 'get_remote_ip_http', side_effect=http_ips) as mock_http, \
             patch.object(_mod, 'udp_ping', side_effect=udp_ips) as mock_udp, \
             patch.object(_mod, 'print_element_msg'):
            check_remote_ip_perception()
        self.mock_http, self.mock_udp = mock_http, mock_udp
        return _mod._report.section["findings"]

    @staticmethod
    def by_id(findings, fid):
        return [f for f in findings if f["id"] == fid]

    def test_probes_v6_hosts_with_their_family(self):
        self._run([V4] * 3 + [V6] * 2, [V4] * 3 + [V6] * 2)
        urls = [c.args[0] for c in self.mock_http.call_args_list]
        self.assertEqual(urls[3:], ["https://conntest-east1-v6.allstarlink.org/ip",
                                    "https://conntest-west2-v6.allstarlink.org/ip"])
        udp = [(c.args[0], c.kwargs["family"]) for c in self.mock_udp.call_args_list]
        self.assertEqual(udp, [
            ("udp://conntest-east1.allstarlink.org:4570", 4),
            ("udp://conntest-west1.allstarlink.org:4569", 4),
            ("udp://conntest-west2.allstarlink.org:4569", 4),
            ("udp://conntest-east1-v6.allstarlink.org:4570", 6),
            ("udp://conntest-west2-v6.allstarlink.org:4569", 6),
        ])

    def test_dual_stack_all_ok(self):
        findings = self._run([V4] * 3 + [V6] * 2, [V4] * 3 + [V6] * 2)
        self.assertEqual(self.by_id(findings, "public_ip.http_consensus")[0]["data"], {"ips": [V4]})
        self.assertEqual(self.by_id(findings, "public_ip.iax_consensus")[0]["level"], "ok")
        self.assertEqual(self.by_id(findings, "public_ip.http_iax_match")[0]["level"], "ok")
        v6 = self.by_id(findings, "public_ip.ipv6_consensus")
        self.assertEqual([f["level"] for f in v6], ["ok"])
        self.assertEqual(v6[0]["data"], {"ips": [V6]})
        probes = self.by_id(findings, "public_ip.http_probe") + self.by_id(findings, "public_ip.iax_probe")
        self.assertEqual(sorted(p["data"]["family"] for p in probes), [4] * 6 + [6] * 4)
        self.assertNotIn("warning", [f["level"] for f in findings])

    def test_no_ipv6_is_one_info(self):
        """With no IPv6 at all the IPv6 probes are not listed and nothing warns."""
        findings = self._run([V4] * 3 + NO_V6, [V4] * 3 + NO_V6)
        v6 = self.by_id(findings, "public_ip.ipv6_consensus")
        self.assertEqual([f["level"] for f in v6], ["info"])
        self.assertEqual(v6[0]["data"], {"ips": []})
        self.assertFalse([f for f in findings if f["data"].get("family") == 6])
        self.assertNotIn("warning", [f["level"] for f in findings])

    def test_partial_ipv6_failure_warns(self):
        findings = self._run([V4] * 3 + [V6, None], [V4] * 3 + [V6, V6])
        failed = [f for f in findings if f["data"].get("family") == 6 and f["data"]["ip"] is None]
        self.assertEqual(len(failed), 1)
        self.assertEqual(failed[0]["level"], "warning")
        self.assertEqual(failed[0]["data"]["url"], "https://conntest-west2-v6.allstarlink.org/ip")
        self.assertEqual(self.by_id(findings, "public_ip.ipv6_consensus")[0]["level"], "ok")

    def test_ipv6_udp_blocked_warns_per_probe(self):
        findings = self._run([V4] * 3 + [V6] * 2, [V4] * 3 + NO_V6)
        failed = [f for f in self.by_id(findings, "public_ip.iax_probe") if f["data"]["ip"] is None]
        self.assertEqual([f["data"]["family"] for f in failed], [6, 6])

    def test_ipv6_disagreement_is_warning_not_cgnat_error(self):
        findings = self._run([V4] * 3 + [V6, "2001:db8::6"], [V4] * 3 + [V6] * 2)
        v6 = self.by_id(findings, "public_ip.ipv6_consensus")[0]
        self.assertEqual(v6["level"], "warning")
        self.assertEqual(v6["data"], {"ips": ["2001:db8::5", "2001:db8::6"]})
        # IPv4 consensus is unaffected by the IPv6 addresses
        self.assertEqual(self.by_id(findings, "public_ip.http_consensus")[0]["level"], "ok")


class TestHttpIaxComparison(unittest.TestCase):
    """HTTP and IAX perceived IPs are compared when each has consensus (#198)."""

    def _run(self, http_ips, iax_ips):
        _mod._report = _mod.Report()
        _mod._report.begin_section("public_ip")
        with patch.object(_mod, 'get_remote_ip_http', side_effect=list(http_ips) + NO_V6), \
             patch.object(_mod, 'udp_ping', side_effect=list(iax_ips) + NO_V6), \
             patch.object(_mod, 'print_ok'), \
             patch.object(_mod, 'print_info'), \
             patch.object(_mod, 'print_warning') as mock_warn, \
             patch.object(_mod, 'print_error'):
            check_remote_ip_perception()
        found = [f for f in _mod._report.section["findings"] if f["id"] == "public_ip.http_iax_match"]
        return found, [c.args[0] for c in mock_warn.call_args_list]

    def test_different_ips_warn_cgnat(self):
        found, warnings = self._run(["203.0.113.5"] * 3, ["100.64.1.2"] * 3)
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["level"], "warning")
        self.assertEqual(found[0]["data"], {"http_ip": "203.0.113.5", "iax_ip": "100.64.1.2"})
        self.assertTrue(any("CGNAT" in w for w in warnings))

    def test_same_ip_is_ok(self):
        found, warnings = self._run(["203.0.113.5"] * 3, ["203.0.113.5"] * 3)
        self.assertEqual([f["level"] for f in found], ["ok"])
        self.assertEqual(warnings, [])

    def test_ipv6_http_not_compared(self):
        """The UDP probes are IPv4 only; an IPv6 HTTP address is not a mismatch."""
        found, warnings = self._run(["2001:db8::5"] * 3, ["203.0.113.5"] * 3)
        self.assertEqual([f["level"] for f in found], ["info"])
        self.assertEqual(warnings, [])

    def test_no_comparison_without_consensus(self):
        found, _ = self._run(["203.0.113.5", "203.0.113.6", "203.0.113.5"], ["100.64.1.2"] * 3)
        self.assertEqual(found, [])
        found, _ = self._run(["203.0.113.5"] * 3, [None, None, None])
        self.assertEqual(found, [])


if __name__ == "__main__":
    unittest.main()
