"""One-shot, read-only audits of fixed catalog examples, never a production check."""
from __future__ import annotations

from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
from threading import local
from time import sleep
from urllib.parse import urlencode

from app import public_provider_http, quick_answers
from app import new_catalog_examples, public_catalog_registry
from app.catalog_scope_hold import HELD_ORIGINAL_IDS
from app.historical_catalog_examples import HISTORICAL_EXAMPLES
from app.verified_source_reply import ProviderReply, ProviderStatus

if __package__:
    from .catalog_historical_roster import HISTORICAL_BATCHES
else:
    from catalog_historical_roster import HISTORICAL_BATCHES

NEW_EXAMPLES = new_catalog_examples.ENGLISH_AUDIT_CASES
FAILED_PRIOR = {'rocket-launches':'Not restored: no verified future launch on adapter check, and HTTP 403 on follow-up.'}


def audit(only: list[str] | None = None) -> dict:
    routes = public_catalog_registry.ROUTES
    labels = {slug:label for slug, _, label in routes}
    cases = HISTORICAL_EXAMPLES | NEW_EXAMPLES
    roster = [slug for batch in HISTORICAL_BATCHES for slug in batch]
    if (len(roster) != 100 or len(set(roster)) != 100 or set(HISTORICAL_EXAMPLES) - set(roster)
            or set(NEW_EXAMPLES) & set(roster) or (set(roster)-set(HISTORICAL_EXAMPLES))!=HELD_ORIGINAL_IDS or len(labels) != len(routes) or set(labels) != set(cases)):
        raise ValueError('Catalog audit and code inventory disagree')
    selected = set(cases) if only is None else set(only)
    if not selected or selected - set(cases):
        raise ValueError('Select exact IDs with fixed audit examples. Pending and unknown IDs cannot be queried.')
    # A selected audit checks only those examples; unselected routes get no outcome.
    mode = 'inventory_repeat' if only is None else 'selected_examples'
    state = local()
    original_get = public_provider_http.get

    def observed_get(url, params, **kw):
        try:
            result=original_get(url, params, **kw)
        except public_provider_http.ProviderReadError as exc:
            # Policy rejections and local cooldown happen before transport. An
            # unattempted endpoint is not evidence of an upstream check.
            if exc.code not in {'path_rejected','query_rejected','local_cooldown'}:
                state.targets.append(url + ('?' + urlencode(params, doseq=True) if params else ''))
            state.diagnostic = {'code': exc.code}
            if exc.status is not None:
                state.diagnostic['http_status'] = exc.status
            raise
        state.targets.append(url + ('?' + urlencode(params, doseq=True) if params else ''))
        return result


    def check(slug: str) -> dict:
        state.targets = []
        state.diagnostic = None
        try:
            reply = quick_answers.answer(cases[slug], enable_provider_lookups=True, provider_allowlist=frozenset({slug}))
            outcome = 'verified' if (isinstance(reply,ProviderReply) and reply.provider == labels[slug] and len(state.targets)==1) else 'unavailable' if isinstance(reply,ProviderStatus) else 'unexpected_result'
        except Exception:
            outcome = 'unavailable'
        diagnostic = None if outcome == 'verified' else (state.diagnostic or {'code': 'adapter_result_not_validated'})
        return {'slug':slug, 'label':labels[slug], 'example':cases[slug], 'source_urls':state.targets,
                'previous_checkpoint':'restored' if slug in HISTORICAL_EXAMPLES else 'new',
                'current_upstream_check':outcome, 'diagnostic':diagnostic, 'activated':False, 'deployed':False}

    public_provider_http.get = observed_get
    try:
        with ThreadPoolExecutor(max_workers=4) as pool:
            # Both NASA examples use one host and must respect its read cooldown.
            nasa_pair = {'nasa-small-body', 'nasa-asteroid-approaches'}
            deferred = {'nasa-small-body'} if nasa_pair <= selected else set()
            checked = list(pool.map(check, sorted(selected - deferred)))
            if deferred:
                sleep(2.1)
                checked.append(check('nasa-small-body'))
            checked.sort(key=lambda row: row['slug'])
    finally:
        public_provider_http.get = original_get
    pending = [{'slug':slug, 'batch':i, 'verification':'blocked_403_or_unverifiable' if slug in FAILED_PRIOR else 'not_revalidated',
                'note':FAILED_PRIOR.get(slug,'Not counted on this build.'), 'activated':False, 'deployed':False}
               for i,batch in enumerate(HISTORICAL_BATCHES, start=1) for slug in batch if slug not in HISTORICAL_EXAMPLES]
    return {'checked_at_utc':datetime.now(timezone.utc).isoformat(), 'mode':mode, 'checked_example_ids':sorted(selected),
            'upstream_checks':checked, 'historical_pending':pending,
            'scope':'Fixed public example queries only. Live upstream is not live bot or production verification.'}


if __name__ == '__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--only', action='append', metavar='ADAPTER_ID',
                        help='Check only this exact adapter example; repeat for a small batch.')
    options = parser.parse_args()
    try:
        result = audit(options.only)
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps(result,ensure_ascii=False,indent=2))
