"""Unit tests for safe_fetch module. All offline, using injected resolvers and openers."""

import socket
import sys
import threading
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "apps/api") not in sys.path:
    sys.path.insert(0, str(ROOT / "apps/api"))

from app.services.safe_fetch import (  # noqa: E402
    UnsafeUrlError,
    assert_public_url,
    default_opener,
    fetch_status,
    fetch_text,
)


class TestAddressClasses(unittest.TestCase):
    """Test rejection of all non-public IPv4 and IPv6 address ranges."""

    def test_public_ipv4_allowed(self):
        url, ips = assert_public_url("http://93.184.216.34/")
        self.assertEqual(url, "http://93.184.216.34/")
        self.assertEqual(ips, ["93.184.216.34"])

    def test_public_ipv6_allowed(self):
        url, ips = assert_public_url("http://[2606:4700:4700::1111]/")
        self.assertEqual(url, "http://[2606:4700:4700::1111]/")
        self.assertEqual(ips, ["2606:4700:4700::1111"])

    def test_loopback_ipv4_127_0_0_1(self):
        with self.assertRaises(UnsafeUrlError) as ctx:
            assert_public_url("http://127.0.0.1/")
        self.assertEqual(str(ctx.exception), "private_ip")

    def test_loopback_ipv4_range(self):
        with self.assertRaises(UnsafeUrlError) as ctx:
            assert_public_url("http://127.254.1.2/")
        self.assertEqual(str(ctx.exception), "private_ip")

    def test_loopback_ipv6(self):
        with self.assertRaises(UnsafeUrlError) as ctx:
            assert_public_url("http://[::1]/")
        self.assertEqual(str(ctx.exception), "private_ip")

    def test_private_rfc1918_10(self):
        with self.assertRaises(UnsafeUrlError) as ctx:
            assert_public_url("http://10.0.0.1/")
        self.assertEqual(str(ctx.exception), "private_ip")

    def test_private_rfc1918_172(self):
        with self.assertRaises(UnsafeUrlError) as ctx:
            assert_public_url("http://172.16.0.1/")
        self.assertEqual(str(ctx.exception), "private_ip")

    def test_private_rfc1918_192(self):
        with self.assertRaises(UnsafeUrlError) as ctx:
            assert_public_url("http://192.168.1.1/")
        self.assertEqual(str(ctx.exception), "private_ip")

    def test_link_local_ipv4_cloud_metadata(self):
        with self.assertRaises(UnsafeUrlError) as ctx:
            assert_public_url("http://169.254.169.254/latest/meta-data")
        self.assertEqual(str(ctx.exception), "private_ip")

    def test_link_local_ipv6(self):
        with self.assertRaises(UnsafeUrlError) as ctx:
            assert_public_url("http://[fe80::1]/")
        self.assertEqual(str(ctx.exception), "private_ip")

    def test_cgnat_100_64(self):
        with self.assertRaises(UnsafeUrlError) as ctx:
            assert_public_url("http://100.64.0.1/")
        self.assertEqual(str(ctx.exception), "private_ip")

    def test_multicast_ipv4(self):
        with self.assertRaises(UnsafeUrlError) as ctx:
            assert_public_url("http://224.0.0.1/")
        self.assertEqual(str(ctx.exception), "private_ip")

    def test_multicast_ipv6(self):
        with self.assertRaises(UnsafeUrlError) as ctx:
            assert_public_url("http://[ff02::1]/")
        self.assertEqual(str(ctx.exception), "private_ip")

    def test_reserved_ipv4_240(self):
        with self.assertRaises(UnsafeUrlError) as ctx:
            assert_public_url("http://240.0.0.1/")
        self.assertEqual(str(ctx.exception), "private_ip")

    def test_broadcast_ipv4(self):
        with self.assertRaises(UnsafeUrlError) as ctx:
            assert_public_url("http://255.255.255.255/")
        self.assertEqual(str(ctx.exception), "private_ip")

    def test_unspecified_ipv4(self):
        with self.assertRaises(UnsafeUrlError) as ctx:
            assert_public_url("http://0.0.0.0/")
        self.assertEqual(str(ctx.exception), "private_ip")

    def test_unspecified_ipv6(self):
        with self.assertRaises(UnsafeUrlError) as ctx:
            assert_public_url("http://[::]/")
        self.assertEqual(str(ctx.exception), "private_ip")

    def test_unique_local_ipv6_ula(self):
        with self.assertRaises(UnsafeUrlError) as ctx:
            assert_public_url("http://[fc00::1]/")
        self.assertEqual(str(ctx.exception), "private_ip")

        with self.assertRaises(UnsafeUrlError) as ctx:
            assert_public_url("http://[fd12:3456:789a::1]/")
        self.assertEqual(str(ctx.exception), "private_ip")


class TestIPv6TransitionMechanisms(unittest.TestCase):
    """Test IPv6 transition forms that embed private or loopback IPv4 addresses."""

    def test_ipv4_mapped_ipv6_loopback(self):
        with self.assertRaises(UnsafeUrlError) as ctx:
            assert_public_url("http://[::ffff:127.0.0.1]/")
        self.assertEqual(str(ctx.exception), "private_ip")

    def test_ipv4_mapped_ipv6_private(self):
        with self.assertRaises(UnsafeUrlError) as ctx:
            assert_public_url("http://[::ffff:10.0.0.1]/")
        self.assertEqual(str(ctx.exception), "private_ip")

    def test_ipv4_mapped_ipv6_metadata(self):
        with self.assertRaises(UnsafeUrlError) as ctx:
            assert_public_url("http://[::ffff:169.254.169.254]/")
        self.assertEqual(str(ctx.exception), "private_ip")

    def test_ipv4_compatible_ipv6(self):
        with self.assertRaises(UnsafeUrlError) as ctx:
            assert_public_url("http://[::127.0.0.1]/")
        self.assertEqual(str(ctx.exception), "private_ip")

    def test_6to4_ipv6_private(self):
        with self.assertRaises(UnsafeUrlError) as ctx:
            assert_public_url("http://[2002:7f00:0001::]/")
        self.assertEqual(str(ctx.exception), "private_ip")

    def test_nat64_ipv6_private(self):
        with self.assertRaises(UnsafeUrlError) as ctx:
            assert_public_url("http://[64:ff9b::127.0.0.1]/")
        self.assertEqual(str(ctx.exception), "private_ip")

    def test_nat64_metadata(self):
        with self.assertRaises(UnsafeUrlError) as ctx:
            assert_public_url("http://[64:ff9b::169.254.169.254]/")
        self.assertEqual(str(ctx.exception), "private_ip")


class TestNonCanonicalIPv4Literals(unittest.TestCase):
    """Test rejection of decimal, hex, octal, and short-form IPv4 representations."""

    def test_decimal_integer_ip(self):
        with self.assertRaises(UnsafeUrlError) as ctx:
            assert_public_url("http://2130706433/")
        self.assertEqual(str(ctx.exception), "private_ip")

    def test_hex_integer_ip(self):
        with self.assertRaises(UnsafeUrlError) as ctx:
            assert_public_url("http://0x7f000001/")
        self.assertEqual(str(ctx.exception), "private_ip")

    def test_dotted_hex_ip(self):
        with self.assertRaises(UnsafeUrlError) as ctx:
            assert_public_url("http://0x7f.0.0.1/")
        self.assertEqual(str(ctx.exception), "private_ip")

    def test_octal_dotted_ip(self):
        with self.assertRaises(UnsafeUrlError) as ctx:
            assert_public_url("http://0177.0.0.1/")
        self.assertEqual(str(ctx.exception), "private_ip")

    def test_octal_single_number_ip(self):
        with self.assertRaises(UnsafeUrlError) as ctx:
            assert_public_url("http://017700000001/")
        self.assertEqual(str(ctx.exception), "private_ip")

    def test_short_form_ip_2_parts(self):
        with self.assertRaises(UnsafeUrlError) as ctx:
            assert_public_url("http://127.1/")
        self.assertEqual(str(ctx.exception), "private_ip")

    def test_short_form_ip_3_parts(self):
        with self.assertRaises(UnsafeUrlError) as ctx:
            assert_public_url("http://127.0.1/")
        self.assertEqual(str(ctx.exception), "private_ip")

    def test_short_form_ip_10_1(self):
        with self.assertRaises(UnsafeUrlError) as ctx:
            assert_public_url("http://10.1/")
        self.assertEqual(str(ctx.exception), "private_ip")


class TestForbiddenHostnames(unittest.TestCase):
    """Test rejection of special and internal hostname suffixes."""

    def test_localhost(self):
        with self.assertRaises(UnsafeUrlError) as ctx:
            assert_public_url("http://localhost/")
        self.assertEqual(str(ctx.exception), "private_ip")

    def test_subdomain_localhost(self):
        with self.assertRaises(UnsafeUrlError) as ctx:
            assert_public_url("http://app.localhost/")
        self.assertEqual(str(ctx.exception), "private_ip")

    def test_dot_local(self):
        with self.assertRaises(UnsafeUrlError) as ctx:
            assert_public_url("http://printer.local/")
        self.assertEqual(str(ctx.exception), "private_ip")

    def test_dot_internal(self):
        with self.assertRaises(UnsafeUrlError) as ctx:
            assert_public_url("http://database.internal/")
        self.assertEqual(str(ctx.exception), "private_ip")

    def test_internal_exact(self):
        with self.assertRaises(UnsafeUrlError) as ctx:
            assert_public_url("http://internal/")
        self.assertEqual(str(ctx.exception), "private_ip")


class TestUrlValidation(unittest.TestCase):
    """Test validation of schemes, ports, userinfo, and malformed inputs."""

    def test_userinfo_rejected(self):
        with self.assertRaises(UnsafeUrlError) as ctx:
            assert_public_url("http://user:pass@example.com/")
        self.assertEqual(str(ctx.exception), "userinfo")

    def test_userinfo_without_password_rejected(self):
        with self.assertRaises(UnsafeUrlError) as ctx:
            assert_public_url("http://admin@example.com/")
        self.assertEqual(str(ctx.exception), "userinfo")

    def test_disallowed_schemes(self):
        for bad_scheme in (
            "ftp://example.com/",
            "file:///etc/passwd",
            "gopher://example.com/",
            "data:text/html,test",
            "javascript:alert(1)",
        ):
            with self.subTest(scheme=bad_scheme):
                with self.assertRaises(UnsafeUrlError) as ctx:
                    assert_public_url(bad_scheme)
                self.assertEqual(str(ctx.exception), "scheme")

    def test_disallowed_ports(self):
        for bad_port in (21, 22, 25, 8000, 3000, 8888):
            with self.subTest(port=bad_port):
                with self.assertRaises(UnsafeUrlError) as ctx:
                    assert_public_url(f"http://example.com:{bad_port}/")
                self.assertEqual(str(ctx.exception), "port")

    def test_allowed_ports(self):
        fake_res = lambda h, p: ["93.184.216.34"]
        for port in (80, 443, 8080, 8443):
            with self.subTest(port=port):
                scheme = "https" if port in (443, 8443) else "http"
                url, ips = assert_public_url(
                    f"{scheme}://example.com:{port}/", resolver=fake_res
                )
                self.assertEqual(ips, ["93.184.216.34"])

    def test_backslashes_rejected(self):
        with self.assertRaises(UnsafeUrlError) as ctx:
            assert_public_url("http://example.com\\test")
        self.assertEqual(str(ctx.exception), "invalid_url")

    def test_control_characters_rejected(self):
        with self.assertRaises(UnsafeUrlError) as ctx:
            assert_public_url("http://example.com/\r\ntest")
        self.assertEqual(str(ctx.exception), "invalid_url")

    def test_empty_host_rejected(self):
        with self.assertRaises(UnsafeUrlError) as ctx:
            assert_public_url("http:///path")
        self.assertEqual(str(ctx.exception), "invalid_host")


class TestDnsResolution(unittest.TestCase):
    """Test DNS resolution safety and rejection of mixed IP results."""

    def test_single_public_ip_resolution(self):
        fake_res = lambda h, p: ["93.184.216.34"]
        url, ips = assert_public_url("http://example.com/", resolver=fake_res)
        self.assertEqual(url, "http://example.com/")
        self.assertEqual(ips, ["93.184.216.34"])

    def test_multiple_public_ips_resolution(self):
        fake_res = lambda h, p: ["93.184.216.34", "93.184.216.35"]
        url, ips = assert_public_url("http://example.com/", resolver=fake_res)
        self.assertEqual(ips, ["93.184.216.34", "93.184.216.35"])

    def test_mixed_public_and_private_resolution_rejected(self):
        fake_res = lambda h, p: ["93.184.216.34", "10.0.0.1"]
        with self.assertRaises(UnsafeUrlError) as ctx:
            assert_public_url("http://mixed.example.com/", resolver=fake_res)
        self.assertEqual(str(ctx.exception), "private_ip")

    def test_mixed_public_and_loopback_ipv6_rejected(self):
        fake_res = lambda h, p: ["2606:4700:4700::1111", "::1"]
        with self.assertRaises(UnsafeUrlError) as ctx:
            assert_public_url("http://mixed6.example.com/", resolver=fake_res)
        self.assertEqual(str(ctx.exception), "private_ip")

    def test_empty_dns_resolution_rejected(self):
        fake_res = lambda h, p: []
        with self.assertRaises(UnsafeUrlError) as ctx:
            assert_public_url("http://nxdomain.example.com/", resolver=fake_res)
        self.assertEqual(str(ctx.exception), "dns_error")


class TestFetchTextBasic(unittest.TestCase):
    """Test fetch_text operation with mock opener and headers inspection."""

    def test_fetch_text_html_success(self):
        fake_res = lambda h, p: ["93.184.216.34"]

        def fake_opener(ip, host, port, scheme, path, headers, timeout):
            self.assertEqual(ip, "93.184.216.34")
            self.assertEqual(headers["User-Agent"], "A30-Research/1.0")
            self.assertNotIn("Cookie", headers)
            self.assertNotIn("Authorization", headers)
            return 200, {"content-type": "text/html; charset=utf-8"}, [b"<html>OK</html>"]

        res = fetch_text(
            "http://example.com/", resolver=fake_res, opener=fake_opener
        )
        self.assertEqual(res["url"], "http://example.com/")
        self.assertEqual(res["status"], 200)
        self.assertEqual(res["content_type"], "text/html")
        self.assertEqual(res["text"], "<html>OK</html>")
        self.assertFalse(res["truncated"])

    def test_fetch_text_json_success(self):
        fake_res = lambda h, p: ["93.184.216.34"]
        fake_opener = lambda *args: (
            200,
            {"content-type": "application/json"},
            [b'{"status": "ok"}'],
        )
        res = fetch_text(
            "http://example.com/api", resolver=fake_res, opener=fake_opener
        )
        self.assertEqual(res["content_type"], "application/json")
        self.assertEqual(res["text"], '{"status": "ok"}')


class TestFetchTextRedirects(unittest.TestCase):
    """Test safe redirect following, limits, loops, and relative path resolution."""

    def test_redirect_to_public_url(self):
        fake_res = lambda h, p: ["93.184.216.34"]
        step = 0

        def fake_opener(ip, host, port, scheme, path, headers, timeout):
            nonlocal step
            step += 1
            if step == 1:
                return (
                    302,
                    {"location": "http://example.com/final", "content-type": "text/html"},
                    [],
                )
            return 200, {"content-type": "text/html"}, [b"Final Page"]

        res = fetch_text(
            "http://example.com/start", resolver=fake_res, opener=fake_opener
        )
        self.assertEqual(res["url"], "http://example.com/final")
        self.assertEqual(res["text"], "Final Page")

    def test_relative_redirect_resolution(self):
        fake_res = lambda h, p: ["93.184.216.34"]
        step = 0

        def fake_opener(ip, host, port, scheme, path, headers, timeout):
            nonlocal step
            step += 1
            if step == 1:
                return 301, {"location": "/relative/page", "content-type": "text/html"}, []
            return 200, {"content-type": "text/html"}, [b"Relative Success"]

        res = fetch_text(
            "http://example.com/base/index", resolver=fake_res, opener=fake_opener
        )
        self.assertEqual(res["url"], "http://example.com/relative/page")
        self.assertEqual(res["text"], "Relative Success")

    def test_redirect_to_private_ip_rejected(self):
        fake_res = lambda h, p: ["93.184.216.34"]
        fake_opener = lambda *args: (
            302,
            {"location": "http://127.0.0.1/admin", "content-type": "text/html"},
            [],
        )
        with self.assertRaises(UnsafeUrlError) as ctx:
            fetch_text(
                "http://example.com/start", resolver=fake_res, opener=fake_opener
            )
        self.assertEqual(str(ctx.exception), "private_ip")

    def test_redirect_loop_detected(self):
        fake_res = lambda h, p: ["93.184.216.34"]
        step = 0

        def fake_opener(ip, host, port, scheme, path, headers, timeout):
            nonlocal step
            step += 1
            if step % 2 == 1:
                return 302, {"location": "http://example.com/b", "content-type": "text/html"}, []
            return 302, {"location": "http://example.com/a", "content-type": "text/html"}, []

        with self.assertRaises(UnsafeUrlError) as ctx:
            fetch_text("http://example.com/a", resolver=fake_res, opener=fake_opener)
        self.assertEqual(str(ctx.exception), "redirect_limit")

    def test_redirect_limit_exceeded(self):
        fake_res = lambda h, p: ["93.184.216.34"]
        step = 0

        def fake_opener(ip, host, port, scheme, path, headers, timeout):
            nonlocal step
            step += 1
            return 302, {"location": f"http://example.com/step{step}", "content-type": "text/html"}, []

        with self.assertRaises(UnsafeUrlError) as ctx:
            fetch_text(
                "http://example.com/step0",
                resolver=fake_res,
                opener=fake_opener,
                max_redirects=3,
            )
        self.assertEqual(str(ctx.exception), "redirect_limit")


class TestFetchTextStreamingAndTimeout(unittest.TestCase):
    """Test body truncation and wall-clock timeout enforcement."""

    def test_oversized_body_truncated(self):
        fake_res = lambda h, p: ["93.184.216.34"]
        fake_opener = lambda *args: (
            200,
            {"content-type": "text/plain"},
            [b"1234567890" * 10],
        )
        res = fetch_text(
            "http://example.com/",
            resolver=fake_res,
            opener=fake_opener,
            max_bytes=25,
        )
        self.assertTrue(res["truncated"])
        self.assertEqual(len(res["text"]), 25)
        self.assertEqual(res["text"], "1234567890123456789012345")

    def test_exact_max_bytes_not_truncated(self):
        fake_res = lambda h, p: ["93.184.216.34"]
        fake_opener = lambda *args: (
            200,
            {"content-type": "text/plain"},
            [b"12345"],
        )
        res = fetch_text(
            "http://example.com/",
            resolver=fake_res,
            opener=fake_opener,
            max_bytes=5,
        )
        self.assertFalse(res["truncated"])
        self.assertEqual(res["text"], "12345")

    def test_slow_body_timeout_enforced(self):
        fake_res = lambda h, p: ["93.184.216.34"]

        def slow_iter():
            yield b"start"
            time.sleep(0.08)
            yield b"end"

        fake_opener = lambda *args: (200, {"content-type": "text/plain"}, slow_iter())
        with self.assertRaises(UnsafeUrlError) as ctx:
            fetch_text(
                "http://example.com/",
                resolver=fake_res,
                opener=fake_opener,
                timeout=0.03,
            )
        self.assertEqual(str(ctx.exception), "timeout")


class TestContentTypeAndCharset(unittest.TestCase):
    """Test content type enforcement and charset decoding fallbacks."""

    def test_disallowed_content_type_rejected(self):
        fake_res = lambda h, p: ["93.184.216.34"]
        fake_opener = lambda *args: (
            200,
            {"content-type": "application/octet-stream"},
            [b"binary"],
        )
        with self.assertRaises(UnsafeUrlError) as ctx:
            fetch_text(
                "http://example.com/", resolver=fake_res, opener=fake_opener
            )
        self.assertEqual(str(ctx.exception), "content_type")

    def test_missing_content_type_rejected(self):
        fake_res = lambda h, p: ["93.184.216.34"]
        fake_opener = lambda *args: (200, {}, [b"text"])
        with self.assertRaises(UnsafeUrlError) as ctx:
            fetch_text(
                "http://example.com/", resolver=fake_res, opener=fake_opener
            )
        self.assertEqual(str(ctx.exception), "content_type")

    def test_declared_charset_iso_8859_1(self):
        fake_res = lambda h, p: ["93.184.216.34"]
        fake_opener = lambda *args: (
            200,
            {"content-type": "text/html; charset=iso-8859-1"},
            [b"H\xe9llo"],
        )
        res = fetch_text(
            "http://example.com/", resolver=fake_res, opener=fake_opener
        )
        self.assertEqual(res["text"], "Héllo")

    def test_invalid_charset_fallback_to_utf8_replace(self):
        fake_res = lambda h, p: ["93.184.216.34"]
        fake_opener = lambda *args: (
            200,
            {"content-type": "text/html; charset=unknown-encoding-xyz"},
            [b"Hello \xff World"],
        )
        res = fetch_text(
            "http://example.com/", resolver=fake_res, opener=fake_opener
        )
        self.assertIn("Hello ", res["text"])
        self.assertIn("\ufffd", res["text"])


class TestDnsRebinding(unittest.TestCase):
    """Test DNS rebinding mitigation ensuring connection to checked IP only."""

    def test_dns_rebinding_connects_to_first_checked_ip(self):
        resolve_count = 0

        def rebinding_resolver(host, port):
            nonlocal resolve_count
            resolve_count += 1
            if resolve_count == 1:
                return ["93.184.216.34"]
            return ["127.0.0.1"]

        opener_called_ips = []

        def tracking_opener(ip, host, port, scheme, path, headers, timeout):
            opener_called_ips.append(ip)
            return 200, {"content-type": "text/html"}, [b"Safe Rebinding Protected"]

        res = fetch_text(
            "http://rebind.example.com/",
            resolver=rebinding_resolver,
            opener=tracking_opener,
        )
        self.assertEqual(res["status"], 200)
        self.assertEqual(resolve_count, 1)
        self.assertEqual(opener_called_ips, ["93.184.216.34"])



class SlowlorisTest(unittest.TestCase):
    """Added by the A30 gate: the generated opener blocked in read(65536) and ignored the deadline."""

    def test_trickling_body_stops_at_deadline(self):
        srv = socket.socket()
        srv.bind(("127.0.0.1", 0))
        srv.listen(1)
        port = srv.getsockname()[1]

        def serve():
            conn, _ = srv.accept()
            conn.recv(4096)
            conn.sendall(
                b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\n"
                b"Content-Length: 1000000\r\n\r\n"
            )
            for _ in range(40):
                try:
                    conn.sendall(b"x")
                except OSError:
                    break
                time.sleep(0.25)
            conn.close()

        threading.Thread(target=serve, daemon=True).start()
        start = time.monotonic()
        with self.assertRaises(UnsafeUrlError) as ctx:
            fetch_text(
                "http://example.com/",
                resolver=lambda h, p: ["93.184.216.34"],
                opener=lambda ip, h, p, s, pq, hd, to: default_opener(
                    "127.0.0.1", h, port, s, pq, hd, to
                ),
                timeout=1.5,
            )
        elapsed = time.monotonic() - start
        srv.close()
        self.assertEqual(str(ctx.exception), "timeout")
        self.assertLess(elapsed, 3.0)


class GateAdversarialTest(unittest.TestCase):
    def _blocked(self, url):
        with self.assertRaises(UnsafeUrlError):
            assert_public_url(url, resolver=lambda h, p: ["93.184.216.34"])

    def test_metadata_and_loopback_literals(self):
        for u in (
            "http://169.254.169.254/latest/meta-data/",
            "http://[::1]/",
            "http://[::ffff:127.0.0.1]/",
            "http://[::ffff:169.254.169.254]/",
            "http://[64:ff9b::7f00:1]/",
            "http://[2002:7f00:1::]/",
            "http://0x7f.0.0.1/",
            "http://2130706433/",
            "http://127.1/",
            "http://0177.0.0.1/",
            "http://localhost./",
            "http://foo.localhost/",
            "file:///etc/passwd",
            "http://example.com:22/",
            "http://user@example.com/",
        ):
            with self.subTest(u=u):
                self._blocked(u)

    def test_redirect_to_internal_is_blocked(self):
        def opener(ip, h, p, s, pq, hd, to):
            return 302, {"Location": "http://169.254.169.254/"}, iter([b""])

        with self.assertRaises(UnsafeUrlError) as ctx:
            fetch_text(
                "http://example.com/",
                resolver=lambda h, p: ["93.184.216.34"],
                opener=opener,
            )
        self.assertEqual(str(ctx.exception), "private_ip")

    def test_redirect_loop_is_limited(self):
        def opener(ip, h, p, s, pq, hd, to):
            return 302, {"Location": "/next"}, iter([b""])

        with self.assertRaises(UnsafeUrlError):
            fetch_text(
                "http://example.com/",
                resolver=lambda h, p: ["93.184.216.34"],
                opener=opener,
            )

    def test_mixed_dns_answer_with_one_private_ip_is_blocked(self):
        with self.assertRaises(UnsafeUrlError):
            assert_public_url(
                "http://example.com/",
                resolver=lambda h, p: ["93.184.216.34", "10.0.0.5"],
            )


class FetchStatusTest(unittest.TestCase):
    PUBLIC = staticmethod(lambda h, p: ["93.184.216.34"])

    def test_returns_status_and_pins_ip(self):
        seen = []

        def opener(ip, h, p, s, pq, hd, to):
            seen.append(ip)
            return 503, {}, iter([b"body"])

        self.assertEqual(fetch_status("http://example.com/x", resolver=self.PUBLIC, opener=opener), 503)
        self.assertEqual(seen, ["93.184.216.34"])

    def test_redirect_is_reported_not_followed(self):
        calls = []

        def opener(ip, h, p, s, pq, hd, to):
            calls.append(ip)
            return 302, {"Location": "http://169.254.169.254/"}, iter([b""])

        self.assertEqual(fetch_status("http://example.com/", resolver=self.PUBLIC, opener=opener), 302)
        self.assertEqual(len(calls), 1)

    def test_blocked_targets_never_reach_the_opener(self):
        def opener(*a):
            raise AssertionError("opener must not be called")

        for u in ("http://169.254.169.254/", "http://[::ffff:127.0.0.1]/", "http://localhost/", "file:///etc/passwd"):
            with self.subTest(u=u), self.assertRaises(UnsafeUrlError):
                fetch_status(u, resolver=self.PUBLIC, opener=opener)

    def test_rebinding_resolver_is_asked_once(self):
        n = {"c": 0}

        def resolver(h, p):
            n["c"] += 1
            return ["93.184.216.34"] if n["c"] == 1 else ["127.0.0.1"]

        got = []

        def opener(ip, h, p, s, pq, hd, to):
            got.append(ip)
            return 200, {}, iter([])

        fetch_status("http://rebind.example.com/", resolver=resolver, opener=opener)
        self.assertEqual((n["c"], got), (1, ["93.184.216.34"]))


class MonitorDefaultFetchTest(unittest.TestCase):
    def test_internal_targets_report_unreachable_without_any_connection(self):
        from unittest import mock

        from app.services import monitors

        with mock.patch("socket.create_connection", side_effect=AssertionError("no connection allowed")):
            for u in (
                "http://169.254.169.254/latest/meta-data/",
                "http://127.0.0.1:8080/",
                "http://[::ffff:10.0.0.1]/",
                "http://localhost/",
                "ftp://example.com/",
            ):
                with self.subTest(u=u):
                    self.assertEqual(monitors.default_fetch(u), 0)

if __name__ == "__main__":
    unittest.main()
