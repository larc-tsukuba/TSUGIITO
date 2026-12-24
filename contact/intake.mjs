import {mailEnabled,sendConfirmation} from "./receipt.mjs";

const host="lepton-2025.tail68a763.ts.net";
const origins=new Set(["https://"+host,"https://"+host+":8702","https://akikuno.github.io","https://larc-tsukuba.github.io"]);
const owner="akikuno", repo="TSUGIITO-contact";
const target="/repos/"+owner+"/"+repo;
const encoder=new TextEncoder();

export function checkQuota(state,hash,now) {
    const day=Math.floor(now/86400000);
    if (state.day!==day) Object.assign(state,{day,total:0,visitors:{}});
    const prev=state.visitors[hash] || {time:0,count:0};
    if (state.total>=30 || prev.count>=3 || now-prev.time<60000) return false;
    state.visitors[hash]={time:now,count:prev.count+1};
    state.total++;
    return true;
}
function base64(bytes) {
    return btoa(String.fromCharCode(...bytes)).replaceAll("+","-").replaceAll("/","_").replace(/=+$/,"");
}

// Internal calls are server-to-server. Never forward a client header or a GitHub token.
function box(env, path, data) {
    const inbox=env.BUDGET.get(env.BUDGET.idFromName("contact"));
    return inbox.fetch("https://internal/"+path, {method:"POST", body:JSON.stringify(data)});
}
async function deliver(request,env,path) {
    const header=request.headers.get("authorization") || "";
    const secret=path==="ready" ? env.READY_TOKEN : env.INBOX_TOKEN;
    if (!secret || request.method!=="POST" || request.headers.has("origin") ||
        !header.startsWith("Bearer ") || header.length>128) return new Response(null,{status:403});
    const actual=encoder.encode(header.slice(7));
    const expected=encoder.encode(secret);
    if (actual.length!==expected.length || !crypto.subtle.timingSafeEqual(actual,expected))
        return new Response(null,{status:403});
    if (path==="pull" || path==="ready") return box(env,path,{});
    if (path==="ack" || path==="check") {
        if (Number(request.headers.get("content-length"))>120) return new Response(null,{status:400});
        const data=await request.json().catch(()=>null);
        if (typeof data?.id==="string" && /^[a-f0-9-]{36}$/.test(data.id))
            return box(env,path,{id:data.id});
    }
    return new Response(null,{status:400});
}
export async function accept(request,env) {
    const path=new URL(request.url).pathname;
    if (path==="/receipt") {
        if (request.method!=="POST" || request.headers.has("origin") || !mailEnabled(env) ||
            !request.headers.get("content-type")?.startsWith("application/json") ||
            !(Number(request.headers.get("content-length"))<=100)) return new Response(null,{status:403});
        const data=await request.json().catch(()=>null);
        if (typeof data?.ticket!=="string" || !/^[0-9a-f]{64}$/.test(data.ticket))
            return new Response(null,{status:400});
        const claim=await box(env,"receipt",{ticket:data.ticket});
        if (!claim.ok) return claim;
        const {number,email}=await claim.json();
        // Only the server can choose a copy address. Never accept it from the form.
        const cc=env.RECEIPT_CC?.trim();
        const receipt={number,email};
        if (cc && cc.length<=254 && /^[a-zA-Z0-9._+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$/.test(cc) &&
            cc.toLowerCase()!==email.toLowerCase()) receipt.cc=cc;
        return Response.json(receipt,{headers:{"Cache-Control":"no-store"}});
    }
    if (path.startsWith("/inbox/")) return deliver(request,env,path.slice(7));
    const origin=request.headers.get("Origin");
    if (!origins.has(origin)) return new Response(null,{status:403});
    const headers={"Access-Control-Allow-Origin":origin,"Access-Control-Allow-Methods":"GET, POST, OPTIONS",
        "Access-Control-Allow-Headers":"Content-Type","Cache-Control":"no-store","Vary":"Origin"};
    const reply=status=>new Response(null,{status,headers});
    if (new URL(request.url).pathname!=="/contact") return reply(404);
    if (request.method==="OPTIONS") return reply(204);
    if (!["GET","POST"].includes(request.method)) return reply(405);
    if (!env.TURNSTILE_SECRET || !env.INBOX_TOKEN || !env.BUDGET) return reply(503);
    if (request.method==="GET") return reply(204);
    if (!request.headers.get("content-type")?.startsWith("application/json") ||
        request.headers.has("content-encoding") || !(Number(request.headers.get("content-length"))>0) ||
        Number(request.headers.get("content-length"))>16384) return reply(413);
    let data;
    try { data=await request.json(); } catch { return reply(400); }
    const valid=(s,max)=>typeof s==="string" && s.trim().length>0 && s.length<=max;
    if (!data || typeof data.id!=="string" || !/^[a-f0-9-]{36}$/.test(data.id) || data.website || !valid(data.subject,110) || /[\r\n]/.test(data.subject) ||
        !valid(data.message,2500) || !valid(data.token,2048) || typeof data.email!=="string" ||
        data.email.length>254 || !/^[A-Za-z0-9.!#$%&'*+/=?^_{}|~-]+@[a-zA-Z0-9.-]+\.[A-Za-z]{2,}$/.test(data.email)) return reply(400);
    const ip=request.headers.get("CF-Connecting-IP");
    if (!ip) return reply(403);
    try {
        const response=await fetch("https://challenges.cloudflare.com/turnstile/v0/siteverify",{
            method:"POST",body:new URLSearchParams({secret:env.TURNSTILE_SECRET,response:data.token,remoteip:ip}),
            signal:AbortSignal.timeout(8000)
        });
        const verified=await response.json();
        if (!response.ok || !verified.success || verified.hostname!==new URL(origin).hostname || verified.action!=="contact") return reply(403);
        const hash=base64(new Uint8Array(await crypto.subtle.digest("SHA-256",encoder.encode(env.TURNSTILE_SECRET+"|"+Math.floor(Date.now()/86400000)+"|"+ip))));
        const {id,subject,message,email}=data;
        const queued=await box(env,"accept",{hash,id,subject,message,email,mail:mailEnabled(env)});
        if (!queued.ok) return reply(queued.status===429?429:503);
        const number=queued.headers.get("X-Inquiry-Number");
        const sent=await sendConfirmation(env,queued.headers.get("X-Receipt-Ticket"));
        return Response.json({number,sent},{status:202,headers});
    } catch { return reply(503); }
}
