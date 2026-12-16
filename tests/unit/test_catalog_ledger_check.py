from copy import deepcopy
import pytest
from scripts import check_catalog_ledger


@pytest.fixture
def consolidated(monkeypatch):
    monkeypatch.setattr(check_catalog_ledger,'HISTORICAL_BATCHES',(('hist-id',),('wait-id',)))
    evidence={
        'checked_at_utc':'2026-12-16T10:55:00+00:00','last_full_repeat_at_utc':'2026-12-16T10:36:00+00:00',
        'latest_run_mode':'selected_examples','checked_example_ids':['new-id'],
        'upstream_checks':[
            {'slug':'hist-id','checked_at_utc':'2026-12-16T10:36:00+00:00','verification_run':'inventory_repeat','previous_checkpoint':'restored','source_urls':['https://example.test/history'],'current_upstream_check':'unavailable','activated':False,'deployed':False},
            {'slug':'new-id','checked_at_utc':'2026-12-16T10:55:00+00:00','previous_checkpoint':'new','verification_run':'selected_examples','source_urls':['https://new.example.test/new'],'current_upstream_check':'verified','activated':False,'deployed':False},
        ],
        'historical_pending':[{'slug':'wait-id','batch':2,'next_route':'review','note':'Not counted in this build','activated':False,'deployed':False}],
    }
    ledger='''آخر فحص: 2026-12-16 13:55:00. آخر فحص شامل: 2026-12-16 13:36:00.
| استرجاع | **1 من أصل 2** |
| جديد | **1**، منفصلين |
| معلّق | **1**، مذكورين |
| آخر فحص شامل | **0/1 مسترجَع + 0/0 جديد**. 0 من أصل 1 بالفحص الشامل. |
| فحوص بعده | **1** إضافة ناجحة في **1** فحوص محددة. |
## الـ1 الجداد، خارج رقم الـ1
| جديد | `new-id` | [طلب](https://new.example.test/new) | نجح، فحص محدد 2026-12-16 13:55:00 |
## الـ1 اللي لسا ما رجعوا
| `wait-id` | 2 | يحتاج مراجعة |
## تدقيق الـ1 المسترجَعين واحد واحد
| سجل | `hist-id` | نجح سابقاً؛ تعذّر الآن | [طلب](https://example.test/history) |
'''
    return evidence,ledger


def test_consolidated_evidence_gate(consolidated):
    evidence,ledger=consolidated
    assert check_catalog_ledger.validate(evidence,ledger)=={'historical':1,'new':1,'pending':1,'historical_by_batch':{1:1},'full_repeat_unavailable':['hist-id']}


@pytest.mark.parametrize('old,new',[
    ('`wait-id`','`different-id`'),
    ('https://new.example.test/new','https://example.test/history'),
    ('نجح سابقاً؛ تعذّر الآن','نجح'),
    ('فحص محدد','فحص شامل'),
    ('13:36:00','13:37:00'),
    ('فحص محدد 2026-12-16 13:55:00','فحص محدد 2026-12-16 13:54:00'),
    ('| 2 |','| 1 |'),
    ('0 من أصل 1 بالفحص الشامل','1 من أصل 1 بالفحص الشامل'),
    ('في **1** فحوص محددة','في **2** فحوص محددة'),
])
def test_gate_rejects_ledger_drift(consolidated,old,new):
    evidence,ledger=consolidated
    with pytest.raises(ValueError):
        check_catalog_ledger.validate(evidence,ledger.replace(old,new))


def test_gate_rejects_silent_activation_conflation(consolidated):
    evidence,ledger=consolidated
    changed=deepcopy(evidence); changed['upstream_checks'][1]['deployed']=True
    with pytest.raises(ValueError,match='activation claim'):
        check_catalog_ledger.validate(changed,ledger)


def test_gate_marks_previous_new_failure_in_full_repeat(consolidated):
    evidence,ledger=consolidated
    evidence['latest_run_mode']='inventory_repeat'
    evidence['last_full_repeat_at_utc']=evidence['checked_at_utc']
    evidence['checked_example_ids']=['hist-id','new-id']
    for row in evidence['upstream_checks']:
        row.update(checked_at_utc=evidence['checked_at_utc'],verification_run='inventory_repeat',current_upstream_check='unavailable')
    with pytest.raises(ValueError,match='new examples unavailable'):
        check_catalog_ledger.validate(evidence,ledger)
    ledger=ledger.replace('نجح، فحص محدد 2026-12-16 13:55:00','نجح سابقاً؛ تعذّر الآن').replace('0/0 جديد','0/1 جديد').replace('0 من أصل 1','0 من أصل 2').replace('**1** إضافة ناجحة في **1**','**0** إضافة ناجحة في **0**')
    assert check_catalog_ledger.validate(evidence,ledger)['full_repeat_unavailable']==['hist-id','new-id']


@pytest.mark.parametrize('field,replacement',[
    ('checked_at_utc','2026-12-16T10:36:00+00:00'),
    ('checked_at_utc','2026-12-16T10:56:00+00:00'),
    ('checked_at_utc','2026-12-16T10:55:00'),
    ('verification_run','inventory_repeat'),
])
def test_gate_rejects_reclassified_or_stale_selected_row(consolidated,field,replacement):
    evidence,ledger=consolidated
    evidence['upstream_checks'][1][field]=replacement
    with pytest.raises(ValueError):
        check_catalog_ledger.validate(evidence,ledger)


def test_gate_checks_exact_latest_batch_ids(consolidated):
    evidence,ledger=consolidated
    evidence['checked_example_ids'].append('hist-id')
    with pytest.raises(ValueError,match='exact rows'):
        check_catalog_ledger.validate(evidence,ledger)


def test_gate_checks_approved_pending_reasons(consolidated):
    evidence,ledger=consolidated
    pending=deepcopy(evidence['historical_pending'])
    check_catalog_ledger.validate(evidence,ledger,pending)
    evidence['historical_pending'][0]['note']='New reason without evidence'
    with pytest.raises(ValueError,match='approved checkpoint'):
        check_catalog_ledger.validate(evidence,ledger,pending)


def test_old_literal_space_is_rendered_as_the_same_canonical_link():
    raw='https://poetrydb.org/author/Emily Dickinson/title'
    exact='https://poetrydb.org/author/Emily%20Dickinson/title'
    assert check_catalog_ledger.source_link(raw)==exact
    assert check_catalog_ledger.source_link(exact)==exact
    unrelated='https://example.test/item?q=a%20b&x=1'
    assert check_catalog_ledger.source_link(unrelated)==unrelated
