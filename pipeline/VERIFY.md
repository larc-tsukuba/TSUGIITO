# Release verification

## 2026-12-16

The release check recomputed SHA-256 over the indexes, card IDs, details and shared text in the order used by `src/tsugiito/web_data.py`. All 51,744 records from the 2026-12-15 build give the digest `b920343d9733268cd83005148ffca2cabc5c41cfa10a1e837d6fb26fe1ee8946` in `docs/data/manifest.json`.

The release label and cache key changed together with the IMSR match files. The download checks compare the card IDs in the CSV and ZIP to the site indexes. The CSV includes 38,090 cards shown by default and the ZIP includes 49,781 cards available with all sets enabled. These checks do not repeat the upstream data collection.

## Earlier builds

The 49,729-card data digest is `754f0cfd6977e6b7ec3fd08594c10d0190db705bf9c507380a0b1b208a967595`.

The previous full rebuild matched the web data byte for byte at digest `c018c67247251e178f6b1966b38ab28779ff966972c197ad14de7cb8a1763eac`.

## Reproduce

Set up Python and the pinned inputs as described in the [pipeline guide](README.md). From the repository root, run the following commands.

```bash
pipeline/fetch_data.sh /path/to/data --check
pipeline/run_all.sh --data-root /path/to/data --out ./card-build
"${PYTHON:-python}" pipeline/verify.py ./card-build/web
```
