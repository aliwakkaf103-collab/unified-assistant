"""Safe HTTP/HTTPS fetching service with SSRF and DNS-rebinding protection.

Limitations / NOT covered:
- HTTP/2 and HTTP/3 protocols (HTTP/1.1 only).
- HTTP / HTTPS / SOCKS proxies (direct connections to verified IP only).
- IPv6 zone identifiers / scope IDs (e.g. fe80::1%eth0).
- Custom OS-level DNS search domains or /etc/hosts overrides.
- Non-standard IDNA normalization forms.
"""

from __future__ import annotations

import codecs
import http.client
import ipaddress
import re
import socket
import ssl
import time
import typing
import urllib.parse


class UnsafeUrlError(ValueError):
    """Raised when a URL or fetch operation violates safety policies."""

    pass


ALLOWED_SCHEMES: frozenset[str] = frozenset({"http", "https"})
ALLOWED_PORTS: frozenset[int] = frozenset({80, 443, 8080, 8443})
DEFAULT_PORTS: dict[str, int] = {"http": 80, "https": 443}

FORBIDDEN_HOST_SUFFIXES: tuple[str, ...] = (
    ".local",
    ".internal",
    ".localhost",
    ".lan",
    ".home.arpa",
    ".corp",
)
FORBIDDEN_HOST_EXACT: frozenset[str] = frozenset(
    {"localhost", "local", "internal", "lan", "corp"}
)

IPV4_DISALLOWED_NETWORKS: tuple[ipaddress.IPv4Network, ...] = (
    ipaddress.IPv4Network("0.0.0.0/8"),  # Current network / unspecified
    ipaddress.IPv4Network("10.0.0.0/8"),  # Private RFC 1918
    ipaddress.IPv4Network("100.64.0.0/10"),  # CGNAT / Shared Address Space
    ipaddress.IPv4Network("127.0.0.0/8"),  # Loopback
    ipaddress.IPv4Network("169.254.0.0/16"),  # Link-Local (incl. cloud metadata)
    ipaddress.IPv4Network("172.16.0.0/12"),  # Private RFC 1918
    ipaddress.IPv4Network("192.0.0.0/24"),  # IETF Protocol Assignments
    ipaddress.IPv4Network("192.0.2.0/24"),  # TEST-NET-1
    ipaddress.IPv4Network("192.168.0.0/16"),  # Private RFC 1918
    ipaddress.IPv4Network("198.18.0.0/15"),  # Benchmarking
    ipaddress.IPv4Network("198.51.100.0/24"),  # TEST-NET-2
    ipaddress.IPv4Network("203.0.113.0/24"),  # TEST-NET-3
    ipaddress.IPv4Network("224.0.0.0/4"),  # Multicast
    ipaddress.IPv4Network("240.0.0.0/4"),  # Reserved / Future use
    ipaddress.IPv4Network("255.255.255.255/32"),  # Limited Broadcast
)

IPV6_DISALLOWED_NETWORKS: tuple[ipaddress.IPv6Network, ...] = (
    ipaddress.IPv6Network("::/128"),  # Unspecified
    ipaddress.IPv6Network("::1/128"),  # Loopback
    ipaddress.IPv6Network("100::/64"),  # Discard-Only
    ipaddress.IPv6Network("2001:2::/48"),  # Benchmarking
    ipaddress.IPv6Network("2001:db8::/32"),  # Documentation
    ipaddress.IPv6Network("fc00::/7"),  # Unique-Local (ULA)
    ipaddress.IPv6Network("fe80::/10"),  # Link-Local
    ipaddress.IPv6Network("fec0::/10"),  # Site-Local (deprecated)
    ipaddress.IPv6Network("ff00::/8"),  # Multicast
)


def is_public_ipv4(ip: ipaddress.IPv4Address) -> bool:
    """Return True if IPv4 address is globally reachable and public."""
    if not ip.is_global:
        return False
    if (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    ):
        return False
    for net in IPV4_DISALLOWED_NETWORKS:
        if ip in net:
            return False
    return True


def is_public_ipv6(ip: ipaddress.IPv6Address) -> bool:
    """Return True if IPv6 address is globally reachable, public, and wraps no private IPv4."""
    if not ip.is_global:
        return False
    if (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
        or ip.is_site_local
    ):
        return False
    for net in IPV6_DISALLOWED_NETWORKS:
        if ip in net:
            return False

    # 1. IPv4-mapped IPv6 (::ffff:0:0/96)
    if ip.ipv4_mapped:
        if not is_public_ipv4(ip.ipv4_mapped):
            return False

    # 2. IPv4-compatible IPv6 (::/96)
    if ip in ipaddress.IPv6Network("::/96"):
        embedded = ipaddress.IPv4Address(ip.packed[-4:])
        if not is_public_ipv4(embedded):
            return False

    # 3. 6to4 (2002::/16)
    if ip.sixtofour:
        if not is_public_ipv4(ip.sixtofour):
            return False

    # 4. NAT64 Well-Known Prefix (64:ff9b::/96)
    if ip in ipaddress.IPv6Network("64:ff9b::/96"):
        embedded = ipaddress.IPv4Address(ip.packed[-4:])
        if not is_public_ipv4(embedded):
            return False

    # 5. NAT64 Local Prefix (64:ff9b:1::/48)
    if ip in ipaddress.IPv6Network("64:ff9b:1::/48"):
        embedded = ipaddress.IPv4Address(ip.packed[-4:])
        if not is_public_ipv4(embedded):
            return False

    # 6. Teredo (2001::/32)
    if ip in ipaddress.IPv6Network("2001::/32"):
        server_ip = ipaddress.IPv4Address(ip.packed[4:8])
        if not is_public_ipv4(server_ip):
            return False
        client_ip = ipaddress.IPv4Address(bytes(b ^ 0xFF for b in ip.packed[12:16]))
        if not is_public_ipv4(client_ip):
            return False

    # 7. ISATAP
    if ip.packed[8:12] in (b"\x00\x00\x5e\xfe", b"\x02\x00\x5e\xfe"):
        embedded = ipaddress.IPv4Address(ip.packed[12:16])
        if not is_public_ipv4(embedded):
            return False

    return True


def is_public_ip_str(ip_str: str) -> bool:
    """Validate string representation of an IP address."""
    try:
        ip = ipaddress.ip_address(ip_str)
    except ValueError:
        return False
    if isinstance(ip, ipaddress.IPv4Address):
        return is_public_ipv4(ip)
    elif isinstance(ip, ipaddress.IPv6Address):
        return is_public_ipv6(ip)
    return False


def check_host_safety(raw_host: str) -> tuple[str, bool]:
    """Validate host syntax, rejecting non-canonical IPs and forbidden names.

    Returns (cleaned_host, is_ip_literal).
    """
    if not raw_host:
        raise UnsafeUrlError("invalid_host")

    if any(ord(c) < 32 or ord(c) == 127 for c in raw_host) or "\\" in raw_host:
        raise UnsafeUrlError("invalid_host")

    # IPv6 literal in brackets [::1]
    if raw_host.startswith("[") and raw_host.endswith("]"):
        inner = raw_host[1:-1]
        try:
            ip = ipaddress.IPv6Address(inner)
        except ValueError:
            raise UnsafeUrlError("invalid_host")
        if not is_public_ipv6(ip):
            raise UnsafeUrlError("private_ip")
        return inner, True

    # IPv6 without brackets containing colons
    if ":" in raw_host:
        try:
            ip = ipaddress.IPv6Address(raw_host)
        except ValueError:
            raise UnsafeUrlError("invalid_host")
        if not is_public_ipv6(ip):
            raise UnsafeUrlError("private_ip")
        return raw_host, True

    # Reject hex single integer (0x7f000001)
    if re.fullmatch(r"0[xX][0-9a-fA-F]+", raw_host):
        raise UnsafeUrlError("private_ip")

    # Reject decimal single integer (2130706433)
    if re.fullmatch(r"\d+", raw_host):
        raise UnsafeUrlError("private_ip")

    parts = raw_host.split(".")
    is_all_numeric_parts = all(
        re.fullmatch(r"0[xX][0-9a-fA-F]+|\d+", p) for p in parts
    )

    if is_all_numeric_parts:
        # Short forms (127.1, 10.1, 127.0.1)
        if len(parts) != 4:
            raise UnsafeUrlError("private_ip")

        for p in parts:
            if p.startswith(("0x", "0X")):
                raise UnsafeUrlError("private_ip")
            if len(p) > 1 and p.startswith("0"):
                raise UnsafeUrlError("private_ip")
            val = int(p)
            if not (0 <= val <= 255):
                raise UnsafeUrlError("private_ip")

        try:
            ip = ipaddress.IPv4Address(raw_host)
        except ValueError:
            raise UnsafeUrlError("private_ip")

        if not is_public_ipv4(ip):
            raise UnsafeUrlError("private_ip")

        return raw_host, True

    # Domain name checks
    host_lower = raw_host.lower().rstrip(".")
    if host_lower in FORBIDDEN_HOST_EXACT or any(
        host_lower.endswith(suffix) for suffix in FORBIDDEN_HOST_SUFFIXES
    ):
        raise UnsafeUrlError("private_ip")

    try:
        ascii_host = host_lower.encode("idna").decode("ascii")
    except Exception:
        raise UnsafeUrlError("invalid_host")

    labels = ascii_host.split(".")
    for label in labels:
        if not label or len(label) > 63:
            raise UnsafeUrlError("invalid_host")
        if not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?", label):
            raise UnsafeUrlError("invalid_host")

    return ascii_host, False


def default_resolver(host: str, port: int) -> list[str]:
    """Default DNS resolver using socket.getaddrinfo."""
    try:
        infos = socket.getaddrinfo(
            host, port, type=socket.SOCK_STREAM, proto=socket.IPPROTO_TCP
        )
    except socket.gaierror as e:
        raise UnsafeUrlError("dns_error") from e
    except Exception as e:
        raise UnsafeUrlError("dns_error") from e

    ips: list[str] = []
    for _family, _socktype, _proto, _canonname, sockaddr in infos:
        ip = sockaddr[0]
        if ip not in ips:
            ips.append(ip)

    if not ips:
        raise UnsafeUrlError("dns_error")
    return ips


def assert_public_url(url: str, *, resolver=None) -> tuple[str, list[str]]:
    """Return (normalized_url, resolved_public_ips). Raise UnsafeUrlError otherwise.

    resolver(host, port) -> list[str] of IP strings; defaults to socket.getaddrinfo based. Tests inject a fake.
    """
    if not isinstance(url, str):
        raise UnsafeUrlError("invalid_url")

    if "\\" in url or any(ord(c) < 32 or ord(c) == 127 for c in url):
        raise UnsafeUrlError("invalid_url")

    try:
        parsed = urllib.parse.urlsplit(url)
    except Exception as e:
        raise UnsafeUrlError("invalid_url") from e

    if (
        "@" in parsed.netloc
        or parsed.username is not None
        or parsed.password is not None
    ):
        raise UnsafeUrlError("userinfo")

    scheme = parsed.scheme.lower()
    if scheme not in ALLOWED_SCHEMES:
        raise UnsafeUrlError("scheme")

    try:
        port = parsed.port
    except ValueError:
        raise UnsafeUrlError("port")

    if port is None:
        port = DEFAULT_PORTS[scheme]
    elif port not in ALLOWED_PORTS:
        raise UnsafeUrlError("port")

    raw_host = parsed.hostname
    if not raw_host:
        raise UnsafeUrlError("invalid_host")

    cleaned_host, is_literal = check_host_safety(raw_host)

    if is_literal:
        resolved_ips = [cleaned_host]
    else:
        res = resolver if resolver is not None else default_resolver
        try:
            resolved_ips = res(cleaned_host, port)
        except UnsafeUrlError:
            raise
        except Exception as e:
            raise UnsafeUrlError("dns_error") from e

        if not resolved_ips:
            raise UnsafeUrlError("dns_error")

        for ip_str in resolved_ips:
            if not is_public_ip_str(ip_str):
                raise UnsafeUrlError("private_ip")

    host_for_netloc = (
        f"[{cleaned_host}]"
        if ":" in cleaned_host and not cleaned_host.startswith("[")
        else cleaned_host
    )
    if (scheme == "http" and port == 80) or (scheme == "https" and port == 443):
        netloc = host_for_netloc
    else:
        netloc = f"{host_for_netloc}:{port}"

    path = parsed.path if parsed.path else "/"
    normalized_url = urllib.parse.urlunsplit((scheme, netloc, path, parsed.query, ""))

    return normalized_url, resolved_ips


def default_opener(
    ip: str,
    host: str,
    port: int,
    scheme: str,
    path_and_query: str,
    headers: dict[str, str],
    timeout: float,
) -> tuple[int, dict[str, str], typing.Iterator[bytes]]:
    """Default HTTP/HTTPS opener connecting directly to the verified public IP."""
    deadline = time.monotonic() + timeout
    sock = socket.create_connection((ip, port), timeout=timeout)
    if scheme == "https":
        context = ssl.create_default_context()
        sock = context.wrap_socket(sock, server_hostname=host)
        conn = http.client.HTTPSConnection(host, port, timeout=timeout)
    else:
        conn = http.client.HTTPConnection(host, port, timeout=timeout)

    conn.sock = sock
    try:
        conn.request("GET", path_and_query, headers=headers)
        resp = conn.getresponse()
    except Exception:
        conn.close()
        raise

    status = resp.status
    headers_dict = dict(resp.getheaders())

    def body_iter() -> typing.Iterator[bytes]:
        try:
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise UnsafeUrlError("timeout")
                # One recv at most, bounded by the time left, so a trickling server
                # cannot hold the call past the deadline (read(n) would block for n bytes).
                sock.settimeout(remaining)
                chunk = resp.read1(65536)
                if not chunk:
                    break
                yield chunk
        finally:
            conn.close()

    return status, headers_dict, body_iter()


def fetch_text(
    url: str,
    *,
    resolver=None,
    opener=None,
    max_bytes=1_000_000,
    max_redirects=3,
    timeout=10.0,
    allowed_types=(
        "text/html",
        "text/plain",
        "application/json",
        "application/xhtml+xml",
    ),
) -> dict:
    """Return {"url": final_url, "status": int, "content_type": str, "text": str, "truncated": bool}.

    opener(ip, host, port, scheme, path_and_query, headers, timeout) -> (status, headers_dict, body_bytes_iter) is injectable for tests.
    """
    start_time = time.monotonic()
    deadline = start_time + timeout

    current_url = url
    redirect_count = 0
    visited_urls: set[str] = set()
    allowed_mime_types = tuple(t.lower().strip() for t in allowed_types)

    while True:
        if time.monotonic() >= deadline:
            raise UnsafeUrlError("timeout")

        normalized_url, resolved_ips = assert_public_url(
            current_url, resolver=resolver
        )

        if normalized_url in visited_urls:
            raise UnsafeUrlError("redirect_limit")
        visited_urls.add(normalized_url)

        target_ip = resolved_ips[0]

        parsed = urllib.parse.urlsplit(normalized_url)
        scheme = parsed.scheme
        host = parsed.hostname or ""
        port = parsed.port or DEFAULT_PORTS[scheme]
        path = parsed.path if parsed.path else "/"
        path_and_query = f"{path}?{parsed.query}" if parsed.query else path

        host_hdr = (
            host
            if (scheme == "http" and port == 80)
            or (scheme == "https" and port == 443)
            else f"{host}:{port}"
        )
        req_headers = {
            "User-Agent": "A30-Research/1.0",
            "Host": host_hdr,
            "Accept": "*/*",
            "Accept-Encoding": "identity",
            "Connection": "close",
        }

        rem_timeout = deadline - time.monotonic()
        if rem_timeout <= 0:
            raise UnsafeUrlError("timeout")

        op = opener if opener is not None else default_opener
        # Every candidate IP already passed assert_public_url. Try IPv4 first, then the rest:
        # some hosts (Railway) have no IPv6 egress, and one dead address must not fail the fetch.
        candidates = [ip for ip in resolved_ips if ":" not in ip] + [ip for ip in resolved_ips if ":" in ip]
        last_exc: Exception | None = None
        status = 0
        for target_ip in candidates[:4]:
            rem_timeout = deadline - time.monotonic()
            if rem_timeout <= 0:
                raise UnsafeUrlError("timeout")
            try:
                status, resp_headers, body_bytes_iter = op(
                    target_ip, host, port, scheme, path_and_query, req_headers, rem_timeout
                )
                last_exc = None
                break
            except UnsafeUrlError:
                raise
            except Exception as e:
                last_exc = e
        if last_exc is not None:
            if time.monotonic() >= deadline:
                raise UnsafeUrlError("timeout") from last_exc
            raise UnsafeUrlError("http_error") from last_exc

        headers_lower = {str(k).lower(): str(v) for k, v in resp_headers.items()}

        if status in (301, 302, 303, 307, 308):
            location = headers_lower.get("location")
            if location:
                redirect_count += 1
                if redirect_count > max_redirects:
                    raise UnsafeUrlError("redirect_limit")
                current_url = urllib.parse.urljoin(normalized_url, location)
                continue

        ct_raw = headers_lower.get("content-type", "")
        if not ct_raw:
            raise UnsafeUrlError("content_type")

        ct_parts = [p.strip() for p in ct_raw.split(";") if p.strip()]
        if not ct_parts:
            raise UnsafeUrlError("content_type")

        mime_type = ct_parts[0].lower()
        if mime_type not in allowed_mime_types:
            raise UnsafeUrlError("content_type")

        charset = "utf-8"
        for p in ct_parts[1:]:
            if p.lower().startswith("charset="):
                c = p[8:].strip().strip("\"'")
                if c:
                    charset = c
                break

        collected_chunks: list[bytes] = []
        total_bytes = 0
        truncated = False

        it = iter(body_bytes_iter)
        try:
            for chunk in it:
                if time.monotonic() >= deadline:
                    raise UnsafeUrlError("timeout")
                if not chunk:
                    continue
                if not isinstance(chunk, (bytes, bytearray)):
                    chunk = bytes(chunk)

                rem_bytes = max_bytes - total_bytes
                if len(chunk) > rem_bytes:
                    collected_chunks.append(chunk[:rem_bytes])
                    total_bytes += rem_bytes
                    truncated = True
                    break
                else:
                    collected_chunks.append(chunk)
                    total_bytes += len(chunk)
                    if total_bytes == max_bytes:
                        try:
                            next_chunk = next(it)
                            if next_chunk and len(next_chunk) > 0:
                                truncated = True
                        except StopIteration:
                            pass
                        break
        except UnsafeUrlError:
            raise
        except Exception as e:
            if time.monotonic() >= deadline:
                raise UnsafeUrlError("timeout") from e
            raise UnsafeUrlError("http_error") from e

        raw_bytes = b"".join(collected_chunks)

        try:
            codecs.lookup(charset)
            text = raw_bytes.decode(charset, errors="replace")
        except (LookupError, UnicodeDecodeError):
            text = raw_bytes.decode("utf-8", errors="replace")

        return {
            "url": normalized_url,
            "status": int(status),
            "content_type": mime_type,
            "text": text,
            "truncated": truncated,
        }


def fetch_status(url: str, *, resolver=None, opener=None, timeout: float = 5.0) -> int:
    """Return the HTTP status of one GET without following redirects and without reading the body.

    For health monitors that only need a status code. The URL is validated like fetch_text (public IPs
    only, allowed ports) and the connection is pinned to the validated IP. A redirect is reported as its
    3xx status and never followed, so a monitored site cannot bounce the check to an internal address.
    Raises UnsafeUrlError on a blocked URL or a connection failure.
    """
    normalized_url, resolved_ips = assert_public_url(url, resolver=resolver)
    parsed = urllib.parse.urlsplit(normalized_url)
    scheme = parsed.scheme
    host = parsed.hostname or ""
    port = parsed.port or DEFAULT_PORTS[scheme]
    path = parsed.path or "/"
    path_and_query = f"{path}?{parsed.query}" if parsed.query else path
    host_hdr = host if port == DEFAULT_PORTS[scheme] else f"{host}:{port}"
    headers = {
        "User-Agent": "A30-Monitor/1.0",
        "Host": host_hdr,
        "Accept": "*/*",
        "Accept-Encoding": "identity",
        "Connection": "close",
    }
    op = opener if opener is not None else default_opener
    candidates = [ip for ip in resolved_ips if ":" not in ip] + [ip for ip in resolved_ips if ":" in ip]
    last_exc: Exception | None = None
    for ip in candidates[:4]:
        try:
            status, _resp_headers, body_iter = op(ip, host, port, scheme, path_and_query, headers, timeout)
            last_exc = None
            break
        except UnsafeUrlError:
            raise
        except Exception as e:
            last_exc = e
    if last_exc is not None:
        raise UnsafeUrlError("http_error") from last_exc
    close = getattr(body_iter, "close", None)
    if callable(close):
        close()
    return int(status)
