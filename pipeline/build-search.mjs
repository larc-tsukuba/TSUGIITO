import {readFile, writeFile} from "node:fs/promises";
import {searchCatalog} from "../docs/catalog.js";

import {extendDiseases,extendClasses,indexDiseases,indexClasses} from "../docs/disease.js";

const data = new URL("../docs/data/", import.meta.url);
const load = async file => JSON.parse(await readFile(new URL(file,data),"utf8"));
const catalog = await searchCatalog(load, await load("manifest.json"));
// Include the category links without loading disease associations on the home page.
const [base,extra,tree] = await Promise.all(["disease.json","disease_extension.json","disease_classes.json"].map(load));
const human = indexDiseases(extendDiseases(base,extra));
if (tree.version !== human.version) throw Error("Incompatible disease data");
const {groups,categories} = indexClasses(extendClasses(tree,extra),human);
catalog.diseaseCategories = categories.map(id=>[id,groups.get(id).name]);
const path = new URL("search-index.json",data);
const output = JSON.stringify(catalog) + "\n";
if (process.argv.includes("--check")) {
    if ((await readFile(path,"utf8")).replace(/\r\n/g,"\n") !== output) throw Error("Run node pipeline/build-search.mjs");
} else await writeFile(path,output);
console.log(catalog.version,catalog.genes.length,"genes",catalog.phenotypes.length,"phenotype choices");
await import('./result-index.mjs');
