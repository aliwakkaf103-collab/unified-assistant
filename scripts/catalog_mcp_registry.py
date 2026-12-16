"""Create a metadata-only snapshot; never install, connect, activate or run MCP servers."""
from __future__ import annotations

import argparse
import gzip
import io
import json
import re
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

SOURCE = 'https://registry.modelcontextprotocol.io/v0.1/servers'
PROVENANCE = 'https://modelcontextprotocol.io/registry/registry-aggregators'
STATUS = 'io.modelcontextprotocol.registry/official'
MAX_BODY = 2_000_000
MAX_PAGES = 25
NAME = re.compile(r'[a-z0-9][a-z0-9.-]{1,127}/[A-Za-z0-9][A-Za-z0-9._/-]{0,126}\Z')
VERSION = re.compile(r'[A-Za-z0-9][A-Za-z0-9._+-]{0,79}\Z')


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def fetch(cursor: str | None) -> dict:
    params = {'limit': '100', 'version': 'latest'}
    if cursor:
        params['cursor'] = cursor
    req = urllib.request.Request(SOURCE + '?' + urllib.parse.urlencode(params),
                                 headers={'Accept':'application/json', 'Accept-Encoding':'gzip', 'User-Agent':'unified-assistant-catalog/1.0'})
    with urllib.request.build_opener(NoRedirect).open(req, timeout=8) as response:
        if response.headers.get_content_type() != 'application/json':
            raise ValueError('Registry response was not JSON')
        raw = response.read(MAX_BODY + 1)
        if len(raw) > MAX_BODY:
            raise ValueError('Registry page exceeds byte budget')
        encoding = response.headers.get('Content-Encoding','').lower()
        if encoding == 'gzip':
            with gzip.GzipFile(fileobj=io.BytesIO(raw)) as reader:
                raw = reader.read(MAX_BODY + 1)
        elif encoding not in ('', 'identity'):
            raise ValueError('Unsupported compression')
        if len(raw) > MAX_BODY:
            raise ValueError('Registry page exceeds byte budget')
        return json.loads(raw)


def snapshot(target: int, read_page=fetch) -> dict:
    if type(target) is not int or not 1 <= target <= 2000:
        raise ValueError('Target must be 1 to 2000')
    start = time.monotonic()
    found: dict[str, dict] = {}
    withheld, pages = 0, 0
    visited: set[str] = set()
    cursor = None
    for _ in range(MAX_PAGES):
        if time.monotonic() - start > 90:
            raise ValueError('Registry scan exceeded wall-clock budget')
        doc = read_page(cursor)
        pages += 1
        if not isinstance(doc, dict) or not isinstance(rows := doc.get('servers'), list) or len(rows) > 100 or not isinstance(meta := doc.get('metadata'), dict):
            raise ValueError('Unexpected registry schema')
        for item in rows:
            if not isinstance(item, dict) or not isinstance(server := item.get('server'), dict) or not isinstance(wrapper := item.get('_meta'), dict):
                withheld += 1
                continue
            official = wrapper.get(STATUS)
            name, version = server.get('name'), server.get('version')
            if (not isinstance(official,dict) or official.get('status') != 'active' or official.get('isLatest') is not True
                    or not isinstance(name,str) or not NAME.fullmatch(name) or any(x in ('.', '..', '') for x in name.split('/'))
                    or not isinstance(version,str) or not VERSION.fullmatch(version)):
                withheld += 1
                continue
            # Only identity metadata crosses the intake boundary. Source status says
            # the entry is published. It does not say anything about app permissions.
            key = name.casefold()
            if key in found and (found[key]['name'], found[key]['version']) != (name, version):
                raise ValueError('Inconsistent latest records in registry')
            found[key] = {'name':name, 'version':version, 'local_status':'reference_only'}
        if len(found) >= target:
            break
        cursor = meta.get('nextCursor')
        if cursor is None or cursor == '':
            break
        if not isinstance(cursor,str) or len(cursor) > 512 or not cursor.isascii() or not cursor.isprintable() or cursor in visited:
            raise ValueError('Invalid or repeated pagination cursor')
        visited.add(cursor)
    return {'source':SOURCE, 'documentation':PROVENANCE, 'retrieved_at':datetime.now(timezone.utc).isoformat(),
            'counts':{'cataloged':len(found),'verified':0,'active':0,'withheld':withheld,'pages':pages},
            'target_met':len(found) >= target, 'elapsed_seconds':round(time.monotonic()-start,3),
            'entries':sorted(found.values(), key=lambda row: row['name'])}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--target',type=int,default=1001)
    parser.add_argument('--output',type=Path,required=True)
    args = parser.parse_args()
    result = snapshot(args.target)
    with args.output.open('x', encoding='utf-8') as dst:
        json.dump(result,dst,indent=2)
        dst.write('\n')
    print(json.dumps({key:value for key,value in result.items() if key != 'entries'}))


if __name__ == '__main__':
    main()
