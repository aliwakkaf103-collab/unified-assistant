"""device_id must be a UUID at the contract layer: a bad value gets a 422 from
FastAPI instead of a 500 from the uuid column insert (seen live 2026-12-05:
psycopg InvalidTextRepresentation on POST /api/v1/auth/session)."""
import unittest

from pydantic import ValidationError

from contracts import (
    EmailCodeVerifyRequest,
    GoogleSignInCallbackRequest,
    GoogleTicketRequest,
    SessionCreateRequest,
)

GOOD = "3f6b2c1a-9e4d-4a7b-8c5d-2e1f0a9b8c7d"

PAYLOADS = [
    (SessionCreateRequest, {"email": "a@b.co", "password": "x"}),
    (EmailCodeVerifyRequest, {"email": "a@b.co", "code": "123456"}),
    (GoogleTicketRequest, {"ticket": "t" * 12}),
    (GoogleSignInCallbackRequest, {"code": "c", "state": "s"}),
]


class DeviceIdUuidValidationTest(unittest.TestCase):
    def test_non_uuid_device_id_rejected(self):
        for model, payload in PAYLOADS:
            with self.assertRaises(ValidationError, msg=model.__name__):
                model(**payload, device_id="smoke-docs-run")

    def test_uuid_and_missing_device_id_accepted(self):
        for model, payload in PAYLOADS:
            self.assertEqual(model(**payload, device_id=GOOD).device_id, GOOD)
            self.assertIsNone(model(**payload).device_id)

    def test_too_long_device_id_rejected(self):
        for model, payload in PAYLOADS:
            with self.assertRaises(ValidationError, msg=model.__name__):
                model(**payload, device_id=GOOD + "extra")


if __name__ == "__main__":
    unittest.main()
