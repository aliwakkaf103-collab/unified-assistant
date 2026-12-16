import httpx

from app import open_library_lookup as lib, quick_answers

ISBN='9780140328721'


def test_explicit_and_validate():
    assert lib.valid_isbn(ISBN)
    assert lib.valid_isbn('0140328726')
    assert not lib.valid_isbn('9780140328722')
    assert 'not valid' in quick_answers._provider_answer('ISBN 9780140328722')
    assert lib.parse_request('كتاب ISBN 978-0-14-032872-1') == {'isbn': ISBN, 'ar': True}
    assert lib.parse_request('notes ISBN ' + ISBN) is None


def test_localized_lookup_cache_and_fixed_host(monkeypatch):
    calls=[]

    def send(req):
        calls.append(req)
        return httpx.Response(200, json={'ISBN:'+ISBN: {'key':'/books/OL7353617M','title':'Fantastic Mr. Fox','authors':[{'name':'Roald Dahl'}],'url':'http://untrusted.invalid/'}})

    client=httpx.Client(transport=httpx.MockTransport(send))
    monkeypatch.setattr(lib.httpx, 'stream', client.stream)
    monkeypatch.setattr(lib, '_CACHE', {})
    monkeypatch.setattr(lib, '_LAST', float('-inf'))
    out=quick_answers._provider_answer('كتاب ISBN ' + ISBN)
    assert 'المؤلف: Roald Dahl' in out and 'https://openlibrary.org/books/OL7353617M' in out
    assert 'untrusted.invalid' not in out
    assert 'Author: Roald Dahl' in quick_answers._provider_answer('ISBN ' + ISBN)
    assert len(calls)==1 and calls[0].url.host=='openlibrary.org' and not calls[0].content
