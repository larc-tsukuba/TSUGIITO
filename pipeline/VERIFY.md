# Release verification

The current web data were regenerated from the previously verified card build. For groups K through P, the cross builder now retains the explanation on cards with evidence for a cross but no usable IMSR mouse. Only the explanation fields and the manifest digest changed.

The 49,729-card data digest is `754f0cfd6977e6b7ec3fd08594c10d0190db705bf9c507380a0b1b208a967595`.

The previous full rebuild matched the web data byte for byte at digest `c018c67247251e178f6b1966b38ab28779ff966972c197ad14de7cb8a1763eac`.

## Reproduce

Set up Python and the pinned inputs as described in the [pipeline guide](README.md). From the repository root, run the following commands.

```bash
pipeline/fetch_data.sh /path/to/data --check
pipeline/run_all.sh --data-root /path/to/data --out ./card-build
"${PYTHON:-python}" pipeline/verify.py ./card-build/web
```
