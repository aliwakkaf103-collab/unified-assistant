"""Verify and replay a local recovery kit without a Git remote or running project code."""
from __future__ import annotations

import argparse
from hashlib import sha1, sha256
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import tarfile
from tempfile import TemporaryDirectory

_ARCHIVE_LIMIT=12_000_000
_MEMBER_LIMIT=2_000_000
_TOTAL_LIMIT=40_000_000
_FILES_LIMIT=10_000


def _verify_bytes(path: Path, expected: str) -> bytes:
    if not re.fullmatch(r'[0-9a-f]{64}',expected):
        raise ValueError('An exact lowercase SHA-256 is required.')
    with path.open('rb') as fh:
        data = fh.read(_ARCHIVE_LIMIT+1)
    if not data or len(data)>_ARCHIVE_LIMIT or sha256(data).hexdigest()!=expected:
        raise ValueError(f'{path.name} does not match the size bound or expected SHA-256.')
    return data


def _git_hash(kind: bytes, data: bytes) -> bytes:
    return sha1(kind+b' '+str(len(data)).encode()+b'\0'+data).digest()  # Git object ID, not artifact integrity.


def _root_tree(files: dict[tuple[str,...],tuple[bytes,bytes]]) -> str:
    nested={}
    for parts,meta in sorted(files.items()):
        d=nested
        for part in parts[:-1]:
            d=d.setdefault(part,{})
            if not isinstance(d,dict):
                raise ValueError('Archive has a file that is also a directory.')
        if parts[-1] in d:
            raise ValueError('Archive has colliding file names.')
        d[parts[-1]]=meta

    def digest(t):
        rows=[]
        for name, data in t.items():
            is_dir=isinstance(data,dict)
            mode,ident=(b'40000',digest(data)) if is_dir else data
            key=name.encode()
            rows.append((key+(b'/' if is_dir else b''),mode+b' '+key+b'\0'+ident))
        return _git_hash(b'tree',b''.join(raw for _,raw in sorted(rows)))
    return digest(nested).hex()


def unpack_base(data: bytes, root: Path, expected_tree: str) -> int:
    if not root.is_dir() or any(root.iterdir()) or not re.fullmatch('[a-f0-9]{40}',expected_tree):
        raise ValueError('Use a new empty scratch directory and verified source tree ID.')
    import io
    files={}
    visited=set()
    total=0
    with tarfile.open(fileobj=io.BytesIO(data),mode='r:gz') as tar:
        for member in tar:
            parts=tuple(member.name.split('/'))
            if (len(parts)>32 or any(not part or part in ('.','..') or '\\' in part or any(ord(c)<32 for c in part) for part in parts)
                    or member.name in visited or len(visited)>=_FILES_LIMIT or any(part.casefold()=='.git' for part in parts)):
                raise ValueError('Unsafe or duplicate base archive member.')
            visited.add(member.name)
            target=root.joinpath(*parts)
            if member.isdir() and member.size==0:
                target.mkdir(parents=True,exist_ok=True)
                continue
            if not member.isfile() or member.issparse() or not 0<=member.size<=_MEMBER_LIMIT:
                raise ValueError('Base archive contains a non-regular or oversized member.')
            total+=member.size
            if total>_TOTAL_LIMIT:
                raise ValueError('Base archive exceeds the extracted size budget.')
            with tar.extractfile(member) as fh:
                body=fh.read(member.size+1)
            if len(body)!=member.size:
                raise ValueError('Base archive member size does not match.')
            target.parent.mkdir(parents=True,exist_ok=True)
            with target.open('xb') as dst:
                dst.write(body)
            mode=b'100755' if member.mode & 0o111 else b'100644'
            target.chmod(0o755 if mode==b'100755' else 0o644)
            files[parts]=(mode,_git_hash(b'blob',body))
    if not files or _root_tree(files)!=expected_tree:
        raise ValueError('Base archive does not reproduce the expected Git tree.')
    return len(files)


def check_plain_tree(root: Path) -> None:
    for folder,dirs,files in os.walk(root,followlinks=False):
        for leaf in dirs+files:
            path=Path(folder)/leaf
            mode=path.lstat().st_mode
            if leaf.casefold()=='.git' or not (stat.S_ISDIR(mode) or stat.S_ISREG(mode)):
                raise ValueError('Replayed tree contains metadata, links or special files outside this kit format.')


def replay(base: Path, base_sha: str, tree_id: str, patch: Path, patch_sha: str, output: Path | None) -> dict:
    source=_verify_bytes(base,base_sha)
    edits=_verify_bytes(patch,patch_sha)
    if output is not None and (not output.parent.is_dir() or output.exists() or output.is_symlink()):
        raise ValueError('Output must be a new path under an existing directory.')
    with TemporaryDirectory(prefix='unified-replay-',dir=output.parent if output is not None else None) as tmp:
        scratch=Path(tmp).resolve()
        clear=scratch/'empty-git-config'; clear.write_text('')
        project=scratch/'source'; project.mkdir()
        local_patch=scratch/'recovery.patch'; local_patch.write_bytes(edits)
        count=unpack_base(source,project,tree_id)
        env={k:v for k,v in os.environ.items() if k in ('PATH','LANG','LC_ALL','SYSTEMROOT')}
        env.update(GIT_CONFIG_NOSYSTEM='1',GIT_CONFIG_GLOBAL=str(clear),GIT_CEILING_DIRECTORIES=str(scratch),HOME=str(scratch))
        subprocess.run(['git','apply','--check',str(local_patch)],cwd=project,env=env,check=True,timeout=30)
        subprocess.run(['git','apply',str(local_patch)],cwd=project,env=env,check=True,timeout=30)
        check_plain_tree(project)
        if output is not None:
            output.mkdir()  # Never replace an existing project path.
            shutil.copytree(project,output,dirs_exist_ok=True)
    return {'base_files':count,'base_tree':tree_id,'base_sha256':base_sha,'patch_sha256':patch_sha,
            'applied_in_scratch':True,'output_created':output is not None,'project_code_executed':False}


def main() -> None:
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('base','base-sha256','base-tree','patch','patch-sha256'):
        p.add_argument('--'+k,required=True,type=Path if k in ('base','patch') else str)
    p.add_argument('--output',type=Path,help='Optional new target directory. If omitted, replay in scratch only.')
    args=p.parse_args()
    try:
        result=replay(args.base,args.base_sha256,args.base_tree,args.patch,args.patch_sha256,args.output)
    except (OSError,ValueError,tarfile.TarError,subprocess.SubprocessError) as exc:
        p.error(str(exc))
    print(json.dumps(result,sort_keys=True))


if __name__=='__main__':
    main()
