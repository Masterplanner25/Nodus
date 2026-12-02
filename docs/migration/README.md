# Migration guides

Find your upgrade path. Upgrading across several releases means reading every
guide on the way, oldest first.

| Upgrading from | To | Read |
|---|---|---|
| any 5.x or 6.x | a later one | [what-can-stop-working.md](what-can-stop-working.md): every change since 5.0.0 that can break a working setup, release by release, with the fix |
| 5.x | 6.0 | [v6.0-staged-flips.md](v6.0-staged-flips.md): the seven behaviours that warned through 5.x and now fail, and the four removed surfaces. `nodus check --staged` on 5.x lists what in your project they affect |
| 4.x | 5.0 | [v5.0-deny-by-default.md](v5.0-deny-by-default.md): the one breaking change in 5.0.0, for anyone embedding `NodusRuntime` |
| 4.0.x | 4.1 | [v4.0-to-v4.1.md](v4.0-to-v4.1.md): no breaking changes |
| 4.0.0 | a later 4.0.x | [v4.0-patch-notes.md](v4.0-patch-notes.md) |
| 3.x | 4.0 | [v3-to-v4.md](v3-to-v4.md) |
| 2.x | 3.0 | [v2-to-v3.md](v2-to-v3.md) |

The 2.x to 4.1 guides are records of those releases and are not updated as the
language moves. `what-can-stop-working.md` gets new rows at every release.

Whatever the path, match errors on `error["kind"]`, not on message text: kinds
are stable across releases, and messages are refined.
