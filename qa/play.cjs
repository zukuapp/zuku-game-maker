// Play the archived bytes through real keyboard and touch input. No game globals are patched.
const fs=require('node:fs');
const path=require('node:path');
const {pathToFileURL}=require('node:url');
const assert=require('node:assert/strict');
const {chromium}=require(process.env.PW_PATH||'playwright-core');
const input=process.argv[2],proof=process.argv[3];
const main=async()=>{
  assert.notEqual(process.getuid?.(),0);
  const {inspectZwf,inspectZip}=await import(pathToFileURL(path.join(process.env.ZUKU_CLI_HOME,'lib/vendor/zwf/format.mjs')));
  const browser=await chromium.launch({executablePath:process.env.CHROME_BIN,chromiumSandbox:true,
    args:['--disable-dev-shm-usage','--disable-gpu','--disable-background-networking','--disable-extensions',
      '--disable-component-update','--renderer-process-limit=2','--lang=ko-KR','--no-first-run','--mute-audio']});
  fs.mkdirSync(proof,{recursive:true});
  try {
    for(const [mode,duration] of [['jump',1720],['catch',2250],['dodge',1360]]) {
      const original=fs.readFileSync(path.join(input,'sky-'+mode+'.zwf'));
      const {zip}=await inspectZwf(original);
      assert.ok(Buffer.from(zip).equals(fs.readFileSync(path.join(input,'sky-'+mode+'.zip'))));
      const {unpacked}=inspectZip(zip);
      for (const touch of [false,true]) {
        const label=mode+(touch?'-touch':'-desktop');
        const errors=[];
        const viewport=touch?{width:390,height:844}:{width:1366,height:768};
        const page=await browser.newPage({viewport,hasTouch:touch,reducedMotion:touch?'reduce':'no-preference'});
        page.setDefaultTimeout(4500);
        page.on('pageerror',e=>errors.push(e.message));
        page.on('console',m=>{if(m.type()==='error')errors.push(m.text());});
        await page.route('**/*',route=>{
          const u=new URL(route.request().url()),file=u.pathname.slice(1);
          if(u.origin!=='https://test.invalid'||!['index.html','game.js'].includes(file)) {
            errors.push('unexpected asset');return route.abort();
          }
          return route.fulfill({contentType:file==='game.js'?'text/javascript; charset=utf-8':'text/html; charset=utf-8',
            body:Buffer.from(unpacked[file])});
        });
        const stamp=new Date('2026-12-01T00:00:00Z');
        await page.clock.install({time:stamp});
        await page.clock.pauseAt(new Date(stamp.getTime()+500));
        await page.goto('https://test.invalid/index.html');
        const snap=name=>page.screenshot({path:path.join(proof,label+'-'+name+'.png')});
        const advance=ms=>page.clock.runFor(Math.round(ms));
        const screen=()=>page.locator('#field').getAttribute('data-phase');
        const score=()=>page.locator('#score').innerText();
        const press=()=>touch?page.touchscreen.tap(viewport.width/2,viewport.height/2):page.keyboard.press('Space');
        const button=async id=>{
          const r=await page.locator('#'+id).boundingBox();
          return page.touchscreen.tap(r.x+r.width/2,r.y+r.height/2);
        };
        async function checkLayout() {
          const m=await page.evaluate(()=>{
            const root=document.documentElement, buttons=[...document.querySelectorAll('button')];
            return {w:innerWidth,h:innerHeight,wide:root.scrollWidth>innerWidth,overflow:root.scrollHeight>innerHeight+2,
              small:buttons.some(b=>b.offsetHeight<44||b.offsetWidth<44),
              overlap:buttons.some((b,i)=>i>0&&b.getBoundingClientRect().left<buttons[i-1].getBoundingClientRect().right)};
          });
          assert.ok(!m.wide&&!m.small&&!m.overlap&&!m.overflow,JSON.stringify(m));
        }
        await advance(20);
        assert.equal(await screen(),'ready');
        await snap('ready');
        await checkLayout();
        if(touch){
          for(const [width,height] of [[320,568],[844,390],[568,320],[768,1024],[390,844]]) {
            await page.setViewportSize({width,height});await advance(50);
            if(width===320||width===568) await snap(String(width));
            await checkLayout();
          }
        }
        if(touch) await button('action');else await press();
        assert.equal(await screen(),'running');
        await advance(110);
        if(touch) await button('pause');else await page.keyboard.press('p');
        assert.equal(await screen(),'paused');
        await advance(duration+200);assert.equal(await score(),'0 / 3');
        if(touch) await button('pause');else await page.keyboard.press('p');
        if(mode==='dodge') await press();
        await advance(duration+230);
        assert.equal(await screen(),'lost');
        await snap('lost');
        if(touch) await button('reset');else await page.keyboard.press('r');
        assert.equal(await screen(),'running');
        for(let i=0;i<3;i++){
          const reach=duration*(1-.025*i);
          if(mode==='jump') {
            await advance(reach-485);
            await press();
            await advance(350);
            if(i===0)await snap('playing');
          } else {
            if(mode==='catch'?i<2:i===1) await press();
            await advance(reach-165);
            if(i===0)await snap('playing');
          }
          for(let j=0;j<40&&await screen()==='running'&&await score()===i+' / 3';j++) await advance(16);
          assert.equal(await score(),(i+1)+' / 3',label+' round '+i);
        }
        assert.equal(await screen(),'won');
        await snap('won');
        await press();
        assert.equal(await screen(),'running');
        assert.equal(await score(),'0 / 3');
        assert.deepEqual(errors,[]);
        console.log('PASS',label,'pause, resume, loss, restart, 3 points, win, replay, layout');
        await page.close();
      }
    }
  } finally {await browser.close();}
};
main().catch(e=>{console.error(e);process.exitCode=1;});
