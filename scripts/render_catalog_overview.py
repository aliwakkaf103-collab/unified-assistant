"""Render the current English catalog overview without rewriting historical notes."""
from __future__ import annotations

import argparse
from pathlib import Path
import re

if __package__:
    from .check_catalog_ledger import _time, summarize_runs
    from .render_catalog_ledger_ar import read
else:
    from check_catalog_ledger import _time, summarize_runs
    from render_catalog_ledger_ar import read

_ROOT=Path(__file__).resolve().parents[1]/'docs'
_START='<!-- catalog-overview:start -->'
_END='<!-- catalog-overview:end -->'


def overview(evidence: dict, name: str, fixtures: dict) -> str:
    if not re.fullmatch(r'recovery-wave[0-9]+-evidence\.json',name) or fixtures.get('evidence')!=name:
        raise ValueError('The overview and fixture counts must use the same saved audit.')
    checks=evidence['upstream_checks']
    historical=sum(r['previous_checkpoint']=='restored' for r in checks)
    pending=len(evidence['historical_pending'])
    current=sum(r['previous_checkpoint']=='new' for r in checks)
    run=summarize_runs(evidence)
    time_full=_time(evidence.get('last_full_repeat_at_utc',evidence['checked_at_utc']))
    time_current=_time(evidence['checked_at_utc'])
    mcp=evidence['mcp_registry_snapshot']; skills=evidence['skills']
    return f'''# Unified catalog restoration

- Original historical roster: **{historical}/{historical+pending}** received a verified upstream example on the recovered source. **{pending}** are held with their exact individual reasons.
- New references: **{current}**, separate from historical restoration and not a deployment count.
- Latest full repeat: **{run['full_passed']}/{run['full_total']}** at {time_full} Damascus time ({run['full_historical_passed']}/{run['full_historical_total']} historical, {run['full_new_passed']}/{run['full_new_total']} then-new). Subsequent selected batches verified {run['selected']} new examples in {run['selected_runs']} checks. Latest check included in this audit: {time_current} Damascus time. These were not one simultaneous pass.
- Local clean replay: **{fixtures['focused_tests']}** focused tests, **{fixtures['acceptance_scenarios']}** synthetic web/Telegram scenarios, **{fixtures['api_operations']}** API operations checked. No production turn or deployment was verified.
- MCP and skill references: **{mcp['cataloged_reference_only']:,}** MCP metadata rows and **{skills['reference_only_staged']}** inert skill drafts. **{mcp['external_verified']}** external MCP connectors verified, **{mcp['external_activated']}** activated, **{skills['installed_or_executed_from_archive']}** archived skills installed or executed.

[Current Arabic ledger](integrations/RECOVERY_CURRENT_AR.md) · [Current audit evidence](integrations/{name}) · [New-reference scope index](integrations/catalog-new-reference-scopes.json) · [Original held reasons](integrations/RECOVERY_WAVE17_AR.md)
'''


def splice(document: str, block: str) -> str:
    if document.count(_START)!=1 or document.count(_END)!=1 or document.index(_START)>document.index(_END):
        raise ValueError('Exactly one ordered pair of overview markers is required.')
    a,rest=document.split(_START)
    _,b=rest.split(_END)
    return a+_START+'\n\n'+block.rstrip()+'\n\n'+_END+b


def main() -> None:
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--evidence',required=True,type=Path)
    p.add_argument('--fixtures',type=Path,default=_ROOT/'integrations/catalog-local-verification.json')
    p.add_argument('--document',type=Path,default=_ROOT/'CATALOG_RESTORATION.md')
    p.add_argument('--check',action='store_true')
    args=p.parse_args()
    try:
        old=args.document.read_text(encoding='utf-8')
        new=splice(old,overview(read(args.evidence),args.evidence.name,read(args.fixtures)))
        if args.check:
            if new!=old:
                raise ValueError('The English overview is stale.')
        else:
            print(new,end='')
    except (OSError,ValueError,KeyError,TypeError) as exc:
        p.error(str(exc))


if __name__=='__main__':
    main()
