"""Local-only project-chat path for one read-only browser rehearsal."""
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import subprocess

from app.config import settings
from app import public_read_plan
from app.public_browser_egress import OnePublicRead

KIND = 'local_public_browser_fixture'
LIVE_KIND = 'local_pinned_public_browser_read'
LABEL = 'Local Chromium fixture, not the public site'
UNTRUSTED = 'external_untrusted_display_only'
_COMMAND = re.compile(r'(?:open|visit) (?:https://)?playwright\.dev/docs/intro/? and (?:tell me|read) (?:the|its) (?:page )?title[?.]?|(?:افتح|افتحي) (?:https://)?playwright\.dev/docs/intro/? (?:وقلي|وقلّي|وقل لي) (?:شو )?عنوان الصفحة[؟?]?',re.IGNORECASE)
_TITLE = re.compile(r'Local Example [0-9a-f]{16}')
_ASSERTIONS_TITLE = re.compile(r'Local Assertions [0-9a-f]{16}')


@dataclass(frozen=True)
class LocalBrowserFixture:
    tenant_id: str
    user_id: str
    node_modules: Path
    live_read: OnePublicRead | None = None
    route_reads: bool = False
    release_fixture: public_read_plan.ReleaseFixture | None = None
    browser_permitted: bool = True

    def __post_init__(self):
        if self.route_reads and self.live_read is not None:
            raise ValueError('The routing rehearsal cannot use the existing live read permit')


def _selected(request, ctx):
    if request is None or settings.app_env.lower() not in {'test','development'}:
        return None
    if os.getenv('APP_ENV',settings.app_env).lower() not in {'test','development'}:
        return None
    state = getattr(request.scope.get('app'),'state',None)
    f = getattr(state,'public_browser_fixture',None)
    return f if type(f) is LocalBrowserFixture and (f.tenant_id,f.user_id)==(ctx.tenant_id,ctx.user_id) else None


def applies(request, ctx, text: str) -> bool:
    f=_selected(request,ctx)
    if f is None:
        return False
    if f.route_reads:
        return public_read_plan.select(text,connector=type(f.release_fixture) is public_read_plan.ReleaseFixture,
                                       browser=f.browser_permitted) is not None
    return bool(len(text)<=180 and _COMMAND.fullmatch(text.strip()))


def reply(request,ctx,conn,conversation,text,*,direct,linked_chat,has_attachments):
    f = _selected(request,ctx)
    if not f or not applies(request,ctx,text):
        return None
    plan = (public_read_plan.select(text,connector=type(f.release_fixture) is public_read_plan.ReleaseFixture,
                                    browser=f.browser_permitted) if f.route_reads else None)
    ar = plan.ar if plan else text.lstrip().startswith('افتح')
    def message(en,sy):
        return sy if ar else en
    scope = conn.execute('''SELECT 1 FROM conversations AS c JOIN projects AS p
        ON p.id=c.project_id AND p.tenant_id=c.tenant_id
        WHERE c.id=? AND c.tenant_id=? AND c.created_by=? AND p.owner_id=?
          AND p.status='active' AND c.deleted_at IS NULL''',
        (conversation,ctx.tenant_id,ctx.user_id,ctx.user_id)).fetchone()
    if linked_chat and not conn.execute('''SELECT 1 FROM telegram_links WHERE id=? AND tenant_id=? AND user_id=?
        AND conversation_id=? AND revoked_at IS NULL''',(linked_chat,ctx.tenant_id,ctx.user_id,conversation)).fetchone():
        direct = False
    source = [{'kind':KIND,'label':LABEL}]
    if conn.dialect!='sqlite' or not direct or not scope or has_attachments:
        return message('The browser test needs a direct text request in your own chat. No page was opened.',
                       'تجربة المتصفح بدها طلب نصّي مباشر بمحادثتك. ما فتحت شي.'), source
    if plan and plan.route is public_read_plan.Route.HOLD:
        return message('That read is not available in this test. No connector or browser was opened.',
                       'هالقراءة مو متاحة بهالتجربة. ما فتحت ربط ولا متصفح.'), source
    if plan and plan.route is public_read_plan.Route.CONNECTOR:
        from app import public_release
        from app.verified_source_reply import ProviderStatus

        canonical='إصدار عام: fastapi 0.115.0' if ar else 'public release: fastapi 0.115.0'
        output=public_release.lookup(canonical,read_record=f.release_fixture.read)
        if not output or isinstance(output,ProviderStatus):
            return message('The GitHub connector did not verify the release. No browser was opened.',
                           'ربط غيت هاب ما أكّد الإصدار. ما فتحت المتصفح.'), source
        record=output.split('\n',1)[0]
        return message(f'GitHub connector test record: {record}. No browser was opened.',
                       f'سجل تجريبي من ربط غيت هاب: {record}. ما فتحت المتصفح.'), [
                    {'kind':KIND,'label':'Local GitHub connector fixture','route':'connector'}]
    try:
        root = Path(__file__).resolve().parents[3]
        script = root/'tests/fixtures/public_browser/public-read.sh'
        if type(f.live_read) is OnePublicRead:
            public_title = f.live_read.browser_title(root,script,f.node_modules)
            return message(f'The page title is {public_title.text}.\n{public_title.url}',
                           f'عنوان الصفحة: {public_title.text}.\n{public_title.url}'), [
                {'kind':LIVE_KIND,'label':'Observed public page title, display only','url':public_title.url,'trust':UNTRUSTED}]
        argv=[str(script),str(f.node_modules)]
        if plan and plan.route is public_read_plan.Route.BROWSER:
            argv.append('--assertions-fixture')
        run = subprocess.run(argv, cwd=root, env={'PATH':'/usr/bin:/bin'},
                             stdin=subprocess.DEVNULL, capture_output=True, check=True, text=True, timeout=18)
        result = json.loads(run.stdout) if len(run.stdout)<512 else None
        if (not isinstance(result,dict) or set(result)!={'kind','title'} or result['kind']!='loopback_browser_fixture'
                or not isinstance(result['title'],str) or not (_ASSERTIONS_TITLE if plan else _TITLE).fullmatch(result['title'])):
            raise ValueError('Invalid local browser output')
    except (OSError, ValueError, subprocess.SubprocessError):
        if f.live_read is not None:
            return message('I did not verify a new title from the public page. I did not retry.',
                           'ما تأكدت من عنوان جديد للصفحة العامة، وما كرّرت المحاولة.'), source
        return message('The local browser test did not return a verified page title. The public site was not opened.',
                       'تجربة المتصفح المحلية ما رجّعت عنوان صفحة مؤكّد. ما فتحت الموقع العام.'), source
    title = result['title']
    if plan and plan.route is public_read_plan.Route.BROWSER:
        return message(f'Browser fallback read this title from a local documentation fixture: {title}. The public site was not opened.',
                       f'المتصفح البديل قرأ هالعنوان من صفحة توثيق تجريبية: {title}. ما فتحت الموقع العام.'), [
                    {'kind':KIND,'label':LABEL,'route':'browser','trust':UNTRUSTED}]
    return message(f'Chromium read this title from the local test page: {title}. The public site was not opened.',
                   f'قرأت هالعنوان من صفحة الاختبار المحلية بالمتصفح: {title}. ما فتحت الموقع العام.'), [source[0] | {'trust':UNTRUSTED}]
