"""Combine an existing catalog ledger with a new selected-only passing audit.

This does not contact providers, change historical status, or imply a full
repeat. Existing timestamps remain attached to the rows they actually checked.
"""
from __future__ import annotations

import argparse
from datetime import datetime
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

if __package__:
    from .catalog_historical_roster import HISTORICAL_BATCHES
else:
    from catalog_historical_roster import HISTORICAL_BATCHES


def _when(value: str) -> datetime:
    parsed=datetime.fromisoformat(value)
    if parsed.utcoffset() is None:
        raise ValueError('Evidence must carry timezone-aware verification times.')
    return parsed


def source_host(raw: object, *, historic_path_space: bool = False) -> str | None:
    if not isinstance(raw,str) or not 1<=len(raw)<=1000 or any((ch.isspace() and ch!=' ') or ord(ch)<32 or ord(ch)==127 for ch in raw):
        return None
    try:
        parsed=urlsplit(raw)
        if not parsed.hostname or parsed.scheme!='https' or parsed.netloc.lower()!=parsed.hostname or parsed.fragment:
            return None
        host=parsed.hostname.rstrip('.')
        if not re.fullmatch(r'[a-z0-9](?:[a-z0-9.-]{0,251}[a-z0-9])?',host) or '..' in host:
            return None
        if ' ' in raw and (not historic_path_space or ' ' in parsed.query or ' ' not in parsed.path):
            return None
        return host
    except ValueError:
        return None


def distinct_new_hosts(rows: list[dict]) -> None:
    existing=set()
    fresh={}
    for row in rows:
        urls=row.get('source_urls',[])
        host=source_host(urls[0],historic_path_space=row['previous_checkpoint']=='restored') if len(urls)==1 else None
        if host is None:
            raise ValueError('A checked row lacks exactly one valid HTTPS source.')
        if row['previous_checkpoint']=='restored':
            existing.add(host)
        elif row['previous_checkpoint']=='new':
            if host in fresh:
                raise ValueError(f'New IDs {fresh[host]} and {row["slug"]} share a source host.')
            fresh[host]=row['slug']
    if existing & fresh.keys():
        raise ValueError('A new ID shares a source host with the original restoration.')


def merge(previous: dict, selected: dict, descriptions: dict[str,str]) -> dict:
    roster={slug:i for i,batch in enumerate(HISTORICAL_BATCHES,start=1) for slug in batch}
    old_rows=previous['upstream_checks']
    old_ids={r['slug'] for r in old_rows}
    old_historical={r['slug'] for r in old_rows if r['previous_checkpoint']=='restored'}
    pending=previous['historical_pending']
    pending_ids={r['slug'] for r in pending}
    new_rows=selected['upstream_checks']
    new_ids={r['slug'] for r in new_rows}
    last_full=previous.get('last_full_repeat_at_utc') or previous['checked_at_utc']
    latest=selected['checked_at_utc']
    if _when(last_full)>_when(previous['checked_at_utc']) or _when(latest)<=_when(previous['checked_at_utc']):
        raise ValueError('Audit times do not advance from previous evidence.')
    if len(old_ids)!=len(old_rows) or len(pending_ids)!=len(pending) or old_historical & pending_ids or old_historical | pending_ids != roster.keys() or (old_ids-old_historical) & roster.keys():
        raise ValueError('Previous evidence does not match the historical roster.')
    if any(r['batch']!=roster[r['slug']] or not r.get('note') or not r.get('next_route') for r in pending):
        raise ValueError('A historical blocker or original batch is missing.')
    if set(r['slug'] for r in selected['historical_pending']) != pending_ids:
        raise ValueError('Selected audit cannot change historical pending IDs.')
    if selected.get('mode')!='selected_examples' or not new_ids or len(new_ids)!=len(new_rows) or new_ids!=set(selected['checked_example_ids']):
        raise ValueError('Expected only the exact, distinct selected examples.')
    if new_ids & (old_ids | roster.keys()) or new_ids!=set(descriptions) or not all(isinstance(v,str) and bool(v.strip()) for v in descriptions.values()):
        raise ValueError('Each selection must be a distinct new ID with a written scope.')
    if any(r['previous_checkpoint']!='new' or r['current_upstream_check']!='verified' or r.get('diagnostic') is not None
           or len(r.get('source_urls',[]))!=1 or source_host(r['source_urls'][0]) is None for r in new_rows):
        raise ValueError('Only source-verified new examples can enter the ledger.')
    if any(r['activated'] is not False or r['deployed'] is not False for r in old_rows + pending + new_rows):
        raise ValueError('This ledger is for local verification only, not activation or deployment.')
    distinct_new_hosts(old_rows+new_rows)
    observed=[{'checked_at_utc':last_full,'verification_run':'inventory_repeat'}|r for r in old_rows]
    observed.extend(r|{'checked_at_utc':latest,'verification_run':'selected_examples'} for r in new_rows)
    return previous|{
        'checked_at_utc':latest,
        'last_full_repeat_at_utc':last_full,
        'latest_run_mode':'selected_examples',
        'checked_example_ids':sorted(new_ids),
        'upstream_checks':sorted(observed,key=lambda r:r['slug']),
        'new_this_wave':sorted(new_ids),
        'historical_change_this_wave':[],
        'new_reference_scope':descriptions,
        'scope':'Combined saved evidence. This is not a simultaneous or live production verification. Per-row time and mode identify what each run checked.',
    }


def main() -> None:
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--previous',type=Path,required=True)
    p.add_argument('--selected',type=Path,required=True)
    p.add_argument('--scopes',type=Path,required=True)
    args=p.parse_args()
    try:
        result=merge(*(json.loads(f.read_text(encoding='utf-8')) for f in (args.previous,args.selected,args.scopes)))
    except (TypeError,KeyError,ValueError,OSError) as exc:
        p.error(str(exc))
    print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=='__main__':
    main()
