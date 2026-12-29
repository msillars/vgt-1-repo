# Data

How Matthew's data is described and handled. The position at 29 December 2026.

Related pages: [The operating model](operating-model.md) · [What lives where](what-lives-where.md) · [Glossary](glossary.md)

## Type

What the file is: Photo-RAW, Photo-JPG, database, spreadsheet, presentation, Word document, Markdown, and others as they turn up. Type decides which function can read a file. It says nothing about care.

## Kind

How much care the data needs. Every piece of data has one kind. Private is the default.

| Kind | What it is | Where it may live | What may see it | May an AI be given it |
|---|---|---|---|---|
| **Open** | Fine for anyone to see | Anywhere | Anyone | Yes |
| **Private** | His, not for others | His own places | Him, and a User he gives one view | Through a door he chooses |
| **Sensitive** | Real harm if seen: finance, health, identity documents | His own places, never sandbox | Him only | Only for a task he has asked for |

**Commercial** is a flag on top of a kind. It marks someone else's data, held under their terms. It arrives only after their agreement is on record, lives in the work Compose project only, and an AI is given it only if their terms allow.

A kind or a flag is added when a new project or idea needs one.

## Where a thing is stored

Anything bulky, or that cannot be remade, lives on the NAS and is read in place. The server holds only small working data that can be remade or is backed up (28 Dec 2026).

## The data sets

What is known now, kept by hand. A row is added when a use brings a new data set.

| Data set | Type | Kind | Home |
|---|---|---|---|
| Photos | Photo-RAW, Photo-JPG | Private | NAS |
| The work record | Database, Markdown, documents | Private, with some Commercial | Mac |
| Finances | Database, spreadsheet | Sensitive | Mac |
| The server's setup | Scripts and settings | Private | GitHub |
| Passwords | | Sensitive | Bitwarden |
| The server's backup copies | Copy of the server's data | As the original | NAS |
| Test pages | Made-up | Open | Server |
