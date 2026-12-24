"""First interaction to enable untested cards from the loaded Maf table."""
from bench import *
async def run(roots,name):
    proc,host=server(roots)
    gold=json.loads((OUT/'expected.json').read_text())
    async def task(b,dev,i):
        for v in ([0,1] if i%2==0 else [1,0]):
            ctx,p=await setup(b,dev)
            try:
                await p.goto(host+str(v)+'/results.html#gene=Maf')
                await p.evaluate('()=>window.measured')
                t,sig=await p.evaluate("""async()=>{
                    const t=performance.now();
                    document.querySelector("#show-untested").click();
                    while(!location.hash.includes("untested=1")){
                        if(performance.now()-t>10000)throw Error("timeout");
                        await new Promise(requestAnimationFrame);
                    }
                    await new Promise(requestAnimationFrame);
                    await new Promise(requestAnimationFrame);
                    return [performance.now()-t,stats().sig];
                }""")
                assert sha(json.dumps(sig).encode())==gold[dev+'-any']
                out.write(json.dumps([dev,i,v,t])+'\n')
            finally:await ctx.close()
    try:
        async with async_playwright() as pw:
            b=await pw.chromium.launch(channel='chrome')
            with (OUT/(name+'-switch.jsonl')).open('x') as out:
                for dev in devices:
                    for i in range(0,20,4):
                        await asyncio.gather(*(task(b,dev,j) for j in range(i,i+4)))
            await b.close()
    finally:
        proc.stdin.close()
        proc.wait()
asyncio.run(run(sys.argv[2:],sys.argv[1]))
