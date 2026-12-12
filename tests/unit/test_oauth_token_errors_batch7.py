import sys
import unittest
from pathlib import Path
from unittest import mock

import httpx

ROOT_DIR = Path(__file__).resolve().parents[2]
for _pkg in ("apps/api", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    _p = str(ROOT_DIR / _pkg)
    if _p not in sys.path:
        sys.path.insert(0, _p)

from providers import oauth  # noqa: E402
from providers.oauth import OAuthTokenError, get_oauth_adapter


def _resp(status, body=None, text=None):
    req = httpx.Request("POST", "https://t.example/token")
    if body is not None:
        return httpx.Response(status, json=body, request=req)
    return httpx.Response(status, text=text or "", request=req)


class _Client:
    def __init__(self, resp=None, exc=None):
        self.resp, self.exc = resp, exc

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def post(self, *a, **k):
        if self.exc:
            raise self.exc
        return self.resp


class TestOAuthTokenErrors(unittest.TestCase):
    def _call(self, resp=None, exc=None):
        ad = get_oauth_adapter("google")
        with mock.patch.object(oauth.httpx, "Client", lambda **k: _Client(resp, exc)):
            return ad.exchange_code(client_id="a", client_secret="b", code="c", redirect_uri="r", code_verifier="v")

    def _kind(self, resp=None, exc=None):
        with self.assertRaises(OAuthTokenError) as cm:
            self._call(resp, exc)
        return cm.exception

    def test_ok(self):
        self.assertEqual(self._call(_resp(200, {"access_token": "x"}))["access_token"], "x")

    def test_invalid_grant(self):
        e = self._kind(_resp(400, {"error": "invalid_grant", "error_description": "secret detail"}))
        self.assertEqual(e.kind, "invalid_grant")
        self.assertNotIn("secret detail", str(e))

    def test_rejected_and_unavailable(self):
        self.assertEqual(self._kind(_resp(401, {"error": "invalid_client"})).kind, "rejected")
        self.assertEqual(self._kind(_resp(503, text="down")).kind, "unavailable")
        self.assertEqual(self._kind(_resp(429, {})).kind, "unavailable")

    def test_bad_response(self):
        self.assertEqual(self._kind(_resp(200, text="<html>")).kind, "bad_response")
        self.assertEqual(self._kind(_resp(200, {"nope": 1})).kind, "bad_response")

    def test_network(self):
        self.assertEqual(self._kind(exc=httpx.ConnectTimeout("t")).kind, "network")

    def test_refresh_uses_same_mapping(self):
        ad = get_oauth_adapter("google")
        with mock.patch.object(oauth.httpx, "Client", lambda **k: _Client(_resp(400, {"error": "invalid_grant"}))):
            with self.assertRaises(OAuthTokenError):
                ad.refresh_token(client_id="a", client_secret="b", refresh_token="r")

    def test_revoke_network_is_false(self):
        ad = get_oauth_adapter("google")
        with mock.patch.object(oauth.httpx, "Client", lambda **k: _Client(exc=httpx.ConnectError("x"))):
            self.assertFalse(ad.revoke_token(token="t"))


if __name__ == "__main__":
    unittest.main()
