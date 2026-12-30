# Data

How Matthew's data is described and handled. The position at 29 December 2026.

[Front page](README.md) · [Operating model](operating-model.md) · [What lives where](what-lives-where.md) · [Data](data.md) · [Glossary](glossary.md) · [Use case template](use-case-template.md)

## Type

What the file is: Photo-RAW, Photo-JPG, database, spreadsheet, presentation, Word document, Markdown, and others as they turn up. Type decides which function can read a file. It says nothing about care.

## Kind

How much care the data needs. Every piece of data has one kind. Private is the default.

| Kind | What it is | Where it may live | What may see it | May an AI be given it |
|---|---|---|---|---|
| **Public** | Fine for anyone to see | Anywhere | Anyone | Yes |
| **Private** | His, not for others | His own places | Him, and a User he gives one view | Through a gateway he chooses |
| **Sensitive** | Real harm if seen: finance, health, identity documents | His own places, never sandbox | Him only | Only for a task he has asked for |
| **Commercial** | Someone else's data, held under their terms | The work Compose project only, once their agreement is on record | Him, and whoever their terms allow | Only if their terms allow |

A kind is added when a new project or idea needs one. The standard name for kind is data classification.

## Where a thing is stored

Anything bulky, or that cannot be remade, lives on the NAS and is read in place. The server holds only small working data that can be remade or is backed up (28 Dec 2026).

## The data sets

What is known now, kept by hand. A row is added when a use case brings a new data set.

| Data set | Type | Kind | Home |
|---|---|---|---|
| Photos | Photo-RAW, Photo-JPG | Private | NAS |
| The work record | Database, Markdown, documents | Private; the client material in it is Commercial | Mac |
| Finances | Database, spreadsheet | Sensitive | Mac |
| The server's setup | Scripts and settings | Private | GitHub |
| Passwords | | Sensitive | Bitwarden |
| The server's backup copies | Copy of the server's data | As the original | NAS |
| Test pages | Made-up | Public | Server |
| Status: each check's results and history | Database | Private | Server. Can be remade |
| The de-dupe catalogue: the earlier scans kept whole, and the running list of what is in Photos | Database | Private | Server. Backed up nightly. Can be remade |
