"""Materialize small synthetic snapshots with the same schemas as pipeline inputs."""

import csv
import gzip
import json
import zlib
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import pandas as pd

TERMS = ("MP:0000002", "MP:0000003", "MP:0000004")
GENES = ("GapA", "KnownA", "GapB", "KnownB", "GapC", "KnownC")
NAMES = ("increased test trait", "abnormal test trait", "decreased test trait")


def archive(path):
    """Write the three COPY blocks used by the PostgreSQL snapshot reader."""
    blocks = {
        "acc_logicaldb": b"1\tPubMed\n",
        "acc_accession": b"\n".join(
            f"0\t{i}\t0\t0\t1\t{i}".encode() for i in range(101, 104)
        )
        + b"\n",
        "bib_refs": b"\n".join(
            str(i).encode() + b"\t0" * 8 + b"\t2000" for i in range(101, 104)
        )
        + b"\n",
    }
    result = bytearray(b"PGDMP\x01\x10\x00")
    for name, block in blocks.items():
        result.extend(f"COPY mgd.{name} ".encode())
        result.extend(b"\x01\x01\x00\x00\x00\x02")
        result.extend((len(result) + 8).to_bytes(8, "little"))
        result.extend(b"\x01\x00" + bytes(4))
        payload = zlib.compress(block)
        result.extend(b"\x00" + len(payload).to_bytes(4, "little") + payload + bytes(5))
    path.write_bytes(result)


def materialize(root):
    data, frozen = root / "data", root / "frozen"

    def write(base, path, content=""):
        target = base / path
        target.parent.mkdir(parents=True, exist_ok=True)
        opener = gzip.open if target.suffix == ".gz" else open
        with opener(target, "wt", encoding="utf-8") as stream:
            stream.write(content)
        return target

    def tsv(rows):
        return "".join("\t".join(map(str, row)) + "\n" for row in rows)

    markers = [f"MGI:{i}" for i in range(1, 7)]
    write(
        data,
        "mapping/mgi/raw/MGI_EntrezGene.rpt.txt",
        tsv(
            (m, g, "O", "", "", "", "", "", i)
            for i, (m, g) in enumerate(zip(markers, GENES), 1)
        ),
    )
    for path in (
        "mapping/mgi/raw/MRK_List2.rpt.gz",
        "mapping/mgi/raw/MRK_ENSEMBL.rpt.txt",
        "mapping/mgi/raw/MRK_SwissProt_TrEMBL.rpt.txt",
        "gene-function/ensembl-paralog/raw/Compara.116.protein_default.homologies.tsv.gz",
        "gene-function/go/raw/mgi.gaf.gz",
        "ontology/go/raw/go-basic.obo",
        "gene-function/reactome/raw/ReactomePathwaysRelation.txt",
        "gene-function/reactome/raw/ReactomePathways.txt",
        "gene-function/reactome/raw/NCBI2Reactome_All_Levels.txt",
        "interaction/ppi/biogrid/raw/BIOGRID-ORGANISM-Mus_musculus-5.0.261.tab3.txt",
        "disease/gencc/raw/gencc-submissions.csv",
        "disease/hpo/raw/genes_to_disease.txt",
        "disease/hpo/raw/phenotype.hpoa",
    ):
        write(data, path)
    write(data, "disease/orphanet/raw/en_product6.xml", "<root/>")
    hom = [
        (i, "mouse", "10090", g, i, m, "", "")
        for i, (m, g) in enumerate(zip(markers, GENES), 1)
    ]
    hom += [
        (i, "human", "9606", g.upper(), 1000 + i, "", f"HGNC:{i}", "")
        for i, g in enumerate(GENES, 1)
    ]
    write(data, "mapping/mgi/raw/HOM_MouseHumanSequence.rpt", tsv(hom))
    signor = [""] * 29
    for ix, value in {
        0: "GAPA",
        1: "protein",
        4: "KNOWNA",
        5: "protein",
        8: "up-regulates",
        12: "9606",
        21: "101",
        22: "t",
    }.items():
        signor[ix] = value
    write(data, "interaction/signaling/signor/raw/signor_human.tsv", tsv([signor]))
    write(data, "interaction/signaling/signor/raw/signor_mouse.tsv")
    write(
        data,
        "interaction/ligand-receptor/connectomedb/raw/ConnectomeDB2025_mouse.csv",
        "Ligand MGI ID,Receptor MGI ID,Ligand Symbols,Receptor Symbols,AI summary\n",
    )
    write(
        data,
        "gene-function/interpro/raw/MGI_InterProDomains.rpt.txt",
        tsv(("IPR100", "Test domain", m, g) for m, g in zip(markers[2:4], GENES[2:4])),
    )
    write(
        data,
        "gene-function/corum/raw/corum_allComplexes.txt",
        "organism\tsubunits_gene_name\n",
    )
    write(data, "interaction/ppi/humannet/raw/HumanNet-FN.tsv.gz", "1005\t1006\t2.5\n")
    write(data, "interaction/ppi/humannet/raw/HS-CC.tsv.gz", "1005\t1006\t1.5\n")
    intact = data / "interaction/ppi/intact/raw/mouse.zip"
    intact.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(intact, "w") as zipped:
        zipped.writestr("mouse.txt", "")
    coexpress = write(
        data,
        "expression/coexpressdb/raw/CoExpressDB-Mmu-u.v22-05.G17008-S239840.combat_pca.subagging.z.d.zip",
    )
    with ZipFile(coexpress, "w") as zipped:
        zipped.writestr("5", "6 2.0\n")
    mgi = data / "phenotype/mgi/raw"
    for name in (
        "ALL_IMPC_EM",
        "KOMP_Allele",
        "EUCOMM_Allele",
        "NorCOMM_Allele",
        "MGI_PhenoGenoMP",
    ):
        write(mgi, f"{name}.rpt")
    write(
        mgi,
        "MGI_PhenotypicAllele.rpt",
        tsv(
            (f"MGI:{100 + i}", f"{g}<null>", "", "Targeted", "Null/knockout", "", m)
            for i, (m, g) in enumerate(zip(markers, GENES), 1)
            if i in {2, 3, 4, 6}
        ),
    )
    write(
        mgi,
        "MGI_GenePheno.rpt",
        tsv(
            (
                f"{g}<null>/{g}<null>",
                f"{g}<null>",
                f"MGI:{100 + i}",
                "",
                term,
                pmid,
                m,
                f"MGI:{200 + i}",
            )
            for i, g, m, term, pmid in (
                (2, GENES[1], markers[1], TERMS[0], 101),
                (3, GENES[2], markers[2], TERMS[0], 101),
                (4, GENES[3], markers[3], TERMS[1], 102),
                (4, GENES[3], markers[3], TERMS[0], 102),
                (4, GENES[3], markers[3], TERMS[2], 102),
                (6, GENES[5], markers[5], TERMS[2], 103),
            )
        ),
    )
    archive(mgi / "mgd.postgres.dump")
    path = write(
        data, "phenotype/impc/raw/release-25.0/genotype-phenotype-assertions-ALL.csv.gz"
    )
    with gzip.open(path, "wt", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(
            (
                "marker_accession_id",
                "mp_term_id",
                "marker_symbol",
                "resource_name",
                "zygosity",
                "procedure_stable_id",
                "pipeline_name",
                "procedure_name",
            )
        )
        writer.writerows(
            (m, TERMS[i // 2], g, "IMPC", "homozygote", "IMPC_ABC_001", "Adult", "Test")
            for i, (m, g) in enumerate(zip(markers, GENES))
        )
        writer.writerows(
            (markers[i], term, GENES[i], "IMPC", "homozygote", "IMPC_ABC_001", "Adult", "Test")
            for i, term in ((1, TERMS[2]), (0, TERMS[1]), (3, TERMS[0]))
        )
    ontology = write(
        root,
        "mp.obo",
        "format-version: 1.2\n\n[Term]\nid: MP:0000001\nname: mammalian phenotype\n"
        + "".join(
            f"\n[Term]\nid: {term}\nname: {name}\nis_a: MP:0000001\n"
            for term, name in zip(TERMS, NAMES)
        ),
    )
    write(frozen, "double_mutant_references.tsv", "gene_a\tgene_b\tpmid\n")
    write(frozen, "fn_negative_cdf.tsv", "score\tpercentile\n0\t98\n2\t99\n")
    pd.DataFrame({"increased_id": [TERMS[0]], "decreased_id": [TERMS[2]]}).to_parquet(
        frozen / "opposite_terms.parquet"
    )
    write(
        frozen,
        "card_ids.tsv",
        "mp_term_id\tunknown_gene\tunknown_mgi\tknown_gene\tknown_mgi\tcard_id\n"
        + tsv(
            [
                (TERMS[0], GENES[0], markers[0], GENES[1], markers[1], "A000010"),
                (TERMS[1], GENES[2], markers[2], GENES[3], markers[3], "A000005"),
                (TERMS[2], "Retired", "MGI:7", GENES[5], markers[5], "A000050"),
            ]
        ),
    )
    write(
        frozen,
        "card_identities.tsv",
        "card_id\tmp_term_id\tunknown_gene\tknown_gene\tunknown_mgi\tknown_mgi\n"
        + tsv(
            (
                f"A{i + 1:06}",
                term,
                *GENES[2 * i : 2 * i + 2],
                *markers[2 * i : 2 * i + 2],
            )
            for i, term in enumerate(TERMS[:2])
        ),
    )
    write(
        frozen,
        "relations_v02_1.jsonl",
        "".join(
            json.dumps(
                {
                    "card_id": f"A{i + 1:06}",
                    "grade": "none",
                    "shared_sentence": "Frozen fixture statement.",
                }
            )
            + "\n"
            for i in range(2)
        ),
    )
    write(
        frozen,
        "uniprot_accessions.tsv",
        "gene\tmgi\taccession\tsource_species\nGapA\tMGI:1\tP00001\tmouse\n",
    )
    audit = write(
        root,
        "audit.json",
        json.dumps(
            [
                {
                    "cards": ["A000010", "A000050"],
                    "verdict": "keep",
                    "directed_reading": True,
                    "note": "",
                    "pmids": ["101"],
                    "label": "",
                    "mechanism": "",
                }
            ]
        ),
    )
    bulk = data / "expression/tabula-muris/processed"
    write(bulk, "tms_pseudobulk_genes.txt", "\n".join(GENES) + "\n")
    write(
        bulk,
        "tms_pseudobulk_meta.tsv",
        "tissue\tcell_type\tage\tmouse\nTest\tA\t3m\tM1\nTest\tB\t3m\tM1\nTest\tC\t3m\tM1\n",
    )
    np.save(
        bulk / "tms_pseudobulk_counts.npy",
        np.array([[0, 0, 0, 0, 0, 1], [1] * 6, [2] * 6]),
    )
    return data, frozen, ontology, audit


if __name__ == "__main__":
    import sys

    materialize(Path(sys.argv[1]))
