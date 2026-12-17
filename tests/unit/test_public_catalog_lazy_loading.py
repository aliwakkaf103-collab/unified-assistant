from importlib import import_module
from pathlib import Path
import subprocess
import sys

from app import public_catalog_registry as registry


def test_full_static_catalog_map_matches_real_module_metadata():
    """Test-only imports keep the deploy-time registry free of discovery/import scans."""
    planned=[(slug,lookup.module,lookup.attr,label) for slug,lookup,label in registry.ROUTES]
    actual=[]
    for module in dict.fromkeys(m for _,m,_,_ in planned):
        mod=import_module(module)
        actual.extend((slug,module,fn.__name__,label) for slug,fn,label in mod.ROUTES)
    assert planned==actual


def test_directory_and_disabled_catalogs_do_not_load_implementation():
    root=Path(__file__).resolve().parents[2]
    source=r'''
import sys
from pathlib import Path
root = Path.cwd()
for package in ("apps/api", "packages/contracts"):
    sys.path.insert(0, str(root / package))
from app import provider_directory,public_catalog_registry,quick_answers,public_provider_http

def loaded():
    return sorted(n for n in sys.modules if n.startswith(('app.catalog_ordinary','app.catalog_restored')))
assert loaded()==[]
assert provider_directory.lookup('restored source examples',True,frozenset({'france-commune'}))
assert loaded()==[]
def reject(*_,**__): raise AssertionError('Unexpected provider network')
public_provider_http.get=reject
assert quick_answers._provider_answer('montevideo cultural spaces dataset',frozenset({'not-selected'})) is None
assert loaded()==[]
assert quick_answers._provider_answer('unrelated phrase',frozenset({'montevideo-cultural-spaces-catalog'})) is None
assert loaded()==['app.catalog_ordinary69']
assert 'app.crossref_lookup' not in sys.modules
'''
    subprocess.run([sys.executable,'-c',source],cwd=root,check=True,timeout=10)
