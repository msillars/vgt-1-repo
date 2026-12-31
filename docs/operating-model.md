# The operating model

How this server is worked on and run. The position at 31 December 2026. The reasons and the history are in the decision register, not here.

[Front page](README.md) · [Operating model](operating-model.md) · [What lives where](what-lives-where.md) · [Data](data.md) · [Glossary](glossary.md) · [Use case template](use-case-template.md)

## 1. What it is

An always-on server of Matthew's own. It runs jobs on data, usually his or a source he wants to compute on, with nobody sitting there, and shows him the result from anywhere.

**Work is organised by Compose project.** A Compose project is a type of work. There are four for work now: personal, work, sandbox and photos. More may be added. Each is treated as its own server for one area of work. A service is a component inside it. A fifth Compose project, infrastructure, holds what several use cases need and none of them owns.

**Data is described by type and by kind.** Type is what the file is. Kind is how much care it needs: public, private, sensitive or commercial, with private as the default. The handling for each is on the page [Data](data.md).

There is one secure way in.

AI is used as a service that calls his functions. He does not serve it.

## 2. Who does what

A role is what must be done, not who does it.

| Role | What must be done |
|---|---|
| Owner | Decides what it is for and what is allowed. Carries the risk |
| Lead | Holds the design and the order of work. Says what good enough is |
| Builder | Makes the change, inside the design, in the files |
| Operator | Holds the keys. Applies changes, grants access, runs anything privileged |
| Checker | Proves the change did what was agreed, independently of the Builder |
| User | Uses a view. Sees that one thing only |

**Who holds them now:** Matthew is Owner, Lead and Operator. Claude is Builder. The acceptance test is Checker, then Matthew. Matthew is the only User so far.

**The first rule: the Builder never acts as Operator** (28 Dec 2026). On the server this is enforced: the Builder's login cannot run anything privileged. On the admin pages of the NAS and the router it cannot be enforced, so any setting about access is shown to the Operator as a choice before it is set.

## 3. How work is done

### How an action is taken

There are four ways. Who is acting, and where, decides what the action may do (31 Dec 2026).

| Way | Who | Where | What it may do |
|---|---|---|---|
| Building | The Builder | The files, the test environment | Nothing on the server |
| Setting up | The Operator | The command line | Change what the server is: apply, the acceptance test |
| Using | The Owner, or a User | A view, or a command where no view has it yet | What the use case is for, through its functions |
| Unattended | The server alone | A job on a timer | Never change what cannot be remade |

A job that a press on a view starts counts as using, not unattended: the Owner started it, and it does that one thing and stops.

### Changing the setup

1. The Lead agrees the plan and what counts as proven.
2. The Builder makes the change in the files.
3. The Checker proves it in a test environment.
4. The Operator applies it to the server and runs the acceptance test.
5. The Lead says it meets the bar, and it is recorded.

### Adding a use case

1. An idea becomes a use case when it names its data, its function and its view. It gets a page made from the [use case template](use-case-template.md).
2. What counts as proven is agreed before it starts.
3. It is built end to end, lifting scripts that already work.
4. It is live and used before the next one starts.
5. A review follows. A part is shared only when a second use case needs it.

### Adding infrastructure

1. Infrastructure is what several use cases need and none of them owns. It lives in the infrastructure Compose project, or at the level of the server.
2. It is added when a use case or a standing rule needs it, not ahead of the need.
3. The plan and what counts as proven are agreed first.
4. A Compose project is given one narrow piece of it. Any path between a Compose project and infrastructure is a setting about access, shown to the Owner as a choice.
5. It is built by "Changing the setup".
6. It is recorded on the page [What lives where](what-lives-where.md). It does not get a use case page.

### Running unattended

1. A job has one home and its own identity. It touches only what the data rules give it.
2. An unattended job never changes what cannot be remade. Anything that would move or delete it comes to the Owner as a proposal.
3. A result says what it ran on, and running it twice gives the same answer.
4. Silence is not success. A job reports that it ran. A job that failed or has gone quiet is shown on the status page, and the NAS emails the Owner if the server itself goes quiet. *The status page is live (29 Dec 2026). Not yet set: the NAS's task and its email.*

### Standing rules

- Nothing is set up by hand. The files are the server (20 Dec 2026).
- Nothing existing is changed without the whole being considered (27 Dec 2026).
- A rule exists because something went wrong. No gate is added that the Owner has not asked for (28 Dec 2026).

## 4. What it holds, and who and what may see it

- **One owner, many users.** Only the Owner logs in to the server or changes it. A User is given one service and nothing else.
- **Compose projects cannot reach each other.** A crossing is one named, read-only function, and none exists until a second use case needs it.
- **Infrastructure is out of reach.** No Compose project can reach the infrastructure Compose project, and it cannot reach into them. A job reports by writing a file in its own data folder, and the server passes it on.
- **Sandbox only ever gets made-up data.**
- **One way in.** The Owner's own devices reach it privately. Everything he looks at is reached through the web server. Nothing is public unless the Owner opens one service on purpose.
- **Nothing unattended changes the NAS.** Each NAS folder the server reaches is named in the files and is read-only. The one exception is the inbox. The Owner, using a view, can add files to it; so can the Operator, by command. Nothing on the server can change or remove anything in Photos. One service is given the inbox for writing, only in the run a press starts, and it only adds: it never overwrites or removes a file (31 Dec 2026, changing the rule of 29 Dec 2026 that no service can write to the inbox).
- **How data is handled** is on the page [Data](data.md). Each place and its one job is on the page [What lives where](what-lives-where.md).

## 5. How this model is kept

1. It is read when work on the server calls for it.
2. If a conversation needs to change it, the change is made then, with the Owner's agreement.
3. It holds the current position only.
4. If this page and the server disagree, that is a fault to fix.
