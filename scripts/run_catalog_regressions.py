"""Run the catalog fixture regression pack and ledger check without live credentials.

This driver uses a Python loopback guard for the fixture processes. It is not
an OS sandbox. Real public source checks use catalog_restoration_audit.py.
"""
from __future__ import annotations

import argparse
import json
import os
import re
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from xml.etree import ElementTree

_ROOT = Path(__file__).resolve().parents[1]
_PACKAGES = (
    'apps/api', 'apps/worker', 'packages/domain', 'packages/contracts',
    'packages/policies', 'packages/providers', 'packages/persona', 'packages/helpers',
    'packages/jobs', 'packages/voice',
)
_UNIT = (
    'mcp_registry_index', 'verify_mcp_reference_index', 'merge_mcp_registry_window', 'mcp_plugins', 'rex_rebuild', 'catalog_fiscal3',
    'catalog_audit_selection', 'catalog_ledger_check', 'catalog_evidence_merge', 'run_catalog_regressions',
    'render_catalog_ledger_ar', 'render_catalog_overview', 'preview_catalog_allowlist', 'catalog_reference_scopes', 'replay_recovery_bundle',
    'conversation_export_p01', 'share_summary_p02',
    'stage_skill_archive', 'verify_skill_reference_manifest', 'public_provider_http', 'public_provider_dispatch',
    'quick_answers_batch14', 'provider_directory', 'conversation_reads',
    'web_conversation_entry_points', 'skill_foundry_f06', 'skill_sandbox_p7',
)
_SECURITY = (
    'privacy_b7', 'tenant_isolation_and_rls', 'no_unauthenticated_share_routes_b066',
    'provider_startup_guard_p9_3', 'provider_selection_worker_preflight_p9_3',
)

_GUARD = '''import os
import socket

_allowed = {None, "localhost", "127.0.0.1", "::1", b"localhost", b"127.0.0.1", b"::1"}
_addrinfo, _byname, _byname_ex = socket.getaddrinfo, socket.gethostbyname, socket.gethostbyname_ex
_connect, _connect_ex, _sendto = socket.socket.connect, socket.socket.connect_ex, socket.socket.sendto

def _host(host):
    if host not in _allowed:
        raise OSError("Catalog fixture external networking is disabled")

def getaddrinfo(host, *args, **kwargs):
    _host(host)
    return _addrinfo(host, *args, **kwargs)

def gethostbyname(host):
    _host(host)
    return _byname(host)

def gethostbyname_ex(host):
    _host(host)
    return _byname_ex(host)

def _address(sock, address):
    if sock.family in (socket.AF_INET, socket.AF_INET6):
        _host(address[0])

def connect(self, address):
    _address(self, address)
    return _connect(self, address)

def connect_ex(self, address):
    _address(self, address)
    return _connect_ex(self, address)

def sendto(self, data, *args):
    _address(self, args[-1])
    return _sendto(self, data, *args)

socket.getaddrinfo, socket.gethostbyname, socket.gethostbyname_ex = getaddrinfo, gethostbyname, gethostbyname_ex
socket.socket.connect, socket.socket.connect_ex, socket.socket.sendto = connect, connect_ex, sendto
os.environ["CATALOG_LOOPBACK_GUARD_ACTIVE"] = "1"
'''


def build_env(scratch: Path, root: Path = _ROOT) -> dict[str,str]:
    """Use only fixture config; do not copy credentials or deployment switches."""
    scratch.joinpath('sitecustomize.py').write_text(_GUARD,encoding='utf-8')
    env={k:os.environ[k] for k in ('PATH','LANG','LC_ALL','TZ','SYSTEMROOT') if k in os.environ}
    env.update({'APP_ENV':'development','MODEL_PROVIDER':'mock','A30_TEXT_ONLY_PILOT':'true',
                'TMPDIR':str(scratch),'HOME':str(scratch),'PYTHONNOUSERSITE':'1',
                'PYTHONPATH':os.pathsep.join(map(str,(scratch,root,*(root/p for p in _PACKAGES))))})
    return env


def test_paths(root: Path = _ROOT) -> list[str]:
    unit=root/'tests/unit';sec=root/'tests/security'
    chosen={unit/f'test_{name}.py' for name in _UNIT} | {sec/f'test_{name}.py' for name in _SECURITY}
    chosen.update(unit.glob('test_catalog_ordinary*.py'))
    chosen.update(unit.glob('test_restored_catalog*.py'))
    if not all(p.is_file() for p in chosen):
        raise ValueError('A catalog regression fixture file is missing.')
    return [str(p.relative_to(root)) for p in sorted(chosen)]


def passed_suite(path: Path) -> int:
    root=ElementTree.parse(path).getroot()
    suites=[root] if root.tag=='testsuite' else root.findall('testsuite')
    if not suites:
        raise ValueError('Focused test result does not contain a JUnit suite.')
    return sum(int(s.attrib['tests'])-sum(int(s.attrib.get(k,0)) for k in ('skipped','failures','errors')) for s in suites)


def observed_counts(suite: Path, acceptance: str, api: str | None) -> dict[str,int]:
    counts={'focused_tests':passed_suite(suite),'acceptance_scenarios':len(re.findall(r'^PASS  ',acceptance,re.M))}
    if api is not None:
        match=re.findall(r'^OK: .* \(([0-9]+) operations\)\.$',api,re.M)
        if len(match)!=1:
            raise ValueError('API verification did not report an exact operation count.')
        counts['api_operations']=int(match[0])
    return counts


def match_counts(actual: dict[str,int], expected: dict) -> None:
    for k,count in actual.items():
        if type(expected.get(k)) is not int or count!=expected[k] or count<=0:
            raise ValueError(f'Published fixture count for {k} does not match this run: observed {count}.')


def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--evidence',required=True,type=Path)
    parser.add_argument('--skip-openapi',action='store_true')
    args=parser.parse_args()
    if not args.evidence.is_file():
        parser.error('The evidence file must already exist locally.')
    with TemporaryDirectory(prefix='catalog-fixture-') as folder:
        scratch=Path(folder)
        env=build_env(scratch)
        junit=scratch/'focused.xml'
        checks=[
            ['-c','import os; assert os.environ.get("CATALOG_LOOPBACK_GUARD_ACTIVE") == "1"'],
            ['-m','pytest','-q',f'--junitxml={junit}',*test_paths()],
            ['scripts/unified_acceptance.py'],
            ['scripts/check_catalog_ledger.py','--evidence',str(args.evidence.resolve()),
             '--pending-baseline','docs/integrations/recovery-wave17-evidence.json'],
            ['scripts/render_catalog_ledger_ar.py','--evidence',str(args.evidence.resolve()),
             '--check','docs/integrations/RECOVERY_CURRENT_AR.md'],
            ['scripts/render_catalog_overview.py','--evidence',str(args.evidence.resolve()),'--check'],
            ['scripts/catalog_reference_scopes.py','--evidence',str(args.evidence.resolve()),
             '--check','docs/integrations/catalog-new-reference-scopes.json'],
        ]
        if not args.skip_openapi:
            checks += [['scripts/openapi_contract_check.py'],['scripts/check_api_endpoints_drift.py']]
        counted={}
        for command in checks:
            capture=command[0] in {'scripts/unified_acceptance.py','scripts/check_api_endpoints_drift.py'}
            try:
                process=subprocess.run([sys.executable,*command],cwd=_ROOT,env=env,timeout=75,check=True,
                                       text=True,stdout=subprocess.PIPE if capture else None)
                if capture:
                    print(process.stdout,end='',flush=True)
                    counted[command[0]]=process.stdout
            except subprocess.CalledProcessError as exc:
                if exc.stdout:
                    print(exc.stdout,end='',flush=True)
                raise SystemExit(exc.returncode) from None
            except subprocess.TimeoutExpired:
                raise SystemExit('A fixture verification step timed out; no full pass claimed.') from None
        actual=observed_counts(junit,counted['scripts/unified_acceptance.py'],counted.get('scripts/check_api_endpoints_drift.py'))
        summary=_ROOT/'docs/integrations/catalog-local-verification.json'
        try:
            match_counts(actual,json.loads(summary.read_text(encoding='utf-8')))
        except (ValueError,OSError) as exc:
            raise SystemExit(str(exc)) from None
        print(json.dumps(actual,sort_keys=True))


if __name__=='__main__':
    main()
