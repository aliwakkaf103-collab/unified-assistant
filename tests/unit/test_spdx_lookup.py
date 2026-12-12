from app import quick_answers, spdx_lookup as s


def test_distinct_exact_identifier(monkeypatch):
    monkeypatch.setattr(s.public_provider_http,'get',lambda *_:{'licenseId':'MIT','name':'MIT License','licenseText':'Not returned'})
    reply=quick_answers.answer('رخصة SPDX: MIT',enable_provider_lookups=True)
    assert reply.provider=='SPDX' and 'MIT License' in reply and 'Not returned' not in reply
    assert 'could not be verified' in quick_answers.answer('spdx license: BSD-3-Clause',enable_provider_lookups=True)
