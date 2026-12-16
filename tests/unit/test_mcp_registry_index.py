from hashlib import sha256

import pytest

from providers.mcp_plugins import import_mcp_tools_sync
from providers.tool_gateway import ProductionToolGateway
from scripts.catalog_mcp_registry import STATUS, snapshot


def row(name, version='1.0', status='active'):
    return {'server': {'name':name, 'version':version, 'description':'untrusted fixture', 'remotes':[{'url':'https://example.test'}]},
            '_meta':{STATUS:{'status':status,'isLatest':True}}}


def test_snapshot_is_paginated_deduplicated_and_inert():
    pages = {None:{'servers':[row('org.example/one'),row('org.example/no',status='deleted')], 'metadata':{'nextCursor':'page-2'}},
             'page-2':{'servers':[row('org.example/one'),row('org.example/two')],'metadata':{}}}
    data=snapshot(2,pages.__getitem__)
    assert data['counts'] == {'cataloged':2,'verified':0,'active':0,'withheld':1,'pages':2}
    assert data['target_met'] and all(set(entry)=={'name','version','local_status'} for entry in data['entries'])
    assert all(entry['local_status']=='reference_only' for entry in data['entries'])


def test_cursors_and_conflicting_latest_fail_closed():
    with pytest.raises(ValueError, match='pagination cursor'):
        snapshot(2,lambda _: {'servers':[], 'metadata':{'nextCursor':'same'}})
    with pytest.raises(ValueError, match='Inconsistent latest'):
        snapshot(2,lambda _: {'servers':[row('org.example/one'),row('org.example/one','2.0')], 'metadata':{}})


def test_unreviewed_inventory_cannot_connect_or_activate():
    gateway=ProductionToolGateway()
    for descriptor in ({'url':'https://example.test'}, 'https://example.test'):
        with pytest.raises(ValueError, match='in-process'):
            import_mcp_tools_sync(descriptor,gateway,server_name='demo',operator_allowlist={'sample'})
    assert not any(t['name'].startswith('mcp:') for t in gateway.list_tools())


def test_local_read_only_annotation_needs_review_and_cannot_run_with_approval_only():
    from fastmcp import FastMCP

    server=FastMCP('local')
    called=[]

    @server.tool(annotations={'readOnlyHint':True,'destructiveHint':False})
    def sample() -> str:
        called.append(True)
        return sha256(b'data').hexdigest()

    name='mcp:demo:sample'
    gateway=ProductionToolGateway()
    result=import_mcp_tools_sync(server,gateway,server_name='demo',operator_allowlist={'sample'})
    assert not result[0].executable_read_only
    outcome=gateway.execute(name,{},tenant_id='tenant-x',allowed_tools={name},approval_valid=True)
    assert not outcome.ok and called==[]
