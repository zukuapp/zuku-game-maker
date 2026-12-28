import {test,after} from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {writeFile, mkdir} from 'node:fs/promises';
import {join} from 'node:path';
import {once} from 'node:events';
import {Client} from '@modelcontextprotocol/sdk/client/index.js';
import {StreamableHTTPClientTransport} from '@modelcontextprotocol/sdk/client/streamableHttp.js';
import {service} from '../main.mjs';

let now=1000;
// A dynamic port is chosen before sending requests. Use a fixed Host in the SDK transport.
const app=service({host:'git.zuku.kr',clock:()=>now,cap:20}).listen(0,'127.0.0.1');
await once(app,'listening');
const base='http://127.0.0.1:'+app.address().port;
import http from 'node:http';
function request(path,init={}) {
  return new Promise((resolve,reject)=>{
    const req=http.request(base+path,{method:init.method||'GET',headers:{host:'git.zuku.kr',...init.headers}},res=>{
      const chunks=[];
      res.on('data',data=>chunks.push(data));
      res.on('error',reject);
      res.on('end',()=>resolve({status:res.statusCode,headers:res.headers,bytes:Buffer.concat(chunks)}));
    });
    req.on('error',reject);
    req.end(init.body);
  });
}
const client=new Client({name:'zuku-test',version:'1.0.0'});
const transport=new StreamableHTTPClientTransport(new URL('https://git.zuku.kr/cli/mcp'),{
  fetch:async (url,init)=>{
    const req=new Request(url,init);
    const response=await request(new URL(req.url).pathname,{method:req.method,headers:Object.fromEntries(req.headers),
      body:req.body ? Buffer.from(await req.arrayBuffer()) : undefined});
    return new Response(response.bytes.length?response.bytes:null,{status:response.status,headers:response.headers});
  }
});
after(async()=>{await client.close();app.close();});
const invoke=(name,args)=>client.callTool({name,arguments:args});
async function call(name,args) {
  const result=await invoke(name,args);
  assert.ok(!result.isError, JSON.stringify(result.content).slice(0,200));
  const data=result.structuredContent;
  assert.deepEqual(data, JSON.parse(result.content[0].text));
  return data;
}
const hash=buffer=>createHash('sha256').update(buffer).digest('hex');
const pathname=url=>new URL(url).pathname;
let game,other,artifact;

test('initialize and discover exactly four approved tools',async()=>{
  await client.connect(transport);
  assert.equal(client.getServerVersion().name,'zuku-cli');
  const {tools}=await client.listTools();
  assert.deepEqual(tools.map(t=>t.name).sort(),['zuku_check_files','zuku_create_game','zuku_package_game','zuku_validate_game']);
  for(const tool of tools) {
    assert.equal(tool.annotations.destructiveHint,false);
    assert.equal(tool.annotations.openWorldHint,false);
    assert.equal(tool.annotations.readOnlyHint,['zuku_check_files','zuku_validate_game'].includes(tool.name));
    assert.deepEqual(tool._meta.securitySchemes,[{type:'noauth'}]);
    assert.equal(tool.inputSchema.additionalProperties,false);
  }
});
test('editable project is a real source archive with an isolated link',async()=>{
  game=await call('zuku_create_game',{name:'lantern',title:'별빛 언덕',goal:3,lang:'ko'});
  assert.equal(game.published,false);
  assert.equal(game.settings.mode,'jump');
  assert.match(game.project_id,/^[0-9a-f]{48}$/);
  assert.ok(game.files.includes('zukujs.json'));
  const response=await request(pathname(game.source_url));
  assert.equal(response.status,200);
  assert.equal(hash(response.bytes),game.source_sha256);
  assert.equal(response.bytes.toString('ascii',0,2),'PK');
  assert.equal(response.headers['cache-control'],'private, no-store, max-age=0');
  assert.equal(response.headers['x-content-type-options'],'nosniff');
  assert.match(response.headers['content-disposition'],/^attachment/);
  assert.equal((await request(pathname(game.source_url),{method:'HEAD'})).bytes.length,0);
  other=await call('zuku_create_game',{name:'other',mode:'catch',goal:30,lang:'en'});
  assert.notEqual(other.project_id,game.project_id);
  assert.equal((await request(pathname(game.source_url).replace('lantern-source','other-source'))).status,404);
  assert.equal((await request(pathname(game.source_url).replace(/\/[a-f0-9]{48}\//,'/'+other.project_id+'/'))).status,404);
});
test('filename-only diagnostics distinguish missing, unsafe, duplicate and wrong case',async()=>{
  const result=await call('zuku_check_files',{files:['game/index.html','Hero.png','hero.png','../a.js'],references:['star.png','heRo.png','https://example.org/asset.png']});
  assert.equal(result.valid,false);
  assert.deepEqual(result.issues.map(i=>i.code).sort(),['CASE_OR_UNICODE_MISMATCH','DUPLICATE_PATH','MISSING_ASSET','MISSING_ROOT_INDEX','UNSAFE_PATH','UNSAFE_REFERENCE']);
  assert.equal((await call('zuku_check_files',{files:['index.html','game.js'],references:['game.js']})).valid,true);
});
test('validation without a matching build fails closed',async()=>{
  for (const id of [game.project_id,'0'.repeat(48)]) {
    const data=await invoke('zuku_validate_game',{project_id:id,format:'zwf'});
    assert.equal(data.isError,true);
    assert.equal(data.content[0].text,id===game.project_id?'PACKAGE_NOT_BUILT':'PROJECT_EXPIRED_OR_UNKNOWN');
  }
});
test('ZWF2 and ZIP re-read by CLI, stable retries and embedded ZIP',async()=>{
  const bytes={};
  for(const format of ['zwf','zip']) {
    const args={project_id:game.project_id,format};
    const result=await call('zuku_package_game',args);
    assert.equal(result.published,false);
    assert.equal(result.file_count,3);
    assert.deepEqual(await call('zuku_package_game',args),result);
    const checked=await call('zuku_validate_game',args);
    const file=await request(pathname(result.download_url));
    assert.equal(hash(file.bytes),result.sha256);
    assert.equal(result.sha256,checked.sha256);
    assert.equal(file.bytes.length,checked.bytes);
    assert.ok(checked.valid && !checked.playtested);
    bytes[format]=file.bytes;
    artifact=pathname(result.download_url);
  }
  assert.equal(bytes.zwf.toString('ascii',0,4),'ZWF2');
  assert.ok(bytes.zwf.subarray(16+bytes.zwf.readUInt32LE(8)).equals(bytes.zip));
});
test('three modes, all palettes and pace settings reach actual CLI admission',async()=>{
  for (const [i,mode] of ['jump','catch','dodge'].entries()) {
    const project=await call('zuku_create_game',{name:'sky-'+mode,title:['달빛 언덕','별빛 수집가','Dawn Patrol'][i],mode,goal:3,lang:i===2?'en':'ko',
      palette:['dusk','lagoon','dawn'][i],pace:['normal','relaxed','swift'][i]});
    for(const format of ['zip','zwf','source']) {
      const file=format==='source'?project.source_url:
        (await call('zuku_package_game',{project_id:project.project_id,format})).download_url;
      const response=await request(pathname(file));
      assert.equal(response.status,200);
      if (process.env.ZUKU_TEST_OUTPUT) {
        await mkdir(process.env.ZUKU_TEST_OUTPUT,{recursive:true});
        await writeFile(join(process.env.ZUKU_TEST_OUTPUT,file.split('/').pop()),response.bytes);
      }
    }
  }
});
test('no user shell, credential, arbitrary source, unsupported format or traversal input',async()=>{
  for(const bad of [{name:'../game'},{name:'-evil'},{name:'con'},{name:'game',title:'<script>'},{name:'test',goal:0},
       {name:'test',goal:31},{name:'test',source:'untrusted'},{name:'test',token:'untrusted'},{name:'tmp',command:'deploy'}]) {
    assert.equal((await invoke('zuku_create_game',bad)).isError,true);
  }
  assert.equal((await invoke('zuku_package_game',{project_id:game.project_id,format:'html'})).isError,true);
  assert.equal((await invoke('zuku_deploy',{})).isError,true);
});
test('origin, authority, headers, methods, envelope and size',async()=>{
  const post=(headers={},body='{}')=>request('/cli/mcp',{headers:{'content-type':'application/json',...headers},body,method:'POST'});
  for(const [h,c] of [[{host:'invalid.local'},403],[{origin:'https://example.org'},403],[{cookie:'test'},400],
    [{authorization:'test'},400],[{'content-type':'text/plain'},415],[{'content-encoding':'gzip'},415]]) {
    assert.equal((await post(h)).status,c);
  }
  for(const body of ['{','[]','null','{}']) assert.equal((await post({},body)).status,400);
  assert.equal((await post({},'x'.repeat(65537))).status,413);
  assert.equal((await request('/cli/mcp')).status,405);
  assert.equal((await request('/cli/mcp?arg=a')).status,404);
  assert.equal((await request(artifact,{method:'POST'})).status,405);
});
test('expiry invalidates both download types and project capability',async()=>{
  now+=900001;
  for (const path of [artifact,pathname(game.source_url)]) assert.equal((await request(path)).status,404);
  assert.equal((await invoke('zuku_package_game',{project_id:game.project_id,format:'zip'})).isError,true);
});
