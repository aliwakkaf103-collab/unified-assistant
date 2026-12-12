from app import archive_lookup as a, quick_answers


def test_only_explicit_matching_record(monkeypatch):
    output = {'result':{'identifier':'poems00dick','title':'Poems','description':'Unused body'}}
    monkeypatch.setattr(a.public_provider_http, 'get', lambda *_: output)
    ans=quick_answers._provider_answer('عنصر الأرشيف: poems00dick')
    assert ans.provider == 'Internet Archive' and 'Poems' in ans and 'Unused body' not in ans
    assert a.lookup('archive item: ../secret') is None
    output['result']['identifier']='other'
    assert 'could not be verified' in quick_answers._provider_answer('archive item: poems00dick')
