# Release verification

The two files are **byte-for-byte identical**.

| File | Cards | SHA-256 |
|---|---:|---|
| Published `docs/data/cards.json` | 2,106 | `9c397a08193875dde6aa960888adbf8dcae470df8783ed6a21eca51e25fe7d74` |
| Rebuilt `web/cards.json` | 2,106 | `9c397a08193875dde6aa960888adbf8dcae470df8783ed6a21eca51e25fe7d74` |

## Reproduce

Set up Python and the pinned inputs as described in the [pipeline guide](README.md). From the repository root, run the following commands.

```bash
pipeline/fetch_data.sh /path/to/data --check
pipeline/run_all.sh --data-root /path/to/data --out ./card-build
"${PYTHON:-python}" pipeline/verify.py ./card-build/web/cards.json
```
