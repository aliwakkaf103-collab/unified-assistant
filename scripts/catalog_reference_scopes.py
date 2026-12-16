"""Export one recorded operating scope per new public adapter, from saved local evidence."""
from __future__ import annotations

import argparse
from datetime import datetime
import json
from pathlib import Path
import re

_BASE=Path(__file__).resolve().parents[1]/'docs/integrations'
_NUM=re.compile(r'recovery-wave([0-9]+)-evidence\.json')
_FISCAL_REVIEWS={
    'boc-usd-cad':'Single recent official USD/CAD reference observation with date. No trading, order placement, or account access.',
    'bcb-selic-daily':'Single recent official daily Selic value and date. Daily percent, not annualized; no trading or account access.',
    'us-treasury-debt':'Single recent official Treasury total outstanding debt, with internal and public components reconciled. No write or account access.',
}


def _read(path: Path) -> dict:
    return json.loads(path.read_text(encoding='utf-8'))


def _name(wave_file: str) -> int:
    match=_NUM.fullmatch(wave_file)
    if not match:
        raise ValueError('Only versioned recovery evidence files can provide scope records.')
    return int(match[1])


def collect(current: dict, current_file: str, sources: list[tuple[str,dict]]) -> dict:
    through=_name(current_file)
    new={r['slug'] for r in current['upstream_checks'] if r['previous_checkpoint']=='new'}
    output={}
    latest=datetime.fromisoformat(current['checked_at_utc'])

    def remember(slug,description,source):
        if slug not in new:
            return
        if not isinstance(description,str) or not description.strip() or len(description)>800:
            raise ValueError(f'{slug} has an invalid scope description.')
        entry={'scope':description,'source':source}
        if slug in output and output[slug]['scope']!=description:
            raise ValueError(f'{slug} has conflicting scope descriptions; review before choosing one.')
        output.setdefault(slug,entry)

    for file,snapshot in sorted(sources,key=lambda pair:_name(pair[0])):
        wave=_name(file)
        if wave>through or datetime.fromisoformat(snapshot['checked_at_utc'])>latest:
            continue
        declared=snapshot.get('new_reference_scope',{})
        if isinstance(declared,str) and len(snapshot.get('new_this_wave',[]))==1:
            declared={snapshot['new_this_wave'][0]:declared}
        if not isinstance(declared,dict):
            raise ValueError(f'{file} lacks distinct IDs for its declared new scopes.')
        snapshot_new={r['slug'] for r in snapshot['upstream_checks'] if r['previous_checkpoint']=='new'}
        if declared.keys()-snapshot_new:
            raise ValueError(f'{file} assigns scope without showing that identity in the new bucket.')
        for slug,description in declared.items():
            remember(slug,description,f'docs/integrations/{file}')
    for slug,description in _FISCAL_REVIEWS.items():
        if slug not in output:
            remember(slug,description,'apps/api/app/catalog_fiscal3.py')
    if output.keys()!=new:
        raise ValueError('New reference scopes do not cover the exact inventory.')
    return {'evidence':current_file,'new_reference_count':len(new),'scopes':output}


def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--evidence',type=Path,required=True)
    parser.add_argument('--archive-dir',type=Path,default=_BASE)
    parser.add_argument('--check',type=Path)
    args=parser.parse_args()
    try:
        current=_read(args.evidence)
        sources=[(p.name,_read(p)) for p in args.archive_dir.glob('recovery-wave*-evidence.json') if _NUM.fullmatch(p.name)]
        index=collect(current,args.evidence.name,sources)
        rendered=json.dumps(index,ensure_ascii=False,indent=2,sort_keys=True)+'\n'
        if args.check:
            if args.check.read_text(encoding='utf-8')!=rendered:
                raise ValueError('The saved index differs from the recorded new reference scopes.')
        else:
            print(rendered,end='')
    except (KeyError,ValueError,TypeError,OSError) as exc:
        parser.error(str(exc))


if __name__=='__main__':
    main()
