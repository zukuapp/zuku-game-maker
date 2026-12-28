// Only these modules from the official CLI are loaded. No shell, dynamic command or caller-supplied paths.
import {randomBytes} from 'node:crypto';
import {mkdtemp, readFile, writeFile, rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {isAbsolute, join} from 'node:path';
import {pathToFileURL} from 'node:url';
import {z} from 'zod';

const home = process.env.ZUKU_CLI_HOME;
if (!home || !isAbsolute(home)) throw Error('Set ZUKU_CLI_HOME to a verified CLI installation.');
const meta = JSON.parse(await readFile(join(home, 'package.json'), 'utf8'));
if (meta.name !== '@zuku/cli' || meta.version !== '0.4.2') throw Error('CLI 0.4.2 required.');
const load = file => import(pathToFileURL(join(home, file)));
const {default: create} = await load('commands/create.mjs');
const {default: validate, checkProject} = await load('commands/validate.mjs');
const {safePath} = await load('lib/vendor/zwf/format.mjs');
const {zipWriter} = await load('lib/zip.mjs');
const {sha256} = await load('lib/project-package.mjs');
const html = await readFile(new URL('./game/index.html', import.meta.url),'utf8');
const js = await readFile(new URL('./game/game.js', import.meta.url),'utf8');
const version = meta.version;
const download = 'https://git.zuku.kr/cli/download/';
const sourceFiles = ['README.md','src/game.js','src/index.html','src/jump.manifest.json','zukujs.json'];
const jump = JSON.stringify({schema_version:'1',format:'html5',entry_point:'index.html',permissions:{network:'none'}}, null, 2);
const key = z.string().regex(/^[a-f0-9]{48}$/);
const format = z.enum(['zwf','zip']);
const file = z.string().min(1).max(200);
export const options = z.strictObject({
  name: z.string().regex(/^[a-z0-9][a-z0-9_-]{0,47}$/).refine(n=>!/^(?:con|prn|aux|nul|com[0-9]|lpt[0-9])$/.test(n)).describe('Short project slug, e.g. moon-hop. No private identifiers.'),
  title: z.string().trim().min(1).max(36).regex(/^[\p{L}\p{M}\p{N} .!_()\-]+$/u).optional(),
  mode: z.enum(['jump','catch','dodge']).default('jump'),
  goal: z.number().int().min(1).max(30).default(5),
  pace: z.enum(['relaxed','normal','swift']).default('normal'),
  palette: z.enum(['dusk','dawn','lagoon']).default('dusk'),
  lang: z.enum(['ko','en']).default('ko')
});
const filesInput = z.strictObject({files:z.array(file).min(1).max(150), references:z.array(file).max(150).default([])});
const archiveInput = z.strictObject({project_id:key, format});
const reply = data => ({content:[{type:'text',text:JSON.stringify(data)}],structuredContent:data});
const error = code => ({isError:true,content:[{type:'text',text:code}]});
const token = () => randomBytes(24).toString('hex');
const receipt = ({entry,sha256,bytes,kind,file_count}) => ({format:kind,entry,sha256,bytes,file_count});
const inspect = async (cwd, name) => validate([name],{cwd});

async function workspace(fn) {
  const cwd = await mkdtemp(join(tmpdir(),'game-'));
  try { return await fn(cwd); }
  finally { await rm(cwd,{recursive:true,force:true}); }
}
async function materialize(cwd, config) {
  const {name, lang, palette, title = name, mode, goal, pace} = config;
  const project = await create([name],{cwd});
  const dir = project.path;
  const manifest = JSON.parse(await readFile(join(dir,'zukujs.json'),'utf8'));
  const description = lang==='ko' ? '화면을 탭하거나 스페이스 키로 조작해 보세요.' : 'Tap or press Space to play.';
  const readme = '# ' + title + '\n\n' + description + '\n\n'
    + (lang==='ko' ? 'src/index.html을 열어 실행하세요. src/game.js의 rules에서 목표와 속도를 바꿀 수 있어요.'
          : 'Open src/index.html to play. Edit rules in src/game.js to change the pace and goal.') + '\n';
  const data = {
    'zukujs.json': JSON.stringify({...manifest,title,description},null,2)+'\n',
    'src/index.html': html.replaceAll('{{title}}',title).replaceAll('{{lang}}',lang)
      .replaceAll('{{palette}}',palette).replaceAll('{{controls}}',lang==='ko'?'게임 조작':'Game controls'),
    'src/game.js': js.replace('{{config}}',JSON.stringify({mode,goal,pace,palette,lang})),
    'src/jump.manifest.json': jump+'\n',
    'README.md': readme
  };
  for (const f of sourceFiles) await writeFile(join(dir,f),data[f]);
  const checked = await inspect(cwd,name);
  if (!checked.valid || checked.file_count !== 3) throw Error('project');
  return data;
}
async function sourceZip(data) {
  const chunks=[];
  const writer = zipWriter(async b=>{chunks.push(b);},{maxBytes:65536});
  for(const file of sourceFiles) await writer.add(file,Buffer.from(data[file]));
  await writer.finish();
  return Buffer.concat(chunks);
}
async function build(config, format) {
  return workspace(async cwd=>{
    await materialize(cwd,config);
    // This is the CLI package command's compiler. Its normal output-directory
    // guard walks to '/', which the service may not read. We own the entire
    // private workspace and only create a fixed exclusive file for readback.
    const {result}=await checkProject(join(cwd,config.name),format);
    const buffer=Buffer.from(result.bytes);
    if (buffer.length > 65536) throw Error('size');
    const filename='download.'+format;
    await writeFile(join(cwd,filename),buffer,{flag:'wx',mode:0o600});
    const checked=await inspect(cwd,filename);
    if (!checked.valid || checked.kind!==format || sha256(buffer)!==checked.sha256) throw Error('mismatch');
    return {buffer, ...receipt(checked)};
  });
}
function inventory({files,references}) {
  const seen=new Map(), issues=[];
  for (const [i,path] of files.entries()) {
    const folded=path.normalize('NFC').toLowerCase();
    if (!safePath(path)) issues.push({code:'UNSAFE_PATH',file_index:i});
    if (seen.has(folded)) issues.push({code:'DUPLICATE_PATH',file_index:i,other_index:seen.get(folded)});
    else seen.set(folded,i);
  }
  const entry=files.find(name=>name==='index.html'||name==='index.htm')??null;
  if (!entry) issues.push({code:'MISSING_ROOT_INDEX'});
  for(const [i,path] of references.entries()){
    if(!safePath(path)) {issues.push({code:'UNSAFE_REFERENCE',reference_index:i});continue;}
    const available=seen.get(path.normalize('NFC').toLowerCase());
    if (available===undefined) issues.push({code:'MISSING_ASSET',reference_index:i});
    else if (files[available]!==path) issues.push({code:'CASE_OR_UNICODE_MISMATCH',reference_index:i,file_index:available});
  }
  return reply({cli:version,scope:'names_only',valid:!issues.length,entry,file_count:files.length,
    issue_count:issues.length,issues:issues.slice(0,30),indices:'zero-based'});
}

export function tools({clock=Date.now, ttl=900000, cap=512}={}) {
  const store=new Map(), links=new Map();
  let busy=0;
  function expire(){
    const now=clock();
    for (const [id,project] of store) if(project.deadline<=now) {
      for (const doc of project.files.values()) links.delete(doc.link);
      store.delete(id);
    }
  }
  function save(project, type, buffer, filename){
    const doc={buffer,filename,link:token()};
    project.files.set(type,doc);
    links.set(doc.link,doc);
    return download + doc.link + '/' + filename;
  }
  async function start(config) {
    if (store.size>=cap) return error('CAPACITY_BUSY');
    const data=await workspace(cwd=>materialize(cwd,config));
    const src=await sourceZip(data);
    const id=token(), deadline=clock()+ttl;
    const project={config,deadline,files:new Map()};
    if (store.size>=cap) return error('CAPACITY_BUSY');
    store.set(id,project);
    const url=save(project,'source',src,config.name+'-source.zip');
    return reply({cli:version,project_id:id, settings:config,source_url:url,source_sha256:sha256(src),
      source_bytes:src.length,files:sourceFiles,expires_at:new Date(deadline).toISOString(),published:false});
  }
  async function archive({project_id:id,format}) {
    const project=store.get(id);
    if(!project) return error('PROJECT_EXPIRED_OR_UNKNOWN');
    const {buffer,...data}=await build(project.config,format);
    expire();
    if(!store.has(id)) return error('PROJECT_EXPIRED_OR_UNKNOWN');
    const existing = project.files.get(format);
    if(existing && !existing.buffer.equals(buffer)) throw Error('changed');
    const url=existing ? download+existing.link+'/'+existing.filename :
      save(project,format,buffer,project.config.name+'.'+format);
    return reply({cli:version,download_url:url,...data,expires_at:new Date(project.deadline).toISOString(),published:false});
  }
  async function verify({project_id:id,format}) {
    const project=store.get(id);
    if(!project) return error('PROJECT_EXPIRED_OR_UNKNOWN');
    const item=project.files.get(format);
    if(!item) return error('PACKAGE_NOT_BUILT');
    return workspace(async cwd=>{
      await writeFile(join(cwd,item.filename),item.buffer,{flag:'wx',mode:0o600});
      const check=await inspect(cwd,item.filename);
      if(!check.valid || check.sha256!==sha256(item.buffer)) throw Error('mismatch');
      return reply({cli:version,scope:'archive',valid:true,...receipt(check),playtested:false,published:false});
    });
  }
  function register(server) {
    function add(name,title,description,inputSchema,readOnly,idempotent,run) {
      const annotations={readOnlyHint:readOnly, destructiveHint:false,openWorldHint:false,idempotentHint:idempotent};
      server.registerTool(name,{title,description,inputSchema,annotations,_meta:{securitySchemes:[{type:'noauth'}]}},
        async input=>{
          expire();
          if (busy>=4) return error('CAPACITY_BUSY');
          busy++;
          try {return await run(input);}
          catch {return error('CLI_CHECK_FAILED');}
          finally {busy--;}
        });
    }
    add('zuku_create_game','Create an editable ZUKU game',
      'Create a small jump, star catch or dodge game from settings with the ZUKU CLI. Returns a source ZIP and project_id. Temporary links last 15 minutes. Anyone with a link can download. No account or publishing.',options,false,false,start);
    add('zuku_check_files','Check game file names',
      'Check package-relative file names and resolved references for unsafe paths, a missing root index, duplicates and case errors. Supply names only. Does not read files, fetch URLs or play the game.',filesInput,true,true,inventory);
    add('zuku_package_game','Build a playable file',
      'Build a ZWF2 upload file (zwf) or playable HTML5 zip for a project_id from zuku_create_game. Returns a temporary download link and SHA-256. No publication.',archiveInput,false,true,archive);
    add('zuku_validate_game','Verify a packaged game',
      'Re-read a zwf or zip built by zuku_package_game for this project_id and verify structure and SHA-256 with the official CLI. No browser playtest.',archiveInput,true,true,verify);
  }
  function find(link,filename){
    expire();
    const item=links.get(link);
    return item?.filename===filename ? item.buffer : undefined;
  }
  return {register,find,expire};
}
