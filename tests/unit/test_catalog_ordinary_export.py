import json

from app.share_summary import build_summary
from app.verified_source_reply import export_source, KIND


def test_verified_source_label_is_data_not_message_content():
    records=[{'type':'grounding_source','kind':KIND,'label':'<b>Catalog</b>\nhttps://example.test/other'}]
    assert export_source('agent',json.dumps(records))=={'kind':KIND,'label':'Catalog [link omitted]'}
    assert export_source('user',records) is None
    assert export_source('agent','invalid JSON') is None


def test_ambiguous_provider_label_does_not_choose_a_source():
    records=[{'type':'grounding_source','kind':KIND,'label':label} for label in ('Catalog A','Catalog B')]
    assert export_source('agent',records)=={'kind':KIND,'label':'External public source'}


def test_plain_email_summary_preserves_source_attribution_without_sending():
    text=build_summary('Fixture',[
        {'sender_type':'user','content':'مرحبا','created_at':'t1'},
        {'sender_type':'agent','content':'Catalogue result','created_at':'t2','attachments':[
            {'type':'grounding_source','kind':KIND,'label':'Verified Catalogue'}]},
    ])
    assert 'You:' in text and 'Catalogue result' in text
    assert 'A30 (external source: \u2068Verified Catalogue\u2069)' in text
