"""The connector talks only to a mock transport here. No token or live site."""
import base64
from dataclasses import asdict, replace
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import patch
import json
from pathlib import Path
import sys
import sqlite3
import socket

import httpx
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[2] / 'apps/api'))
from app.gmail_draft_journey import Binding, Outcome, Preview, Route, validated_draft  # noqa: E402
from test_gmail_draft_review import db, _connect  # noqa: E402, F401
from app.gmail_draft_review import ReviewStatus, open_review, review_status  # noqa: E402
from app.services.gmail_draft_connector import OwnedConnection, _ExactDraftTransport, save_verified_draft  # noqa: E402

COMPOSE = 'https://www.googleapis.com/auth/gmail.compose'
P = Preview('review-fake',Binding('t','u','c','web-auth-test','acct-test'),
            validated_draft('test-to@example.invalid','موعد تجريبي','مرحبا، شو رأيك بكرا؟\n\n'),
            Route.CONNECTOR,'test-from@example.invalid',100,True)
ACCOUNT = OwnedConnection('t','u','acct-test',P.account_address,frozenset({COMPOSE}))


def _approved(conn, provider, *, proposal=P, account=ACCOUNT, **args):
    return save_verified_draft(conn, proposal, args.pop('binding', proposal.binding), connection=account,
                                provider=provider, **({'reviewed_id': proposal.id, 'reviewed_digest': proposal.digest,
                                                       'now': 50, 'direct_explicit_confirmation': True} | args))


@pytest.fixture(autouse=True)
def no_socket_and_fake_proxy(monkeypatch):
    monkeypatch.setenv('HTTPS_PROXY','https://proxy-must-not-be-used.invalid')
    with patch.object(socket.socket,'connect',side_effect=AssertionError('Unexpected live socket')) as net:
        yield
    net.assert_not_called()


def _run(db, *, proposal=P, account=ACCOUNT, anomaly=None, followup=False, provider_factory=httpx.MockTransport, **args):
    history = []
    raw = None

    def provider(request):
        nonlocal raw
        assert request.url.host == 'gmail.googleapis.com'
        assert request.headers['Authorization'] == 'Bearer mock-token-not-live'
        assert 'cookie' not in request.headers and 'x-irrelevant' not in request.headers
        history.append((request.method,request.url.path))
        with _connect(db) as check:
            assert review_status(check,proposal,proposal.binding,now=50) is ReviewStatus.UNVERIFIED
        if history[-1] == ('GET','/gmail/v1/users/me/profile'):
            if anomaly == 'profile_redirect':
                return httpx.Response(307,headers={'Location':'https://not-the-gmail-service.invalid/'})
            return httpx.Response(200,json={'emailAddress':'wrong@example.invalid' if anomaly == 'wrong_profile' else P.account_address})
        if history[-1] == ('POST','/gmail/v1/users/me/drafts'):
            raw = json.loads(request.content)['message']['raw']
            if anomaly == 'transport_details':
                raise RuntimeError('mock-token-not-live private exception details')
            if anomaly == 'post_timeout':
                raise httpx.ReadTimeout('mock exception')
            if anomaly == 'post_redirect':
                return httpx.Response(307,headers={'Location':'https://not-the-gmail-service.invalid/'})
            return httpx.Response(201,json={'id':'../messages/send' if anomaly == 'unsafe_id' else 'fixture-1'})
        if history[-1] == ('GET','/gmail/v1/users/me/drafts/fixture-1'):
            assert request.url.params['format'] == 'raw'
            if anomaly == 'readback_404':
                return httpx.Response(404)
            if anomaly == 'wrong_body':
                mime = base64.urlsafe_b64decode(raw).replace(b'To: test-to@example.invalid',b'To: different@example.invalid')
                raw = base64.urlsafe_b64encode(mime).decode()
            if anomaly == 'injected_recipients':
                mime = base64.urlsafe_b64decode(raw).replace(b'To: test-to@example.invalid',b'To: test-to@example.invalid\r\nBcc: different@example.invalid')
                raw = base64.urlsafe_b64encode(mime).decode()
            return httpx.Response(200,json={'id':'fixture-1','message':{'labelIds':{'no_draft_label': [], 'sent_label': ['DRAFT','SENT'], 'malformed_label': 'DRAFT'}.get(anomaly,['DRAFT']), 'raw':raw}})
        raise AssertionError('Unexpected request')
    with _connect(db) as conn:
        assert open_review(conn,proposal,request_id='request-fixture',now=10)
    received = provider_factory(provider)
    with _connect(db) as conn:
        receipt = _approved(conn,received,proposal=proposal,account=account,**args)
    if followup:
        prior = history[:]
        with _connect(db) as fresh:
            assert _approved(fresh,received,proposal=proposal,account=account,**args).outcome is Outcome.UNKNOWN
            assert history == prior
    return receipt,history


def test_exact_only_one_create_plus_readback(db):
    r, history = _run(db)
    assert r.outcome is Outcome.VERIFIED and r.draft_id == 'fixture-1'
    assert [meth for meth,_ in history] == ['GET','POST','GET']
    assert all('/send' not in path for _,path in history)
    assert 'token' not in str(asdict(ACCOUNT))
    assert 'mock-token' not in str(asdict(r))


@pytest.mark.parametrize('anomaly,n', [('post_timeout',2),('post_redirect',2),('unsafe_id',2),('readback_404',3),
                                     ('wrong_body',3),('injected_recipients',3),('no_draft_label',3),
                                     ('sent_label',3),('malformed_label',3),('transport_details',2)])
def test_unknown_no_second_post_and_no_send(db,anomaly,n):
    r,history = _run(db,anomaly=anomaly,followup=True)
    assert r.outcome is Outcome.UNKNOWN and not r.draft_id and len(history) == n
    assert 'mock-token' not in str(asdict(r))
    assert [method for method,_ in history].count('POST') == 1


@pytest.mark.parametrize('anomaly', ['profile_redirect','wrong_profile'])
def test_wrong_profile_and_redirect_never_write(db,anomaly):
    r,history = _run(db,anomaly=anomaly)
    assert r.outcome is Outcome.NOT_STARTED and len(history) == 1 and history[0][0] == 'GET'


@pytest.mark.parametrize('change', [{'tenant_id':'other'},{'user_id':'other'},{'account_id':'other'},
                                   {'account_address':'other@example.invalid'},{'scopes':frozenset()},
                                   {'scopes':frozenset({COMPOSE,'https://www.googleapis.com/auth/gmail.send'})}])
def test_wrong_connection_never_calls_provider(db,change):
    r,history = _run(db,account=replace(ACCOUNT,**change))
    assert r.outcome is Outcome.NOT_STARTED and not history


@pytest.mark.parametrize('change', [{'synthetic':False},{'route':Route.BROWSER},{'draft':replace(P.draft,recipient='real@example.com')}])
def test_only_local_synthetic_connector_proposals_enter_adapter(db,change):
    r,history = _run(db,proposal=replace(P,**change))
    assert r.outcome is Outcome.NOT_STARTED and not history


@pytest.mark.parametrize('args',[{'direct_explicit_confirmation': False}, {'reviewed_digest': 'wrong'},
                                 {'reviewed_id':'wrong'}, {'now':100}, {'binding':replace(P.binding,context_id='other')}])
def test_no_transport_until_exact_durable_claim(db,args):
    r,history = _run(db,**args)
    assert r.outcome is Outcome.UNKNOWN and history == []


def test_reject_live_transport_even_before_claim(db):
    with httpx.HTTPTransport() as transport:
        r,history = _run(db,provider_factory=lambda _provider: transport)
    assert r.outcome is Outcome.NOT_STARTED and history == []
    with _connect(db) as conn:
        assert review_status(conn,P,P.binding,now=50) is ReviewStatus.PENDING


def test_single_post_across_competing_workers_and_lost_receipt(db,tmp_path):
    outbox = tmp_path/'unsent-synthetic.sqlite3'
    with sqlite3.connect(outbox) as box:
        box.execute('CREATE TABLE unsent (raw TEXT)')
    barrier = Barrier(2)
    with _connect(db) as conn:
        assert open_review(conn,P,request_id='race',now=10)

    def provider(request):
        if request.method == 'GET':
            return httpx.Response(200,json={'emailAddress':P.account_address})
        assert request.method == 'POST' and request.url.path == '/gmail/v1/users/me/drafts'
        with sqlite3.connect(outbox) as box:
            box.execute('INSERT INTO unsent VALUES (?)',(json.loads(request.content)['message']['raw'],))
        raise httpx.ReadTimeout('Save persisted; receipt lost')

    def worker(_):
        with _connect(db) as conn:
            barrier.wait(timeout=5)
            return _approved(conn,httpx.MockTransport(provider)).outcome

    with ThreadPoolExecutor(max_workers=2) as executor:
        assert list(executor.map(worker,range(2))) == [Outcome.UNKNOWN,Outcome.UNKNOWN]
    with _connect(db) as fresh:
        assert review_status(fresh,P,P.binding,now=51) is ReviewStatus.UNVERIFIED
        assert _approved(fresh,httpx.MockTransport(provider)).outcome is Outcome.UNKNOWN
    with sqlite3.connect(outbox) as box:
        assert box.execute('SELECT count(*) FROM unsent').fetchone() == (1,)


def test_transport_denies_unapproved_method_location_body_and_next_operation():
    accepted = []
    base = 'https://gmail.googleapis.com/gmail/v1/users/me'
    body = {'message':{'raw':'fixture-exact'}}
    auth = {'Authorization':'Bearer mock-token-not-live'}

    def provider(req):
        assert 'x-irrelevant' not in req.headers
        accepted.append((req.method,str(req.url)))
        if len(accepted) == 1:
            return httpx.Response(200,json={'emailAddress':P.account_address})
        return httpx.Response(200,json={'id':'expected-only'})

    with httpx.Client(transport=_ExactDraftTransport(httpx.MockTransport(provider),body,P.account_address)) as client:
        for method,url in [('POST',base+'/drafts'),('GET',base+'/messages'),('GET',base+'/profile?extra=yes')]:
            with pytest.raises(httpx.RequestError):
                client.request(method,url,headers=auth)
        with pytest.raises(httpx.RequestError):
            client.get(base+'/profile',headers=auth | {'Host':'elsewhere.invalid'})
        with pytest.raises(httpx.RequestError):
            client.get(base+'/profile',headers=auth | {'Cookie':'not-approved=1'})
        client.get(base+'/profile',headers=auth | {'X-Irrelevant':'not forwarded'})
        for url,other_body in [(base+'/messages/send', body),(base+'/drafts/send', body),
                               (base+'/drafts?alt=media', body),(base.replace('gmail.googleapis.com','elsewhere.invalid')+'/drafts',body),
                               (base+'/drafts',{'message':{'raw':'changed'}})]:
            with pytest.raises(httpx.RequestError):
                client.post(url,headers=auth,json=other_body)
        client.post(base+'/drafts',headers=auth,json=body)
        with pytest.raises(httpx.RequestError):
            client.post(base+'/drafts',headers=auth,json=body)
        with pytest.raises(httpx.RequestError):
            client.get(base+'/drafts/wrong?format=raw',headers=auth)
        client.get(base+'/drafts/expected-only?format=raw',headers=auth)
    assert len(accepted) == 3


def test_transport_itself_blocks_create_when_profile_does_not_match():
    operations = []
    def provider(request):
        operations.append(request.method)
        return httpx.Response(200,json={'emailAddress':'wrong@example.invalid'})
    body = {'message':{'raw':'fixture-exact'}}
    with httpx.Client(transport=_ExactDraftTransport(httpx.MockTransport(provider),body,P.account_address)) as client:
        prefix = 'https://gmail.googleapis.com/gmail/v1/users/me'
        auth = {'Authorization':'Bearer mock-token-not-live'}
        client.get(prefix+'/profile',headers=auth)
        with pytest.raises(httpx.RequestError):
            client.post(prefix+'/drafts',headers=auth,json=body)
    assert operations == ['GET']
