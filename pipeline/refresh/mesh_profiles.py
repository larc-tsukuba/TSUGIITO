"""Write the yearly inputs of the MeSH profiles: config/mp_mesh_papers.tsv.gz and config/mesh_idf.tsv.gz.

mp_mesh_papers.tsv.gz: (MP term, PMID) of every phenotype MGI reports for a mutant of one gene (MGI_PhenoGenoMP.rpt; no
consortium allele, no cre or flp driver, no transgene, without "no abnormal phenotype detected"). topic_papers.py builds
the profile of a term from the papers of the term and of every term below it in the MP ontology of the build.
mesh_idf.tsv.gz: for each descriptor UI, the papers of the PubMed cache that carry it or a descriptor below it in the tree
(check tags left out) and idf = log(N / papers), N being the papers of the cache with MeSH terms.

Run once a year, with the MeSH tree of the year (refresh/mesh_tables.py), so that the monthly update keeps the weights
fixed. The MeSH terms of the MGI papers missing from --cache are asked for at NCBI first (see topic_papers.py).
No randomness.

python pipeline/refresh/mesh_profiles.py --data-root DATA --cache CACHE/pubmed [--offline]
"""
import argparse
import datetime
import math
from pathlib import Path

import numpy as np

from common import write_table
from inputs import input_version
from topic_papers import CONFIG, Everything, mesh_of, mesh_tree, nodes, read_cache, single_gene_reports


def document_frequency(mesh, tree, chunk=100_000):
    """(papers with MeSH terms, papers with each node)."""
    vocabulary, _, expand, _ = tree
    counts, total, batch = np.zeros(len(vocabulary), np.int64), 0, []
    for _, headings in mesh.values():
        found = nodes(headings, expand)
        if len(found):
            batch.append(found)
            total += 1
        if len(batch) == chunk:
            counts += np.bincount(np.concatenate(batch), minlength=len(vocabulary))
            batch = []
    if batch:
        counts += np.bincount(np.concatenate(batch), minlength=len(vocabulary))
    return total, counts


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data-root", required=True)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--offline", action="store_true", help="Use the cache alone")
    args = parser.parse_args()
    today = datetime.date.today()
    reports = single_gene_reports(args.data_root)
    write_table(CONFIG / "mp_mesh_papers.tsv.gz",
                f"# MGI_PhenoGenoMP.rpt {input_version('mgi_phenogenomp')}, written by pipeline/refresh/mesh_profiles.py "
                f"on {today}.\n# Phenotypes MGI reports for a mutant of one gene and the papers that report them.",
                ["mp_term_id", "pmid"], reports)
    mesh_of(args.cache, {pmid for _, pmid in reports}, args.offline)
    mesh, _ = read_cache(args.cache, Everything())
    tree = mesh_tree()
    total, counts = document_frequency(mesh, tree)
    rows = [[ui, int(count), f"{math.log(total / count):.6f}"] for ui, count in zip(tree[0], counts) if count]
    write_table(CONFIG / "mesh_idf.tsv.gz",
                f"# {total:,} papers of the PubMed cache with MeSH terms, written by pipeline/refresh/mesh_profiles.py on "
                f"{today}.\n# papers: those with the descriptor or one below it (check tags left out); idf = log(N / papers).",
                ["ui", "papers", "idf"], rows)
    print(f"{len(reports):,} (term, paper) pairs; {total:,} papers with MeSH terms; {len(rows):,} descriptors")


if __name__ == "__main__":
    main()
