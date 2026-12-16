"""Verify saved skill reference metadata without opening archives, loading prose or running skills."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path

if __package__:
    from .skill_reference_metadata import SHA256, SLUG, reference_draft
else:
    from skill_reference_metadata import SHA256, SLUG, reference_draft

_LIMIT=2_000_000


def _pairs(pairs):
    out={}
    for key,value in pairs:
        if key in out:
            raise ValueError('Manifest has duplicate JSON fields.')
        out[key]=value
    return out


def _canonical(value):
    return json.dumps(value,sort_keys=True,allow_nan=False,ensure_ascii=False)


def examine(raw: bytes, expected: str | None = None) -> dict:
    if not isinstance(raw,bytes) or not 1<=len(raw)<=_LIMIT:
        raise ValueError('Saved manifest is empty or exceeds the local byte budget.')
    digest=sha256(raw).hexdigest()
    if expected is not None and (not SHA256.fullmatch(expected) or digest!=expected):
        raise ValueError('Saved manifest hash does not match the expected checksum.')
    doc=json.loads(raw,object_pairs_hook=_pairs)
    if not isinstance(doc,dict) or not doc or len(doc)>32:
        raise ValueError('Manifest requires a non-empty set of named archive namespaces.')
    pc={}
    member_digests=set()
    for ns, saved in sorted(doc.items()):
        if not SLUG.fullmatch(ns) or len(ns)>24 or not isinstance(saved,list) or not 1<=len(saved)<=5000:
            raise ValueError('Invalid namespace or reference count.')
        seen=set()
        archive_hashes=set()
        for row in saved:
            if not isinstance(row,dict) or not isinstance(manifest:=row.get('manifest'),dict) or not isinstance(p:=manifest.get('provenance'),dict):
                raise ValueError('A reference lacks inert manifest provenance.')
            path, ar, member=p.get('member_path'),p.get('archive_sha256'),p.get('member_sha256')
            if not isinstance(path,str) or len(path)>400 or not all(isinstance(v,str) and SHA256.fullmatch(v) for v in (ar,member)):
                raise ValueError('Invalid saved path or checksum.')
            parts=path.split('/')
            if not 3<=len(parts)<=6 or parts[-1]!='SKILL.md' or not all(SLUG.fullmatch(k) for k in parts[:-1]):
                raise ValueError('Invalid saved SKILL.md member path.')
            slug=parts[-2]
            if slug in seen or _canonical(row)!=_canonical(reference_draft(ns,slug,ar,path,member)):
                raise ValueError('Duplicate entry or metadata outside the inert draft schema.')
            seen.add(slug)
            archive_hashes.add(ar)
            member_digests.add(member)
        if len(archive_hashes)!=1:
            raise ValueError('One namespace must refer to a single reviewed archive checksum.')
        pc[ns]={'reference_drafts':len(seen),'archive_sha256':next(iter(archive_hashes))}
    return {'manifest_sha256':digest,'namespace_counts':pc,'reference_drafts':sum(x['reference_drafts'] for x in pc.values()),
            'distinct_member_checksums':len(member_digests),'permissions_granted':0,'skills_executed':0,
            'scope':'Saved draft metadata only. Archive bytes, original prose and execution were not read or tested.'}


def main() -> None:
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--manifest',required=True,type=Path)
    p.add_argument('--sha256',help='Expected SHA-256 of the saved manifest bytes.')
    args=p.parse_args()
    try:
        with args.manifest.open('rb') as src:
            result=examine(src.read(_LIMIT+1),args.sha256)
    except (OSError,ValueError,TypeError) as exc:
        p.error(str(exc))
    print(json.dumps(result,indent=2,sort_keys=True))


if __name__=='__main__':
    main()
