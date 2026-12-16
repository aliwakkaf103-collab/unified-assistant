"""One local Web chat to one isolated browser request. Default is synthetic."""
import os
from pathlib import Path
import secrets
import sys
import tempfile
from unittest import mock
from contextlib import nullcontext

ROOT = Path(__file__).resolve().parents[1]
for package in ('apps/api','packages/domain','packages/contracts','packages/policies','packages/providers','packages/persona','packages/helpers','packages/jobs','packages/voice'):
    sys.path.insert(0,str(ROOT/package))


def main(libs: Path, *, live: bool) -> int:
    with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ,dict(
            APP_ENV='development',DATABASE_URL=f'sqlite:///{tmp}/public.sqlite3',MODEL_PROVIDER='mock',
            A30_LOCKDOWN='false',A30_TEXT_ONLY_PILOT='true',TELEGRAM_BOT_TOKEN='')):
        from fastapi.testclient import TestClient
        from app import conversations_api as conversations, public_browser_fixture as browser, public_browser_egress as broker
        from app.db import db_session, init_db
        from app.main import app
        from app.verified_source_reply import for_history

        init_db()
        client=TestClient(app)
        password='Aq9!' + secrets.token_urlsafe(24)
        email='test@example.invalid'
        assert client.post('/api/v1/auth/register',json={'email':email,'password':password,'display_name':'Read rehearsal',
            'tenant_name':'Read Fixture','tenant_slug':'pinned-public-one-shot'}).status_code==201
        auth=client.post('/api/v1/auth/session',json={'email':email,'password':password})
        assert auth.status_code==200
        h={'Authorization':f"Bearer {auth.json()['data']['access_token']}"}
        project=client.get('/api/v1/projects',headers=h).json()['data']['items'][0]['id']
        conv=client.post('/api/v1/conversations',headers=h,json={'project_id':project}).json()['data']['id']
        with db_session() as db:
            context=db.execute('SELECT tenant_id,created_by FROM conversations WHERE id=?',(conv,)).fetchone()
        capability=broker.OnePublicRead()
        app.state.public_browser_fixture=browser.LocalBrowserFixture(context['tenant_id'],context['created_by'],libs,capability)
        try:
            sample_title='Read-only browser bridge fixture ' + secrets.token_hex(8)
            # The fixture tries script, a form and subresource markup. The safe title is the static DOM title.
            payload=(f'<html><head><title>{sample_title}</title></head><body>'
                     '<script>document.title="DO NOT TAKE THIS VALUE"</script>'
                     '<form action="/unexpected" method="post"></form><img src="/never-loaded"></body></html>').encode()
            fake_transport=mock.patch.object(broker,'_exact_get',return_value=payload) if not live else nullcontext()
            with fake_transport as fake, \
                 mock.patch.object(conversations,'_generate_chat_reply',side_effect=AssertionError('Browser entered model')) as model, \
                 mock.patch.object(conversations,'maybe_autotitle',side_effect=AssertionError('Browser entered autotitle')) as autotitle, \
                 mock.patch.object(conversations,'_extract_memory_candidates',side_effect=AssertionError('Browser entered memory')) as memory:
                req={'content':'Open https://playwright.dev/docs/intro and tell me the page title'}
                route=f'/api/v1/conversations/{conv}/messages'
                first=client.post(route,headers=h,json=req)
                assert first.status_code==202
                result=first.json()['data']
                sources=result['reply_sources']
                attempted=capability.requested
                if not sources or sources[0]['kind']!=browser.LIVE_KIND:
                    if live:
                        print('HOLD: local chat returned no verified title; isolated browser requested fixed document:',attempted)
                        return 1
                    raise AssertionError('Synthetic bridge did not verify title')
                assert attempted and sources[0]['url']==broker.URL
                assert result['reply_content'].endswith('\n'+broker.URL)
                if fake:
                    fake.assert_called_once_with()
                    assert sample_title in result['reply_content']
                again=client.post(route,headers=h,json=req).json()['data']
                assert again['reply_sources'][0]['kind']!=browser.LIVE_KIND
                assert 'did not retry' in again['reply_content']
                if fake:
                    fake.assert_called_once_with()
                with db_session() as db:
                    stored=db.execute('SELECT sender_type,content,attachments FROM messages WHERE id=?',(result['reply_message_id'],)).fetchone()
                    assert 'omitted' in for_history(stored)
                for isolated in (model,autotitle,memory):
                    isolated.assert_not_called()
                print('PASS:', 'public HTTPS bytes rendered through real local project chat' if live else 'synthetic bytes rendered through real local project chat')
                print(result['reply_content'])
                print('Replay held. No model, autotitle or memory call.')
                return 0
        finally:
            del app.state.public_browser_fixture


if __name__=='__main__':
    if len(sys.argv) not in {2,3} or (len(sys.argv)==3 and sys.argv[2]!='--one-public-read'):
        raise SystemExit('Supply the project Playwright node_modules path; optionally --one-public-read.')
    raise SystemExit(main(Path(sys.argv[1]).resolve(),live=len(sys.argv)==3))
