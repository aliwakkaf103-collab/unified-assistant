"""The inert draft schema shared by the skill archive importer and offline verifier."""
from __future__ import annotations

import re

SLUG = re.compile(r'[a-z][a-z0-9-]{0,63}\Z')
SHA256 = re.compile(r'[a-f0-9]{64}\Z')


def reference_draft(namespace: str, slug: str, archive_digest: str, path: str, body_digest: str) -> dict:
    manifest = {
        'skill_id': f'imported-{namespace}-{slug}', 'name': slug,
        'version': '0.1.0', 'description': 'Imported guidance reference. Review required; execution disabled.',
        'inputs': {'type': 'object'}, 'outputs': {'type': 'object'}, 'permissions': [], 'allowed_tools': [],
        'model_policy': {'complexity': 'low'}, 'timeout': 30,
        'budget_limits': {'max_cost_usd': 0.0},
        'execution_policy': {'reference_only': True, 'allow_host_fs': False, 'allow_docker_socket': False,
                             'egress_allowlist': [], 'steps': []},
        'provenance': {'archive_sha256': archive_digest, 'member_path': path, 'member_sha256': body_digest},
    }
    return {'approval_status': 'draft', 'needs_human_review': True, 'manifest': manifest}
