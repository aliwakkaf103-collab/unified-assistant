"""Merge a complete saved registry window, retaining only reference metadata. No networking."""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re

if __package__:
    from .catalog_mcp_registry import MAX_PAGES, NAME, SOURCE, STATUS, VERSION
else:
    from catalog_mcp_registry import MAX_PAGES, NAME, SOURCE, STATUS, VERSION

_SCHEMA='mcp-reference-window-v1'
_STATES={'active','deprecated','deleted'}
_OVERLAP=timedelta(minutes=2)
_MAX_ROWS=10_000
_MAX_INPUT=12_000_000
_ROW_FIELDS={'name','version','registry_status','is_latest','updated_at'}
_STATE_FIELDS={'schema','source','observed_subset_only','checkpoint_utc','rows','counts'}
_CAPTURE_FIELDS={'source','started_at_utc','finished_at_utc','complete','pages'}
_PAGE_FIELDS={'requested_cursor','requested_since','response'}
_RFC3339=re.compile(r'([0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2})(?:\.([0-9]{1,9}))?(Z|[+-][0-9]{2}:[0-9]{2})\Z')


def _time(value) -> tuple[datetime,int]:
    match=_RFC3339.fullmatch(value) if isinstance(value,str) else None
    if not match:
        raise ValueError('Registry window requires an RFC3339 timestamp with an offset.')
    stamp,fraction,offset=match.groups()
    digits=(fraction or '').ljust(9,'0')
    date=datetime.fromisoformat(stamp+'.'+digits[:6]+offset.replace('Z','+00:00')).astimezone(timezone.utc)
    return date,int(digits[6:])


def _utc(stamp: tuple[datetime,int]) -> str:
    dt,nanos=stamp
    return dt.isoformat(timespec='microseconds').removesuffix('+00:00')+f'{nanos:03d}Z'


def _pairs(pairs):
    out={}
    for k,v in pairs:
        if k in out:
            raise ValueError('Input has a duplicate JSON field.')
        out[k]=v
    return out


def read(path: Path) -> dict:
    with path.open('rb') as fh:
        body=fh.read(_MAX_INPUT+1)
    if len(body)>_MAX_INPUT:
        raise ValueError('Saved window exceeds the byte budget.')
    return json.loads(body,object_pairs_hook=_pairs)


def _identity(name,version) -> tuple[str,str]:
    if (not isinstance(name,str) or not NAME.fullmatch(name) or any(p in ('','.','..') for p in name.split('/'))
            or not isinstance(version,str) or not VERSION.fullmatch(version)):
        raise ValueError('A record lacks a valid registry identity.')
    return name.casefold(),version


def _row(name,version,status,latest,when) -> tuple[tuple[str,str],dict]:
    identity=_identity(name,version)
    if not isinstance(status,str) or status not in _STATES or type(latest) is not bool:
        raise ValueError('A registry status or latest flag is missing or invalid.')
    return identity,{'name':name,'version':version,'registry_status':status,'is_latest':latest,'updated_at':_utc(_time(when))}


def _counts(rows: list[dict]) -> dict:
    groups={}
    for r in rows:
        if r['is_latest']:
            groups.setdefault(r['name'].casefold(),[]).append(r)
    ready=sum(len(g)==1 and g[0]['registry_status']=='active' for g in groups.values())
    return {'observed_versions':len(rows),'reference_candidates':ready,
            'deprecated_records':sum(r['registry_status']=='deprecated' for r in rows),
            'deleted_records':sum(r['registry_status']=='deleted' for r in rows),
            'uncertain_latest_names':sum(len(g)>1 for g in groups.values()),'verified':0,'active':0}


def empty_checkpoint(checkpoint: str) -> dict:
    """Start an explicitly partial observation window, never claim a complete baseline."""
    return {'schema':_SCHEMA,'source':SOURCE,'observed_subset_only':True,'checkpoint_utc':_utc(_time(checkpoint)),
            'rows':[],'counts':_counts([])}


def merge_window(state: dict, capture: dict) -> dict:
    if (not isinstance(state,dict) or state.keys()!=_STATE_FIELDS or state['schema']!=_SCHEMA or state['source']!=SOURCE
            or state['observed_subset_only'] is not True or not isinstance(state['rows'],list) or len(state['rows'])>_MAX_ROWS):
        raise ValueError('A partial reference-only checkpoint is required.')
    checkpoint=_time(state['checkpoint_utc'])
    if not isinstance(capture,dict) or capture.keys()!=_CAPTURE_FIELDS or capture['source']!=SOURCE or capture['complete'] is not True:
        raise ValueError('A complete ordered capture of the official registry window is required.')
    started,finished=(_time(capture[k]) for k in ('started_at_utc','finished_at_utc'))
    if not checkpoint < started <= finished:
        raise ValueError('The capture does not advance the prior checkpoint.')
    since=(checkpoint[0]-_OVERLAP,checkpoint[1])
    indexed={}
    for prior in state['rows']:
        if not isinstance(prior,dict) or prior.keys()!=_ROW_FIELDS:
            raise ValueError('A checkpoint row contains fields outside the inert metadata schema.')
        key,clean=_row(prior['name'],prior['version'],prior['registry_status'],prior['is_latest'],prior['updated_at'])
        if key in indexed:
            raise ValueError('Checkpoint contains duplicate name/version records.')
        indexed[key]=clean
    if not isinstance(state['counts'],dict) or any(type(v) is not int for v in state['counts'].values()) or state['counts']!=_counts(list(indexed.values())):
        raise ValueError('Checkpoint counts do not match sanitized records.')
    pages=capture['pages']
    if not isinstance(pages,list) or not 1<=len(pages)<=MAX_PAGES:
        raise ValueError('Capture page count is outside its bound.')
    pending_cursor=None
    visited=set()
    for page_no,page in enumerate(pages):
        if (not isinstance(page,dict) or page.keys()!=_PAGE_FIELDS or _time(page['requested_since'])!=since
                or page['requested_cursor']!=pending_cursor or (page_no and pending_cursor is None)):
            raise ValueError('The capture did not preserve the cursor chain and overlap cutoff.')
        doc=page['response']
        if not isinstance(doc,dict) or not isinstance(values:=doc.get('servers'),list) or len(values)>100 or not isinstance(meta:=doc.get('metadata'),dict):
            raise ValueError('Unexpected registry page shape.')
        for item in values:
            if not isinstance(item,dict) or not isinstance(server:=item.get('server'),dict) or not isinstance(wrap:=item.get('_meta'),dict) or not isinstance(official:=wrap.get(STATUS),dict):
                raise ValueError('An observation lacks official status metadata.')
            key,updated=_row(server.get('name'),server.get('version'),official.get('status'),official.get('isLatest'),official.get('updatedAt'))
            changed=_time(updated['updated_at'])
            if not since <= changed <= finished:
                raise ValueError('An official record timestamp is outside the captured interval.')
            old=indexed.get(key)
            if old is not None:
                original_time=_time(old['updated_at'])
                if changed==original_time and updated!=old:
                    raise ValueError('Equal-time records conflict; no checkpoint advanced.')
                if changed<=original_time:
                    continue
            indexed[key]=updated
        pending_cursor=meta.get('nextCursor')
        if pending_cursor=='':
            pending_cursor=None
        if pending_cursor is not None:
            if not isinstance(pending_cursor,str) or len(pending_cursor)>512 or not pending_cursor.isascii() or not pending_cursor.isprintable() or pending_cursor in visited:
                raise ValueError('Invalid or repeated registry cursor.')
            visited.add(pending_cursor)
    if pending_cursor is not None or len(indexed)>_MAX_ROWS:
        raise ValueError('Capture is partial or exceeds the reference record budget; checkpoint not advanced.')
    records=[indexed[key] for key in sorted(indexed)]
    return state|{'checkpoint_utc':_utc(started),'rows':records,'counts':_counts(records)}


def main() -> None:
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--capture',type=Path,required=True)
    initial=p.add_mutually_exclusive_group(required=True)
    initial.add_argument('--checkpoint',type=Path,help='Prior reviewed inert checkpoint JSON.')
    initial.add_argument('--partial-seed-at',help='Explicit starting cutoff for an observed subset, not a complete baseline.')
    args=p.parse_args()
    try:
        prior=read(args.checkpoint) if args.checkpoint else empty_checkpoint(args.partial_seed_at)
        print(json.dumps(merge_window(prior,read(args.capture)),indent=2,sort_keys=True))
    except (OSError,ValueError,TypeError,OverflowError) as exc:
        p.error(str(exc))


if __name__=='__main__':
    main()
