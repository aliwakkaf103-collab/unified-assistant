// Public-page rehearsal only. No URL input, saved browser state or external network.
import assert from 'node:assert/strict';
import {existsSync, readFileSync, readlinkSync} from 'node:fs';
import {execFileSync} from 'node:child_process';
import {createServer} from 'node:http';
import {chromium} from 'playwright';

assert.notEqual(readlinkSync('/proc/self/ns/net'),process.env.A30_PUBLIC_HOST_NET_NAMESPACE);
assert.notEqual(process.getuid(),0);
assert.match(readFileSync('/proc/self/status','utf8'),/^CapEff:\s+0+$/m);
for (const folder of ['/home','/root','/run']) assert.equal(existsSync(folder),false);
assert.ok(!Object.keys(process.env).some(key=>/PROXY|TOKEN|COOKIE|KEY/.test(key)));
for (const family of ['-4','-6']) {
  assert.equal(execFileSync('/usr/sbin/ip',[family,'route','show','table','main'],{encoding:'utf8'}).trim(),'');
}
assert.deepEqual(JSON.parse(execFileSync('/usr/sbin/ip',['-j','link','show'],{encoding:'utf8'})).map(x=>x.ifname),['lo']);

async function liveBridge() {
  // Chrome is already confined before it asks its supervisor for one document.
  // This exact typed request is not a shell command, address or network socket.
  const target='https://playwright.dev/docs/intro';
  const instance=await chromium.launch({executablePath:'/opt/google/chrome/chrome',chromiumSandbox:true,headless:true,
    args:['--disable-background-networking','--disable-sync','--disable-quic']});
  try {
    const diagnostic=await instance.newPage();
    await diagnostic.goto('chrome://sandbox/');
    const sandbox=await diagnostic.locator('body').innerText();
    assert.match(sandbox,/adequately sandboxed/i);
    assert.doesNotMatch(sandbox,/not adequately sandboxed/i);
    await diagnostic.close();
    const ctx=await instance.newContext({javaScriptEnabled:false,serviceWorkers:'block',acceptDownloads:false});
    assert.deepEqual(await ctx.cookies(),[]);
    await ctx.routeWebSocket('**/*',route=>route.close());
    let allowed=0;
    await ctx.route('**/*',async route=>{
      const req=route.request();
      if (allowed || req.method()!=='GET' || req.url()!==target || !req.isNavigationRequest() || req.redirectedFrom()) return route.abort();
      allowed++;
      process.stdout.write('read_pinned_public_title_v1\n');
      try {
        const chunks=[];
        let bytes=0;
        for await (const chunk of process.stdin) {
          bytes+=chunk.length;
          assert.ok(bytes<725000);
          chunks.push(chunk);
        }
        const wire=JSON.parse(Buffer.concat(chunks).toString('utf8'));
        const doc=Buffer.from(wire.document,'base64');
        assert.ok(doc.length>0 && doc.length<=512*1024);
        await route.fulfill({status:200,headers:{'Content-Type':'text/html; charset=utf-8',
          'Content-Security-Policy':"default-src 'none'; base-uri 'none'; form-action 'none'; frame-src 'none'; connect-src 'none'"},body:doc});
      } catch {
        await route.abort();
      }
    });
    const page=await ctx.newPage();
    const res=await page.goto(target,{waitUntil:'domcontentloaded',timeout:12000});
    assert.equal(res.status(),200);
    assert.equal(page.url(),target);
    assert.equal(allowed,1);
    assert.deepEqual(await ctx.cookies(),[]);
    const title=await page.title();
    assert.ok(title.trim() && title.length<=150);
    assert.equal(title,await page.locator('head title').textContent());
    console.log(JSON.stringify({kind:'pinned_live_browser',url:page.url(),title}));
  } finally {
    await instance.close();
  }
}

if (process.argv[2]==='--live-bridge') {
  await liveBridge();
  process.exit(0);
}

const operations=[];
const prefix=process.argv[2]==='--assertions-fixture' ? 'Local Assertions' : 'Local Example';
const pageHtml=`<!doctype html><html><head><meta charset="utf-8"><title>Placeholder, before rendering</title></head>
<body><script>
const random = Array.from(crypto.getRandomValues(new Uint8Array(8)),b=>b.toString(16).padStart(2,'0')).join('');
const header = document.createElement('h1');
header.textContent = document.title = '${prefix} ' + random;
document.body.append(header);
</script></body></html>`;
const server=createServer((req,res)=>{
  operations.push([req.method,req.url]);
  if (req.method!=='GET'||req.url!=='/read-demo') {res.writeHead(405).end();return;}
  res.writeHead(200,{'Content-Type':'text/html; charset=utf-8','Cache-Control':'no-store',
    'Content-Security-Policy':"default-src 'none'; script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"});
  res.end(pageHtml);
});
await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
const url=`http://127.0.0.1:${server.address().port}/read-demo`;
let browser;
try {
  browser=await chromium.launch({executablePath:'/opt/google/chrome/chrome',chromiumSandbox:true,headless:true,
    args:['--disable-background-networking','--disable-sync','--disable-quic']});
  const ctx=await browser.newContext({serviceWorkers:'block',acceptDownloads:false});
  await ctx.routeWebSocket('**/*',route=>route.close());
  let navigated=false;
  await ctx.route('**/*',route=>{
    const req=route.request();
    if (navigated || req.url()!==url || req.method()!=='GET' || !req.isNavigationRequest() || req.redirectedFrom()) return route.abort();
    navigated=true;
    return route.continue();
  });
  const page=await ctx.newPage();
  const result=await page.goto(url,{waitUntil:'domcontentloaded',timeout:5000});
  assert.equal(result.status(),200);
  assert.equal(page.url(),url);
  const title=await page.title();
  assert.match(title,new RegExp('^'+prefix+' [0-9a-f]{16}$'));
  assert.equal(title,await page.locator('h1').innerText());
  assert.deepEqual(operations,[['GET','/read-demo']]);
  console.log(JSON.stringify({kind:'loopback_browser_fixture',title}));
} finally {
  await browser?.close();
  server.close();
}
