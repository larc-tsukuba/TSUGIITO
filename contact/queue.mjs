import {checkQuota} from "./intake.mjs";

export function init(sql) {
    sql.exec(`CREATE TABLE IF NOT EXISTS inbox (
        id TEXT PRIMARY KEY, received INTEGER NOT NULL, payload TEXT,
        delivered INTEGER
    )`);
    sql.exec(`CREATE TABLE IF NOT EXISTS receipts (
        id TEXT PRIMARY KEY, number TEXT UNIQUE NOT NULL, ticket TEXT UNIQUE, expires INTEGER NOT NULL
    )`);
}

// Acknowledgement clears message and email immediately. Retain opaque IDs for retry protection.
const available="delivered IS NULL AND (ticket IS NULL OR expires<=?)";
export function handle(storage, path, data, now) {
    const sql=storage.sql;
    const reply=status=>new Response(null,{status,headers:{"cache-control":"no-store"}});
    const accepted=number=>new Response(null,{status:204,headers:{"X-Inquiry-Number":number}});
    if (path==="receipt") {
        const [row]=[...sql.exec(`SELECT receipts.number,inbox.payload FROM receipts JOIN inbox USING(id)
            WHERE ticket=? AND expires>? AND inbox.payload IS NOT NULL`,data.ticket,now)];
        if (!row) return reply(404);
        sql.exec("UPDATE receipts SET ticket=NULL WHERE ticket=?",data.ticket);
        return Response.json({number:row.number,email:JSON.parse(row.payload).email},
            {headers:{"cache-control":"no-store"}});
    }
    if (path==="ready") {
        // The scheduler may check for work but cannot read messages or acknowledge them.
        const rows=sql.exec("SELECT 1 FROM inbox LEFT JOIN receipts USING(id) WHERE "+available+" LIMIT 1",now);
        return Response.json({ready:[...rows].length>0},{headers:{"cache-control":"no-store"}});
    }
    if (path==="pull") {
        sql.exec("DELETE FROM inbox WHERE delivered < ?", now-7*86400000);
        sql.exec("DELETE FROM receipts WHERE id NOT IN (SELECT id FROM inbox)");
        // An acknowledgement erases the address. Hold an item while its receipt ticket is
        // still redeemable (at most 60 seconds) so the confirmation can read it first.
        const rows=sql.exec(`SELECT id,received,payload,number FROM inbox LEFT JOIN receipts USING(id)
            WHERE ${available} ORDER BY received,id LIMIT 10`,now);
        return Response.json([...rows].map(({id,received,payload,number})=>{
            const item=JSON.parse(payload);
            if (number) item.message="Inquiry number: "+number+"\n\n"+item.message;
            return {id,received,...item};
        }),
            {headers:{"cache-control":"no-store"}});
    }
    const {id}=data;
    if (path==="ack") {
        sql.exec("UPDATE inbox SET delivered=?, payload=NULL WHERE id=? AND delivered IS NULL",now,id);
        return reply(204);
    }
    if (path!=="accept" && path!=="check") return reply(404);
    const [existing]=[...sql.exec("SELECT number FROM inbox LEFT JOIN receipts USING(id) WHERE id=?",id)];
    if (existing) return existing.number ? accepted(existing.number) : reply(204);
    if ([...sql.exec("SELECT COUNT(*) AS n FROM inbox WHERE delivered IS NULL")][0].n>=300) return reply(503);
    const probe=path==="check";
    if (!probe) {
        const state=storage.kv.get("budget") || {};
        if (!checkQuota(state,data.hash,now)) return reply(429);
        storage.kv.put("budget",state);
    }
    const {subject,message,email}=data;
    const payload=probe ? {probe:true,subject:"Delivery test",message:"Automated check of the private inbox.",email:""}
        : {subject,message,email};
    sql.exec("INSERT INTO inbox (id,received,payload) VALUES (?,?,?)",id,now,JSON.stringify(payload));
    if (probe) return reply(204);
    const number="Q-"+crypto.randomUUID().replaceAll("-","").slice(-16).toUpperCase();
    const ticket=data.mail && email ? (crypto.randomUUID()+crypto.randomUUID()).replaceAll("-","") : null;
    sql.exec("INSERT INTO receipts (id,number,ticket,expires) VALUES (?,?,?,?)",id,number,ticket,now+60000);
    const response=accepted(number);
    if (ticket) response.headers.set("X-Receipt-Ticket",ticket);
    return response;
}
