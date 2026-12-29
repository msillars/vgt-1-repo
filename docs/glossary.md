# Glossary

The terms used for the server. One word for one thing. The position at 29 December 2026.

[Front page](README.md) · [Operating model](operating-model.md) · [What lives where](what-lives-where.md) · [Data](data.md) · [Glossary](glossary.md) · [Use case template](use-case-template.md)

| Term | What it means | Standard name | Not |
|---|---|---|---|
| **Compose project** | A type of work, treated as its own server. Four now: personal, work, sandbox, photos. A fifth holds infrastructure | Compose project | Area |
| **Infrastructure** | What several use cases need and none of them owns. Also the name of the Compose project that holds it | Platform services; shared services | Use case, for something every use case needs |
| **Service** | A component inside a Compose project. One folder, one file | Service | Compose project, for a single service |
| **Use case** | Something the server does for Matthew, once it names its data, function and view. Until then it is an idea | Use case | Use |
| **Data, function, view** | The three parts of every use case: what it runs on, what runs, what he looks at | | |
| **Type** | What a file is: Photo-RAW, database, Markdown | File type | |
| **Kind** | How much care data needs: public, private, sensitive or commercial | Data classification | Personal, which is a Compose project |
| **Check** | One thing whose state is worth knowing, with how often it is expected and its last result | Check; health check | |
| **Report** | The file a job writes each time it runs, to say that it ran or that it failed | Heartbeat | |
| **Web server** | The one way in to everything Matthew looks at. It passes each request to the right view | Reverse proxy | Gateway, which is for functions |
| **View** | What Matthew looks at: a page a service shows | | |
| **NAS connector** | The list of NAS folders the server reads, each read-only, and the one line that gives a folder to a service | Read-only network mount | |
| **Status page** | The one page that shows the state of every check | Status page | |
| **Operating model** | How the server is worked on and run | Operating model | Manual; playbook, which is the server's settings file |
| **The setup** | The files in the repository that make the server | Configuration; infrastructure as code | |
| **Apply** | Make the server match the files: `./apply.sh`. The Operator runs it, because it needs his password | Apply | |
| **Acceptance test** | Proves the server does what was agreed: `sudo ./check.sh` | Acceptance test | The check |
| **Test environment** | A temporary machine on the Mac where a change is proven before it reaches the server | Test environment | Throwaway copy |
| **Gateway** | The one controlled way in to a Compose project's functions, for an AI or anything else outside it. Not built | Gateway; API | Door |

## The roles

Defined in the [operating model](operating-model.md#2-who-does-what).

| Role | Standard name |
|---|---|
| Owner | Owner |
| Lead | Design authority |
| Builder | Developer |
| Operator | Operator |
| Checker | Tester; the checker in maker-checker |
| User | User |
