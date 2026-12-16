"""Actual API and authenticated Telegram callback fixtures, never external mail."""
from __future__ import annotations

from dataclasses import replace
import hashlib
from pathlib import Path
import os
import secrets
import socket
import sqlite3
import sys
import tempfile
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for package in ('apps/api','packages/domain','packages/contracts','packages/policies','packages/providers','packages/persona','packages/helpers','packages/jobs','packages/voice'):
    sys.path.insert(0,str(ROOT/package))


def main():
    with tempfile.TemporaryDirectory() as temp, mock.patch.dict(os.environ,dict(
        APP_ENV='development',DATABASE_URL=f'sqlite:///{temp}/app.sqlite3',MODEL_PROVIDER='mock',
        A30_LOCKDOWN='false',A30_TEXT_ONLY_PILOT='true',TELEGRAM_WEBHOOK_SECRET='local-fixture-header',
        A30_PILOT_DURABLE_TELEGRAM='false',TELEGRAM_BOT_TOKEN='',
    )):
        from fastapi.testclient import TestClient
        from app import conversations_api as conv_api, telegram_channel as tg
        from app.db import db_session, init_db
        from app.gmail_draft_chat import APPROVAL_MARK, LocalPreviewFixture
        from app.gmail_draft_journey import Readiness
        from app.gmail_draft_local_save import CALLBACK_PREFIX, LocalDraftMailbox
        from app.main import app
        from app.services import gmail_draft_connector

        init_db()
        mailbox_path=Path(temp)/'only-unsent.sqlite3'
        mailbox=LocalDraftMailbox(mailbox_path)
        client=TestClient(app)
        password='Aq9!' + secrets.token_urlsafe(24)
        email='test@example.invalid'; slug='review-actions-fixture'; cid=701; bot=5501
        reg=client.post('/api/v1/auth/register',json={'email':email,'password':password,'display_name':'Draft review fixture',
                        'tenant_name':'Draft review test','tenant_slug':slug})
        assert reg.status_code==201,reg.status_code

        def login():
            r=client.post('/api/v1/auth/session',json={'email':email,'password':password})
            assert r.status_code==200,r.status_code
            return {'Authorization':f"Bearer {r.json()['data']['access_token']}"}

        first,other=login(),login()
        assert hashlib.sha256(first['Authorization'].encode()).digest()!=hashlib.sha256(other['Authorization'].encode()).digest()
        project=client.get('/api/v1/projects',headers=first).json()['data']['items'][0]['id']
        conversation=client.post('/api/v1/conversations',headers=first,json={'project_id':project}).json()['data']['id']
        endpoint=f'/api/v1/conversations/{conversation}'
        with db_session() as db:
            user=db.execute('SELECT tenant_id,created_by FROM conversations WHERE id=?',(conversation,)).fetchone()
        fixture=LocalPreviewFixture(str(user['tenant_id']),str(user['created_by']),'fixture-mailbox',email,
                                    Readiness.ABSENT,Readiness.READY,True,mailbox,bot)
        delivered=[]
        update_id=14000
        hook=f'/api/v1/channels/telegram/webhook/{slug}'
        secret={tg.SECRET_HEADER:'local-fixture-header'}
        full='بدي تجهّزلي مسودة عالجيميل\nإلى: to@example.invalid\nالموضوع: تجربة محلية\nالنص: بلا إرسال.'

        def next_id():
            nonlocal update_id
            update_id+=1
            return update_id

        def delivered_to_bot(chat_id,text,*,review_button=None):
            delivered.append((chat_id,text,review_button))

        def tg_message(text,meta=None):
            return client.post(hook,headers=secret,json={'update_id':next_id(),'message':{'text':text,
                           'chat':{'id':cid,'type':'private'},'from':{'id':cid,'is_bot':False},**(meta or {})}})

        def tg_click(data,original_preview,*,actor=cid,bot_id=bot,original_button=None,headers=secret,event_id=None):
            event_id = next_id() if event_id is None else event_id
            return client.post(hook,headers=headers,json={'update_id':event_id,'callback_query':{
                'id':str(event_id),'data':data,'from':{'id':actor,'is_bot':False},
                'message':{'message_id':next_id(),'chat':{'id':cid,'type':'private'},'text':original_preview,
                           'from':{'id':bot_id,'is_bot':True},'reply_markup':{'inline_keyboard':[[{'text':'fixture review',
                           'callback_data':original_button if original_button is not None else data}]]}},
            }})

        def web_request(text=full):
            r=client.post(f'{endpoint}/messages',headers=first,json={'content':text})
            assert r.status_code==202,r.status_code
            return r.json()['data']

        def approve(review,headers=first,body=None):
            return client.post(f'{endpoint}/local-draft-review/{review}',headers=headers,
                               json={'confirm':'save_local_unsent_draft'} if body is None else body)

        def cards(headers=first):
            r=client.get(f'{endpoint}/messages',headers=headers)
            assert r.status_code==200,r.status_code
            return [a for row in r.json()['data']['items'] for a in row.get('attachments',[]) if a.get('type')==APPROVAL_MARK]

        def saved():
            with sqlite3.connect(mailbox_path) as c:
                return c.execute('SELECT review_id,fixture_mailbox,recipient,subject,body FROM unsent_drafts ORDER BY rowid').fetchall()

        try:
            app.state.gmail_draft_preview_fixture=fixture
            code=client.post('/api/v1/channels/telegram/link-code',headers=first).json()['data']['code']
            with mock.patch.object(socket.socket,'connect',side_effect=AssertionError('The local rehearsal attempted network I/O')),                  mock.patch.object(tg,'send_telegram_message',side_effect=delivered_to_bot), mock.patch.object(tg,'send_typing'), \
                 mock.patch.object(tg,'_try_phone',return_value='Normal reply fixture'), \
                 mock.patch.object(tg,'_maybe_send_voice'), mock.patch.object(tg,'_ack_review_callback') as ack, \
                 mock.patch.object(conv_api,'_generate_chat_reply',side_effect=AssertionError('Preview reached the model')) as model, \
                 mock.patch.object(gmail_draft_connector,'save_verified_draft',side_effect=AssertionError('Local approval called Gmail')) as external:
                assert tg_message('/start '+code).status_code==200
                web=web_request(); rid=web['local_draft_preview']['id']; issued=web['reply_content']
                assert 'ما حفظت شي لسا' in issued and web['local_draft_preview']['action_enabled']
                assert cards()==[{'id':rid,'status':'pending','type':APPROVAL_MARK}]
                assert cards(other)==[]
                assert approve(rid,headers=other).json()['data']['status']=='blocked'
                assert approve(rid,body={}).status_code==422
                assert approve(rid,body={'confirm':'send_mail'}).status_code==422
                assert approve(rid,body={'confirm':'save_local_unsent_draft','sender':'external'}).status_code==422
                assert tg_message(full).status_code==200
                _, tg_preview, button=delivered[-1]
                assert tg_preview==issued and button[0]=='احفظ مسودة اختبار، بلا إرسال'
                tg_data=button[1]; tg_review=tg_data[len(CALLBACK_PREFIX):]
                assert tg_review != rid and cards()==[{'id':rid,'status':'pending','type':APPROVAL_MARK}]
                assert approve(tg_review).json()['data']['status']=='blocked'
                assert tg_click(CALLBACK_PREFIX+rid,issued).status_code==200 and not saved()
                assert tg_click(tg_data,tg_preview,actor=999).status_code==200 and not saved()
                assert tg_click(tg_data,tg_preview,bot_id=999).status_code==200 and not saved()
                assert tg_click(tg_data,tg_preview,original_button='not-the-button').status_code==200 and not saved()
                assert tg_click(tg_data,tg_preview,headers={}).status_code==401 and not saved()
                assert tg_click(tg_data,tg_preview+'changed').status_code==200 and not saved()
                assert tg_message('اي احفظها').status_code==200 and not saved()
                app.state.gmail_draft_preview_fixture=replace(fixture,browser_permitted=False)
                assert approve(rid).json()['data']['status']=='blocked' and not saved()
                app.state.gmail_draft_preview_fixture=fixture
                web_saved=approve(rid).json()['data']; assert web_saved['status']=='saved',web_saved
                assert saved()==[(rid,email,'to@example.invalid','تجربة محلية','بلا إرسال.')]
                assert approve(rid).json()['data']['status']=='already_saved'
                assert cards()[0]['status']=='verified'
                original_event=next_id()
                assert tg_click(tg_data,tg_preview,event_id=original_event).status_code==200
                assert delivered[-1][1]==web_saved['reply']
                deliveries=len(delivered)
                assert tg_click(tg_data,tg_preview,event_id=original_event).status_code==200
                assert len(delivered)==deliveries
                assert tg_click(tg_data,tg_preview).status_code==200
                assert 'ما انحفظت مرة تانية' in delivered[-1][1]
                assert len(saved())==2 and saved()[1][0]==tg_review
                # Callbacks and original draft content never entered model or provider code.
                assert ack.call_count>=3
                model.assert_not_called(); external.assert_not_called()
                uncertain=web_request()['local_draft_preview']['id']
                with mock.patch.object(mailbox,'save',side_effect=sqlite3.OperationalError('fixture interrupted')) as failed:
                    assert approve(uncertain).json()['data']['status']=='unverified'
                    assert approve(uncertain).json()['data']['status']=='unverified'
                    failed.assert_called_once()
                assert len(saved())==2
                expired=web_request()['local_draft_preview']['id']
                with db_session(tenant_id=fixture.tenant_id) as db:
                    deadline=int(db.execute('SELECT expires_at FROM gmail_draft_reviews WHERE id=?',(expired,)).fetchone()['expires_at'])
                with mock.patch('app.gmail_draft_local_save._now',return_value=deadline):
                    assert approve(expired).json()['data']['status']=='blocked'
                # Connector-selected rehearsals are still inert and use the same safeguards.
                app.state.gmail_draft_preview_fixture=replace(fixture,connector=Readiness.READY)
                changed_route=web_request()['local_draft_preview']
                assert changed_route['route']=='connector'
                app.state.gmail_draft_preview_fixture=fixture
                assert approve(changed_route['id']).json()['data']['status']=='blocked'
                edited=web_request()['local_draft_preview']['id']
                with db_session(tenant_id=fixture.tenant_id) as db:
                    db.execute('''UPDATE messages SET content='display changed' WHERE sender_type='agent' AND sequence_no=(
                        SELECT m.sequence_no+1 FROM gmail_draft_reviews r JOIN messages m ON m.id=r.request_id WHERE r.id=?)
                        AND conversation_id=?''',(edited,conversation))
                assert approve(edited).json()['data']['status']=='blocked' and len(saved())==2
                with mock.patch.dict(os.environ,{'APP_ENV':'staging'}):
                    assert approve(rid).status_code==404
                print('PASS: identical Web/Telegram preview and verified test-only receipt; exactly 2 unsent fixture drafts and no Gmail call.')
                print('PASS: different sessions/channels, forged callback, generic yes, expired/changed preview, denied route and uncertain save all fail closed.')
        finally:
            del app.state.gmail_draft_preview_fixture


if __name__=='__main__':
    main()
