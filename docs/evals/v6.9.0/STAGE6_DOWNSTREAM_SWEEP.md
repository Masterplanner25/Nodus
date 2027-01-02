# v6.9.0 — Stage 6 downstream sweep

**Date:** 2027-01-01, after `nodus-lang==6.9.0` reached PyPI, the GitHub release `v6.9.0`
was created and the advisory was published.

- `tools.check_downstream_constraints`: **all 8 companions admit 6.9.0.**
- `tools.check_publish_drift`: **all 13 companions match what they published.**

| consumer | was | now | what changed |
|---|---|---|---|
| nodus-vscode | 0.1.8 | 0.1.8 | nothing: no keyword change |
| nodus-run-action | v1.0.36 | **v1.0.37** | README examples pin `version: '6.9.0'` |
| nodus-wiki | `0a711c1` | **`7225e9b`** | version banners, footer, supported versions, the security note and two parameter rows |

**nodus-mcp-server is affected when it runs on 6.8.0 or earlier.** Code given to `nodus_exec`
could load `.nd` files from outside the home folder, where the server works. Reproduced with the server's settings. A new
install gets 6.9.0; an existing one needs `nodus-lang` upgraded. Its floor moves to
`>=6.9.0` in nodus-mcp-server 0.2.6, which was open as a PR when this was written.
