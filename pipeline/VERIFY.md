# Release verification

## Development build of 16 December 2026

The December 15 snapshot of the source data (STRING v12.5) was rebuilt with a sum of the retained weights and a minimum score of 1.461706. The data digest is dab1e6d40685c22dd33019cc82d0b4ff01c32fdb54da3dd84cd444cad4fc3d60. The 52,455 stored cards include all 51,744 prior cards. The 50,478 displayable cards include 38,635 shown by default. The seven indexes agree with the scores and family-list assignments computed from the full cards. The ZIP and default CSV have the same card IDs as the corresponding indexes after filtering.

The display threshold was calibrated with STRING v12.0. Of 42,777 distinct phenotype-matched controls, 1,626 (3.80%) reached it in calibration and 1,766 (4.13%) in the December 15 snapshot. The separate monthly drift monitor uses 118,200 weighted comparison rows. For these, 1.5618% and 1.7157% respectively reached the non-family threshold.

## Earlier public release

The earlier web data were regenerated from the previously verified card build. For groups K through P, the cross builder now retains the explanation on cards with evidence for a cross but no usable IMSR mouse. Only the explanation fields and the manifest digest changed.

The 49,729-card data digest is `754f0cfd6977e6b7ec3fd08594c10d0190db705bf9c507380a0b1b208a967595`.

The previous full rebuild matched the web data byte for byte at digest `c018c67247251e178f6b1966b38ab28779ff966972c197ad14de7cb8a1763eac`.

## Reproduce

Set up Python and the pinned inputs as described in the [pipeline guide](README.md). From the repository root, run the following commands.

```bash
pipeline/fetch_data.sh /path/to/data --check
pipeline/run_all.sh --data-root /path/to/data --out ./card-build
"${PYTHON:-python}" pipeline/verify.py ./card-build/web
```
