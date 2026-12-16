"""Validate or compare saved metadata snapshots offline. Never contact or enable an MCP server."""
from __future__ import annotations

import argparse
from datetime import datetime
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
import re

if __package__:
    from .catalog_mcp_registry import MAX_PAGES, NAME, PROVENANCE, SOURCE, VERSION
else:
    from catalog_mcp_registry import MAX_PAGES, NAME, PROVENANCE, SOURCE, VERSION

_MAX_INDEX_BYTES=2_000_000
_FIELDS={'source','documentation','retrieved_at','counts','target_met','elapsed_seconds','entries'}
_COUNT_FIELDS={'cataloged','verified','active','withheld','pages'}
_ENTRY_FIELDS={'name','version','local_status'}


def _pairs(pairs):
    out={}
    for key,value in pairs:
        if key in out:
            raise ValueError('Snapshot has duplicate JSON fields.')
        out[key]=value
    return out


def _when(raw) -> datetime:
    if not isinstance(raw,str):
        raise ValueError('Snapshot has no timezone-aware retrieval timestamp.')
    dt=datetime.fromisoformat(raw)
    if dt.utcoffset() is None:
        raise ValueError('Snapshot has no timezone-aware retrieval timestamp.')
    return dt


def review(raw: bytes, expected_sha256: str | None = None) -> dict:
    if not isinstance(raw,bytes) or not 1<=len(raw)<=_MAX_INDEX_BYTES:
        raise ValueError('Snapshot exceeds the local byte budget or is empty.')
    digest=sha256(raw).hexdigest()
    if expected_sha256 is not None and (not re.fullmatch('[a-fA-F0-9]{64}',expected_sha256) or digest!=expected_sha256.lower()):
        raise ValueError('Snapshot SHA-256 does not match the expected checksum.')
    doc=json.loads(raw,object_pairs_hook=_pairs)
    if not isinstance(doc,dict) or doc.keys()!=_FIELDS or doc['source']!=SOURCE or doc['documentation']!=PROVENANCE:
        raise ValueError('Snapshot does not match the metadata-only intake schema.')
    _when(doc['retrieved_at'])
    counts=doc['counts']; entries=doc['entries']; duration=doc['elapsed_seconds']
    if (type(doc['target_met']) is not bool or type(duration) not in (int,float) or not isfinite(duration) or duration<0
            or not isinstance(counts,dict) or counts.keys()!=_COUNT_FIELDS
            or any(type(v) is not int or v<0 for v in counts.values()) or not 1<=counts['pages']<=MAX_PAGES
            or counts['verified']!=0 or counts['active']!=0 or not isinstance(entries,list)
            or len(entries)!=counts['cataloged'] or len(entries)+counts['withheld']>100*counts['pages']):
        raise ValueError('Snapshot counts cannot establish verification, activation, or extra rows.')
    identities=set()
    for row in entries:
        if not isinstance(row,dict) or row.keys()!=_ENTRY_FIELDS or row['local_status']!='reference_only':
            raise ValueError('Snapshot contains fields or state outside the reference-only format.')
        name, version=row['name'], row['version']
        if (not isinstance(name,str) or not NAME.fullmatch(name) or any(s in ('','.','..') for s in name.split('/'))
                or not isinstance(version,str) or not VERSION.fullmatch(version) or name.casefold() in identities):
            raise ValueError('Snapshot contains an invalid or duplicate identity.')
        identities.add(name.casefold())
    return doc|{'sha256':digest}


def load(path: Path, expected_sha256: str | None = None) -> dict:
    with path.open('rb') as fh:
        return review(fh.read(_MAX_INDEX_BYTES+1),expected_sha256)


def compare(older: dict, newer: dict) -> dict:
    if _when(older['retrieved_at'])>=_when(newer['retrieved_at']):
        raise ValueError('Use two verified snapshots in chronological order.')
    def identities(doc):
        return {e['name'].casefold():(e['name'],e['version']) for e in doc['entries']}
    old,new=identities(older),identities(newer)
    def observed(keys, entries):
        return [{'name':entries[k][0],'version':entries[k][1]} for k in sorted(keys)]
    return {
        'older_sha256':older['sha256'],'newer_sha256':newer['sha256'],
        'newly_seen':observed(new.keys()-old.keys(),new),
        'not_seen_in_newer_snapshot':observed(old.keys()-new.keys(),old),
        'observed_version_changes':[{'name':new[k][0],'from':old[k][1],'to':new[k][1]}
                                    for k in sorted(old.keys() & new.keys()) if old[k][1]!=new[k][1]],
        'scope':'Differences between observations of partial catalogs. Omission does not establish removal; nothing was contacted or activated.',
    }


def main() -> None:
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--snapshot',required=True,type=Path,help='Saved local snapshot; if comparing, this is the newer one.')
    p.add_argument('--sha256',help='Expected digest of the supplied snapshot.')
    p.add_argument('--previous',type=Path,help='Older saved snapshot; no network reads.')
    p.add_argument('--previous-sha256',help='Expected digest of the older snapshot.')
    args=p.parse_args()
    if args.previous_sha256 and not args.previous:
        p.error('--previous-sha256 requires --previous.')
    try:
        current=load(args.snapshot,args.sha256)
        out=compare(load(args.previous,args.previous_sha256),current) if args.previous else {k:v for k,v in current.items() if k!='entries'}
    except (OSError,ValueError,TypeError,OverflowError) as exc:
        p.error(str(exc))
    print(json.dumps(out,indent=2,ensure_ascii=False,sort_keys=True))


if __name__=='__main__':
    main()
