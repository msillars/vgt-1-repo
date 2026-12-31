# What lives where

Each place, and its one job. The position at 31 December 2026.

[Front page](README.md) · [Operating model](operating-model.md) · [What lives where](what-lives-where.md) · [Data](data.md) · [Glossary](glossary.md) · [Use case template](use-case-template.md)

| Place | Its one job |
|---|---|
| Server (vgt-1) | Compute: runs jobs and shows views |
| NAS | Keeps what is bulky or cannot be remade, and the server's nightly backup. Will email Matthew if the server goes quiet, once its task is set |
| Mac | Where Matthew works. Master of the work record for now |
| Google Drive | The copy away from home |
| GitHub | The server's setup. No data, no passwords |
| Bitwarden | The master copy of every password |

## On the server now

- Four Compose projects for work: personal, work, sandbox and photos. Each holds one test service, and sandbox holds a test job. Photos was added on 29 Dec 2026 for the use case [De-dupe](de-dupe.md).
- In photos, the de-dupe service and its view. The view is a small service given the pages de-dupe writes, read-only, and one file it can write: each press, one line. It is published on this machine only, and the web server passes /de-dupe/ to it (30 Dec 2026). A press written down starts one run of the de-dupe service that is given the inbox for writing, de-dupe-bring-in; it adds files to the inbox and is not left running (31 Dec 2026).
- A fifth Compose project, infrastructure, for what several use cases need. It holds the status page.
- The web server, on the server itself: the one way in to everything Matthew looks at. Its front page lists the views. A new view is one entry in its settings file.
- The NAS connector: a list of the NAS folders the server reaches, each read-only. A service is given a folder by one line. The list holds four now: the backup copies, the Photos folder, the earlier de-dupe scans, and the inbox. The inbox is the one folder that can be added to: by the run a press starts, and by the Operator. Nothing else on the server can write to the NAS.
- Drives: a drive plugged into the server is opened read-only by one command, under its name. A service is given a drive by one line. Five are named now.
- The status page: one page that shows the state of every check. Its checks are one file in the repository. A job that runs every minute on the server itself passes results to it.
- A nightly backup, pulled by the NAS at 3am. First ran by itself on 29 Dec 2026.
- The web server listens on the server's Tailscale address only, so only Matthew's own devices can open the front page and the status page. Otherwise the server answers remote login only, from the home network and from his own devices away from home.
