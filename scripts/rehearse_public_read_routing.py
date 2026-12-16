"""Run the bounded bilingual planner through local project Web and Telegram chat."""
from dataclasses import replace
from pathlib import Path
import os
import re
import secrets
import socket
import subprocess
import sys
import tempfile
from unittest import mock

ROOT=Path(__file__).resolve().parents[1]
for part in ('apps/api','packages/domain','packages/contracts','packages/policies','packages/providers','packages/persona','packages/helpers','packages/jobs','packages/voice'):
    sys.path.insert(0,str(ROOT/part))


def main(libs):
    with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ,dict(
        APP_ENV='development',DATABASE_URL=f'sqlite:///{tmp}/routes.sqlite3',MODEL_PROVIDER='mock',
        A30_LOCKDOWN='false',A30_TEXT_ONLY_PILOT='true',TELEGRAM_WEBHOOK_SECRET='local-routing-only',
        A30_PILOT_DURABLE_TELEGRAM='false',TELEGRAM_BOT_TOKEN='')):
        from fastapi.testclient import TestClient
        from app import conversations_api as conv_api, public_browser_fixture as browser, public_provider_http as provider
        from app import public_read_plan as plan, telegram_channel as tg
        from app.db import db_session, init_db
        from app.main import app
        from app.verified_source_reply import for_history

        init_db()
        client=TestClient(app)
        email='test@example.invalid'
        password='Aq9!' + secrets.token_urlsafe(24)
        tenant='public-route-fixture'
        assert client.post('/api/v1/auth/register',json={'email':email,'password':password,'display_name':'Routing fixture',
            'tenant_name':'Public route fixture','tenant_slug':tenant}).status_code==201
        auth=client.post('/api/v1/auth/session',json={'email':email,'password':password})
        assert auth.status_code==200
        headers={'Authorization':f"Bearer {auth.json()['data']['access_token']}"}
        project=client.get('/api/v1/projects',headers=headers).json()['data']['items'][0]['id']
        conv=client.post('/api/v1/conversations',headers=headers,json={'project_id':project}).json()['data']['id']
        with db_session() as db:
            ctx=db.execute('SELECT tenant_id,created_by FROM conversations WHERE id=?',(conv,)).fetchone()
        cfg=browser.LocalBrowserFixture(ctx['tenant_id'],ctx['created_by'],libs,route_reads=True,
                                       release_fixture=plan.ReleaseFixture('Synthetic FastAPI release '+secrets.token_hex(5)))
        app.state.public_browser_fixture=cfg
        repo_calls=[]
        launches=[]
        messages=[]
        real_run=subprocess.run
        real_record=plan.ReleaseFixture.read

        def record(f,url,params):
            repo_calls.append((url,params))
            return real_record(f,url,params)
        def run(args,**kw):
            assert str(args[0]).endswith('/tests/fixtures/public_browser/public-read.sh')
            assert len(args)==3 and args[2]=='--assertions-fixture'
            launches.append(args[2])
            return real_run(args,**kw)
        def web(text,**fields):
            result=client.post(f'/api/v1/conversations/{conv}/messages',headers=headers,json={'content':text,**fields})
            assert result.status_code==202
            return result.json()['data']
        def telegram(n,text,**fields):
            update={'update_id':n,'message':{'text':text,'chat':{'id':878,'type':'private'},'from':{'id':878,'is_bot':False},**fields}}
            assert client.post(f'/api/v1/channels/telegram/webhook/{tenant}',headers={tg.SECRET_HEADER:'local-routing-only'},json=update).status_code==200
            return messages[-1]

        try:
            link=client.post('/api/v1/channels/telegram/link-code',headers=headers).json()['data']['code']
            with mock.patch.object(socket.socket,'connect',side_effect=AssertionError('Real sockets forbidden')) as net, \
                 mock.patch.object(provider,'get',side_effect=AssertionError('Vendor connector network forbidden')) as vendor, \
                 mock.patch.object(plan.ReleaseFixture,'read',record), mock.patch.object(browser.subprocess,'run',side_effect=run), \
                 mock.patch.object(tg,'send_telegram_message',side_effect=lambda chat,text:messages.append(text)),mock.patch.object(tg,'send_typing'), \
                 mock.patch.object(tg,'_try_phone',side_effect=AssertionError('Planner should not fall through')) as phone, \
                 mock.patch.object(tg,'_maybe_send_voice',side_effect=AssertionError('No voice on fixture results')) as voice, \
                 mock.patch.object(conv_api,'_generate_chat_reply',side_effect=AssertionError('No model on fixture results')) as model, \
                 mock.patch.object(conv_api,'maybe_autotitle',side_effect=AssertionError('No title model on fixture results')) as title, \
                 mock.patch.object(conv_api,'_extract_memory_candidates',side_effect=AssertionError('No fixture memory')) as memory:
                telegram(880,'/start '+link)
                release_en='Could you look up the FastAPI 0.115.0 release on GitHub?'
                release_ar='فيك تتأكدلي من إصدار FastAPI 0.115.0 ع غيت هاب؟'
                docs_en='What is the page title at https://playwright.dev/docs/test-assertions?'
                docs_ar='فيك تفتح playwright.dev/docs/test-assertions وتقلي شو عنوان الصفحة؟'
                en=web(release_en)
                assert en['reply_sources'][0]['route']=='connector' and cfg.release_fixture.record in en['reply_content']
                assert 'سجل تجريبي من ربط غيت هاب' in telegram(881,release_ar)
                assert repo_calls==[(plan.RELEASE_API,{})]*2 and not launches
                en=web(docs_en)
                assert en['reply_sources'][0]['route']=='browser' and 'The public site was not opened.' in en['reply_content']
                ar=telegram(882,docs_ar)
                assert 'المتصفح البديل' in ar and 'ما فتحت الموقع العام' in ar
                obs=[re.search(r'Local Assertions [a-f0-9]{16}',v) for v in (en['reply_content'],ar)]
                assert all(obs) and obs[0].group()!=obs[1].group()
                assert len(launches)==2 and len(repo_calls)==2

                for denied in ('Open https://unknown.invalid/ and tell me its title.',
                               'Open playwright.dev/docs/test-assertions and tell me its title then log in',
                               'Check the release for FastAPI 0.115.1 on GitHub'):
                    denied_reply=web(denied)
                    assert 'No connector or browser was opened.' in denied_reply['reply_content']
                    assert 'route' not in denied_reply['reply_sources'][0]
                assert 'مو متاحة' in telegram(883,'افتح https://unknown.invalid وقلي شو عنوان الصفحة')
                assert 'محوّلة' in telegram(884,docs_ar,forward_origin={'type':'hidden_user'})
                assert 'مباشر' in telegram(885,release_ar,**{'from':{'id':444,'is_bot':False}})
                assert 'No page was opened' in web(docs_en,attachments=[{'type':'other'}])['reply_content']
                app.state.public_browser_fixture=replace(cfg,browser_permitted=False)
                assert 'No connector or browser was opened.' in web(docs_en)['reply_content']
                assert web(release_en)['reply_sources'][0]['route']=='connector'
                app.state.public_browser_fixture=replace(cfg,release_fixture=None)
                assert 'No connector or browser was opened.' in web(release_en)['reply_content']
                app.state.public_browser_fixture=replace(cfg,release_fixture=plan.ReleaseFixture(None))
                failure=web(release_en)
                assert 'did not verify the release' in failure['reply_content'] and 'No browser was opened' in failure['reply_content']
                assert 'route' not in failure['reply_sources'][0]
                assert len(launches)==2 and len(repo_calls)==4
                for unused in (net,vendor,phone,voice,model,title,memory):
                    unused.assert_not_called()
                with db_session() as db:
                    rows=db.execute("SELECT sender_type,content,attachments FROM messages WHERE conversation_id=? AND sender_type='agent'",(conv,)).fetchall()
                    assert len(rows)>=10
                    assert all('omitted' in for_history(row) for row in rows)
        finally:
            del app.state.public_browser_fixture
        print('PASS: natural Syrian/English requests through Web and emulated Telegram chose the configured connector or isolated browser as appropriate.')
        print('PASS: only two browser launches; denied, unknown, forwarded, attached, unavailable and unverified paths never launched or reported success.')


if __name__=='__main__':
    if len(sys.argv)!=2:
        raise SystemExit('Supply the pinned Playwright node_modules path.')
    main(Path(sys.argv[1]).resolve())
