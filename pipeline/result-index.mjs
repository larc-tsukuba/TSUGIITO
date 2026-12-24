// Run after building the standard data. Do not change the release manifest.
import {readFileSync,writeFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {clinicalLinks,indexDiseases,extendDiseases} from '../docs/disease.js';
const dir=new URL('../docs/data/',import.meta.url);
const read=file=>JSON.parse(readFileSync(new URL(file+'.json',dir)));
const manifest=read('manifest');
const any=read('cards_any_index');
const clinical=indexDiseases(extendDiseases(read('disease'),read('disease_extension')));
const labels=[],byItem=new Map(),brief={},sources={};
for(const [mouse,items] of clinical.byMouse){
    brief[mouse]=items.map(item=>{
        const rows=item.matches.get(mouse);
        const flag=rows.some(r=>r.source==='GWAS')?2:rows.some(r=>r.source)?1:0;
        if(!byItem.has(item)){
            byItem.set(item,labels.length);
            labels.push([item.id,item.name,item.url]);
        }
        const code=3*byItem.get(item)+flag;
        if(flag) (sources[mouse]??={})[code]=clinicalLinks(rows);
        return code;
    });
}
const mapped=Object.keys(clinical.genes).filter(k=>clinical.genes[k]?.length);
const modelCounts={},roleCounts={},terms={},pairs=new Set(),partners=new Set();
const roles={},symbols=new Set();
const inc=(k)=>modelCounts[k]=(modelCounts[k]||0)+1;
for(const c of any){
    for(const name of [c.unknown_gene,c.known_gene])symbols.add(name.toLowerCase());
    function add(name,role){
        const row=roles[name.toLowerCase()]??={};
        (row[role]??=[]).push(c.mp_term_id);
        if(role==='known'){row.name=c.known_gene;row.id=c.known_mgi;}
    }
    add(c.unknown_gene,'unknown');
    add(c.known_gene,'known');
    partners.add(c.known_gene);
    terms[c.mp_term_id]??=c.mp_term_name;
    if(c.impc_recheck==='undecided')continue;
    pairs.add(c.unknown_mgi+'|'+c.mp_term_id);
    for(const name of [c.unknown_gene,c.known_gene]){
        const key=name.toLowerCase();
        roleCounts[key]=(roleCounts[key]||0)+1;
    }
    inc('');
    inc(c.variant_types?'expanded':'original');
    for(const model of new Set(c.variant_types??c.report_types??['Homozygote']))inc(model);
}
function emit(file,text){
    if(process.argv.includes('--check')){
        if(readFileSync(file,'utf8').replace(/\r\n/g,'\n')!==text.replace(/\r\n/g,'\n'))throw Error("Rebuild "+file);
    }else writeFileSync(file,text);
}
function put(name,data){
    const key=createHash('sha256').update(JSON.stringify(data)).digest('hex').slice(0,20);
    const text=JSON.stringify({version:manifest.version,digest:manifest.digest,key,data})+'\n';
    emit(new URL(name+'.json',dir),text);
    return key;
}
import {decodeSet} from '../docs/card-columns.js';
import {gzipSync} from "node:zlib";
import {deepStrictEqual} from "node:assert";
function pack(group,sets){
    const entries=sets.map(set=>[set.name.slice(5),read(set.index.slice(0,-5))]);
    const rows=entries.flatMap(([,cards])=>cards);
    const columns=[];
    const fields=new Set(rows.flatMap(row=>Object.keys(row)));
    const bytes=value=>Buffer.byteLength(JSON.stringify(value));
    const zipped=value=>gzipSync(JSON.stringify(value)).length;
    // Encode each observed combination. An ID with two labels retains both.
    for (const pair of [["mp_term_id","mp_term_name"],["unknown_mgi","unknown_gene"],["known_mgi","known_gene"]]){
        if(!rows.every(row=>pair.every(k=>Object.hasOwn(row,k))))continue;
        for(const name of pair)fields.delete(name);
        fields.add(pair);
    }
    for(const field of fields){
        const codes=new Map(),values=[];
        const raw=rows.map(row=>Array.isArray(field)?field.map(k=>row[k]):row[field]);
        const index=raw.map(value=>{
            if(value===undefined)return -1;
            const key=JSON.stringify(value);
            if(!codes.has(key)){codes.set(key,codes.size);values.push(value);}
            return codes.get(key);
        });
        const coded=[field,values,index],literal=[field,null,raw];
        const use=index.includes(-1)||bytes(coded)<bytes(literal)&&zipped(coded)<zipped(literal);
        const column=use?coded:literal;
        columns.push(column);
        console.log(group,[field].flat().join("+"),raw.length,values.length,bytes(literal),bytes(column),zipped(literal),zipped(column));
    }
    const data={sets:entries.map(([name,cards])=>[name,cards.length]),columns};
    const restored=decodeSet(JSON.parse(JSON.stringify(data)));
    for(const [name,cards] of entries)deepStrictEqual(restored[name],cards);
    console.log(group,"sum",rows.length,bytes(rows),bytes(data),zipped(rows),zipped(data));
    return data;
}
const packedMain=pack('main',manifest.sets.filter(set=>set.name!=='cards_any'));
const packedAny=pack('any',manifest.sets.filter(set=>set.name==='cards_any'));

// Keep the small, version-bound lookup files with the main columns.
// This avoids another round-trip for each level after the manifest check.
const lookups=[manifest.text,'mp_order.json','other_reports.json','source_ids.json',
    ...manifest.sets.map(set=>'hypothesis_levels'+set.name.slice(5)+'.json')];
packedMain.lookup=Object.fromEntries(lookups.map(file=>[file,read(file.slice(0,-5))]));
const stamps={
    'packed-main':put('packed-main',packedMain),
    'packed-any':put('packed-any',packedAny),
    'quick-any':put('quick-any',{roles,symbols:[...symbols],modelCounts,roleCounts,terms,pairs:[...pairs],partners:[...partners],prefixes:[...new Set(any.map(c=>c.card_id[0]))]}),
    'quick-disease':put('quick-disease',{mapped,brief,labels,sources})
};
const html=new URL('../docs/results.html',import.meta.url);
const src=readFileSync(html,'utf8');
if(!src.includes('const quickVersions = ')) throw Error('Missing version marker');
const preloads=['packed-main','quick-any','research_topics','impc_conditions','findings','findings_het','findings_any'].map(name=>{
    const key=manifest.version+(stamps[name]?'-'+stamps[name]:'');
    return '<link rel="preload" href="data/'+name+'.json?v='+key+'" as="fetch" crossorigin>';
});
const page=src.replace(/<!-- result preloads -->[\s\S]*?<!-- end result preloads -->/,
    ['<!-- result preloads -->',...preloads,'<!-- end result preloads -->'].join('\n'));
const preload=page.replace(/data\/quick-disease.json\?v=[^"]+/, 'data/quick-disease.json?v='+manifest.version+'-'+stamps['quick-disease']);
emit(html,preload.replace(/const quickVersions = .*;/,'const quickVersions = '+JSON.stringify(stamps)+';'));
console.log(manifest.version,stamps,modelCounts);
