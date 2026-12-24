import {test} from "node:test";
import assert from "node:assert/strict";
import {checkQuota,accept} from "./intake.mjs";
import {DatabaseSync} from "node:sqlite";
import {handle,init} from "./queue.mjs";
const host="lepton-2025.tail68a763.ts.net", origin="https://"+host+":8702";
const contact={id:crypto.randomUUID(),subject:"Test @name",message:"Feedback\n@name",website:"",email:"sample@example.org",token:"test"};
function req(data={},h={},method="POST"){
    const body=JSON.stringify({...contact,...data});
    return new Request("https://example.org/contact",{method,headers:{origin,"content-type":"application/json",
        "content-length":String(Buffer.byteLength(body)),"CF-Connecting-IP":"192.0.2.1",...h},body:method==="POST"?body:null});
}
test("quota with cooldown, daily client and service caps",()=>{
    const state={},now=1760000000000;
    assert.ok(checkQuota(state,"a",now));
    assert.equal(checkQuota(state,"a",now+59999),false);
    for(let n=1;n<3;n++) assert.ok(checkQuota(state,"a",now+n*60000));
    assert.equal(checkQuota(state,"a",now+180000),false);
    for(let n=0;n<27;n++) assert.ok(checkQuota(state,"b"+n,now));
    assert.equal(checkQuota(state,"c",now),false);
    assert.ok(checkQuota(state,"a",now+86400000));
});
test("preflight, allowed origin and fail-closed configuration",async()=>{
    assert.equal((await accept(req({},{},"OPTIONS"),{})).status,204);
    assert.equal((await accept(req({},{origin:"https://example.org"}),{})).status,403);
    assert.equal((await accept(req(),{})).status,503);
    assert.equal((await accept(req({},{},"GET"),{})).status,503);
    const env={TURNSTILE_SECRET:"x",INBOX_TOKEN:"x",BUDGET:{}};
    assert.equal((await accept(req({},{},"GET"),env)).status,204);
});
test("no outgoing requests before validation",async()=>{
    const env={TURNSTILE_SECRET:"x",INBOX_TOKEN:"x",BUDGET:{}};
    for (const invalid of [{email:"a\nb"},{website:"spam"},{message:" "},{subject:"\nx"},{token:""},{message:"a".repeat(2501)}])
        assert.equal((await accept(req(invalid),env)).status,400);
    assert.equal((await accept(req({message:"a".repeat(17000)}),env)).status,413);
});

test("Pages accepts only its own verified contact requests without GitHub credentials",async t=>{
    const origin="https://akikuno.github.io";
    const saved=[];
    const env={TURNSTILE_SECRET:"test",INBOX_TOKEN:"test",
        BUDGET:{idFromName:x=>x,get:()=>({fetch:async(url,opts)=>{
            saved.push(JSON.parse(opts.body));
            return new Response(null,{status:204});
        }})}};
    for (const method of ["GET","OPTIONS"]) {
        const result=await accept(req({},{origin},method),env);
        assert.equal(result.status,204);
        assert.equal(result.headers.get("Access-Control-Allow-Origin"),origin);
    }
    for (const other of [origin+".example.org", "https://larc-tsukuba.github.io.example.org","http://larc-tsukuba.github.io","http://akikuno.github.io"])
        assert.equal((await accept(req({},{origin:other}),env)).status,403);
    const verified={success:true,hostname:host,action:"contact"};
    t.mock.method(globalThis,"fetch",async()=>Response.json(verified));
    assert.equal((await accept(req({},{origin}),env)).status,403);
    verified.hostname="akikuno.github.io";
    assert.equal((await accept(req(),env)).status,403);
    assert.equal((await accept(req({email:"sample@example.org"},{origin}),env)).status,202);
    assert.equal(saved.length,1);
    assert.equal(saved[0].email,"sample@example.org");
});

function mockStorage(){
    const db=new DatabaseSync(":memory:");
    const kv=new Map();
    kv.put=kv.set;
    const storage={kv,sql:{exec:(query,...params)=>db.prepare(query).all(...params)}};
    init(storage.sql);
    return storage;
}
test("only verified form fields reach the private queue",async t=>{
    const storage=mockStorage();
    const env={TURNSTILE_SECRET:"test",INBOX_TOKEN:"test",
        BUDGET:{idFromName:x=>x,get:()=>({fetch:async(url,options)=>{
            assert.equal(new URL(url).pathname,"/accept");
            return handle(storage,"accept",JSON.parse(options.body),Date.now());
        }})}};
    const verified={success:false,hostname:host,action:"contact"};
    t.mock.method(globalThis,"fetch",async url=>{
        assert.equal(url,"https://challenges.cloudflare.com/turnstile/v0/siteverify");
        return Response.json(verified);
    });
    const status=async(data={})=> (await accept(req(data),env)).status;
    assert.equal(await status(),403);
    verified.success=true;verified.hostname="other";
    assert.equal(await status(),403);
    verified.hostname=host;verified.action="other";
    assert.equal(await status(),403);
    verified.action="contact";
    assert.equal(await status({id:""}),400);
    assert.equal(await status({probe:true}),202);
    assert.equal(await status(),202);
    assert.equal(await status({id:crypto.randomUUID()}),429);
    const rows=await handle(storage,"pull",{},Date.now()).json();
    assert.equal(rows.length,1);
    assert.deepEqual(Object.keys(rows[0]).sort(),["email","id","message","received","subject"]);
    assert.match(rows[0].message,/^Inquiry number: Q-[A-F0-9]{16}\n\n/);
    assert.ok(rows[0].message.endsWith(contact.message));
});
test("reads are repeatable until acknowledged, acknowledgements erase payloads",async()=>{
    const storage=mockStorage();
    const call=(path,data=contact,now=Date.now())=>handle(storage,path,data,now);
    assert.equal(call("check").status,204);
    const rows=await call("pull").json();
    assert.deepEqual(await call("pull").json(),rows);
    assert.equal(rows[0].probe,true);
    assert.equal(call("ack").status,204);
    assert.equal(call("check").status,204);
    assert.deepEqual(await call("pull").json(),[]);
    assert.equal(storage.sql.exec("SELECT payload FROM inbox")[0].payload,null);
    call("pull",{},Date.now()+8*86400000);
    assert.equal(storage.sql.exec("SELECT id FROM inbox").length,0);
});
test("inbox endpoints do not allow browser or unauthenticated access",async()=>{
    for (const path of ["pull","ack","check","ready"]) {
        const url="https://example.org/inbox/"+path;
        assert.equal((await accept(new Request(url,{method:"POST"}),{})).status,403);
        const headers={origin,authorization:"Bearer example"};
        assert.equal((await accept(new Request(url,{method:"POST",headers}),{INBOX_TOKEN:"example"})).status,403);
    }
});
test("bounded backlog with a ten-message batch",async()=>{
    const storage=mockStorage();
    const add=()=>handle(storage,"check",{id:crypto.randomUUID()},Date.now());
    for(let i=0;i<300;i++) assert.equal(add().status,204);
    assert.equal(add().status,503);
    assert.equal((await handle(storage,"pull",{},Date.now()).json()).length,10);
});

import {readFileSync} from "node:fs";
import {runInNewContext} from "node:vm";

test("the Gmail script receives only a one-time ticket and sends a fixed confirmation after storage",async t=>{
    const storage=mockStorage();
    const env={TURNSTILE_SECRET:"test",INBOX_TOKEN:"test",RECEIPT_CC:"lab@example.org",RECEIPT_URL:"https://script.google.com/macros/s/sample/exec",
        BUDGET:{idFromName:x=>x,get:()=>({fetch:async(url,options)=>
            handle(storage,new URL(url).pathname.slice(1),JSON.parse(options.body),Date.now())})}};
    const mails=[],calls=[];
    let fail=false,job;
    t.mock.method(globalThis,"fetch",async(url,options)=>{
        if(url.includes("siteverify")) return Response.json({success:true,hostname:host,action:"contact"});
        calls.push(url);
        if(fail) throw new Error("mail service offline");
        job=JSON.parse(options.body);
        const request=new Request("https://example.org/receipt",{method:"POST",body:options.body,headers:{
            "content-type":"application/json","content-length":String(options.body.length)}});
        const response=await accept(request.clone(),env);
        const data=await response.text();
        const replay=await accept(request,env);
        const script={
            ContentService:{createTextOutput:x=>x},
            UrlFetchApp:{fetch:(url,opts)=>{
                calls.push([url,opts.payload,response.status,replay.status]);
                return {getResponseCode:()=>response.status,getContentText:()=>data};
            }},
            MailApp:{sendEmail:mail=>mails.push(mail)}
        };
        runInNewContext(readFileSync(new URL("./receipt.gs",import.meta.url),"utf8"),script);
        return new Response(script.doPost({postData:{contents:options.body}}));
    });
    const first=await accept(req({cc:"ignored@example.net"}),env);
    const answer=await first.json();
    assert.equal(first.status,202);
    assert.equal(answer.sent,true);
    assert.match(answer.number,/^Q-[A-F0-9]{16}$/);
    assert.deepEqual(Object.keys(job),["ticket"]);
    assert.deepEqual(calls,[env.RECEIPT_URL,["https://tsugiito-contact-dev.akuno.workers.dev/receipt",JSON.stringify(job),200,404]]);
    assert.equal(mails.length,1);
    assert.equal(mails[0].to,contact.email);
    assert.equal(mails[0].cc,"lab@example.org");
    assert.ok(mails[0].body.includes(answer.number));
    assert.ok(!mails[0].body.includes(contact.message));
    assert.equal((await (await accept(req(),env)).json()).number,answer.number);
    assert.equal((await accept(req({id:crypto.randomUUID()}),env)).status,429);
    assert.equal(mails.length,1);
    assert.equal(calls.length,2);
    const [item]=await handle(storage,"pull",{},Date.now()).json();
    assert.equal(item.message,"Inquiry number: "+answer.number+"\n\n"+contact.message);
    fail=true;
    const other=await accept(req({id:crypto.randomUUID()},{"CF-Connecting-IP":"192.0.2.2"}),env);
    assert.equal(other.status,202);
    assert.equal((await other.json()).sent,false);
    assert.equal((await handle(storage,"pull",{},Date.now()).json()).length,1);
    assert.equal((await handle(storage,"pull",{},Date.now()+60001).json()).length,2);
});
test("expired tickets are rejected and an untrusted address cannot add extra recipients",async()=>{
    const storage=mockStorage(),now=Date.now();
    const result=handle(storage,"accept",{...contact,mail:true,hash:"test"},now);
    const ticket=result.headers.get("X-Receipt-Ticket");
    assert.equal(handle(storage,"receipt",{ticket},now+60001).status,404);
    for(const email of ["","a,b@example.com","x@y.org\ncc:foo", "a;b@example.org"]) {
        assert.equal((await accept(req({email}),{TURNSTILE_SECRET:"x",INBOX_TOKEN:"x",BUDGET:{}})).status,400);
    }
});

test("Google confirmation uses a single manual redirect and a GET without the ticket",async t=>{
    const {sendConfirmation}=await import("./receipt.mjs");
    const env={RECEIPT_URL:"https://script.google.com/macros/s/example/exec"};
    const ticket="a".repeat(64);
    for(const code of [302,303]){
        const calls=[];
        const dest="https://script.googleusercontent.com/macros/echo?example=1";
        const stub=t.mock.method(globalThis,"fetch",async (url,opts)=>{
            calls.push([String(url),opts.redirect,opts.method||"GET",opts.body]);
            return calls.length===1 ? Response.redirect(dest,code) : new Response("sent");
        });
        assert.equal(await sendConfirmation(env,ticket),true);
        assert.deepEqual(calls,[[env.RECEIPT_URL,"manual","POST",JSON.stringify({ticket})],
                                [dest,"manual","GET",undefined]]);
        stub.mock.restore();
    }
    for(const dest of ["https://example.org","https://script.googleusercontent.com"]){
        const stub=t.mock.method(globalThis,"fetch",async()=>Response.redirect(dest,302));
        assert.equal(await sendConfirmation(env,ticket),false);
        assert.equal(stub.mock.callCount(),dest==="https://example.org"?1:2);
        stub.mock.restore();
    }
});
test("the Apps Script owner receives one copy if also the recipient",()=>{
    const mails=[];
    const script={
        ContentService:{createTextOutput:x=>x},
        UrlFetchApp:{fetch:()=>({getResponseCode:()=>200,getContentText:()=>JSON.stringify({
            number:"Q-ABCD0123456789AB",email:"LAB@example.org",cc:"lab@example.org"})})},
        MailApp:{sendEmail:mail=>mails.push(mail)}
    };
    runInNewContext(readFileSync(new URL("./receipt.gs",import.meta.url),"utf8"),script);
    assert.equal(script.doPost({postData:{contents:JSON.stringify({ticket:"a".repeat(64)})}}),"sent");
    assert.equal(mails.length,1);
    assert.equal(mails[0].to,"LAB@example.org");
    assert.ok(!Object.hasOwn(mails[0],"cc"));
});

test("receipt copies are optional, single and selected only by the server", async()=>{
    const ticket="a".repeat(64);
    const body=JSON.stringify({ticket,cc:"other@x.y"});
    for(const cc of [undefined,"","bad@x.io,more@x.io","LAB@EXAMPLE.ORG","team@example.org"]){
        const env={RECEIPT_CC:cc,RECEIPT_URL:"https://script.google.com/macros/s/sample/exec",
            BUDGET:{idFromName:x=>x,get:()=>({fetch:async()=>Response.json({
                number:"Q-ABCD0123456789AB",email:"lab@example.org"
            })})}};
        const result=await accept(new Request("https://example.org/receipt",{method:"POST",body,
            headers:{"content-type":"application/json","content-length":String(body.length)}}),env);
        assert.equal(result.status,200);
        assert.equal((await result.json()).cc,cc==="team@example.org"?cc:undefined);
    }
});

test("a new verification token does not erase the reason a submission failed",async()=>{
    const {checkNotice,sendFailure}=await import("../docs/contact.js");
    for(const status of [400,403,413,429,500,503]) {
        assert.ok(sendFailure(status).length>0);
        assert.equal(checkNotice(sendFailure(status)),false);
    }
    assert.ok(checkNotice("Verification is loading…"));
    assert.ok(checkNotice("Verification is unavailable. Select Edit and review your message again."));
});

test("an item is withheld from delivery only while its receipt ticket can still be redeemed",async()=>{
    const storage=mockStorage(),now=1760000000000;
    const ids=async at=>(await handle(storage,"pull",{},at).json()).map(row=>row.id);
    const add=(mail,at,hash)=>{
        const id=crypto.randomUUID();
        const result=handle(storage,"accept",{...contact,id,mail,hash},at);
        assert.equal(result.status,204);
        return {id,ticket:result.headers.get("X-Receipt-Ticket")};
    };
    // Items stored before receipts existed and synthetic checks have no ticket.
    const old=crypto.randomUUID(),probe=crypto.randomUUID();
    storage.sql.exec("INSERT INTO inbox (id,received,payload) VALUES (?,?,?)",old,now-5000,JSON.stringify({subject:"s",message:"m",email:"old@example.org"}));
    assert.equal(handle(storage,"check",{id:probe},now-4000).status,204);
    const plain=add(false,now-3000,"a");
    assert.equal(plain.ticket,null);
    const redeemed=add(true,now-2000,"b"),lapsed=add(true,now-1000,"c"),waiting=add(true,now,"d");
    assert.deepEqual(await ids(now),[old,probe,plain.id]);
    assert.equal(handle(storage,"receipt",{ticket:redeemed.ticket},now+1).status,200);
    assert.deepEqual(await ids(now+1),[old,probe,plain.id,redeemed.id]);
    assert.deepEqual(await ids(now+59000),[old,probe,plain.id,redeemed.id,lapsed.id]);
    // The held item keeps its address, and its ticket still works until it expires.
    assert.equal((await handle(storage,"receipt",{ticket:waiting.ticket},now+59999).json()).email,contact.email);
    const all=await ids(now+59999);
    assert.deepEqual(all,[old,probe,plain.id,redeemed.id,lapsed.id,waiting.id]);
    const late=add(true,now+120000,"e");
    assert.ok(!(await ids(now+179999)).includes(late.id));
    assert.ok((await ids(now+180000)).includes(late.id));
    assert.equal(handle(storage,"receipt",{ticket:late.ticket},now+180000).status,404);
    for(const id of all) assert.equal(handle(storage,"ack",{id},now+180000).status,204);
    assert.deepEqual(await ids(now+180000),[late.id]);
});
test("the form rejects exactly the addresses the Worker rejects",async t=>{
    const {validEmail}=await import("../docs/contact.js");
    t.mock.method(globalThis,"fetch",async()=>Response.json({success:false}));
    const env={TURNSTILE_SECRET:"x",INBOX_TOKEN:"x",BUDGET:{}};
    const cases={"alex@example.org":true,"a.b+c@sub.example.co.jp":true,"o'neil@example.org":true,"A_B-c@EXAMPLE.ORG":true,
        "a@b.c":false,"alex@example":false,"alex@例え.jp":false,"álex@example.org":false,"a b@example.org":false,
        "a@b@example.org":false,"alex@example.org,x@example.org":false,"`a@example.org":false,"@example.org":false,
        "":false,["a".repeat(243)+"@example.org"]:false,["a".repeat(242)+"@example.org"]:true};
    for(const [email,ok] of Object.entries(cases)) {
        assert.equal(validEmail(email),ok,email);
        assert.equal((await accept(req({email}),env)).status,ok?403:400,email);
    }
});

test("public Pages accepts only a challenge for its own host and contact action",async t=>{
    const origin="https://larc-tsukuba.github.io";
    const env={TURNSTILE_SECRET:"test",INBOX_TOKEN:"test",BUDGET:{
        idFromName:x=>x,get:()=>({fetch:async()=>new Response(null,{status:204})})}};
    for (const method of ["GET","OPTIONS"]) {
        const res=await accept(req({},{origin},method),env);
        assert.equal(res.status,204);
        assert.equal(res.headers.get("Access-Control-Allow-Origin"),origin);
    }
    const result={success:true,hostname:"akikuno.github.io",action:"contact"};
    t.mock.method(globalThis,"fetch",async()=>Response.json(result));
    const post=()=>accept(req({},{origin}),env);
    assert.equal((await post()).status,403);
    result.hostname="larc-tsukuba.github.io";
    result.action="other";
    assert.equal((await post()).status,403);
    result.action="contact";
    assert.equal((await post()).status,202);
    assert.equal((await accept(req({},{origin:"https://akikuno.github.io"}),env)).status,403);
});

test("the scheduler sees just a boolean and cannot read or acknowledge any inquiry",async t=>{
    const {timingSafeEqual}=await import("node:crypto");
    const subtle=crypto.subtle;
    if (!subtle.timingSafeEqual) {
        Object.defineProperty(subtle,"timingSafeEqual",{value:timingSafeEqual,configurable:true});
        t.after(()=>{delete subtle.timingSafeEqual;});
    }
    const storage=mockStorage(),now=Date.now();
    const env={INBOX_TOKEN:"inbox",READY_TOKEN:"check",BUDGET:{
        idFromName:x=>x,get:()=>({fetch:async url=>handle(storage,new URL(url).pathname.slice(1),{},now)})}};
    const call=(path="ready",key="check")=>accept(new Request("https://example.org/inbox/"+path,{
        method:"POST",headers:{authorization:"Bearer "+key}}),env);
    for(const path of ["pull","ack","check"]) assert.equal((await call(path)).status,403);
    assert.equal((await call("ready","wrong")).status,403);
    assert.deepEqual(await (await call()).json(),{ready:false});
    const a=handle(storage,"accept",{...contact,hash:"h",mail:true},now);
    assert.deepEqual(await (await call()).json(),{ready:false});
    handle(storage,"receipt",{ticket:a.headers.get("X-Receipt-Ticket")},now);
    const res=await call();
    assert.equal(res.headers.get("cache-control"),"no-store");
    assert.deepEqual(await res.json(),{ready:true});
    handle(storage,"ack",contact,now);
    assert.deepEqual(await (await call()).json(),{ready:false});
});
