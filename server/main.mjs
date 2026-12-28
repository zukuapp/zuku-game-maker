import {createServer} from 'node:http';
import {pathToFileURL} from 'node:url';
import {McpServer} from '@modelcontextprotocol/sdk/server/mcp.js';
import {StreamableHTTPServerTransport} from '@modelcontextprotocol/sdk/server/streamableHttp.js';
import {tools} from './cli.mjs';

const origins = new Set(['https://chatgpt.com','https://platform.openai.com','https://git.zuku.kr']);
const maxInput = 64 * 1024;
const reject = (res, code) => {
  if (!res.headersSent) res.writeHead(code,{'Content-Type':'application/json'});
  res.end(JSON.stringify({error:'Request not accepted',status:code}));
};
export function service({host='git.zuku.kr', ...options}={}) {
  const app=tools(options);
  const timer=setInterval(app.expire,30000);
  timer.unref();
  let active=0;
  const server=createServer({requestTimeout:12000,headersTimeout:8000,maxHeaderSize:16384},async(req,res)=>{
    res.setHeader('Cache-Control','private, no-store, max-age=0');
    res.setHeader('X-Content-Type-Options','nosniff');
    res.setHeader('Referrer-Policy','no-referrer');
    res.setHeader('Content-Security-Policy',"default-src 'none'; sandbox");
    res.setHeader('X-Robots-Tag','noindex, nofollow');
    if (req.headers.host!==host || (req.headers.origin!==undefined && !origins.has(req.headers.origin)))
      return reject(res,403);
    if (req.headers.authorization || req.headers.cookie) return reject(res,400);
    const download=/^\/cli\/download\/([a-f0-9]{48})\/([a-z0-9_-]{1,55}\.(?:zip|zwf))$/.exec(req.url);
    if (download) {
      if (!['GET','HEAD'].includes(req.method)) { res.setHeader('Allow','GET, HEAD');return reject(res,405); }
      const file=app.find(download[1],download[2]);
      if (!file) return reject(res,404);
      res.writeHead(200,{'Content-Type':'application/octet-stream','Content-Length':file.length,
        'Content-Disposition':'attachment; filename="'+download[2]+'"'});
      return res.end(req.method==='HEAD'?undefined:file);
    }
    if (req.url!=='/cli/mcp') return reject(res,404);
    if (req.method!=='POST') {res.setHeader('Allow','POST');return reject(res,405);}
    if (!/^application\/json(?:\s*;|$)/i.test(req.headers['content-type']||'') || req.headers['content-encoding'])
      return reject(res,415);
    if (Number(req.headers['content-length'])>maxInput) return reject(res,413);
    if (active>=16) return reject(res,429);
    active++;
    let mcp,transport;
    try {
      const buffers=[];
      let used=0;
      for await (const part of req) {
        used+=part.length;
        if (used>maxInput) return reject(res,413);
        buffers.push(part);
      }
      let body;
      try {body=JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(Buffer.concat(buffers)));}
      catch {return reject(res,400);}
      if (!body || Array.isArray(body) || body.jsonrpc!=='2.0' || typeof body.method!=='string')
        return reject(res,400);
      mcp=new McpServer({name:'zuku-cli',version:'1.3.0'});
      app.register(mcp);
      transport=new StreamableHTTPServerTransport({sessionIdGenerator:undefined,enableJsonResponse:true});
      await mcp.connect(transport);
      await transport.handleRequest(req,res,body);
    } catch {
      if (!res.writableEnded) reject(res,500);
    } finally {
      active--;
      if (mcp) await mcp.close().catch(()=>{ if(!res.writableEnded) res.destroy(); });
    }
  });
  server.on('close',()=>clearInterval(timer));
  server.maxConnections=50;
  return server;
}

if (process.argv[1] && import.meta.url===pathToFileURL(process.argv[1]).href) {
  if (process.getuid?.()===0) throw Error('Run in a non-root sandbox');
  const http=service();
  if (process.env.LISTEN_PID===String(process.pid) && process.env.LISTEN_FDS==='1')
    http.listen({fd:3});
  else if (process.env.ZUKU_LOCAL_TEST==='1') http.listen(3388,'127.0.0.1');
  else throw Error('An inherited socket is required');
  process.on('SIGTERM',()=>http.close());
}
