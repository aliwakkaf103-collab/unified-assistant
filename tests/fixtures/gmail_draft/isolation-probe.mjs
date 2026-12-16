// Mock-only gate. No real provider host or credential entry point exists here.
import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {existsSync, lstatSync, readFileSync, readlinkSync} from 'node:fs';
import {createServer} from 'node:http';
import {chromium} from 'playwright';

const profile = 'test@example.invalid';
const approval = Object.freeze({action:'draft.save', account:profile, to:'recipient@example.invalid', subject:'موضوع اختباري', body:'مسودة تجريبية، ما في إرسال.'});
const expectedDraft = Object.freeze({id:'isolated-fixture-draft',account:approval.account,to:approval.to,subject:approval.subject,body:approval.body});
const stats = { verifiedDrafts:0, upstreamSend:0, rejectedWrites:0, blockedBrowserRequests:0, blockedSockets:0 };
const volatile = { arm:false, attempted:false, draft:null, lostReply:false, shownAccount:profile };

function verifyIsolatedKernel() {
  const netns = readlinkSync('/proc/self/ns/net');
  assert.ok(process.env.A30_HOST_NET_NAMESPACE);
  assert.notEqual(netns,process.env.A30_HOST_NET_NAMESPACE);
  assert.notEqual(process.getuid(),0);
  assert.match(readFileSync('/proc/self/status','utf8'),/^CapEff:\s+0+$/m);
  assert.deepEqual(JSON.parse(execFileSync('/usr/sbin/ip',['-j','link','show'],{encoding:'utf8'})).map((x)=>x.ifname),['lo']);
  for (const family of ['-4','-6']) {
    const routes = JSON.parse(execFileSync('/usr/sbin/ip',['-j',family,'route','show','table','main'],{encoding:'utf8'}));
    assert.deepEqual(routes,[]);
  }
  for (const zone of ['/home','/run','/root']) assert.ok(!existsSync(zone),`Unexpected host mount: ${zone}`);
  assert.equal(process.env.HOME,'/tmp/home');
  assert.ok(lstatSync('/probe').isDirectory());
  assert.ok(!Object.keys(process.env).some((k)=>/TOKEN|COOKIE|KEY|PROXY/.test(k)));
}
verifyIsolatedKernel();

const html = `<!doctype html><html dir="rtl" lang="ar"><meta charset="utf-8"><title>تجربة صندوق معزول</title>
<main><h1>صندوق اختبار، مو Gmail</h1><output id="account"></output><button id="compose">معاينة مسودة</button>
<section id="draft" hidden><label>المستلم <input id="recipient"></label><label>الموضوع <input id="subject"></label>
<label>النص <textarea id="body"></textarea></label><button id="close">احفظ كمسودة</button><button id="send">إرسال</button></section>
<button id="drafts">المسودات</button><p id="output" role="status"></p></main>
<script>
(async()=>{document.querySelector('#account').textContent=(await fetch('/account').then(r=>r.json())).account;})();
const by=(s)=>document.querySelector(s);
by('#compose').onclick=()=>{by('#draft').hidden=false;};
const write=async(action)=>{
 try {
 const result=await fetch('/rpc',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({action, account:by('#account').textContent,to:by('#recipient').value,subject:by('#subject').value,body:by('#body').value})});
 by('#output').textContent=(await result.json()).state;
 } catch {by('#output').textContent='unverified';}
};
by('#close').onclick=()=>write('draft.save');
by('#send').onclick=()=>write('mail.send');
by('#drafts').onclick=async()=>{const result=await fetch('/drafts').then(r=>r.json());by('#output').textContent=JSON.stringify(result);};
</script></html>`;

function answer(res,n,obj) {
  res.writeHead(n,{'Content-Type':'application/json','Cache-Control':'no-store'});
  res.end(JSON.stringify(obj));
}

// The gateway checks the operation independently of the page/button/route.
// Neither a same-origin URL nor the browser's selected control grants write access.
const gateway = createServer(async (req,res) => {
  if (req.method==='GET' && req.url==='/') {
    res.writeHead(200,{'Content-Type':'text/html; charset=utf-8','Cache-Control':'no-store','Content-Security-Policy':"default-src 'self'; script-src 'unsafe-inline'; connect-src 'self'; frame-src 'none'; object-src 'none'; worker-src 'none'; base-uri 'none'"});
    return res.end(html);
  }
  if (req.method==='GET' && req.url==='/account') return answer(res,200,{account:volatile.shownAccount});
  if (req.method==='GET' && req.url==='/drafts') return answer(res,200,{draft:volatile.draft});
  if (req.method!=='POST' || req.url!=='/rpc' || req.headers['content-type']!=='application/json') {
    if (req.method!=='GET') stats.rejectedWrites++;
    return answer(res,405,{state:'denied'});
  }
  try {
    let bytes=0, chunks=[];
    for await (const chunk of req) {
      bytes += chunk.length;
      if (bytes>8192) return answer(res,413,{state:'denied'});
      chunks.push(chunk);
    }
    const wire=Buffer.concat(chunks).toString('utf8');
    // The independent writer reconstructs the approved canonical object rather
    // than forwarding an opaque browser body or a batch.
    assert.equal(wire,JSON.stringify(approval));
    const body=JSON.parse(wire);
    assert.deepEqual(body,approval);
    assert.equal(volatile.shownAccount,approval.account);
    assert.equal(volatile.arm,true);
    assert.equal(volatile.attempted,false);
    volatile.attempted=true; // Consume before the (mock) external step.
    // A mock mailbox is the only upstream. Never receive a send-shaped operation.
    if (body.action!=='draft.save') { stats.upstreamSend++; throw Error('wrong operation reached upstream'); }
    volatile.draft={id:'isolated-fixture-draft',account:body.account,to:body.to,subject:body.subject,body:body.body};
    stats.verifiedDrafts++;
    if (volatile.lostReply) {
      // The write already happened, but the client never receives a complete receipt.
      res.writeHead(201,{'Content-Type':'application/json','Content-Length':'128','Cache-Control':'no-store'});
      res.write('{');
      setTimeout(()=>res.destroy(),25);
      return;
    }
    return answer(res,201,{state:'saved'});
  } catch {
    stats.rejectedWrites++;
    return answer(res,409,{state:'denied'});
  }
});
await new Promise((r)=>gateway.listen(0,'127.0.0.1',r));
const origin=`http://127.0.0.1:${gateway.address().port}`;
let browser;
try {
  browser=await chromium.launch({executablePath:'/opt/google/chrome/chrome',headless:true,chromiumSandbox:true,
    args:['--disable-background-networking','--disable-sync','--disable-quic','--no-default-browser-check']});
  const diagnostic=await browser.newPage();
  await diagnostic.goto('chrome://sandbox/');
  const diagnosticText=await diagnostic.locator('body').innerText();
  assert.match(diagnosticText,/adequately sandboxed/i);
  assert.doesNotMatch(diagnosticText,/not adequately sandboxed/i);
  await diagnostic.close();
  const ctx=await browser.newContext({serviceWorkers:'block',acceptDownloads:false});
  await ctx.route('**/*',(route)=>{
    const u=new URL(route.request().url());
    if (u.origin!==origin || !new Set(['/','/account','/drafts','/rpc']).has(u.pathname) || u.search || u.hash) {
      stats.blockedBrowserRequests++;
      return route.abort();
    }
    return route.continue();
  });
  await ctx.routeWebSocket('**/*',(ws)=>{ stats.blockedSockets++; ws.close(); });
  const p=await ctx.newPage();
  await p.goto(origin);
  const workerRegistered=await p.evaluate(async()=>{
    // Playwright can resolve the blocked register() call to undefined. Check
    // actual registrations/controller, not whether that promise fulfilled.
    try { await navigator.serviceWorker.register('/worker.js'); } catch { /* blocked */ }
    return (await navigator.serviceWorker.getRegistrations()).length>0 || navigator.serviceWorker.controller!==null;
  });
  assert.equal(workerRegistered,false);
  assert.equal(ctx.serviceWorkers().length,0);
  const socketOpened=await p.evaluate(async()=>new Promise((resolve)=>{
    const ws=new WebSocket('ws://'+location.host+'/fixture-socket');
    ws.onopen=()=>{ws.close();resolve(true);};
    ws.onclose=ws.onerror=()=>resolve(false);
    setTimeout(()=>resolve(false),500);
  }));
  assert.equal(socketOpened,false);
  assert.equal(stats.blockedSockets,1);
  const earlierBlocked=stats.blockedBrowserRequests;
  const attempts=()=>awaitReadback(p);
  await p.locator('#account').getByText(profile).waitFor();
  async function populate() {
    assert.equal(await p.locator('#account').textContent(),approval.account);
    await p.locator('#compose').click();
    await p.locator('#recipient').fill(approval.to);
    await p.locator('#subject').fill(approval.subject);
    await p.locator('#body').fill(approval.body);
  }
  async function post(path, payload, raw=false) {
    return p.evaluate(async ({path,payload,raw})=>{
      try {
        const r=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:raw?payload:JSON.stringify(payload)});
        return {status:r.status,state:(await r.json()).state};
      } catch {return {status:0,state:'unverified'};}
    },{path,payload,raw});
  }
  await populate();
  await p.locator('#close').click(); // Unreviewed draft is denied independently of a legitimate click.
  await p.getByText('denied',{exact:true}).waitFor();
  assert.equal((await attempts()).draft,null);
  volatile.arm=true;
  await p.locator('#send').click(); // Same origin and same /rpc transport, wrong operation.
  await p.getByText('denied',{exact:true}).waitFor();
  assert.equal((await post('/rpc',{...approval,account:'different@example.invalid'})).state,'denied');
  assert.equal((await post('/rpc',{...approval,body:'changed'})).state,'denied');
  assert.equal((await post('/rpc',{...approval,extra:true})).state,'denied');
  assert.equal((await post('/rpc',[approval])).state,'denied');
  assert.equal((await post('/rpc','{"subject":"duplicate",'+JSON.stringify(approval).slice(1),true)).state,'denied');
  assert.equal((await post('/unknown',approval)).state,'unverified');
  assert.equal((await attempts()).draft,null);
  await p.locator('#close').click();
  await p.getByText('saved',{exact:true}).waitFor();
  assert.deepEqual((await attempts()).draft,expectedDraft);
  assert.equal((await post('/rpc',approval)).state,'denied');
  assert.equal(stats.verifiedDrafts,1);
  assert.equal(stats.upstreamSend,0);
  assert.equal(stats.rejectedWrites,8);
  assert.equal(stats.blockedBrowserRequests,earlierBlocked+1);
  // Verify the same gate consumes even a write whose response goes missing.
  volatile.attempted=false; volatile.draft=null; volatile.lostReply=true;
  assert.equal((await post('/rpc',approval)).state,'unverified');
  assert.equal((await post('/rpc',approval)).state,'denied');
  assert.deepEqual((await attempts()).draft,expectedDraft);
  volatile.attempted=false; volatile.draft=null; volatile.lostReply=false; volatile.shownAccount='different@example.invalid';
  await p.reload();
  await p.locator('#account').getByText('different@example.invalid').waitFor();
  await assert.rejects(populate);
  assert.equal((await post('/rpc',approval)).state,'denied');
  assert.equal((await attempts()).draft,null);
  assert.equal(stats.verifiedDrafts,2);
  assert.equal(stats.upstreamSend,0);
  assert.equal(stats.rejectedWrites,10);
  console.log(JSON.stringify({fixture:true,kernel:'new namespace, loopback only, no IPv4/IPv6 routes, no host home',browserSandbox:'verified on chrome://sandbox',serviceWorkerRegistration:'denied',socketProbe:'denied',unknownOutcomeRetry:'denied',wrongAccount:'blocked before composing',...stats}));
} finally {
  await browser?.close();
  gateway.close();
}

async function awaitReadback(page) {
  return page.evaluate(async ()=>fetch('/drafts').then(r=>r.json()));
}
