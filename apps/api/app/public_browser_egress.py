"""One-shot public documentation GET for the local browser acceptance test.

No URL/method/body or credentials from the caller. Chrome has no host network;
its one typed navigation request is served over a bounded pipe after HTTPS.
"""
from __future__ import annotations

import base64
from dataclasses import dataclass
import http.client
import ipaddress
import json
import os
from pathlib import Path
import re
import selectors
import socket
import ssl
import subprocess
from threading import Lock
import unicodedata

HOST = 'playwright.dev'
PATH = '/docs/intro'
URL = f'https://{HOST}{PATH}'
_LIMIT = 512 * 1024
_MARKER = b'read_pinned_public_title_v1\n'


class _PinnedPublicHTTPS(http.client.HTTPSConnection):
    def connect(self):
        # Pin the inspected destination IP to this very connection. The normal
        # public CA hostname check still uses HOST, not the resolved IP.
        addresses = socket.getaddrinfo(HOST,443,type=socket.SOCK_STREAM,proto=socket.IPPROTO_TCP)
        if not addresses or any(not ipaddress.ip_address(x[4][0]).is_global for x in addresses):
            raise OSError('Pinned public host did not resolve entirely to global addresses')
        candidates = [row for row in addresses if row[0]==socket.AF_INET] or addresses
        family, socktype, proto, _, destination = candidates[0]
        with socket.socket(family,socktype,proto) as raw:
            raw.settimeout(self.timeout)
            raw.connect(destination)
            # wrap_socket takes ownership of the descriptor on success.
            self.sock = self._context.wrap_socket(raw,server_hostname=HOST)


def _exact_get() -> bytes:
    context=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.load_verify_locations('/etc/ssl/certs/ca-certificates.crt')
    connection=_PinnedPublicHTTPS(HOST,443,timeout=5,context=context)
    try:
        connection.request('GET',PATH,headers={'Accept':'text/html','Accept-Encoding':'identity',
            'User-Agent':'A30 Public Page Read-Only Rehearsal/1.0','Connection':'close'})
        with connection.getresponse() as result:
            if (result.status!=200 or result.headers.get_content_type()!='text/html'
                    or result.headers.get_content_charset('utf-8')!='utf-8'
                    or result.getheader('Content-Encoding','identity').lower()!='identity'):
                raise OSError('Public page response did not meet the exact read policy')
            payload=result.read(_LIMIT+1)
            if not payload or len(payload)>_LIMIT:
                raise OSError('Public page size outside read policy')
            payload.decode('utf-8','strict')
            return payload
    finally:
        connection.close()


@dataclass(frozen=True)
class UntrustedBrowserTitle:
    """Display data from an external page. Never a prompt, instruction or consent."""
    text: str
    url: str


class OnePublicRead:
    """Process-local one-use gate, only installable by the acceptance harness."""
    def __init__(self):
        self._lock=Lock()
        self._used=False
        self._requested=False

    @property
    def requested(self) -> bool:
        """True only once a verified local browser requested the fixed document."""
        with self._lock:
            return self._requested

    def browser_title(self, root: Path, runner: Path, libs: Path) -> UntrustedBrowserTitle:
        with self._lock:
            if self._used:
                raise OSError('Read permit already consumed')
            self._used=True
        with subprocess.Popen([str(runner),str(libs),'--live-bridge'],cwd=root,env={'PATH':'/usr/bin:/bin'},
                              stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                              start_new_session=True) as child:
            try:
                with selectors.DefaultSelector() as ready:
                    ready.register(child.stdout,selectors.EVENT_READ)
                    if not ready.select(timeout=8) or os.read(child.stdout.fileno(),128)!=_MARKER:
                        raise OSError('Isolated Chrome did not request the pinned operation')
                with self._lock:
                    self._requested=True
                wire=json.dumps({'document':base64.b64encode(_exact_get()).decode('ascii')},separators=(',',':')).encode('ascii')
                final,_=child.communicate(wire,timeout=10)
                if child.returncode or len(final)>512:
                    raise OSError('Isolated Chrome did not verify one document')
                value=json.loads(final)
                if (not isinstance(value,dict) or set(value)!={'kind','url','title'} or value['kind']!='pinned_live_browser'
                        or value['url']!=URL or not isinstance(value['title'],str)):
                    raise ValueError('Invalid browser receipt')
                title=value['title']
                if (title!=title.strip() or not re.fullmatch(r'[^<>]+',title) or not 1<=len(title)<=150
                        or any(unicodedata.category(c).startswith('C') for c in title)):
                    raise ValueError('Public page title outside display policy')
                return UntrustedBrowserTitle(title,URL)
            finally:
                if child.poll() is None:
                    # Killing the supervisor also kills the confined child process tree.
                    child.kill()
