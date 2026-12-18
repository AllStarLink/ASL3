"""
Tests for HTTP registration checking functions in bin/asl-node-auth-check.

Coverage:
  - check_http_registration()
  - find_http_registration()
"""

import importlib.machinery
import importlib.util
import os
import unittest
from unittest.mock import patch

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
check_http_registration = _mod.check_http_registration
find_http_registration = _mod.find_http_registration


class TestFindHttpRegistration(unittest.TestCase):
    """Tests for find_http_registration() function."""

    def test_find_http_registration_found(self):
        """Valid HTTP registration output returns correct tuple."""
        http_output = """
Host            Username        Perceived IP:Port  Refresh  State
register.allst  12345           44.15.4.13:4569    104      Registered
register.allst  54321           44.15.4.14:4569    104      Registered
2 HTTP registrations.
        """
        with patch.object(_mod.subprocess, 'check_output', return_value=http_output.strip()):
            host, perceived, state = find_http_registration("12345")
            self.assertEqual(host, "register.allst")
            self.assertEqual(perceived, "44.15.4.13:4569")
            self.assertEqual(state, "Registered")

    def test_find_http_registration_not_found(self):
        """Node not in registry returns None tuple."""
        http_output = """
Host            Username        Perceived IP:Port  Refresh  State
register.allst  54321           44.15.4.14:4569    104      Registered
1 HTTP registrations.
        """
        with patch.object(_mod.subprocess, 'check_output', return_value=http_output.strip()):
            host, perceived, state = find_http_registration("12345")
            self.assertIsNone(host)
            self.assertIsNone(perceived)
            self.assertIsNone(state)

    def test_find_http_registration_command_fails(self):
        """Failed asterisk command returns None tuple."""
        import subprocess as real_subprocess
        with patch.object(_mod.subprocess, 'check_output', side_effect=real_subprocess.CalledProcessError(1, 'asterisk')):
            host, perceived, state = find_http_registration("12345")
            self.assertIsNone(host)
            self.assertIsNone(perceived)
            self.assertIsNone(state)

    def test_find_http_registration_empty_output(self):
        """Empty output (no registrations) returns None tuple."""
        with patch.object(_mod.subprocess, 'check_output', return_value="".strip()):
            host, perceived, state = find_http_registration("12345")
            self.assertIsNone(host)
            self.assertIsNone(perceived)
            self.assertIsNone(state)

    def test_find_http_registration_with_state_multiple_words(self):
        """State value with multiple words is captured correctly."""
        http_output = """
Host            Username        Perceived IP:Port  Refresh  State
register.allst  12345           44.15.4.13:4569    104      Request sent
1 HTTP registrations.
        """
        with patch.object(_mod.subprocess, 'check_output', return_value=http_output.strip()):
            host, perceived, state = find_http_registration("12345")
            self.assertEqual(state, "Request sent")

    def test_find_http_registration_multiple_nodes(self):
        """Multiple registrations are searched correctly."""
        http_output = """
Host            Username        Perceived IP:Port  Refresh  State
register.allst  54321           44.15.4.14:4569    104      Registered
register.allst  12345           44.15.4.13:4569    104      Registered
register.allst  99999           44.15.4.15:4569    104      Registered
3 HTTP registrations.
        """
        with patch.object(_mod.subprocess, 'check_output', return_value=http_output.strip()):
            host, perceived, state = find_http_registration("12345")
            self.assertEqual(host, "register.allst")
            self.assertEqual(perceived, "44.15.4.13:4569")

    def test_find_http_registration_malformed_line_ignored(self):
        """Malformed registration lines with too few columns are ignored."""
        http_output = """
Host            Username        Perceived IP:Port  Refresh  State
register.allst  12345           44.15.4.13:4569
2 HTTP registrations.
        """
        with patch.object(_mod.subprocess, 'check_output', return_value=http_output.strip()):
            host, perceived, state = find_http_registration("12345")
            self.assertIsNone(host)
            self.assertIsNone(perceived)
            self.assertIsNone(state)


class TestCheckHttpRegistration(unittest.TestCase):
    """Tests for check_http_registration() function."""

    def test_check_http_registration_success(self):
        """Successful registration returns True."""
        http_output = """
Host            Username        Perceived IP:Port  Refresh  State
register.allst  12345           44.15.4.13:4569    104      Registered
1 HTTP registrations.
        """
        with patch.object(_mod.subprocess, 'check_output', return_value=http_output.strip()), \
             patch.object(_mod, 'reverse_dns', return_value='register.allstarlink.org'), \
             patch.object(_mod, 'print_ok'), \
             patch.object(_mod, 'print_error'):
            result, _, _ = check_http_registration("12345")
            self.assertTrue(result)

    def test_check_http_registration_not_found(self):
        """Registration not found returns False."""
        http_output = """
1 HTTP registrations.
        """
        with patch.object(_mod.subprocess, 'check_output', return_value=http_output.strip()), \
             patch.object(_mod, 'print_error') as mock_err:
            result, _, _ = check_http_registration("12345")
            self.assertFalse(result)
            mock_err.assert_called_once()

    def test_check_http_registration_not_registered_state(self):
        """Non-registered state returns False."""
        http_output = """
Host            Username        Perceived IP:Port  Refresh  State
register.allst  12345           44.15.4.13:4569    104      Request sent
1 HTTP registrations.
        """
        with patch.object(_mod.subprocess, 'check_output', return_value=http_output.strip()), \
             patch.object(_mod, 'print_error') as mock_err:
            result, _, _ = check_http_registration("12345")
            self.assertFalse(result)
            # Should report the non-Registered state
            error_call = mock_err.call_args_list[0]
            self.assertIn("Request sent", error_call[0][0])

    def test_check_http_registration_prints_ok_messages(self):
        """Successful registration prints OK messages."""
        http_output = """
Host            Username        Perceived IP:Port  Refresh  State
register.allst  12345           44.15.4.13:4569    104      Registered
1 HTTP registrations.
        """
        with patch.object(_mod.subprocess, 'check_output', return_value=http_output.strip()), \
             patch.object(_mod, 'reverse_dns', return_value='register.allstarlink.org'), \
             patch.object(_mod, 'print_ok') as mock_ok:
            check_http_registration("12345")
            # Should have multiple OK messages
            self.assertGreaterEqual(mock_ok.call_count, 2)

    def test_check_http_registration_handles_missing_reghost(self):
        """Missing reverse DNS result is handled gracefully."""
        http_output = """
Host            Username        Perceived IP:Port  Refresh  State
register.allst  12345           44.15.4.13:4569    104      Registered
1 HTTP registrations.
        """
        with patch.object(_mod.subprocess, 'check_output', return_value=http_output.strip()), \
             patch.object(_mod, 'reverse_dns', return_value='No PTR record'), \
             patch.object(_mod, 'print_ok'):
            result, _, _ = check_http_registration("12345")
            # Should still return True even with DNS issues
            self.assertTrue(result)


# "rpt show registrations" as app_rpt 3.11 prints it (FORMAT/FORMAT2 in
# res_rpt_http_registrations.c), with register_dual_stack = yes
_ROW = "%-47.47s  %-10.10s  %-47.47s %8d %s"
_HEAD = "%-47.47s  %-10.10s  %-47.47s %8.8s %s" % ("Host", "Username", "Perceived", "Refresh", "State")
REG4 = ("52.21.169.197:443", "12345", "44.15.4.13:4569", 180, "Registered")
REG6 = ("[2600:1f18:48c1:1500::b:1]:443", "12345", "[2001:db8::13]:4569", 180, "Registered")
REG6_FAILED = ("[2600:1f18:48c1:1500::b:1]:443", "12345", "<Unregistered>", 180, "Not Registered")
REG4_FAILED = ("52.21.169.197:443", "12345", "<Unregistered>", 180, "Not Registered")


def registrations_output(*rows):
    return "\n".join([_HEAD] + [_ROW % r for r in rows] + [f"{len(rows)} HTTP registrations."])


class TestHostPart(unittest.TestCase):

    def test_forms(self):
        self.assertEqual(_mod.host_part("52.21.169.197:443"), "52.21.169.197")
        self.assertEqual(_mod.host_part("[2600:1f18::b:1]:443"), "2600:1f18::b:1")
        self.assertEqual(_mod.host_part("register.allstarlink.org:443"), "register.allstarlink.org")
        self.assertEqual(_mod.host_part("register.allst"), "register.allst")
        self.assertEqual(_mod.host_part("2600:1f18::b:1"), "2600:1f18::b:1")
        self.assertIsNone(_mod.host_part("[2600:1f18::b:1"))


class TestRegistrarMessage(unittest.TestCase):

    def test_with_name(self):
        self.assertEqual(_mod.registrar_message("aws-east1a-register1.allstarlink.org", "52.21.169.197"),
                         "Registered to aws-east1a-register1.allstarlink.org - 52.21.169.197")

    def test_without_name(self):
        self.assertEqual(_mod.registrar_message(None, "2600:1f18::b:1"),
                         "Registered to 2600:1f18::b:1 (no reverse DNS name)")

    def test_with_family(self):
        self.assertEqual(_mod.registrar_message("aws-east1a-register1.allstarlink.org", "52.21.169.197", 4),
                         "Registered over IPv4 to aws-east1a-register1.allstarlink.org - 52.21.169.197")
        self.assertEqual(_mod.registrar_message(None, "2600:1f18::b:1", 6),
                         "Registered over IPv6 to 2600:1f18::b:1 (no reverse DNS name)")


class TestFindHttpRegistrations(unittest.TestCase):

    def test_dual_stack_rows(self):
        out = registrations_output(REG4, REG6, ("52.21.169.197:443", "54321", "44.15.4.14:4569", 180, "Registered"))
        with patch.object(_mod.subprocess, "check_output", return_value=out):
            self.assertEqual(_mod.find_http_registrations("12345"), [
                ("52.21.169.197:443", "44.15.4.13:4569", "Registered"),
                ("[2600:1f18:48c1:1500::b:1]:443", "[2001:db8::13]:4569", "Registered"),
            ])
            # the single-row helper still gives the first
            self.assertEqual(find_http_registration("12345"),
                             ("52.21.169.197:443", "44.15.4.13:4569", "Registered"))

    def test_none_is_empty_list(self):
        with patch.object(_mod.subprocess, "check_output", return_value=registrations_output(REG4)):
            self.assertEqual(_mod.find_http_registrations("99999"), [])

    def test_command_fails_is_empty_list(self):
        import subprocess as real_subprocess
        with patch.object(_mod.subprocess, "check_output",
                          side_effect=real_subprocess.CalledProcessError(1, "asterisk")):
            self.assertEqual(_mod.find_http_registrations("12345"), [])


class TestDualStackHttpRegistration(unittest.TestCase):
    """app_rpt 3.11 register_dual_stack: one registration per address family."""

    def setUp(self):
        self._saved = _mod._report
        _mod._report = _mod.Report()

    def tearDown(self):
        _mod._report = self._saved

    def run_check(self, rows, ipv6="2001:db8::13", names=None):
        names = names or {"52.21.169.197": "aws-east1a-register1.allstarlink.org"}
        with patch.object(_mod.subprocess, "check_output", return_value=registrations_output(*rows)), \
             patch.object(_mod, "reverse_dns", side_effect=lambda ip: names.get(ip)), \
             patch.object(_mod, "print_element_msg"):
            result = check_http_registration("12345", {"ipv4": "44.15.4.13", "ipv6": ipv6})
        self.findings = _mod._report.sections[0]["findings"]
        return result

    def of(self, fid):
        return [f for f in self.findings if f["id"] == fid]

    def test_both_registered(self):
        self.assertEqual(self.run_check([REG4, REG6]), (True, 0, 0))
        states = self.of("node.registration_state")
        self.assertEqual([(f["level"], f["data"]["family"]) for f in states], [("ok", 4), ("ok", 6)])
        self.assertEqual(states[1]["message"], "HTTP registration state over IPv6 is Registered")
        self.assertEqual([f["message"] for f in self.of("node.perceived_address")], [
            "Perceived HTTP IP:PORT over IPv4 for this node is: 44.15.4.13:4569",
            "Perceived HTTP IP:PORT over IPv6 for this node is: [2001:db8::13]:4569"])
        self.assertEqual([f["data"] for f in self.of("node.perceived_address")], [
            {"address": "44.15.4.13:4569", "family": 4},
            {"address": "[2001:db8::13]:4569", "family": 6}])
        registrars = self.of("node.registrar")
        self.assertEqual(registrars[0]["message"],
                         "Registered over IPv4 to aws-east1a-register1.allstarlink.org - 52.21.169.197")
        self.assertEqual(registrars[1]["data"],
                         {"name": None, "ip": "2600:1f18:48c1:1500::b:1", "family": 6})
        self.assertEqual(registrars[1]["message"],
                         "Registered over IPv6 to 2600:1f18:48c1:1500::b:1 (no reverse DNS name)")

    def test_ipv6_failed_with_ipv6_here_is_error(self):
        self.assertEqual(self.run_check([REG4, REG6_FAILED]), (True, 1, 0))
        failed = self.of("node.registration_state")[1]
        self.assertEqual(failed["level"], "error")
        self.assertEqual(failed["data"], {"type": "HTTP", "state": "Not Registered", "family": 6})
        self.assertEqual(len(self.of("node.registrar")), 1)

    def test_ipv6_failed_without_ipv6_here_is_warning(self):
        """The 3.11 sample config turns on register_dual_stack; an IPv4-only home is not an error."""
        self.assertEqual(self.run_check([REG4, REG6_FAILED], ipv6=None), (True, 0, 1))
        failed = self.of("node.registration_state")[1]
        self.assertEqual(failed["level"], "warning")
        self.assertIn("register_dual_stack = no", failed["message"])

    def test_ipv4_failed_ipv6_registered_is_error(self):
        self.assertEqual(self.run_check([REG4_FAILED, REG6]), (True, 1, 0))
        self.assertEqual(self.of("node.registration_state")[0]["level"], "error")

    def test_all_failed_stops(self):
        """No registration at all: the caller counts the one error and stops."""
        self.assertEqual(self.run_check([REG4_FAILED, REG6_FAILED]), (False, 0, 0))
        self.assertEqual([f["level"] for f in self.of("node.registration_state")], ["error", "error"])

    def test_no_public_ips_given(self):
        with patch.object(_mod.subprocess, "check_output", return_value=registrations_output(REG4, REG6_FAILED)), \
             patch.object(_mod, "reverse_dns", return_value=None), \
             patch.object(_mod, "print_element_msg"):
            self.assertEqual(check_http_registration("12345"), (True, 0, 1))


if __name__ == '__main__':
    unittest.main()
