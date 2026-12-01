"""Compute Tabula Muris Senis cell-type profiles from pseudobulk counts."""

import numpy as np
import pandas as pd


def cell_profiles(data_root, target):
    root = data_root / "expression/tabula-muris/processed"
    counts = np.load(root / "tms_pseudobulk_counts.npy", mmap_mode="r")
    genes = pd.Index(
        (root / "tms_pseudobulk_genes.txt").read_text().splitlines(), name="gene"
    )
    meta = pd.read_csv(root / "tms_pseudobulk_meta.tsv", sep="\t")
    if counts.shape != (len(meta), len(genes)) or not genes.is_unique:
        raise ValueError("Pseudobulk counts and metadata disagree")

    totals = counts.sum(axis=1, dtype=np.float64)
    profiles = {}
    for (tissue, cell), block in meta.groupby(["tissue", "cell_type"]):
        young = block.age.eq("3m")
        chosen = block[young] if young.any() else block
        values = []
        for _, mouse in chosen.groupby("mouse"):
            indices = mouse.index.to_numpy()
            total = totals[indices].sum()
            if total > 0:
                values.append(
                    counts[indices].sum(axis=0, dtype=np.float64) / total * 1e6
                )
        profiles[f"{tissue} | {cell}"] = np.median(values, axis=0).astype(np.float32)
    frame = pd.DataFrame(profiles, index=genes)
    maximum = frame.max(axis=1).replace(0, np.nan)
    frame.insert(
        0,
        "tau",
        (
            (1 - frame.div(maximum, axis=0)).sum(axis=1, min_count=1)
            / (len(profiles) - 1)
        ).astype(np.float32),
    )
    frame.reset_index().to_parquet(target, index=False)
