// Opt-in end-to-end check against public tools. Only original sample settings are sent.
import assert from 'node:assert/strict';
import {Client} from '@modelcontextprotocol/sdk/client/index.js';
import {StreamableHTTPClientTransport} from '@modelcontextprotocol/sdk/client/streamableHttp.js';
import {createHash} from 'node:crypto';
import {readFile} from 'node:fs/promises';
const pack = new URL('../plugins/zuku-game-maker/',import.meta.url);
const {mcpServers}=JSON.parse(await readFile(new URL('mcp.json',pack),'utf8'));
const endpoint=new URL(mcpServers['zuku-cli'].url);
assert.equal(endpoint.href,'https://git.zuku.kr/cli/mcp');
const client=new Client({name:'zuku-cli-public-check',version:'1.3.0'});
const transport=new StreamableHTTPClientTransport(endpoint,{requestInit:{redirect:'error'}});
const call=async(name,args)=>{
  const response=await client.callTool({name:'zuku_'+name,arguments:args});
  assert.equal(!!response.isError,false);
  return response.structuredContent;
};
async function download(url,hash) {
  const address=new URL(url);
  assert.equal(address.origin,endpoint.origin);
  assert.match(address.pathname,/^\/cli\/download\/[a-f0-9]{48}\/[a-z0-9_-]+\.(zip|zwf)$/);
  const res=await fetch(address,{redirect:'error',signal:AbortSignal.timeout(16000)});
  assert.equal(res.status,200);
  assert.match(res.headers.get('content-disposition'),/^attachment/);
  const file=Buffer.from(await res.arrayBuffer());
  assert.equal(createHash('sha256').update(file).digest('hex'),hash);
  return file;
}
try {
  await client.connect(transport);
  const names=(await client.listTools()).tools.map(t=>t.name).sort();
  assert.deepEqual(names,['zuku_check_files','zuku_create_game','zuku_package_game','zuku_validate_game']);
  console.log('PASS discovery',client.getServerVersion().version,names.length);
  for(const [settings,format] of [
    [{name:'star-trail',title:'Star Trail',mode:'catch',lang:'en',pace:'relaxed',goal:3},'source'],
    [{name:'moon-hill',title:'달빛 언덕',mode:'jump',lang:'ko',goal:5},'zwf'],
    [{name:'dawn-patrol',title:'Dawn Patrol',mode:'dodge',lang:'en',pace:'swift',palette:'dawn'},'zip']
  ]) {
    const game=await call('create_game',settings);
    for(const [k,v] of Object.entries(settings))assert.equal(game.settings[k],v);
    assert.equal(game.published,false);
    if (format==='source') {
      const data=await download(game.source_url,game.source_sha256);
      assert.ok(game.files.includes('zukujs.json')&&data.toString('ascii',0,2)==='PK');
    } else {
      const params={project_id:game.project_id,format};
      const result=await call('package_game',params);
      assert.equal(result.published,false);
      const check=await call('validate_game',params);
      assert.ok(check.valid && !check.playtested && check.entry==='index.html' && check.sha256===result.sha256);
      const data=await download(result.download_url,check.sha256);
      assert.equal(data.length,check.bytes);
      assert.ok(format==='zwf'?data.toString('ascii',0,4)==='ZWF2':data.toString('ascii',0,2)==='PK');
    }
    console.log('PASS',settings.name,format);
  }
  const bad=await call('check_files',{files:['index.html','game.js','art/Bird.png'],references:['art/bird.png','moon.png']});
  assert.deepEqual(bad.issues.map(d=>d.code),['CASE_OR_UNICODE_MISMATCH','MISSING_ASSET']);
  const good=await call('check_files',{files:['index.htm','sprites/cat.png'],references:['sprites/cat.png']});
  assert.ok(good.valid && good.entry==='index.htm');
  console.log('PASS missing assets, intact names');
} catch(err) {
  console.error('Live check stopped',err?.name,err?.code,err?.cause?.code);
  process.exitCode=1;
} finally {await client.close();}
