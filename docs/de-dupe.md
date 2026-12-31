# Use case: De-dupe

The first use case. Where it stands is kept current.

[Front page](README.md) · [Operating model](operating-model.md) · [What lives where](what-lives-where.md) · [Data](data.md) · [Glossary](glossary.md) · [Use case template](use-case-template.md)

## What it is for

To check all of my drives to make sure all originals and exports are saved on the NAS, which is backed up. (Matthew, 30 Dec 2026)

One source of truth on the NAS, backed up to the cloud. Any drive can be checked against it, and what the NAS does not have is found and brought in, so the old drives can be retired and reused. For now it is photos (DNG, CRW, JPG and everything else in the Photos folder). It is built to be used again for other files. (Matthew, 29 Dec 2026)

Lightweight: few parts to build and keep running. (Matthew, 30 Dec 2026)

### How a drive goes through

Plugged in, read, compared, reviewed, brought in and checked, marked done for photos, labelled and shelved. (Agreed 30 Dec 2026)

- **The ledger of drives.** The catalogue is the lasting record of each drive, kept off the drive: its name, its size, every file with its fingerprint, and what has been read and done. A drive on the shelf can be looked at without plugging it in.
- **Done is per kind of content.** A drive is finished for photos, labelled and shelved, and may come back for music, films, work or other things, and for its Time Machine backup. When it comes back it goes from compare to marked done only; it is not read again. It is wiped and reused only when every kind is done.
- **The label.** Each drive is labelled physically with its ledger name, its size, and what has been read and done.
- **Five components**, each reusable for other kinds of content: read a drive into the ledger; compare a kind of content with its home on the NAS; review what is missing, as pictures, from anywhere; bring in, with a check; mark that kind done and say what goes on the label. Read, compare and review are built. Bring in is built, by a press on the view (31 Dec 2026). Marking a kind done is not built.

## Data

| Data set | Type | Kind | Home |
|---|---|---|---|
| Photos | Every file type in the Photos folder | Private | NAS, read in place through the NAS connector |
| A drive being checked | Every file type | Private | The drive, in the dock on the server, read-only |
| The catalogue: every file seen, its size, its fingerprint (SHA-256), the place it was seen, when it was read, and any error | Database | Private | Server. Backed up nightly. Can be remade |
| The earlier scans: the RAW list (88,421 files, 10 Nov 2025), the exports list (81,980 files, 25 Oct 2025) and the scan of the Seagate drive (9,504 files, 16 Jan 2026) | Database | Private | NAS, in Photo_Management/DeDupe. Brought into the catalogue whole, so nothing in them is lost |

A place is the NAS or one named drive. One catalogue holds them all, so it can say which places hold a file.

## Function

Four steps. Each can be stopped and run again, and running it twice gives the same answer.

1. Read a place. Fingerprint every file and record it. Every file that could not be read is named. A file is not read again when its path and size match an earlier row and it has not been modified since that row was made.
2. Compare a drive with the NAS. Every file on the drive goes in one of three lists: on the NAS, not on the NAS, could not be read. It refuses to compare when the read of the NAS is not complete.
3. Bring in. The Owner presses Bring in on a folder of the view. The run that press starts copies that folder's missing photos, and the sidecar files beside them, from the drive into the inbox on the NAS, then reads each one back from the inbox and checks its fingerprint. It only adds. The Owner moves the files from the inbox into Photos. (On 30 Dec 2026, before presses, the Operator ran the copy by command.)
4. Bring the catalogue up to date after files are added, moved or removed, without reading unchanged files again.

What it may see: the Photos folder and the drives it is given, all read-only, and its own data folder. It changes no photo. The run a press starts is also given the inbox, for writing: it adds files there and never overwrites or removes one. Reading the NAS runs unattended and reports to the status page.

Exact copies only for now: an edited or re-saved version of a photo counts as a different file.

## View

A first draft, 30 Dec 2026. Each folder on it can be pressed since 31 Dec 2026. It is at /de-dupe/ on the home server, from Matthew's own devices, and has a line on the front page.

It follows the drive in hand and what to do next, not the service's functions. Two ways in, In the dock and On the shelf, and three kinds of page:

1. **A drive.** The drives beside it, in the dock or on the shelf. Where this drive is in its journey. What on it is not on the NAS, by folder, biggest first, each folder with a few small pictures and the rest behind a count. For each folder: how many of its files are also on another drive, and whether the NAS holds files of the same name (an original whose JPG export is on the NAS shows here). What is on the drive by kind. What to write on its label. Whether it can be wiped.
2. **A folder, as pictures.** Every different file in the folder that is not on the NAS, as a small picture with its name and date. A picture opens larger.
3. **The shelf.** Every drive that has been read and is not plugged in. Its page is the same drive page, from the ledger: the pictures stay after the drive is unplugged.

How a file gets its kind: by its type (Matthew, 30 Dec 2026). Camera originals and pictures are photos; then music, films, work and other. A sidecar file (XMP, THM) follows the photo or film of the same name beside it. Only photos have a home on the NAS to compare with so far.

How it is made. The de-dupe service makes a small picture (640 pixels on its longest side) of each different photo not on the NAS, while the drive is in the dock, and keeps it by fingerprint, so a file on two drives is made once. A camera original carries a picture of itself, which is used; a TIF or JPG is shrunk. A file no picture can be made from is named. The service then writes the pages as plain files in its data folder. A second small service, de-dupe-view, is given that one folder, read-only, and serves it through the web server. It cannot see the photos, the drives, the NAS or the catalogue. The pages are written again by each compare and by sudo dedupe view.

### Presses

Each folder that is not on the NAS has up to three buttons (31 Dec 2026).

- **Bring in.** Copies the folder's missing photos and their sidecars into the inbox, under the drive's name and the folder's own path, and checks each one. Offered only while the drive is in the dock. Refused if the folder will not fit on the NAS with 2 GB to spare.
- **Leave behind.** Records that the folder is left on the drive on purpose.
- **Undo.** Takes back a Leave behind, or a Bring in that has not started. It cannot take files out of the inbox: nothing on the server removes anything from the NAS.

The page says where each folder stands: not decided; asked; being brought in, so many of so many; in the inbox and checked, not yet in Photos; part brought in or not brought in, with why and each file named; or left behind.

What a Bring in takes (Matthew, 31 Dec 2026): photos and the sidecar files beside them. Not the app files and text in the same folder.

How a press is taken, chosen by Matthew on 30 Dec 2026 and built on 31 Dec 2026. A press is a choice from a list, not text that gets run: one of three words, and the mark of a folder the de-dupe service itself put on the page. The view service, de-dupe-view, writes it down as one line in one file, which is all it can write. It takes a press only from the page itself, not from another site open in the browser, and only one the pages offer at that moment. A press written down starts one run of the de-dupe service that is given the inbox for writing (de-dupe-bring-in). That run has no network, adds to the inbox only, and goes when its work is done. The page has no login: anything on Matthew's own devices can press.

Not covered, known: after files are moved from the inbox into Photos, the NAS has to be read again (sudo dedupe read nas) and the drive compared again before the folder leaves the page. If the same folder is brought in from a second drive after the move and before that read, it is copied a second time.

Guesses in the draft, not yet tested with Matthew: the decision is per folder, not per picture; five pictures for a folder with the rest behind a count; a folder is the first two levels of the path, as the compare lists it; the NAS having files of the same name is matched by name only.

## Where it lives

The photos Compose project.

The services are de-dupe, de-dupe-view, and de-dupe-bring-in, which is de-dupe given the inbox for writing and started only by a press.

It needs, from infrastructure: the Photos folder as an entry in the NAS connector, read-only; the dock drives opened read-only from the files, not by hand; an inbox folder on the NAS that the server can write to and nothing else (Matthew chose this on 29 Dec 2026, for now). The inbox changed the rule of 28 Dec 2026 that the server never writes to the NAS. Since 31 Dec 2026 one service can add to the inbox, only in the run a press starts (Matthew's choice of that date); the Operator can still write to it by command.

## Proven when

Agreed 29 Dec 2026, before it was built.

1. The whole Photos folder is read. The count matches a plain count of its files, and every unreadable file is named.
2. A random 500 of the files trusted from the earlier scans are read again, and every fingerprint matches.
3. The 1 TB drive in the dock is read, and its three lists add up to the files read.
4. Matthew picks 20 from each list and they are right.
5. Running it twice gives the same answer, and nothing on the NAS or the drive has changed.
6. The missing files reach the NAS through the inbox, each one is checked, and a second compare shows none missing.
7. The second drive is done with no change to the setup beyond naming it.
8. The photos Compose project cannot reach the other Compose projects, and they cannot reach it.
9. The acceptance test still passes.
10. Matthew looks over the result at the end.

### Proven when, for presses

Agreed 31 Dec 2026, before they were built. In the test environment, with made-up files.

1. A press is written down. One for something not on the page, or sent from another site, is refused.
2. Bring in puts exactly that folder's missing files in the inbox, and every fingerprint matches.
3. Pressed twice, or stopped and run again, gives the same result. A file already in the inbox from another drive is skipped and said. One with different content is left and named.
4. Nothing on the NAS outside the inbox changed, the drive is unchanged, and nothing is deleted.
5. Leave behind is recorded and shown, and Undo puts it back.
6. The acceptance test passes, with new lines: the view writes its presses and nothing else, and only the run a press starts can write to the inbox.
7. A folder that will not fit is refused, and a drive not plugged in offers no Bring in.

| Of the seven | Result in the test environment, 31 Dec 2026 |
|---|---|
| 1 | Met. A press from the page was written down as one line. Five were refused and wrote nothing: a folder not on the page, a word that is not a press, text in place of the word, one from another site, and one that did not say where it came from |
| 2 | Met. Bring in on a folder of 12 files put 10 in the inbox: its 9 missing originals and 1 sidecar. Left out: the one already on the NAS, and a text file. Each was read again with another tool and is the same as the file on the drive, with its date kept. The press alone started it |
| 3 | Met. Stopped after 1 of 3 and run again: 1 there already and matching, 2 copied. Set back and run again in full: none copied, and the inbox the same file for file. The same 8 files from a second drive: none copied, and the page says so. A different file of the same name: left as it was and named, and the folder shown as part brought in |
| 4 | Met. The made-up Photos folder and both drives were the same before and after, in content and date. No file ever left the inbox, and no part file was left in it |
| 5 | Met. Leave behind was recorded and shown, with Undo beside it. Undo put the folder back to not decided |
| 6 | Met. All passed, 63 lines in the test environment, where the lines that need the NAS are skipped as before. Eight lines are new |
| 7 | Met. With too little room: refused, nothing copied, and the page says why. With the drive not plugged in: the page offers Leave behind only, a Bring in sent all the same is refused by the view, and one put in the file by hand is refused by the run |

On the server, 31 Dec 2026. The acceptance test passed, 84 lines. Matthew pressed Bring in on QuickExports/HivePhotos from photos-150gb: 12 files were copied into the inbox, each read back and matching its fingerprint, 15 seconds from the press to the pages being written again. He saw the page and the inbox and said it works for now. Not perfect, in his words: the folders contain a jumble of things, there are JPGs I don't want mixed up with camera raws, DNGs and other types of originals. What a folder on the page holds, and so what one press takes, is the next thing to design.

Not proven in the test environment, because the NAS and the drives were made up: the copy over the link to the real inbox, the time a real folder takes, and the time the pages take to be written again from the real catalogue. A browser was stood in for by a tool that sends what a browser sends. The log is on the Mac: ~/vgt-1-build/test/presses-2.log.

## Where it stands

Built in pieces, each proven and live before the next. Live on 30 Dec 2026: everything up to the view, and the view itself. Presses on the view (Bring in, Leave behind, Undo) are live since 31 Dec 2026. Not yet there: a record that a drive is finished, and naming, reading and comparing a new drive from the page.

| Piece | Where it stands |
|---|---|
| The photos Compose project, the NAS connector entries, the inbox, the drives | Live, 29 Dec 2026 |
| The catalogue, and the earlier scans brought in whole. The dedupe command | Live, 30 Dec 2026 |
| Reading the NAS and a drive. A read carries on by itself and can be stopped and carried on | Live, 30 Dec 2026 |
| Comparing a drive with the NAS: what is on the NAS already and what is not, by fingerprint | Live, 30 Dec 2026 |
| The check of 500: fingerprints reused from the earlier scans, read again and matched | Live, 30 Dec 2026 |
| The view: small pictures, the pages, and the service that serves them | Live, 30 Dec 2026. A first draft. The acceptance test passed on the server that evening |
| Presses on the view: Bring in through the inbox with its check, Leave behind, Undo | Live, 31 Dec 2026. Matthew: works for now, not perfect (below) |
| Keeping the NAS list current each night, and reporting to the status page | Not built |

### What was proven on the server, 30 Dec 2026

| Of the ten | Result |
|---|---|
| 1. The whole Photos folder is read, the count matches a plain count, unreadable files are named | Met. 101,153 files, 1.64 TB, the same as a plain count made with another tool. 76,239 fingerprints reused from the earlier scans (58,347 from the RAW list, 17,892 from the exports list); 24,792 files, 244 GB, read. 122 could not be read, each named, all of them empty files |
| 2. A random 500 of the reused fingerprints are read again and match | Met. 500 of 500 match: 372 from the RAW list, 128 from the exports list. 8.8 GB read again |
| 3. The 1 TB drive is read, and its three lists add up | Met. 61,058 files, 557 GB: 58,300 on the NAS already (509 GB), 2,648 not (48 GB), 110 empty. Of the 2,648, 1,956 are different files, 32 GB; the rest are further copies on the drive |
| 5. Twice gives the same answer, nothing on the NAS or the drive changed | Shown in the test environment for reading, comparing and the check. Not yet set down for the server |
| 8 and 9. The Compose projects are kept apart; the acceptance test passes | Met, at each piece |
| 7. The second drive is done with no change to the setup beyond naming it | Met for reading and comparing. The 500 GB drive was read and compared on 30 Dec 2026; three more drives were named and their reads started on 31 Dec 2026, each with no change but its name |
| 4, 6 and 10 | Not yet: his 20 picks, the missing files in Photos with a second compare showing none missing, his look at the end. Four folders were copied to the inbox by command on 30 Dec 2026 |

What the 1 TB drive holds that the NAS does not, biggest first: Photos/MatthewAusExports (162 TIFs, 12.4 GB); WhyYoureNotDead (296 files, 8 GB, on the drive three times); Photos/LondonGlasgowParis2013:14 (500 CR2s, 6.3 GB: the NAS has JPG exports of these and one original); Photos/LDN-GLA-July-2012 (360 files, 2.2 GB). About 250 of the files are app files and text, not photos. The Time Machine backup on it shows as empty from the server and takes up almost nothing.

The catalogue is a running list of what is in the Photos folder on the NAS, kept so that a compare is quick. A drive's list is kept so it need not be read twice. (Matthew, 30 Dec 2026)

How it is used: sudo dedupe status, sudo dedupe import, sudo dedupe read nas, sudo dedupe read and the name of a drive, sudo dedupe progress, sudo dedupe stop, sudo dedupe compare and the name of a drive, sudo dedupe recheck, sudo dedupe view, sudo dedupe act. The service is not left running: each command starts it, it does its work, and it goes. It has no network. sudo dedupe act is what a press starts by itself; run by hand it carries on a Bring in that was stopped. Its image is Python with Pillow (which makes the small pictures), built on the server from the Dockerfile beside its settings. The one service left running is de-dupe-view, which serves the pages and writes each press down.

What a read does. It lists every file in the place, then for each one: if it is unchanged since this service last read it, it is kept; if its path and size match an earlier scan and it was last modified at least a day before that scan, the earlier fingerprint is reused; otherwise the file is read and fingerprinted. A file it cannot read is named. It stops if 25 files in a row cannot be read, because the drive or the NAS has gone. A file that was on the list and is no longer there is marked as gone, not removed.

What a read leaves out, and says it has: what the NAS makes for itself (@eaDir, #recycle, #snapshot); what a Mac or Windows makes for itself (names starting dot-underscore, .DS_Store, Thumbs.db, .Trashes, .Spotlight-V100 and the like); links; a Time Machine backup folder (Backups.backupdb), which is not read yet; and Lightroom's preview folders (ending .lrdata), a cache Lightroom makes for itself and can remake (31 Dec 2026, after a damaged one on oldbackup-2tb held a read for two and a half hours). Lightroom's Smart Previews are read: they are smaller copies of the originals and can be the only copy left of a photo. The 1 TB drive has one.

If the catalogue is ever restored from the nightly backup, take backup/catalogue.db in the service's data folder, not catalogue.db: that copy is made whole after each import and read.

## The earlier scans, checked 30 Dec 2026

Checked before anything was built on them. All three are sound: not damaged, no path twice, every fingerprint whole.

| | RAW list | Exports list | Seagate scan |
|---|---|---|---|
| Made | 10 Nov 2025 | 25 Oct 2025 | 16 Jan 2026 |
| Rows | 88,421 | 81,980 | 9,504 |
| Of which made by the NAS or a Mac, not photos | 0 | 62,409 | 798 |
| Still in Photos and unchanged on 30 Dec 2026 | 58,347 | about 17,900 files | the drive is on the NAS, not this server |
| Gone from Photos since | 30,064 | 6,801 | |

- Three quarters of the exports list is thumbnails the NAS makes for itself (its @eaDir folders). They are kept in the record of that scan, marked, and left out of every list and count of photos.
- Files in _gsdata_ folders (older copies a sync tool saved) are ordinary files. (Matthew, 30 Dec 2026)
- The Photos folder held 101,440 files, 1.64 TB, on 30 Dec 2026, leaving out what the NAS makes for itself. 25,191 of them (244 GB) are on neither list and have to be read; most of the size is DNG files from a newer camera.
- Against both lists, the Seagate drive holds 158 files that are on neither. The January 2026 figure of 2,789 came from comparing against the RAW list only.

What it lifts from the earlier work (Projects/DeDupe in the workspace, and Photo_Management/DeDupe on the NAS): the scanner that made the RAW list (dedupe_v4.py), the duplicates page checked against what is still on disk (generate_current_dashboard_v2.py), the page of files not on the NAS (generate_report.py), and the two scripts that bring a list up to date without reading the photos again (sync_database.py, track_deletions_v2.py). Not lifted as it is: scan_missing.py, which compared against the RAW list only, so its January 2026 result is wrong for every JPG, PNG and TIF.
