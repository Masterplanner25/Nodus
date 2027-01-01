# Nodus Library Incubator

This directory holds design references for the standalone Nodus libraries. Most of
those libraries are published now, from their own repositories, and **the code here is
not what you get from PyPI**: see `docs/ecosystem/README.md` for the published ones.
A scaffold whose name a published package uses is called `nodus-<name>-spec`, so that it
cannot be installed over the real one (#1154). `nodus-container` is the exception: it is
published from here.

Each library is laid out as if it were its own repo:

- `nodus-http`
- `nodus-retry`
- `nodus-events`
- `nodus-store-sql`
- `nodus-agent`
- `nodus-memory`
- `nodus-event`
- `nodus-a2a`

The code here is intentionally Python-first. The public Python APIs are the
canonical contracts that future thin Nodus builtins should wrap.
