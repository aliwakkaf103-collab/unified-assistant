"""Check that a consolidated Arabic ledger agrees with saved audit evidence, offline."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime
import json
from pathlib import Path
import re
from urllib.parse import urlsplit,urlunsplit
from zoneinfo import ZoneInfo

if __package__:
    from .catalog_historical_roster import HISTORICAL_BATCHES
    from .merge_catalog_evidence import distinct_new_hosts
else:
    from catalog_historical_roster import HISTORICAL_BATCHES
    from merge_catalog_evidence import distinct_new_hosts


def _instant(value: str) -> datetime:
    value = datetime.fromisoformat(value)
    if value.utcoffset() is None:
        raise ValueError('The evidence timestamp has no timezone.')
    return value


def _time(value: str) -> str:
    return _instant(value).astimezone(ZoneInfo('Asia/Damascus')).strftime('%Y-%m-%d %H:%M:%S')


def source_link(recorded: str) -> str:
    """Preserve observed URL components while making old raw path spaces clickable."""
    if ' ' not in recorded:
        return recorded
    url=urlsplit(recorded)
    return urlunsplit(url._replace(path=url.path.replace(' ','%20')))


def summarize_runs(evidence: dict) -> dict:
    latest = _instant(evidence['checked_at_utc'])
    mode = evidence['latest_run_mode']
    last_full = _instant(evidence.get('last_full_repeat_at_utc', evidence['checked_at_utc']))
    if mode not in {'inventory_repeat', 'selected_examples'} or (mode == 'inventory_repeat') != (last_full == latest) or last_full > latest:
        raise ValueError('Full and latest evidence timestamps do not match their run modes.')
    full = Counter()
    passed = Counter()
    selected = set()
    selected_runs = set()
    newest = set()
    for row in evidence['upstream_checks']:
        row_at = _instant(row['checked_at_utc'])
        kind = row['previous_checkpoint']
        status = row['current_upstream_check']
        if kind not in {'restored', 'new'} or status not in {'verified', 'unavailable'}:
            raise ValueError('Unknown prior state or upstream outcome.')
        if row['verification_run'] == 'inventory_repeat' and row_at == last_full:
            full[kind] += 1
            passed[kind] += status == 'verified'
        elif (row['verification_run'] == 'selected_examples' and last_full < row_at <= latest
              and kind == 'new' and status == 'verified'):
            selected.add(row['slug'])
            selected_runs.add(row_at)
        else:
            raise ValueError('A row does not match the recorded mode, time or allowed selected scope.')
        if row_at == latest:
            newest.add(row['slug'])
    exact = evidence['checked_example_ids']
    if not newest or len(exact) != len(newest) or set(exact) != newest or not full['restored']:
        raise ValueError('Latest evidence IDs do not match the exact rows verified at that time.')
    return {'full_historical_passed': passed['restored'], 'full_historical_total': full['restored'],
            'full_new_passed': passed['new'], 'full_new_total': full['new'],
            'full_passed': passed.total(), 'full_total': full.total(), 'selected': len(selected),
            'selected_runs': len(selected_runs), 'selected_ids': selected}



def validate(evidence: dict, ledger: str, pending_baseline: list[dict] | None = None) -> dict:
    roster={slug:batch for batch,slugs in enumerate(HISTORICAL_BATCHES,start=1) for slug in slugs}
    checks=evidence['upstream_checks']; pending=evidence['historical_pending']
    observed={r['slug']:r for r in checks}; pending_by_id={r['slug']:r for r in pending}
    if pending_baseline is not None and (len(pending_baseline)!=len(pending) or {r['slug']:r for r in pending_baseline}!=pending_by_id):
        raise ValueError('A pending identity or its exact saved reason changed from the approved checkpoint.')
    historical={r['slug'] for r in checks if r['previous_checkpoint']=='restored'}
    new={r['slug'] for r in checks if r['previous_checkpoint']=='new'}
    if len(observed)!=len(checks) or len(pending_by_id)!=len(pending) or historical | new != observed.keys():
        raise ValueError('Duplicate or unclassified adapter identity in evidence.')
    if historical & pending_by_id.keys() or new & roster.keys() or historical | pending_by_id.keys() != roster.keys():
        raise ValueError('Historical roster coverage and new identities disagree.')
    if any(r['batch']!=roster[r['slug']] or not r.get('note') or not r.get('next_route') for r in pending):
        raise ValueError('Pending item lacks its correct batch or documented review reason.')
    if any(r['activated'] is not False or r['deployed'] is not False for r in checks + pending):
        raise ValueError('An activation claim falls outside this local-only ledger.')
    distinct_new_hosts(checks)
    pending_rows={}
    historical_rows={}
    new_rows={}
    dataset=None
    for line in ledger.splitlines():
        if re.match(r'## الـ[0-9]+ الجداد، خارج رقم الـ[0-9]+$',line):
            dataset=new_rows
        elif re.match(r'## الـ[0-9]+ اللي لسا ما رجعوا$',line):
            dataset=pending_rows
        elif re.match(r'## تدقيق الـ[0-9]+ المسترجَعين واحد واحد$',line):
            dataset=historical_rows
        elif line.startswith('## '):
            dataset=None
        if dataset is None or not line.startswith('| '):
            continue
        slug=re.search(r'`([a-z][a-z0-9-]+)`',line)
        if not slug:
            continue
        if slug[1] in dataset:
            raise ValueError('Duplicate identity in a ledger section.')
        dataset[slug[1]]=line
    if historical_rows.keys()!=historical or new_rows.keys()!=new or pending_rows.keys()!=pending_by_id.keys():
        raise ValueError('Ledger sections do not show the same historical, new, and pending identities as evidence.')
    if any(f'({source_link(observed[k]["source_urls"][0])})' not in line for k,line in (historical_rows | new_rows).items()):
        raise ValueError('A ledger link does not match its recorded source.')
    if any(f'| {r["batch"]} |' not in pending_rows[k] for k,r in pending_by_id.items()):
        raise ValueError('A pending ledger row is assigned to the wrong original batch.')
    historical_unavailable={r['slug'] for r in checks if r['slug'] in historical and r['current_upstream_check']!='verified'}
    marked={k for k,line in historical_rows.items() if 'نجح سابقاً؛ تعذّر الآن' in line}
    if historical_unavailable!=marked:
        raise ValueError('Previously restored examples unavailable in the latest full check must remain marked.')
    new_unavailable={r['slug'] for r in checks if r['slug'] in new and r['current_upstream_check']!='verified'}
    if {k for k,line in new_rows.items() if 'نجح سابقاً؛ تعذّر الآن' in line}!=new_unavailable:
        raise ValueError('Previously verified new examples unavailable during the repeat must remain marked.')
    checked_at=_time(evidence['checked_at_utc'])
    full_at=_time(evidence.get('last_full_repeat_at_utc',evidence['checked_at_utc']))
    if checked_at not in ledger or full_at not in ledger:
        raise ValueError('The ledger is missing the latest or full evidence timestamp.')
    run=summarize_runs(evidence)
    flagged={k for k,line in new_rows.items() if 'فحص محدد' in line}
    if flagged != run['selected_ids'] or any(
        f"فحص محدد {_time(observed[slug]['checked_at_utc'])}" not in new_rows[slug] for slug in flagged
    ):
        raise ValueError('Selected examples and full-round evidence must stay separate in the ledger.')
    full_line=(f"| آخر فحص شامل | **{run['full_historical_passed']}/{run['full_historical_total']} مسترجَع + "
               f"{run['full_new_passed']}/{run['full_new_total']} جديد**. {run['full_passed']} من أصل {run['full_total']} بالفحص الشامل. |")
    selected_line=f"| فحوص بعده | **{run['selected']}** إضافة ناجحة في **{run['selected_runs']}** فحوص محددة. |"
    if full_line not in ledger.splitlines() or selected_line not in ledger.splitlines():
        raise ValueError('The displayed full and selected totals do not match verified runs.')
    counts=Counter(roster[slug] for slug in historical)
    if f'**{len(historical)} من أصل {len(roster)}**' not in ledger or f'**{len(new)}**، منفصلين' not in ledger or f'**{len(pending)}**، مذكورين' not in ledger:
        raise ValueError('At-a-glance counts differ from exact identity counts.')
    return {'historical':len(historical),'new':len(new),'pending':len(pending),'historical_by_batch':dict(counts),'full_repeat_unavailable':sorted(historical_unavailable | new_unavailable)}


def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--evidence',type=Path,required=True)
    parser.add_argument('--pending-baseline',type=Path)
    parser.add_argument('--ledger',type=Path,default=Path('docs/integrations/RECOVERY_CURRENT_AR.md'))
    args=parser.parse_args()
    try:
        pending = json.loads(args.pending_baseline.read_text(encoding='utf-8'))['historical_pending'] if args.pending_baseline else None
        result=validate(json.loads(args.evidence.read_text(encoding='utf-8')),args.ledger.read_text(encoding='utf-8'),pending)
    except (KeyError,TypeError,ValueError,OSError) as exc:
        parser.error(str(exc))
    print(json.dumps(result,ensure_ascii=False,sort_keys=True))


if __name__=='__main__':
    main()
