"""Local Web/Telegram draft-preview rehearsal through real API handlers."""
from pathlib import Path
from hashlib import sha256
import json
import secrets
import subprocess
import time
import os
import sys
import tempfile
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for package in ('apps/api','packages/domain','packages/contracts','packages/policies','packages/providers','packages/persona','packages/helpers','packages/jobs','packages/voice'):
    sys.path.insert(0,str(ROOT/package))


def main():
    with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ,dict(
        APP_ENV='development',DATABASE_URL=f'sqlite:///{tmp}/preview.sqlite3',MODEL_PROVIDER='mock',
        A30_LOCKDOWN='false',A30_TEXT_ONLY_PILOT='true',TELEGRAM_WEBHOOK_SECRET='local-fixture-header',
        A30_PILOT_DURABLE_TELEGRAM='false',TELEGRAM_BOT_TOKEN='',
    )):
        from fastapi.testclient import TestClient
        from app import conversations_api as conv_api, telegram_channel as tg
        from app.db import db_session, init_db
        from app.gmail_draft_chat import LocalPreviewFixture
        from app.gmail_draft_journey import Binding, Outcome, Preview, Readiness, Receipt, Route, validated_draft
        from app.gmail_draft_review import ReviewStatus, claim_review, finish_with_receipt, review_status
        from app.main import app
        from app.verified_source_reply import for_history

        init_db()
        client = TestClient(app)
        name='draft-preview-fixture'
        password='Aq9!' + secrets.token_urlsafe(24)
        email='test@example.invalid'
        reg=client.post('/api/v1/auth/register',json={'email':email,'password':password,'display_name':'Draft rehearsal',
                         'tenant_name':'Draft test','tenant_slug':name})
        assert reg.status_code == 201,reg.status_code
        auth=client.post('/api/v1/auth/session',json={'email':email,'password':password})
        assert auth.status_code == 200,auth.status_code
        h={'Authorization':f"Bearer {auth.json()['data']['access_token']}"}
        pid=client.get('/api/v1/projects',headers=h).json()['data']['items'][0]['id']
        conv=client.post('/api/v1/conversations',headers=h,json={'project_id':pid}).json()['data']['id']
        messages=f'/api/v1/conversations/{conv}/messages'
        with db_session() as db:
            row=db.execute('SELECT tenant_id, created_by FROM conversations WHERE id = ?',(conv,)).fetchone()
        pilot=LocalPreviewFixture(row['tenant_id'],row['created_by'],'inert-mailbox',email,Readiness.ABSENT,Readiness.READY,True)
        try:
            app.state.gmail_draft_preview_fixture=pilot
            delivered=[]
            secret={tg.SECRET_HEADER:'local-fixture-header'}
            hook=f'/api/v1/channels/telegram/webhook/{name}'
            def deliver(chat,text):
                delivered.append((chat,text))
            def tg_msg(uid,text,**extra):
                data={'update_id':uid,'message':{'text':text,'chat':{'id':777,'type':'private'},
                        'from':{'id':777,'is_bot':False},**extra}}
                return client.post(hook,json=data,headers=secret)

            code=client.post('/api/v1/channels/telegram/link-code',headers=h).json()['data']['code']
            request='بدي تجهّزلي مسودة عالجيميل'
            full=request+'\nإلى: to@example.invalid\nالموضوع: موعد تجريبي\nالنص: مرحبا، شو رأيك بكرا؟'
            with mock.patch.object(tg,'send_telegram_message',side_effect=deliver), mock.patch.object(tg,'send_typing'), \
                 mock.patch.object(tg,'_try_phone',side_effect=AssertionError('Pilot reached phone planner')), \
                 mock.patch.object(tg,'_maybe_send_voice',side_effect=AssertionError('Draft crossed into voice')),                  mock.patch.object(tg,'_download_telegram_file',side_effect=AssertionError('Forwarded voice was downloaded or transcribed')), \
                 mock.patch.object(conv_api,'_generate_chat_reply',side_effect=AssertionError('Draft crossed into model')), \
                 mock.patch.object(conv_api,'maybe_autotitle',side_effect=AssertionError('Draft reached autotitle')), \
                 mock.patch.object(conv_api,'_extract_memory_candidates',side_effect=AssertionError('Draft reached memory')):
                assert tg_msg(9001,'/start '+code).status_code == 200
                brief=client.post(messages,headers=h,json={'content':request}).json()['data']
                assert 'لمين' in brief['reply_content'] and 'local_draft_preview' not in brief,brief['reply_content']
                r=client.post(messages,headers=h,json={'content':full})
                assert r.status_code==202,r.status_code
                preview=r.json()['data']
                assert preview['local_draft_preview']['route']=='browser' and preview['local_draft_preview']['saved'] is False
                assert 'ما حفظت شي لسا' in preview['reply_content']
                assert tg_msg(9002,full).status_code==200
                assert delivered[-1][1] == preview['reply_content'],delivered[-1]
                assert tg_msg(9003,full,forward_origin={'type':'hidden_user'}).status_code==200
                assert 'محوّلة' in delivered[-1][1]
                assert tg_msg(9004,full,**{'from':{'id':333,'is_bot':False}}).status_code==200
                assert 'رسالة مباشرة' in delivered[-1][1]
                assert tg_msg(9005,None,voice={'file_id':'inert-voice-fixture'},forward_origin={'type':'hidden_user'}).status_code==200
                assert 'محوّلة' in delivered[-1][1]
                with db_session(tenant_id=pilot.tenant_id) as db:
                    rows=db.execute('SELECT * FROM gmail_draft_reviews').fetchall()
                    assert len(rows)==2 and all(r['state']=='pending' for r in rows)
                    assert len({r['digest'] for r in rows})==2
                    chat_rows=db.execute('SELECT sender_type, content, attachments FROM messages WHERE conversation_id = ?',(conv,)).fetchall()
                    assert all('to@example.invalid' not in for_history(row) for row in chat_rows)
                bad=client.post(messages,headers=h,json={'content':'junk','attachments':[{'type':'local_gmail_draft_preview'}]})
                assert bad.status_code==400
            print('PASS: Web and authenticated Telegram share one local unsaved preview; forwards and wrong sender create no review; draft stays out of model/autotitle/memory.')
            # The rehearsal, not a live surface, supplies the explicit review action.
            # Rebuild precisely what was shown, then commit the single claim BEFORE
            # starting the loopback browser process. The second channel remains unsaved.
            rid=preview['local_draft_preview']['id']
            with db_session(tenant_id=pilot.tenant_id) as db:
                stored=db.execute('SELECT digest, expires_at FROM gmail_draft_reviews WHERE id = ?',(rid,)).fetchone()
                token=h['Authorization'].split(' ',1)[1]
                bind=Binding(pilot.tenant_id,pilot.user_id,conv,'web:'+sha256(token.encode()).hexdigest(),pilot.account_id)
                proposal=Preview(rid,bind,validated_draft('to@example.invalid','موعد تجريبي','مرحبا، شو رأيك بكرا؟'),
                                 Route.BROWSER,pilot.account_address,stored['expires_at'],True)
                assert proposal.digest==stored['digest']
                options={'reviewed_id':rid,'reviewed_digest':proposal.digest,'now':int(time.time())}
                assert claim_review(db,proposal,bind,**options,direct_explicit_confirmation=False) is None
                claim=claim_review(db,proposal,bind,**options,direct_explicit_confirmation=True)
                assert claim is not None
            browser=subprocess.run(['node',str(ROOT/'scripts/rehearse_gmail_draft_browser.mjs')],
                                   cwd=ROOT,check=True,text=True,capture_output=True,timeout=20)
            rendered=json.loads(browser.stdout)
            assert rendered=={'surface':'loopback_chromium_mock_mailbox','persistedDrafts':1,'sendAttempts':0,
                              'invalidWrites':0,'draftId':'fixture-only-1','account':'test@example.invalid',
                              'fields':{'to':proposal.draft.recipient,'subject':proposal.draft.subject,'body':proposal.draft.body}}
            receipt=Receipt(rid,proposal.digest,bind,Route.BROWSER,True,Outcome.VERIFIED,rendered['draftId'])
            with db_session(tenant_id=pilot.tenant_id) as db:
                assert finish_with_receipt(db,claim,receipt)
                assert review_status(db,proposal,bind,now=int(time.time())) is ReviewStatus.VERIFIED
                assert claim_review(db,proposal,bind,**options,direct_explicit_confirmation=True) is None
                assert db.execute("SELECT count(*) AS n FROM gmail_draft_reviews WHERE state='pending'").fetchone()['n']==1
            print('PASS: exact Web review -> one committed fixture claim -> Chromium fake mailbox -> verified unsent receipt; replay blocked.')
        finally:
            del app.state.gmail_draft_preview_fixture


if __name__=='__main__':
    main()
