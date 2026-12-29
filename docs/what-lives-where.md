# What lives where

Each place, and its one job. The position at 29 December 2026.

[Front page](README.md) · [Operating model](operating-model.md) · [What lives where](what-lives-where.md) · [Data](data.md) · [Glossary](glossary.md) · [Use case template](use-case-template.md)

| Place | Its one job |
|---|---|
| Server (vgt-1) | Compute: runs jobs and shows views |
| NAS | Keeps what is bulky or cannot be remade, and the server's nightly backup |
| Mac | Where Matthew works. Master of the work record for now |
| Google Drive | The copy away from home |
| GitHub | The server's setup. No data, no passwords |
| Bitwarden | The master copy of every password |

## On the server now

- Three Compose projects: personal, work and sandbox. Each holds one test service.
- A read-only link to the server's backup copies on the NAS.
- A nightly backup, pulled by the NAS at 3am. First ran by itself on 29 Dec 2026.
- No service is published. The server answers remote login only, from the home network and from Matthew's own devices away from home.
