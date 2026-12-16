"""Refresh the four derived Tabula Muris Senis inputs as a single unit."""

import hashlib
import json
import re
import tempfile
from pathlib import Path

API = "https://api.figshare.com/v2/articles/12654728"
BASE = Path("expression/tabula-muris")
PROFILE = BASE / "processed/celltype_expression.parquet"
MIN_CELLS = 10


def inventory(text):
    result = {}
    for f in json.loads(text)["files"]:
        name = f["name"]
        if not name.endswith(".h5ad"):
            continue
        if (not re.fullmatch(r"tabula-muris-senis-(facs|droplet)-processed-official-annotations-[\w.-]+\.h5ad", name)
                or name in result or not re.fullmatch("[0-9a-f]{32}", f["computed_md5"])
                or not isinstance(f["id"], int)):
            raise ValueError(f"Unexpected TMS file: {name}")
        result[name] = (f["computed_md5"], f["id"])
    if not result:
        raise ValueError("Empty TMS inventory")
    return result


def refresh(args, items, read, download, link, digest, warnings):
    previous = args.snapshot_from
    index = previous / BASE / "inventory.json"
    baseline = Path(__file__).with_name("tms_baseline.json")
    old = json.loads((index if index.exists() else baseline).read_text())

    def fingerprint(d):
        return hashlib.sha256(json.dumps(d, sort_keys=True).encode()).hexdigest()

    version = items["tms_pseudobulk_meta"]["version_or_access_date"]
    if (version.startswith("TMS ") and version != "TMS " + fingerprint(old)) or (
            not version.startswith("TMS ") and old != json.loads(baseline.read_text())):
        raise ValueError("TMS inventory does not match the previous manifest")
    text = None if args.keep_releases else read(API)
    if not text and not args.keep_releases:
        warnings.append("TMS: Figshare unavailable, retaining previous inputs")
    files = inventory(text) if text else {}
    new = {k: v[0] for k, v in files.items()} if files else old
    if old.keys() - new.keys():
        raise ValueError("TMS tissues missing or renamed. Review before updating")
    root = args.data_root
    dest = root / BASE / "inventory.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    changed = []
    if old != new:
        from expression import cell_profiles
        cache = root.parent / "cache/tms"
        cache.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=cache) as tmp:
            paths = []
            for name, (md5, file_id) in sorted(files.items()):
                raw = cache / md5
                original = Path("/mnt/e/TSUMUGI-experiments/data") / BASE / "raw/h5ad" / name
                if not raw.exists() and original.is_file() and old.get(name) == md5:
                    link(original, raw)
                if not raw.exists():
                    download(f"https://ndownloader.figshare.com/files/{file_id}", raw)
                with raw.open("rb") as stream:
                    if hashlib.file_digest(stream, "md5").hexdigest() != md5:
                        raw.unlink()
                        raise ValueError(f"Invalid TMS download: {name}")
                paths.append(Path(tmp) / name)
                link(raw, paths[-1])
            aggregate(paths, Path(tmp) / BASE / "processed")
            cell_profiles(Path(tmp), Path(tmp) / PROFILE)
            for key, item in items.items():
                relative = PROFILE if key == "cell_profiles" else Path(item["local_path"])
                source = Path(tmp) / relative
                sha = digest(source)
                if sha != item["sha256"]:
                    changed.append(key)
                item.update(local_path=str(relative), sha256=sha, version_or_access_date="TMS " + fingerprint(new))
                link(source, root / relative)
    else:
        for key, item in items.items():
            if key == "cell_profiles" and Path(item["local_path"]) != PROFILE:
                continue  # The original profile table lives outside the data root.
            relative = item["local_path"]
            if digest(previous / relative) != item["sha256"]:
                raise ValueError(f"Invalid previous TMS input: {key}")
            link(previous / relative, root / relative)
    dest.write_text(json.dumps(new, sort_keys=True, indent=2) + "\n")
    return changed


def aggregate(files, target):
    """Preserve the original method, tissue, cell type and mouse grouping."""
    import anndata as ad
    import numpy as np
    import pandas as pd
    import scipy.sparse as sp

    target.mkdir(parents=True, exist_ok=True)
    blocks, metas, gene_lists = [], [], []
    for path in files:
        a = ad.read_h5ad(path)
        if a.raw is None:
            raise ValueError(f"Missing raw counts: {path}")
        raw = a.raw.to_adata()
        obs = a.obs
        method = "facs" if "-facs-" in Path(path).name else "droplet"
        tissue = Path(path).stem.split("annotations-")[-1]
        key = obs["cell_ontology_class"].astype(str) + "|" + obs["mouse.id"].astype(str)
        codes, labels = pd.factorize(key)
        indicator = sp.csr_matrix((np.ones(len(codes), dtype=np.float32), (codes, np.arange(len(codes)))), shape=(len(labels), len(codes)))
        summed = np.asarray((indicator @ sp.csr_matrix(raw.X)).todense(), dtype=np.float32)
        cells = np.bincount(codes, minlength=len(labels))
        first = pd.Series(np.arange(len(codes))).groupby(codes).first().to_numpy()
        meta = pd.DataFrame(dict(method=method, tissue=tissue, cell_type=obs["cell_ontology_class"].astype(str).to_numpy()[first], cell_ontology_id=obs["cell_ontology_id"].astype(str).to_numpy()[first],
                                 mouse=obs["mouse.id"].astype(str).to_numpy()[first], age=obs["age"].astype(str).to_numpy()[first], sex=obs["sex"].astype(str).to_numpy()[first],
                                 cells=cells, counts=summed.sum(axis=1)))
        keep = (cells >= MIN_CELLS) & ~meta.cell_type.isin(["nan", ""]).to_numpy()
        blocks.append(summed[keep])
        metas.append(meta[keep])
        gene_lists.append(np.asarray(raw.var_names))
        print(method, tissue, a.shape, "groups", int(keep.sum()), flush=True)
    genes = np.array(sorted(set().union(*map(set, gene_lists))))
    where = {g: i for i, g in enumerate(genes)}
    total = sum(len(b) for b in blocks)
    out = np.zeros((total, len(genes)), dtype=np.float32)
    row = 0
    for block, names in zip(blocks, gene_lists):
        out[row:row + len(block), [where[g] for g in names]] = block
        row += len(block)
    np.save(target / "tms_pseudobulk_counts.npy", out)
    pd.concat(metas, ignore_index=True).to_csv(target / "tms_pseudobulk_meta.tsv", sep="\t", index=False)
    pd.Series(genes).to_csv(target / "tms_pseudobulk_genes.txt", index=False, header=False)
    print("groups", total, "genes", len(genes))
