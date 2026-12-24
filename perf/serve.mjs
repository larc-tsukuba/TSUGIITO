// Loopback only, ephemeral port. Serve identical gzip bytes and cache policy.
import http from 'node:http';
import {readFileSync,statSync,readdirSync} from 'node:fs';
import {resolve,extname,sep} from 'node:path';
import {gzipSync} from 'node:zlib';
const roots=process.argv.slice(2).map(r=>resolve(r,'docs'));
const types={'.js':'text/javascript','.css':'text/css','.html':'text/html','.json':'application/json','.svg':'image/svg+xml','.png':'image/png','.woff2':'font/woff2','.ico':'image/x-icon'};
const cache=new Map();
function get(f){
 if(!cache.has(f))cache.set(f,gzipSync(readFileSync(f),{level:6}));
 return cache.get(f);
}
for(const root of roots)for(const folder of [root,root+'/data'])for(const f of readdirSync(folder)){
 if(types[extname(f)]&&statSync(resolve(folder,f)).isFile())get(resolve(folder,f));
}
const server=http.createServer((req,res)=>{
 try {
  const [,idx,...tail]=decodeURIComponent(req.url.split('?')[0]).split('/');
  if(!/^\d+$/.test(idx))throw Error();
  const root=roots[idx],path=resolve(root,tail.join('/')||'index.html');
  if(!path.startsWith(root+sep)||!types[extname(path)])throw Error();
  const body=get(path);
  res.writeHead(200,{'Content-Type':types[extname(path)],'Cache-Control':'public, max-age=600','Content-Encoding':'gzip','Content-Length':body.length});
  res.end(body);
 }catch{res.writeHead(404);res.end()}
});
server.listen(0,'127.0.0.1',()=>console.log(server.address().port));
process.stdin.resume();
process.stdin.on('end',()=>process.exit());
