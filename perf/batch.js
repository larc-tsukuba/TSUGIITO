// Injected only into an isolated Chrome test page, in the application's module scope.
window.batch = () => {
    const out=[];
    const save=(k,v)=>out.push(JSON.stringify([k,v]));
    const ids=cs=>cs.map(c=>c.card_id);
    // Preserve the original input order for the historical index comparison. Test display order separately.
    const visible=phenotypeGroups(CARDS.filter(isShown)).flatMap(group=>group.cards), search=indexSearch(visible);
    const extra = typeof deferredAny === 'undefined' || anyReady ? null : deferredAny;
    const allSymbols = new Set([...findings.genes.map(row=>row[0]), ...cardsByRole.keys(),...(extra?.symbols||[])].filter(Boolean).map(symbolKey));
    const byGene=new Map();
    for(const row of findings.rows){
        if(rowUndecided(row))continue;
        const key=symbolKey(findings.genes[row[0]][0]||"");
        if(!byGene.has(key))byGene.set(key,[]);
        byGene.get(key).push(row);
    }
    for(const name of allSymbols){
        const rows=byGene.get(name)||[];
        const {unknown=[],known=[]}=cardsByRole.get(name)||{};
        const mgi=rows.length?findings.genes[rows[0][0]][1]:known[0]?.known_mgi;
        const own=rows.map(([,t,state,keys,reports,z])=>{
            const [mpId,label,organs]=findings.terms[t],kind=z.startsWith("Homozygote")?"Homozygote":z;
            const cards=[...keys.map(id=>cardsById.get(id)).filter(Boolean),...(wideCards.get(mgi+"|"+mpId+"|"+kind)||[])].filter(isShown);
            return {mpId,name:label,organs,cards,kind,state,reports};
        });
        const ordered=cards=>phenotypeGroups(cards.filter(isShown)).flatMap(group=>group.cards);
        const m=ordered(known);
        const papers=m.map(card=>({card,l:topicPaperTotal(card,'unknown'),r:knownTopicPapers(card)}));
        const missing=x=>Number(x.l==null||x.r==null);
        papers.sort((a,b)=>missing(a)-missing(b)||(missing(a)?0:a.l-b.l||b.r-a.r));
        save("gene="+name,[unknown.filter(isShown).length,known.filter(isShown).length,
           ids(ordered(unknown)),ids(m),ids(papers.map(x=>x.card)),
           geneTableOrder(own.filter(e=>!e.cards.length)).map(e=>[mgi,e.mpId,e.kind,e.state,e.reports])]);
    }
    for(const lvl of ["top","mid","term"]){
        const opts=phenotypeOptions(index,LEVELDATA,lvl);
        save("options:"+lvl,opts);
        const keys=lvl==="term"?new Set([...Object.keys(index),...CARDS.map(c=>c.mp_term_id),...Object.keys(extra?.terms||{})]):levelIds(lvl);
        for(const id of keys){
            const terms=termsUnder(index,LEVELDATA,lvl,id);
            save("phenotype="+id+"&level="+lvl,phenotypeGroups(terms.flatMap(k=>byTerm[k])).map(g=>[g.key,ids(g.cards)]));
        }
    }
    for(const [key,entry] of [...human.entries,...classes.groups]){
        const item=isGroup(key)?groupMatches(entry,human.entries):entry;
        const rows=search([{kind:"disease",choices:[{keys:item.matches.keys()}]}]);
        save(diseaseHref(key).slice(1),rows.map(r=>r.card.card_id+"/"+r.side));
    }
    let seed=20261220;
    const pick=a=>a[(seed=(Math.imul(1664525,seed)+1013904223)>>>0)%a.length];
    const gs=[...allSymbols],ms=Object.keys(index),ds=[...human.entries.keys()];
    for(let i=0;i<120;i++){
        const a=pick(gs),b=pick(gs),mp=pick(ms),d=pick(ds),op=i%2?"AND":"OR";
        const fields=[{kind:"gene",choices:[{keys:[a]},{keys:[b]}]},{kind:"phenotype",choices:[{keys:[mp]}]}];
        if(i%3===0)fields.push({kind:"disease",choices:[{keys:human.entries.get(d).matches.keys()}]});
        save("gene="+a+"&gene="+b+"&phenotype="+mp+"&op="+op+(i%3===0?"&disease="+d:""),search(fields,op).map(r=>r.card.card_id));
    }
    save("untested",untestedLabel.textContent);
    save("unpaired",unpaired ?? unmatchedFindings(findings,CARDS.filter(c=>!isUndecided(c))));
    save("levels",LEVELDATA);
    save("fields",CARDS);
    window.lines=out;
    return out.length;
};
