import {DurableObject} from "cloudflare:workers";
import {accept} from "./intake.mjs";
import {handle,init} from "./queue.mjs";

// Reuse the existing singleton and its quota counter across deployments.
export class Budget extends DurableObject {
    constructor(ctx,env) {
        super(ctx,env);
        init(ctx.storage.sql);
    }
    async fetch(request) {
        const data=await request.json();
        const path=new URL(request.url).pathname.slice(1);
        const storage=this.ctx.storage;
        return storage.transactionSync(()=>handle(storage,path,data,Date.now()));
    }
}
export default {fetch:accept};
