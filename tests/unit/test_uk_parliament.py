from app import quick_answers, uk_parliament as u


def test_official_record_and_no_current_role_inference(monkeypatch):
    row={'value':{'id':4514,'nameDisplayAs':'Sir Keir Starmer','latestHouseMembership':{'x':'must not use'}}}
    monkeypatch.setattr(u.public_provider_http,'get',lambda *_:row)
    out=quick_answers.answer('uk parliament member: 4514',enable_provider_lookups=True)
    assert 'Sir Keir Starmer' in out and 'not a claim about current office' in out and 'must not use' not in out
    row['value']['id']=1
    assert 'could not be verified' in quick_answers.answer('uk parliament member: 4514',enable_provider_lookups=True)
