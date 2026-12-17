import asyncio
import json

from pilot_web_scope import PilotWebScope, permits
from pilot_ingress import PilotIngress

CID = '358e30e9-0755-43b4-9610-1c21d046d0a3'


def test_exact_web_surface():
    for method,path in [('POST','/api/v1/auth/session'),('POST','/api/v1/auth/password-reset/confirm'),
                        ('GET','/api/v1/me'),('GET','/api/v1/projects'),('GET','/api/v1/notifications'),
                        ('POST','/api/v1/conversations'),('POST',f'/api/v1/conversations/{CID}/messages'),
                        ('GET',f'/api/v1/conversations/{CID}/messages'),('GET','/api/v1/public/status')]:
        assert permits(method,path)
    for method,path in [('POST','/api/v1/auth/register'),('GET','/api/v1/auth/google/start'),
                        ('POST','/api/v1/devices/enroll'),('GET','/api/v1/device-commands/allowlist'),
                        ('POST','/api/v1/integrations'),('GET','/api/v1/admin'),('POST','/api/v1/control'),
                        ('POST','/api/v1/projects'),('GET','/api/v1/unknown'),('POST','/api/v1/conversations/unknown/messages'),
                        ('POST',f'/api/v1/conversations/{CID}/local-draft-review/{CID}'),('POST',f'/api/v1/conversations/{CID}/messages/../actions')]:
        assert not permits(method,path)


def test_denial_before_dispatch_and_telegram_kept_separate():
    seen=[]
    async def handler(scope,receive,send):
        seen.append(scope['path'])
        await send({'type':'http.response.start','status':204,'headers':[]})
        await send({'type':'http.response.body','body':b''})
    app=PilotIngress(PilotWebScope(handler),'123','Z'*32)
    async def call(path, method='POST', secret=None, payload=b'{}'):
        events=[]
        async def send(evt): events.append(evt)
        async def receive(): return {'type':'http.request','body':payload,'more_body':False}
        await app({'type':'http','path':path,'method':method,
                   'headers':[(b'x-telegram-bot-api-secret-token',secret.encode())] if secret else []},receive,send)
        return events[0]['status'], events[1]['body']
    webhook='/api/v1/channels/telegram/webhook/rex-telegram-pilot'
    assert asyncio.run(call('/api/v1/devices/enroll'))[0]==403
    assert asyncio.run(call('/api/v1/auth/register'))[0]==403
    assert asyncio.run(call('/api/v1/auth/password-reset/confirm'))[0]==204
    assert asyncio.run(call(webhook))[0]==401
    group={'update_id':18,'message':{'from':{'id':123,'is_bot':False},'chat':{'id':123,'type':'group'},'text':'x'}}
    assert asyncio.run(call(webhook,secret='Z'*32,payload=json.dumps(group).encode()))==(200,b'')
    group['message']['chat']['type']='private'
    assert asyncio.run(call(webhook,secret='Z'*32,payload=json.dumps(group).encode()))[0]==204
    assert seen==['/api/v1/auth/password-reset/confirm',webhook]
