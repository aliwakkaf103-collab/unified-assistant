"""Preview an explicit list of reviewed catalog IDs offline. No config or service mutations."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys

if not __package__:
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'apps/api'))
from app.catalog_scope_hold import HELD_ORIGINAL_IDS, PUBLIC_ALLOWLIST_MAX_CHARS

_ID=re.compile(r'[a-z][a-z0-9-]{0,47}\Z')


def read_ids(source: Path) -> list[str]:
    with source.open('rb') as fh:
        raw=fh.read(10000)
        if len(raw)==10000 or not raw:
            raise ValueError('Use a bounded nonempty list, one exact reviewed ID per line.')
    return [line.strip() for line in raw.decode('ascii').splitlines() if line.strip()]


def preview(evidence: dict, requested: list[str]) -> dict:
    if not requested or any(not isinstance(x,str) or not _ID.fullmatch(x) for x in requested):
        raise ValueError('Use a nonempty list of exact catalog IDs, not patterns or text.')
    if len(set(requested))!=len(requested):
        raise ValueError('List each catalog ID only once.')
    if HELD_ORIGINAL_IDS.intersection(requested):
        raise ValueError('A selected original ID is still held; no preview applied.')
    joined=','.join(sorted(requested))
    if len(joined)>PUBLIC_ALLOWLIST_MAX_CHARS:
        raise ValueError('This selection exceeds the current runtime allowlist limit; choose a smaller explicit list.')
    observations={row['slug']:row for row in evidence['upstream_checks']}
    if len(observations)!=len(evidence['upstream_checks']) or set(joined.split(','))-observations.keys():
        raise ValueError('Every selected ID must be present once in the reviewed audit.')
    results=[]
    for key in sorted(requested):
        row=observations[key]
        if row['activated'] is not False or row['deployed'] is not False or row['previous_checkpoint'] not in {'restored','new'}:
            raise ValueError('Only local reviewed restoration/reference evidence belongs in this preview.')
        results.append({'id':key,'bucket':row['previous_checkpoint'],'last_observed_status':row['current_upstream_check'],
                        'last_observed_at_utc':row.get('checked_at_utc',evidence['checked_at_utc'])})
    return {'requested':len(results),'serialized_characters':len(joined),'runtime_limit_characters':PUBLIC_ALLOWLIST_MAX_CHARS,
            'review_before_rollout':[r['id'] for r in results if r['last_observed_status']!='verified'],
            'preview_only':True,'configuration_changed':False,'network_used':False,'sources':results,
            'scope':'Saved audit only. This does not check current provider availability, approve IDs, or enable any route.'}


def main() -> None:
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--evidence',type=Path,required=True)
    p.add_argument('--ids-file',type=Path,required=True)
    args=p.parse_args()
    try:
        result=preview(json.loads(args.evidence.read_text(encoding='utf-8')),read_ids(args.ids_file))
    except (OSError,KeyError,TypeError,ValueError) as exc:
        p.error(str(exc))
    print(json.dumps(result,sort_keys=True,indent=2))


if __name__=='__main__':
    main()
