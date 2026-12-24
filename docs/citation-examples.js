import {siteManifest} from "./site.js?v=8";

// Each row is a research decision. The second column names the use of TSUGIITO.
const examples = [
    ["What should I study?", "Understudied phenotypes", [
        "TSUGIITO was used to identify potential functions of Gene X that remain poorly characterized.",
        "Phenotypes underrepresented in the literature on Gene X were selected using TSUGIITO.",
        "Phenotypes were prioritized for further investigation using the MeSH similarity ranking in TSUGIITO.",
        "TSUGIITO was used to identify phenotypes detected by the IMPC for which MGI had no matching PMID-linked annotation under the specified genotype criteria.",
        "TSUGIITO was used to identify additional phenotypes for investigation in existing knockout mouse lines."
    ]],
    ["Which gene should I study?", "Candidate genes", [
        "Candidate genes for genetic interaction studies with Gene X were selected using TSUGIITO.",
        "Candidate modifiers of the phenotype associated with Gene X deficiency were identified using TSUGIITO.",
        "TSUGIITO was used to identify genes whose disruption was associated with the same phenotype as Gene X deficiency.",
        "Gene pairs were selected using TSUGIITO on the basis of shared phenotypes and evidence of molecular associations.",
        "TSUGIITO was used to identify candidate genes whose mutants shared mouse phenotypes with mutants of known disease-associated genes.",
        "Candidate genes potentially involved in the development of disease-associated phenotypes were identified using TSUGIITO."
    ]],
    ["Which mice should I use?", "Mutant mouse lines", [
        "Candidate mouse models of [disease] were selected using TSUGIITO.",
        "Mutant mouse lines exhibiting elevated circulating cholesterol levels were identified using TSUGIITO.",
        "Mouse lines carrying the alleles used in previous studies were identified using TSUGIITO to facilitate replication of the reported phenotypes.",
        "Knockout mouse lines for the functional characterization of disease-associated genes were selected using TSUGIITO."
    ]],
    ["Which Cre driver should I use?", "Cre driver lines", [
        "Cre driver lines for the generation of tissue-specific knockout mice were selected using TSUGIITO.",
        "Cre driver lines previously used in studies of abnormal retinal morphology were identified using TSUGIITO."
    ]],
    ["Which mice should I cross?", "Double-knockout candidates", [
        "Gene pairs for the generation of double-knockout mice were selected using TSUGIITO.",
        "Mutant mouse lines for genetic crosses with Gene X-deficient mice were selected using TSUGIITO."
    ]],
    ["Which organs should I examine?", "Organs for phenotyping", [
        "Organs for phenotypic analysis of knockout mice were selected on the basis of phenotype data obtained from TSUGIITO."
    ]],
    ["What should I measure?", "Assays and outcome measures", [
        "Phenotypic assays were selected using TSUGIITO.",
        "Histological parameters for retinal assessment were selected on the basis of previous studies identified through TSUGIITO.",
        "Assays for follow-up characterization of phenotypes detected by the IMPC were selected using TSUGIITO."
    ]],
    ["Which mutants should I compare?", "Comparison mutants", [
        "Mutant mouse lines for comparative phenotypic analysis were selected using TSUGIITO."
    ]],
    ["Which disease should I study?", "Human disease associations", [
        "TSUGIITO was used to identify human diseases associated with the human ortholog of the mouse gene of interest.",
        "TSUGIITO was used to identify mutant mouse lines potentially relevant to the study of [rare disease]."
    ]],
    ["Where can I obtain mice?", "Archived mouse lines", [
        "Archived mouse lines carrying mutations in the gene of interest were identified using TSUGIITO."
    ]],
    ["Which papers should I consult?", "Previous studies", [
        "TSUGIITO was used to identify studies reporting [phenotype] in other mouse mutants.",
        "Outcome measures were selected on the basis of previous studies of mouse mutants with the same phenotype, identified through TSUGIITO."
    ]],
    ["Which candidates should I prioritize?", "Follow-up of omics and genetic studies", [
        "Differentially expressed genes were prioritized for functional validation using mouse phenotype data obtained from TSUGIITO.",
        "Mouse phenotype data obtained from TSUGIITO were used to assess the functional relevance of candidate genes identified by genome-wide association studies.",
        "Gene–phenotype associations were retrieved from TSUGIITO.",
        "Evidence supporting molecular associations between genes was retrieved from TSUGIITO."
    ]]
];

function element(tag, text) {
    const el = document.createElement(tag);
    el.textContent = text;
    return el;
}

function sample(template, version) {
    const row = document.createElement("div");
    const text = element("p", template.replace("TSUGIITO", `TSUGIITO (version ${version})`));
    const button = element("button", "Copy");
    button.type = "button";
    button.setAttribute("aria-live", "polite");
    bindCopy(button, text);
    row.append(text, button);
    return row;
}

function bindCopy(button, text) {
    button.onclick = async () => {
        try {
            await navigator.clipboard.writeText(text.textContent);
            button.textContent = "Copied";
        } catch {
            window.getSelection().selectAllChildren(text);
            button.textContent = "Text selected";
        }
        setTimeout(() => button.textContent = "Copy", 2000);
    };
}

const reference = document.querySelector(".archive-reference");
bindCopy(reference.querySelector("button"), reference.querySelector("p"));

const list = document.querySelector(".citation-examples");
siteManifest.then(manifest => {
    const version = manifest?.release || manifest?.built || "[version used]";
    for (const [question, purpose, sentences] of examples) {
        const details = document.createElement("details");
        const summary = document.createElement("summary");
        summary.append(element("strong", question), element("span", purpose));
        details.append(summary, ...sentences.map(s => sample(s, version)));
        list.append(details);
    }
});

// Only the public site reads the public release metadata. A new release can
// be live before Zenodo assigns its DOI. Keep the all-versions reference then.
async function showRelease(manifest) {
    if (location.hostname !== "larc-tsukuba.github.io" || !manifest?.release) return;
    const path = "https://raw.githubusercontent.com/larc-tsukuba/TSUGIITO/main/CITATION.cff";
    try {
        const response = await fetch(path, {cache:"no-cache", credentials:"omit", referrerPolicy:"no-referrer"});
        if (!response.ok) return;
        const cff = await response.text();
        const version = /^version: "([0-9.-]+)"\r?$/m.exec(cff)?.[1];
        const year = /^date-released: (\d{4})-\d{2}-\d{2}\r?$/m.exec(cff)?.[1];
        const doi = /^doi: (10\.5281\/zenodo\.\d+)\r?$/m.exec(cff)?.[1];
        if (version !== manifest.release || !year || !doi || doi === "10.5281/zenodo.24732717") return;
        const text = reference.querySelector("p");
        const link = text.querySelector("a");
        link.href = "https://doi.org/" + doi;
        link.textContent = link.href;
        text.replaceChildren(`Kuno, A. (${year}). `, text.querySelector("cite"),
            ` (Version ${version}). Zenodo. `, link);
        reference.querySelector("strong").textContent = "Suggested reference";
    } catch {
        // Network failure leaves the labelled, all-versions DOI available offline.
    }
}
siteManifest.then(showRelease);
