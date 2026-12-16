"""Pinned public page egress safety, with no real sockets or provider reads."""
from email.message import Message
from pathlib import Path
import socket
import ssl
import sys
from unittest.mock import MagicMock, patch

import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'apps/api'))
from app import public_browser_egress as broker  # noqa: E402


def _upstream(status=200, content_type='text/html; charset=utf-8', encoding=None, data=b'<title>Dummy</title>'):
    headers=Message()
    headers['content-type']=content_type
    if encoding:
        headers['content-encoding']=encoding
    headers['location']='https://never-follow.invalid/'
    response=MagicMock(status=status,headers=headers)
    response.getheader.side_effect=lambda key,default=None: headers.get(key,default)
    response.read.return_value=data
    connection=MagicMock()
    connection.getresponse.return_value.__enter__.return_value=response
    return connection,response


def test_only_one_fixed_verified_https_get_and_no_proxy_or_auth(monkeypatch):
    monkeypatch.setenv('HTTPS_PROXY','https://never-use.invalid/')
    monkeypatch.setenv('SSLKEYLOGFILE','/never/use-or-write')
    connection,response=_upstream()
    with patch.object(broker,'_PinnedPublicHTTPS',return_value=connection) as constructor:
        assert broker._exact_get()==b'<title>Dummy</title>'
    constructor.assert_called_once()
    assert constructor.call_args.args==('playwright.dev',443)
    tls=constructor.call_args.kwargs['context']
    assert tls.check_hostname and tls.verify_mode==ssl.CERT_REQUIRED and tls.keylog_filename is None
    connection.request.assert_called_once_with('GET','/docs/intro',headers={
        'Accept':'text/html','Accept-Encoding':'identity', 'User-Agent':'A30 Public Page Read-Only Rehearsal/1.0','Connection':'close'})
    response.read.assert_called_once_with(512*1024+1)
    connection.close.assert_called_once()


@pytest.mark.parametrize('params',[{'status':301},{'status':307},{'status':204},{'content_type':'application/json'},
                                  {'content_type':'text/html; charset=latin1'},{'encoding':'gzip'}])
def test_no_redirect_retry_or_unexpected_response_body(params):
    connection,response=_upstream(**params)
    with patch.object(broker,'_PinnedPublicHTTPS',return_value=connection) as constructor,pytest.raises(OSError):
        broker._exact_get()
    constructor.assert_called_once()
    connection.request.assert_called_once()
    response.read.assert_not_called()
    connection.close.assert_called_once()


@pytest.mark.parametrize('data',[b'',b'x'*(512*1024+1),b'\xff'])
def test_reject_empty_long_or_non_utf8_document(data):
    connection,response=_upstream(data=data)
    with patch.object(broker,'_PinnedPublicHTTPS',return_value=connection),pytest.raises((OSError,UnicodeError)):
        broker._exact_get()
    response.read.assert_called_once_with(512*1024+1)
    connection.request.assert_called_once()


@pytest.mark.parametrize('addresses',[[],[(2,1,6,'',('127.0.0.1',443))],[(2,1,6,'',('8.8.8.8',443)),(2,1,6,'',('172.16.0.2',443))]])
def test_resolver_fails_closed_on_any_private_or_empty_answer(addresses):
    client=broker._PinnedPublicHTTPS(broker.HOST,443)
    with patch.object(socket,'getaddrinfo',return_value=addresses),patch.object(socket,'socket') as sock,pytest.raises(OSError):
        client.connect()
    sock.assert_not_called()


def test_same_resolved_ip_and_tls_host_used_no_second_connection():
    client=broker._PinnedPublicHTTPS(broker.HOST,443,timeout=5,context=MagicMock())
    addresses=[(2,1,6,'',('8.8.8.8',443)),(2,1,6,'',('1.1.1.1',443))]
    with patch.object(socket,'getaddrinfo',return_value=addresses) as dns,patch.object(socket,'socket') as sock:
        client.connect()
    dns.assert_called_once_with('playwright.dev',443,type=socket.SOCK_STREAM,proto=socket.IPPROTO_TCP)
    raw=sock.return_value.__enter__.return_value
    raw.connect.assert_called_once_with(('8.8.8.8',443))
    client._context.wrap_socket.assert_called_once_with(raw,server_hostname='playwright.dev')
