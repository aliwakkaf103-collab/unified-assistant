import subprocess
import sys
from scripts import run_catalog_regressions as runner


def test_fixture_environment_does_not_inherit_integration_config(monkeypatch,tmp_path):
    monkeypatch.setenv('DATABASE_URL','fixture sentinel database')
    monkeypatch.setenv('TELEGRAM_BOT_TOKEN','fixture sentinel telegram')
    monkeypatch.setenv('A30_PUBLIC_PROVIDER_LOOKUPS','true')
    monkeypatch.setenv('CATALOG_LOOPBACK_GUARD_ACTIVE','untrusted environment marker')
    env=runner.build_env(tmp_path)
    assert all(k not in env for k in ('DATABASE_URL','TELEGRAM_BOT_TOKEN','A30_PUBLIC_PROVIDER_LOOKUPS','CATALOG_LOOPBACK_GUARD_ACTIVE'))
    assert env['MODEL_PROVIDER']=='mock'
    assert 'test_catalog_ledger_check.py' in '\n'.join(runner.test_paths())


def test_fixture_guard_blocks_non_loopback_dns_before_any_request(tmp_path):
    env=runner.build_env(tmp_path)
    code='''import os, socket
assert os.environ["CATALOG_LOOPBACK_GUARD_ACTIVE"] == "1"
assert socket.getaddrinfo("127.0.0.1", 80)
try:
    socket.getaddrinfo("example.test", 443)
except OSError as exc:
    assert "external networking is disabled" in str(exc)
else:
    raise AssertionError("fixture lookup escaped the loopback guard")
'''
    subprocess.run([sys.executable,'-c',code],env=env,check=True,timeout=10)


def test_counts_are_measured_and_skip_records_do_not_count(tmp_path):
    path=tmp_path/'focused.xml'
    path.write_text('<testsuites><testsuite tests="5" skipped="1" failures="0" errors="0" /></testsuites>')
    counts=runner.observed_counts(path,'PASS  one\nPASS  two\n','OK: app docs (231 operations).\n')
    assert counts=={'focused_tests':4,'acceptance_scenarios':2,'api_operations':231}
    runner.match_counts(counts,counts)
    assert 'api_operations' not in runner.observed_counts(path,'PASS  one\n',None)


def test_claim_cannot_exceed_observed_fixture_passes():
    import pytest
    with pytest.raises(ValueError,match='observed 4'):
        runner.match_counts({'focused_tests':4},{'focused_tests':5})
