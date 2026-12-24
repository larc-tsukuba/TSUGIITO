// Columns use -1 only for an absent property. Dictionary entries are
// immutable display values. No dictionary index is used for ranking.
export function decodeSet({columns,sets}) {
    const output = {};
    let offset = 0;
    for (const [name,size] of sets) {
        const cards = output[name] = Array.from({length:size},()=>({}));
        for (const [field,dict,values] of columns) {
            if (Array.isArray(field)) {
                const [id,label] = field;
                for (let i=0; i<size; i++) {
                    const code = values[offset+i];
                    const pair = dict === null ? code : dict[code];
                    cards[i][id] = pair[0];
                    cards[i][label] = pair[1];
                }
            } else if (dict === null) {
                for (let i=0; i<size; i++) cards[i][field] = values[offset+i];
            } else {
                for (let i=0; i<size; i++) {
                    const pos = values[offset+i];
                    if (pos !== -1) cards[i][field] = dict[pos];
                }
            }
        }
        offset += size;
    }
    return output;
}
