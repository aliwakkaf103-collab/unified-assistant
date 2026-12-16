"""The connector talks only to a mock transport here. No token or live site."""
import base64
from dataclasses import replace
import json
from pathlib import Path
import sys

import httpx
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[2] / 'apps/api'))
from app.gmail_draft_journey import Binding, Outcome, Preview, Route, validated_draft  # noqa: E402
from app.gmail_draft_review import ClaimedReview  # noqa: E402
from app.services.gmail_draft_connector import OwnedConnection, save_verified_draft  # noqa: E402

COMPOSE = 'https://www.googleapis.com/auth/gmail.compose'
P = Preview('review-fake',Binding('t','u','c','web-auth-test','acct-test'),
            validated_draft('test-to@example.invalid','موعد تجريبي','مرحبا، شو رأيك بكرا؟\n\n'),
            Route.CONNECTOR,'test-from@example.invalid',1000,False)
CLAIM = ClaimedReview(P,'claim-fake')
ACCOUNT = OwnedConnection('t','u','acct-test',P.account_address,frozenset({COMPOSE}),'mock-token-not-live')


def _run(*, claim=CLAIM, account=ACCOUNT, anomaly=None):
    history = []
    raw = None

    def provider(request):
        nonlocal raw
        assert request.url.host == 'gmail.googleapis.com'
        assert request.headers['Authorization'] == 'Bearer mock-token-not-live'
        history.append((request.method,request.url.path))
        if history[-1] == ('GET','/gmail/v1/users/me/profile'):
            if anomaly == 'profile_redirect':
                return httpx.Response(307,headers={'Location':'https://not-the-gmail-service.invalid/'})
            return httpx.Response(200,json={'emailAddress':'wrong@example.invalid' if anomaly == 'wrong_profile' else P.account_address})
        if history[-1] == ('POST','/gmail/v1/users/me/drafts'):
            raw = json.loads(request.content)['message']['raw']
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
            return httpx.Response(200,json={'id':'fixture-1','message':{'labelIds':[] if anomaly == 'no_draft_label' else ['DRAFT'], 'raw':raw}})
        raise AssertionError('Unexpected request')
    with httpx.Client(transport=httpx.MockTransport(provider),follow_redirects=True,trust_env=False) as client:
        return save_verified_draft(client,claim,account),history


def test_exact_only_one_create_plus_readback():
    r, history = _run()
    assert r.outcome is Outcome.VERIFIED and r.draft_id == 'fixture-1'
    assert [meth for meth,_ in history] == ['GET','POST','GET']
    assert all('/send' not in path for _,path in history)
    assert 'mock-token' not in repr(ACCOUNT)


@pytest.mark.parametrize('anomaly,n', [('post_timeout',2),('post_redirect',2),('unsafe_id',2),('readback_404',3),
                                     ('wrong_body',3),('injected_recipients',3),('no_draft_label',3)])
def test_unknown_no_second_post_and_no_send(anomaly,n):
    r,history = _run(anomaly=anomaly)
    assert r.outcome is Outcome.UNKNOWN and len(history) == n
    assert [method for method,_ in history].count('POST') == 1


@pytest.mark.parametrize('anomaly', ['profile_redirect','wrong_profile'])
def test_wrong_profile_and_redirect_never_write(anomaly):
    r,history = _run(anomaly=anomaly)
    assert r.outcome is Outcome.NOT_STARTED and len(history) == 1 and history[0][0] == 'GET'


@pytest.mark.parametrize('change', [{'tenant_id':'other'},{'user_id':'other'},{'account_id':'other'},
                                   {'account_address':'other@example.invalid'},{'scopes':frozenset()},
                                   {'scopes':frozenset({COMPOSE,'https://www.googleapis.com/auth/gmail.send'})}])
def test_wrong_connection_never_calls_provider(change):
    r,history = _run(account=replace(ACCOUNT,**change))
    assert r.outcome is Outcome.NOT_STARTED and not history


@pytest.mark.parametrize('change', [{'synthetic':True},{'route':Route.BROWSER}])
def test_only_non_synthetic_connector_claims_enter_adapter(change):
    r,history = _run(claim=replace(CLAIM,proposal=replace(P,**change)))
    assert r.outcome is Outcome.NOT_STARTED and not history
