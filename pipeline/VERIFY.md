# Release verification

Each rebuilt web file listed below is **byte-for-byte identical** to its published copy.

| File | Rows | SHA-256 |
|---|---:|---|
| Published `docs/data/cards.json` | 2,106 | `9c397a08193875dde6aa960888adbf8dcae470df8783ed6a21eca51e25fe7d74` |
| Rebuilt `web/cards.json` | 2,106 | `9c397a08193875dde6aa960888adbf8dcae470df8783ed6a21eca51e25fe7d74` |
| Published `docs/data/findings.json` | 29,158 | `c036509a82a65ffa15de68d8633cb781e430cf69406af9b7a01688a216b5a301` |
| Rebuilt `web/findings.json` | 29,158 | `c036509a82a65ffa15de68d8633cb781e430cf69406af9b7a01688a216b5a301` |

The findings include 2,208 recorded, 13,110 underexplored for annotated genes, 13,700 underexplored for unannotated genes, 84 opposite-direction only, and 56 with both directions. The 2,106 cards link to 1,641 underexplored findings.

## Reproduce

Set up Python and the pinned inputs as described in the [pipeline guide](README.md). From the repository root, run the following commands.

```bash
pipeline/fetch_data.sh /path/to/data --check
pipeline/run_all.sh --data-root /path/to/data --out ./card-build
"${PYTHON:-python}" pipeline/verify.py ./card-build/web/cards.json
cmp docs/data/findings.json ./card-build/web/findings.json
sha256sum ./card-build/web/findings.json
```
