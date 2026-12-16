from hashlib import sha256
import io
from pathlib import Path
import tarfile

import pytest
from scripts import replay_recovery_bundle as kit


README_TREE='ab4b433ae3c9ac766b1bb5ccffe6ad5db639cb5e'


def archive(name='readme.txt',content=b'original\n',kind=tarfile.REGTYPE):
    raw=io.BytesIO()
    with tarfile.open(fileobj=raw,mode='w:gz') as f:
        member=tarfile.TarInfo(name)
        member.mode=0o644
        member.type=kind
        if kind==tarfile.SYMTYPE:
            member.linkname='elsewhere'
        else:
            member.size=len(content)
        f.addfile(member,io.BytesIO(content))
    return raw.getvalue()


@pytest.fixture
def inputs(tmp_path):
    base=tmp_path/'base.tar.gz'; base.write_bytes(archive())
    patch=tmp_path/'edit.patch'
    patch.write_bytes(b'diff --git a/readme.txt b/readme.txt\n--- a/readme.txt\n+++ b/readme.txt\n@@ -1 +1 @@\n-original\n+replayed\n')
    file_hash=lambda p:sha256(p.read_bytes()).hexdigest()
    return base,file_hash(base),README_TREE,patch,file_hash(patch)


def test_replay_accepts_exact_tree_and_only_materializes_if_requested(inputs,tmp_path):
    count=kit.replay(*inputs,None)
    out=tmp_path/'restored'
    assert count['base_files']==1 and not count['output_created'] and not out.exists()
    assert kit.replay(*inputs,out)['output_created']
    assert (out/'readme.txt').read_text()=='replayed\n'
    assert not (out/'.git').exists()


@pytest.mark.parametrize('name,kind',[('../not-allowed',tarfile.REGTYPE),('shortcut',tarfile.SYMTYPE)])
def test_archive_refuses_non_tree_content(tmp_path,name,kind):
    root=tmp_path/'safe'; root.mkdir()
    with pytest.raises(ValueError):
        kit.unpack_base(archive(name=name,kind=kind),root,README_TREE)
    assert not list(root.iterdir())


def test_recovery_rejects_bad_hash_or_any_existing_destination(inputs,tmp_path):
    base,_,tree,patch,ph=inputs
    with pytest.raises(ValueError,match='SHA-256'):
        kit.replay(base,'0'*64,tree,patch,ph,None)
    with pytest.raises(ValueError,match='new path'):
        kit.replay(*inputs,tmp_path)


def test_post_patch_check_does_not_copy_links(tmp_path):
    root=tmp_path/'staged'; root.mkdir(); target=tmp_path/'external'; target.mkdir()
    (root/'shortcut').symlink_to(target)
    with pytest.raises(ValueError,match='links'):
        kit.check_plain_tree(root)
