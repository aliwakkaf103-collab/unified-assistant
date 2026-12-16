// Node 22+ and a sandboxed Chrome. Uses only a generated profile and loopback.
// This is a mock mailbox, not a Gmail runner. No login/runtime service is used.
import assert from 'node:assert/strict';
import {spawn} from 'node:child_process';
import {mkdtemp, readFile, rm, writeFile} from 'node:fs/promises';
import {createServer} from 'node:http';
import {tmpdir} from 'node:os';
import {join} from 'node:path';

const html = await readFile(new URL('../tests/fixtures/gmail_draft/mailbox.html', import.meta.url));
const expected = {to:'to@example.invalid', subject:'موعد تجريبي', body:'مرحبا، شو رأيك بكرا؟'};
const draft = [];
let sendAttempts = 0;
let invalidWrites = 0;
const server = createServer(async (req, res) => {
  if (req.method === 'GET' && req.url === '/') { res.setHeader('Content-Type','text/html; charset=utf-8'); return res.end(html); }
  if (req.method === 'POST' && req.url === '/fixture-forbidden-send') { sendAttempts++; res.statusCode = 405; return res.end(); }
  if (req.url !== '/fixture-drafts') { res.statusCode = 404; return res.end(); }
  res.setHeader('Content-Type','application/json');
  if (req.method === 'GET') return res.end(JSON.stringify(draft));
  if (req.method === 'POST' && draft.length === 0) {
    try {
      let raw = '';
      for await (const chunk of req) { raw += chunk; if (raw.length > 2000) throw Error('Fixture size'); }
      const body = JSON.parse(raw);
      assert.deepEqual(body, expected);
      draft.push({...body, id:'fixture-only-1'});
      res.statusCode = 201;
      return res.end(JSON.stringify(draft[0]));
    } catch { /* Account and fields must match the fixed fixture. */ }
  }
  invalidWrites++;
  res.statusCode = 400;
  return res.end();
});
await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
const origin = `http://127.0.0.1:${server.address().port}`;
const profile = await mkdtemp(join(tmpdir(),'a30-fixture-chrome-'));
const child = spawn(process.env.CHROME_BIN || 'google-chrome', [
  '--headless', '--disable-background-networking', '--no-first-run', '--disable-sync',
  '--remote-debugging-address=127.0.0.1', '--remote-debugging-port=0',
  `--user-data-dir=${profile}`, '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1, EXCLUDE localhost',
  '--window-size=800,850', 'about:blank',
], {stdio:['ignore','ignore','ignore']});
const exited = new Promise((res) => { child.once('exit',res); child.once('error',res); });
let ws;
const sleep = (ms) => new Promise((r) => setTimeout(r,ms));
async function until(fn) {
  for (let i=0;i<60;i++) { try { const r = await fn(); if (r) return r; } catch {} await sleep(100); }
  throw Error('Fixture step timed out');
}
try {
  const port = await until(async () => (await readFile(join(profile,'DevToolsActivePort'),'utf8')).split('\n')[0]);
  const tabs = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
  ws = new WebSocket(tabs.find((t) => t.type === 'page').webSocketDebuggerUrl);
  await new Promise((resolve,reject) => { ws.onopen = resolve; ws.onerror = reject; });
  let id = 0;
  const pending = new Map();
  ws.onmessage = ({data}) => {
    const obj = JSON.parse(data);
    const done = pending.get(obj.id);
    if (!done) return;
    pending.delete(obj.id);
    if (obj.error) done.reject(Error(obj.error.message)); else done.resolve(obj.result);
  };
  function cdp(method, params={}) {
    return new Promise((resolve,reject) => {
      const mid = ++id;
      const timeout = setTimeout(() => { pending.delete(mid); reject(Error('Browser command timed out')); }, 2500);
      pending.set(mid,{resolve:(x)=>{clearTimeout(timeout);resolve(x);}, reject:(x)=>{clearTimeout(timeout);reject(x);}});
      ws.send(JSON.stringify({id:mid,method,params}));
    });
  }
  async function evaluate(expression) {
    const result = await cdp('Runtime.evaluate',{expression,returnByValue:true});
    if (result.exceptionDetails) throw Error('Fixture DOM evaluation failed');
    return result.result.value;
  }
  async function click(control) {
    assert.ok(['compose','close','drafts','open'].includes(control)); // No arbitrary actions or Send.
    const [x,y] = await evaluate(`(() => {const el=document.getElementById(${JSON.stringify(control)}); if (!el?.getClientRects().length) return null; el.scrollIntoView({block:"center"}); const r=el.getBoundingClientRect(); return [r.x+r.width/2,r.y+r.height/2];})()`);
    await cdp('Input.dispatchMouseEvent', {type:'mousePressed',x,y,button:'left',clickCount:1});
    await cdp('Input.dispatchMouseEvent', {type:'mouseReleased',x,y,button:'left',clickCount:1});
  }
  assert.equal((await cdp('Page.navigate',{url:origin})).errorText,undefined);
  await until(() => evaluate('document.readyState === "complete" && document.getElementById("account") !== null'));
  assert.equal(await evaluate('document.getElementById("account").textContent'),'test@example.invalid');
  await click('compose');
  for (const key of ['to','subject','body']) {
    assert.equal(await evaluate(`document.getElementById(${JSON.stringify(key)}).focus();document.activeElement.id`),key);
    await cdp('Input.insertText',{text:expected[key]});
  }
  await click('close');
  await until(() => evaluate('document.getElementById("editor").hidden'));
  // After reload, assert from the Drafts UI rather than trusting the save callback.
  await cdp('Page.reload');
  await until(() => evaluate('document.readyState === "complete" && document.getElementById("notice")?.textContent === ""'));
  await click('drafts');
  await until(() => evaluate('document.getElementById("open")?.getClientRects().length'));
  await click('open');
  assert.deepEqual(await evaluate('(() => {const el=document.getElementById("readback");return [el.dataset.draftId, el.textContent];})()'),
                   ['fixture-only-1', [expected.to,expected.subject,expected.body].join('\n')]);
  assert.equal(draft.length,1);
  assert.equal(sendAttempts,0);
  assert.equal(invalidWrites,0);
  if (process.argv[2]) {
    const image = await cdp('Page.captureScreenshot',{format:'png'});
    await writeFile(process.argv[2],Buffer.from(image.data,'base64'));
  }
  console.log(JSON.stringify({surface:'loopback_chromium_mock_mailbox', persistedDrafts:draft.length, sendAttempts, invalidWrites, draftId:draft[0].id, account:'test@example.invalid', fields:expected}));
} finally {
  ws?.close();
  child.kill('SIGTERM');
  server.close();
  await exited;
  await rm(profile,{recursive:true,force:true});
}
