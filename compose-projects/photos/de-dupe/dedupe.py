#!/usr/bin/env python3
# De-dupe: a running list of what is in the Photos folder on the NAS, so a drive
# can be checked against it quickly. docs/de-dupe.md.
# It only reads photos. It never changes, moves or deletes one. The one thing it adds to is the
# inbox on the NAS, and only in the run a press starts (bring.py).
#
#   dedupe.py import         bring in the earlier scans, whole
#   dedupe.py check-import   prove the earlier scans are in the catalogue, row for row
#   dedupe.py read <place>   read a place: nas, or the name of an open drive
#   dedupe.py compare <drive>   what on a drive is on the NAS already, and what is not
#   dedupe.py recheck [n]    read n (500) of the reused fingerprints again and see that they match
#   dedupe.py progress       how far each read has got
#   dedupe.py status         what the catalogue holds
#   dedupe.py view [pages]   make the small pictures still to be made, and write the pages (view.py)
#   dedupe.py act            act on the presses written down by the view. Only in the run given the
#                            inbox for writing, de-dupe-bring-in (bring.py)
import collections, datetime, hashlib, os, random, signal, sqlite3, stat, sys, time

DATA = os.environ.get('DEDUPE_DATA', '/data')
SCANS = os.environ.get('DEDUPE_SCANS', '/nas/scans')
NAS = os.environ.get('DEDUPE_NAS', '/nas/photos')
DRIVES = os.environ.get('DEDUPE_DRIVES', '/drives')
CATALOGUE = os.path.join(DATA, 'catalogue.db')
STOP_AFTER = 25          # this many unreadable files in a row means the drive or the NAS has gone
DAY = 86400

# The earlier scans (docs/de-dupe.md, Data). place: where the files were.
# root: the start of each path in that scan, taken off to give the path inside the place.
EARLIER = [
    dict(source='RAW list, 10 Nov 2025', file='Databases/dedupe_scan.db', place='nas',
         root='/volume1/homes/matthew/Photos/', date='scan_date', error='error_type'),
    dict(source='Exports list, 25 Oct 2025', file='Databases/dedupe_exports.db', place='nas',
         root='/volume1/homes/matthew/Photos/', date='scan_date', error=None),
    dict(source='Seagate scan, 16 Jan 2026', file='ScanDatabases/scan_Photos.db', place='seagate-2tb',
         root='/volumeUSB1/usbshare/', date='scanned_at', error='error'),
]

# Files the NAS or a Mac makes for itself. They are kept in the record of an
# earlier scan, marked, and left out of every list and count of photos.
NAS_FOLDERS = ('/@eaDir/', '/#recycle/', '/#snapshot/')
OWN_NAMES = ('.DS_Store', 'Thumbs.db')
# Folders left out when a place is read, and why. The read says how many it left out.
LEFT_OUT = {'@eaDir': 'made by the NAS', '#recycle': 'made by the NAS', '#snapshot': 'made by the NAS',
            '.Trashes': 'made by a Mac', '.Spotlight-V100': 'made by a Mac', '.fseventsd': 'made by a Mac',
            '.TemporaryItems': 'made by a Mac', '.DocumentRevisions-V100': 'made by a Mac',
            'Backups.backupdb': 'a Time Machine backup, not read yet'}


def lightroom_cache(folder):
    # A folder Lightroom keeps beside its catalogue, ending .lrdata: previews it makes for itself
    # and can remake. Thousands of small files and no originals, so a read leaves it out (31 Dec 2026).
    # Smart Previews are not left out: they are smaller copies of the originals, and can be the
    # only copy left of a photo whose original has gone.
    f = folder.lower()
    return f.endswith('.lrdata') and not f.endswith('smart previews.lrdata')


def kind_of(path):
    p = '/' + path
    name = os.path.basename(path)
    if any(f in p for f in NAS_FOLDERS):
        return 'made by the NAS'
    if name.startswith('._') or name in OWN_NAMES:
        return 'made by a Mac or Windows'
    return ''


def now():
    return datetime.datetime.now().isoformat(timespec='seconds')


def n(x):
    return format(x or 0, ',')


def catalogue():
    os.makedirs(DATA, exist_ok=True)
    c = sqlite3.connect(CATALOGUE, timeout=120)
    c.row_factory = sqlite3.Row
    c.execute('pragma journal_mode=wal')     # a read and a look at its progress at the same time
    c.executescript("""
        -- The earlier scans, whole. Never changed after the import.
        create table if not exists earlier (
            source text not null,      -- which scan the row came from
            place text not null,       -- nas, or the name of a drive
            path text not null,        -- the path inside the place
            path_then text not null,   -- the path exactly as the scan wrote it
            size integer,
            hash text,                 -- SHA-256, or empty if it could not be read
            scanned text,              -- when that scan read it, in Melbourne time
            error text,
            kind text not null,        -- empty for a photo; else what made the file
            primary key (source, path_then)
        );
        create index if not exists earlier_place_path on earlier(place, path);
        create index if not exists earlier_hash on earlier(hash);
        create table if not exists imports (
            source text primary key, file text, imported text, rows integer, bytes integer
        );
        -- The running list: what is in each place, as last read.
        create table if not exists files (
            place text not null,       -- nas, or the name of a drive
            path text not null,        -- the path inside the place
            size integer,
            modified real,             -- when the file was last modified
            hash text,                 -- SHA-256, or empty if it could not be read
            origin text,               -- read, or the earlier scan the fingerprint was taken from
            read_at text,
            error text,
            present integer not null default 1,   -- 0: it was there at an earlier read and has gone
            primary key (place, path)
        );
        create index if not exists files_hash on files(hash);
        -- One row for each place that has been read, kept up to date while a read runs.
        create table if not exists places (
            name text primary key, folder text, state text, started text, updated text, finished text,
            found integer, done integer, trusted integer, kept integer, read_now integer,
            unreadable integer, gone integer, bytes_read integer, left_out text, reading text
        );
        -- The last compare of each drive with the NAS, and the files it found not on the NAS.
        create table if not exists compares (
            place text primary key, compared text, nas_read text, place_read text,
            on_nas integer, on_nas_bytes integer, not_on_nas integer, not_on_nas_bytes integer,
            different integer, different_bytes integer, empty integer
        );
        create table if not exists not_on_nas (
            place text not null, path text not null, size integer, hash text,
            copies integer,            -- how many times this same file is on the drive
            primary key (place, path)
        );
        -- Each check of fingerprints taken from the earlier scans against the files as they read now.
        create table if not exists rechecks (
            started text, finished text, reused integer, checked integer, matched integer,
            differed integer, changed integer, unreadable integer, bytes_read integer
        );
    """)
    return c


# ---- the earlier scans -------------------------------------------------------

def source_rows(e):
    f = os.path.join(SCANS, e['file'])
    if not os.path.exists(f):
        sys.exit('STOPPED: ' + f + ' is not there. Is the NAS on, and the earlier scans folder given to this service?')
    # Read-only and without locking: the scans are on a read-only link.
    s = sqlite3.connect('file:' + f + '?mode=ro&immutable=1', uri=True)
    q = 'select path, hash, size, ' + e['date'] + ', ' + (e['error'] or 'null') + ' from files'
    rows = s.execute(q).fetchall()
    s.close()
    return rows


def cmd_import():
    c = catalogue()
    for e in EARLIER:
        if c.execute('select 1 from imports where source=?', (e['source'],)).fetchone():
            print(e['source'] + ': already in the catalogue, left as it is')
            continue
        rows = source_rows(e)
        out = []
        for path, h, size, scanned, error in rows:
            inside = path[len(e['root']):] if path.startswith(e['root']) else path.lstrip('/')
            out.append((e['source'], e['place'], inside, path, size, h, scanned, error, kind_of(path)))
        with c:
            c.executemany('insert into earlier values (?,?,?,?,?,?,?,?,?)', out)
            c.execute('insert into imports values (?,?,?,?,?)',
                      (e['source'], e['file'], now(), len(out), sum(r[4] or 0 for r in out)))
        print(e['source'] + ': ' + n(len(out)) + ' rows brought in')
    safe_copy(c)
    cmd_status(c)


def cmd_check_import():
    # Row for row: the same count, the same total size and the same fingerprints as each scan.
    c = catalogue()
    bad = 0
    for e in EARLIER:
        if not c.execute('select 1 from imports where source=?', (e['source'],)).fetchone():
            print('NOT IMPORTED  ' + e['source'])
            bad += 1
            continue
        rows = source_rows(e)
        theirs = (len(rows), sum(r[2] or 0 for r in rows), len(set(r[1] for r in rows if r[1])))
        got = c.execute('select count(*), coalesce(sum(size),0), count(distinct hash) from earlier where source=?',
                        (e['source'],)).fetchone()
        ours = (got[0], got[1], got[2])
        same = theirs == ours
        bad += not same
        print(('WHOLE  ' if same else 'DIFFERENT  ') + e['source'] + ': ' + n(ours[0]) + ' rows'
              + ('' if same else '  (the scan has ' + str(theirs) + ', the catalogue ' + str(ours) + ')'))
    print('The earlier scans are in the catalogue whole.' if not bad else 'NOT WHOLE: ' + str(bad) + ' of ' + str(len(EARLIER)))
    sys.exit(1 if bad else 0)


# ---- reading a place ---------------------------------------------------------

def fingerprint(path, size):
    # The SHA-256 of a file, read a megabyte at a time (as dedupe_v4.py did, November 2025).
    # Returns the fingerprint, or why there is none, and how many bytes were read.
    h = hashlib.sha256()
    got = 0
    try:
        with open(path, 'rb') as f:
            for block in iter(lambda: f.read(1048576), b''):
                h.update(block)
                got += len(block)
    except FileNotFoundError:
        return None, 'it had gone by the time it came to be read', got
    except PermissionError:
        return None, 'this service is not allowed to read it', got
    except OSError as e:
        return None, 'it could not be read: ' + str(e), got
    if got == 0:
        return None, 'the file is empty', 0
    if got != size:
        return None, 'only ' + n(got) + ' of ' + n(size) + ' bytes could be read', got
    return h.hexdigest(), None, got


def when(text):
    # An earlier scan wrote its times in Melbourne time, with no zone. So does this server.
    try:
        return datetime.datetime.fromisoformat(text).timestamp()
    except (TypeError, ValueError):
        return 0


def folder_of(place):
    return NAS if place == 'nas' else os.path.join(DRIVES, place)


def list_place(folder):
    # Every file in the folder, with its size and when it was modified. Nothing is opened yet.
    files, left, bad = [], collections.Counter(), []
    for d, dirs, names in os.walk(folder, onerror=lambda e: bad.append((e.filename, str(e)))):
        keep = []
        for x in sorted(dirs):
            why = LEFT_OUT.get(x) or ('made by a Mac' if x.startswith('.HFS+ Private') else None)
            if lightroom_cache(x):
                left['Lightroom preview folders (a cache Lightroom makes for itself and can remake)'] += 1
            elif why:
                left['folders called ' + x.strip() + ' (' + why + ')'] += 1
            else:
                keep.append(x)
        dirs[:] = keep
        for name in sorted(names):
            if kind_of(name):
                left['files made by a Mac or Windows'] += 1
                continue
            full = os.path.join(d, name)
            try:
                st = os.lstat(full)
            except OSError as e:
                bad.append((full, str(e)))
                continue
            if not stat.S_ISREG(st.st_mode):
                left['links and other things that are not files'] += 1
                continue
            files.append((os.path.relpath(full, folder), st.st_size, st.st_mtime))
    return files, left, bad


def cmd_read(place):
    c = catalogue()
    folder = folder_of(place)
    try:
        there = os.path.isdir(folder) and bool(os.listdir(folder))
    except OSError:
        there = False
    if not there:
        sys.exit('STOPPED: ' + place + ' is not there, or is empty.'
                 + (' Is the NAS on?' if place == 'nas' else ' Open the drive first: sudo drives open. Its name is shown by: drives list'))
    was = c.execute('select state, updated from places where name=?', (place,)).fetchone()
    if was and was['state'] == 'reading' and time.time() - when(was['updated']) < 120:
        sys.exit('STOPPED: ' + place + ' is already being read. sudo dedupe progress')
    os.makedirs(os.path.join(DATA, 'log'), exist_ok=True)
    log = open(os.path.join(DATA, 'log', 'read-' + place + '.log'), 'a')

    def say(text):
        print(text, flush=True)
        log.write(now() + '  ' + text + chr(10))
        log.flush()

    say('Reading ' + place + ': listing what is there')
    with c:
        c.execute('insert or replace into places(name, folder, state, started, updated) values (?,?,?,?,?)',
                  (place, folder, 'reading', now(), now()))
    files, left, bad = list_place(folder)
    left_out = '; '.join(n(v) + ' ' + k for k, v in sorted(left.items()))
    say(n(len(files)) + ' files found' + ('. Left out: ' + left_out if left_out else ''))
    for path, why in bad:
        say('COULD NOT BE LOOKED IN: ' + str(path) + ' (' + why + ')')
    early = {}
    for r in c.execute("select path, size, hash, scanned, source from earlier where place=? and kind='' and hash is not null and hash<>''", (place,)):
        early[r['path']] = r
    mine = {r['path']: r for r in c.execute('select path, size, modified, hash, origin from files where place=?', (place,))}
    count = collections.Counter()
    state = dict(batch=[], still=[], bytes=0, row=0, last_save=time.time(), last_say=time.time(), began=time.time(), reading='')

    def save(final_state=None, finished=None):
        with c:
            c.executemany('insert or replace into files values (?,?,?,?,?,?,?,?,1)', state['batch'])
            c.executemany('update files set present=1 where place=? and path=?', state['still'])
            c.execute('update places set state=coalesce(?, state), updated=?, finished=?, found=?, done=?, trusted=?, kept=?, '
                      'read_now=?, unreadable=?, gone=?, bytes_read=?, left_out=?, reading=? where name=?',
                      (final_state, now(), finished, len(files), state['row'], count['trusted'], count['kept'], count['read'],
                       count['unreadable'] + len(bad), count['gone'], state['bytes'], left_out, state['reading'], place))
        state['batch'], state['still'] = [], []
        state['last_save'] = time.time()

    def stop(*a):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, stop)
    test_stop = int(os.environ.get('DEDUPE_TEST_STOP_AFTER', '0'))   # used only by the test of carrying on
    in_a_row = 0
    try:
        for rel, size, modified in files:
            state['row'] += 1
            state['reading'] = rel
            m = mine.get(rel)
            e = early.get(rel)
            if m and m['hash'] and m['size'] == size and m['modified'] is not None and abs(m['modified'] - modified) < 1:
                count['kept'] += 1                      # unchanged since this service last read it
                state['still'].append((place, rel))
            elif e and e['size'] == size and modified < when(e['scanned']) - DAY:
                count['trusted'] += 1                   # unchanged since an earlier scan: its fingerprint is reused
                state['batch'].append((place, rel, size, modified, e['hash'], 'earlier scan: ' + e['source'], now(), None))
            else:
                h, why, got = fingerprint(os.path.join(folder, rel), size)
                state['bytes'] += got
                if why:
                    count['unreadable'] += 1
                    say('COULD NOT BE READ: ' + rel + ' (' + why + ')')
                    in_a_row += (why != 'the file is empty')
                else:
                    count['read'] += 1
                    in_a_row = 0
                state['batch'].append((place, rel, size, modified, h, 'read', now(), why))
            if in_a_row >= STOP_AFTER:
                save('stopped')
                say('STOPPED: ' + str(STOP_AFTER) + ' files in a row could not be read. The drive or the NAS has probably gone. '
                    'Run it again to carry on.')
                sys.exit(1)
            if test_stop and state['row'] >= test_stop:
                raise KeyboardInterrupt
            if len(state['batch']) + len(state['still']) >= 500 or time.time() - state['last_save'] > 15:
                save()
            if time.time() - state['last_say'] > 60:
                state['last_say'] = time.time()
                gb = state['bytes'] / 1e9
                say('  ' + n(state['row']) + ' of ' + n(len(files)) + ' files, ' + format(gb, ',.1f') + ' GB read, '
                    + format(state['bytes'] / 1e6 / (time.time() - state['began'] + 0.01), ',.0f') + ' MB a second')
    except KeyboardInterrupt:
        save('stopped')
        say('STOPPED at ' + n(state['row']) + ' of ' + n(len(files)) + ' files, because it was asked to. Run it again to carry on.')
        sys.exit(1)
    listed = set(f[0] for f in files)
    gone = [(place, p) for p, r in mine.items() if p not in listed]
    with c:
        c.executemany('update files set present=0 where place=? and path=? and present=1', gone)
    count['gone'] = c.execute('select count(*) from files where place=? and present=0', (place,)).fetchone()[0]
    save('finished', now())
    safe_copy(c)
    say(place + ': finished')
    say('  ' + n(len(files)) + ' files found')
    say('  ' + n(count['trusted']) + ' unchanged since an earlier scan, fingerprint reused')
    say('  ' + n(count['kept']) + ' unchanged since the last read here')
    say('  ' + n(count['read']) + ' read now (' + format(state['bytes'] / 1e9, ',.1f') + ' GB)')
    say('  ' + n(count['unreadable']) + ' could not be read' + (', named above' if count['unreadable'] else ''))
    say('  ' + n(len(bad)) + ' folders could not be looked in' + (', named above' if bad else ''))
    say('  ' + n(count['gone']) + ' on the list from before and no longer there')
    if left_out:
        say('  left out: ' + left_out)


def cmd_progress(c=None):
    c = c or catalogue()
    rows = c.execute('select * from places order by started').fetchall()
    if not rows:
        print('Nothing has been read yet: sudo dedupe read nas')
    for r in rows:
        line = r['name'] + ': ' + (r['state'] or '')
        if r['state'] == 'reading' and r['found'] is None:
            line = r['name'] + ': listing what is there, since ' + (r['started'] or '')
        elif r['state'] == 'reading' and time.time() - when(r['updated']) > 120:
            line = r['name'] + ': was being read, and has gone quiet since ' + (r['updated'] or '')
        if r['state'] == 'finished':
            line += ' ' + (r['finished'] or '')
        print(line)
        if r['found'] is not None:
            print('    ' + n(r['done']) + ' of ' + n(r['found']) + ' files: ' + n(r['trusted']) + ' reused from an earlier scan, '
                  + n(r['kept']) + ' unchanged since last read, ' + n(r['read_now']) + ' read (' + format((r['bytes_read'] or 0) / 1e9, ',.1f') + ' GB), '
                  + n(r['unreadable']) + ' could not be read, ' + n(r['gone']) + ' gone')
        if r['state'] == 'reading' and r['reading']:
            print('    now at: ' + r['reading'] + '   (as of ' + (r['updated'] or '') + ')')
        if r['state'] == 'stopped':
            print('    stopped part way. sudo dedupe read ' + r['name'] + ' carries on where it left off')


def cmd_status(c=None):
    c = c or catalogue()
    print()
    print('The earlier scans')
    any_rows = False
    for r in c.execute("""select source, place, count(*) n, sum(kind='') photos, sum(kind='made by the NAS') nas,
                       sum(kind='made by a Mac or Windows') mac, sum(hash is null or hash='') unread
                       from earlier group by source order by min(scanned)"""):
        any_rows = True
        print('  ' + r['source'] + '  (' + r['place'] + ')')
        print('      ' + n(r['n']) + ' rows: ' + n(r['photos']) + ' files, '
              + n(r['nas']) + ' made by the NAS, ' + n(r['mac']) + ' made by a Mac or Windows, '
              + n(r['unread']) + ' not read then')
    if not any_rows:
        print('  none brought in yet: sudo dedupe import')
    print()
    print('The running list')
    any_rows = False
    for r in c.execute("""select place, sum(present) there, sum(present and hash is not null) known, sum(present and hash is null) unread,
                       sum(case when present then size else 0 end) bytes, sum(not present) gone from files group by place order by place"""):
        any_rows = True
        print('  ' + r['place'] + ': ' + n(r['there']) + ' files, ' + format((r['bytes'] or 0) / 1e9, ',.1f') + ' GB. '
              + n(r['known']) + ' with a fingerprint, ' + n(r['unread']) + ' without, ' + n(r['gone']) + ' gone since an earlier read')
    if not any_rows:
        print('  nothing read yet: sudo dedupe read nas')
    else:
        print()
        cmd_progress(c)


def size_text(b):
    b = b or 0
    for unit, d in (('TB', 1e12), ('GB', 1e9), ('MB', 1e6), ('KB', 1e3)):
        if b >= d:
            return format(b / d, ',.1f') + ' ' + unit
    return n(b) + ' bytes'


def cmd_compare(place):
    # Sets a drive's list against the NAS list, by fingerprint (the matching of the earlier
    # scripts). It reads the catalogue only: neither the NAS nor the drive is touched.
    c = catalogue()
    if place == 'nas':
        sys.exit('STOPPED: a drive is compared with the NAS. Give the name of a drive: sudo dedupe compare <drive>')
    done = {}
    for name in ('nas', place):
        r = c.execute('select state, finished from places where name=?', (name,)).fetchone()
        if not r:
            sys.exit('STOPPED: ' + name + ' has not been read yet. sudo dedupe read ' + name)
        if r['state'] != 'finished':
            sys.exit('STOPPED: the read of ' + name + ' has not finished (it is ' + (r['state'] or 'not known')
                     + '). To see how far it has got: sudo dedupe progress')
        done[name] = r['finished']
    nas = set(r[0] for r in c.execute('select hash from files where place=? and present=1 and hash is not null', ('nas',)))
    on = on_bytes = off = off_bytes = empty = 0
    different = {}
    rows = []
    for r in c.execute('select path, size, hash from files where place=? and present=1 order by path', (place,)):
        if r['hash'] is None:
            empty += 1
        elif r['hash'] in nas:
            on += 1
            on_bytes += r['size'] or 0
        else:
            off += 1
            off_bytes += r['size'] or 0
            different.setdefault(r['hash'], [r['size'] or 0, 0])[1] += 1
            rows.append((place, r['path'], r['size'], r['hash']))
    different_bytes = sum(v[0] for v in different.values())
    with c:
        c.execute('delete from not_on_nas where place=?', (place,))
        c.executemany('insert into not_on_nas(place, path, size, hash, copies) values (?,?,?,?,?)',
                      [row + (different[row[3]][1],) for row in rows])
        c.execute('insert or replace into compares values (?,?,?,?,?,?,?,?,?,?,?)',
                  (place, now(), done['nas'], done[place], on, on_bytes, off, off_bytes, len(different), different_bytes, empty))
    print()
    print(place + ' compared with the NAS')
    print('  (the NAS as read ' + (done['nas'] or '') + '; ' + place + ' as read ' + (done[place] or '') + ')')
    print()
    print('    Already on the NAS'.ljust(30) + n(on).rjust(9) + ' files' + size_text(on_bytes).rjust(12))
    print('    Not on the NAS'.ljust(30) + n(off).rjust(9) + ' files' + size_text(off_bytes).rjust(12))
    print('      of those, different'.ljust(30) + n(len(different)).rjust(9) + ' files' + size_text(different_bytes).rjust(12))
    print('    Empty, so not compared'.ljust(30) + n(empty).rjust(9) + ' files')
    if off > len(different):
        print('    (' + n(off - len(different)) + ' of the files not on the NAS are further copies of a file already counted)')
    if off:
        folders = {}
        types = {}
        for _, path, size, _ in rows:
            parts = path.split('/')
            f = '/'.join(parts[:min(2, len(parts) - 1)]) or '(the top of the drive)'
            folders.setdefault(f, [0, 0])
            folders[f][0] += 1
            folders[f][1] += size or 0
            t = os.path.splitext(path)[1].lower() or '(no ending)'
            types[t] = types.get(t, 0) + 1
        print()
        print('  Not on the NAS, by folder, biggest first')
        order = sorted(folders.items(), key=lambda kv: (-kv[1][1], kv[0]))
        for f, (count, size) in order[:15]:
            print('    ' + n(count).rjust(7) + ' files' + size_text(size).rjust(12) + '   ' + f)
        if len(order) > 15:
            print('    and ' + n(len(order) - 15) + ' more folders, ' + size_text(sum(v[1] for _, v in order[15:])) + ' between them')
        print()
        print('  By type: ' + ', '.join(n(v) + ' ' + k for k, v in sorted(types.items(), key=lambda kv: (-kv[1], kv[0]))[:10]))
        print()
        print('  The full list is kept in the catalogue.')
    safe_copy(c)
    rewrite_pages(c)


def cmd_recheck(count):
    # Reads again a random lot of the NAS files whose fingerprint was taken from an earlier
    # scan, not read here, and sets each against the fingerprint on the list. It changes
    # nothing: not the NAS, and not the list. A fingerprint that differs is named.
    c = catalogue()
    r = c.execute('select state from places where name=?', ('nas',)).fetchone()
    if not r or r['state'] != 'finished':
        sys.exit('STOPPED: the read of the NAS has not finished. sudo dedupe progress')
    rows = c.execute('select path, size, modified, hash, origin from files where place=? and present=1 '
                     'and hash is not null and origin like ? order by path', ('nas', 'earlier scan:%')).fetchall()
    if not rows:
        print('No fingerprint on the NAS list was taken from an earlier scan, so there is nothing to check.')
        return
    try:
        if not os.listdir(NAS):
            raise OSError
    except OSError:
        sys.exit('STOPPED: the Photos folder is not there, or is empty. Is the NAS on?')
    picked = random.sample(rows, min(count, len(rows)))
    os.makedirs(os.path.join(DATA, 'log'), exist_ok=True)
    log = open(os.path.join(DATA, 'log', 'recheck-nas.log'), 'a')

    def say(text, show=True):
        if show:
            print(text, flush=True)
        log.write(now() + '  ' + text + chr(10))
        log.flush()

    started = now()
    say('Checking ' + n(len(picked)) + ' of the ' + n(len(rows)) + ' fingerprints taken from the earlier scans, picked at random')
    matched = differed = changed = unreadable = read_bytes = 0
    by_source = {}
    for i, f in enumerate(picked, 1):
        full = os.path.join(NAS, f['path'])
        src = by_source.setdefault(f['origin'][len('earlier scan: '):], [0, 0])
        src[0] += 1
        try:
            st = os.lstat(full)
        except OSError:
            st = None
        if st is None:
            changed += 1
            say('NO LONGER THERE: ' + f['path'])
        elif st.st_size != f['size'] or abs(st.st_mtime - (f['modified'] or 0)) > 1:
            changed += 1
            say('CHANGED SINCE THE READ, so not compared: ' + f['path'])
        else:
            got, why, did = fingerprint(full, f['size'])
            read_bytes += did
            if got is None:
                unreadable += 1
                say('COULD NOT BE READ: ' + f['path'] + ' (' + why + ')')
            elif got == f['hash']:
                matched += 1
                src[1] += 1
                say('matches: ' + f['path'], show=False)
            else:
                differed += 1
                say('DOES NOT MATCH: ' + f['path'] + '  (the list has ' + f['hash'][:12] + ', the file now reads ' + got[:12] + ')')
        if i % 50 == 0 and i < len(picked):
            print('  ' + n(i) + ' of ' + n(len(picked)) + ' checked, ' + size_text(read_bytes) + ' read', flush=True)
    with c:
        c.execute('insert into rechecks values (?,?,?,?,?,?,?,?,?)',
                  (started, now(), len(rows), len(picked), matched, differed, changed, unreadable, read_bytes))
    say('')
    say(n(len(picked)) + ' checked, ' + size_text(read_bytes) + ' read again')
    say('    ' + n(matched) + ' match the fingerprint on the list')
    say('    ' + n(differed) + ' do not match')
    say('    ' + n(changed) + ' changed or went since the read, so were not compared')
    say('    ' + n(unreadable) + ' could not be read')
    for name, (asked, ok) in sorted(by_source.items()):
        say('    from the ' + name + ': ' + n(asked) + ' checked, ' + n(ok) + ' match')
    if differed:
        say('NOT ALL MATCH. The ones that do not are named above. The list has not been changed.')
    elif matched == len(picked):
        say('EVERY ONE MATCHES.')
    else:
        say('Every one that could be compared matches. The ones that could not are named above.')
    safe_copy(c)
    sys.exit(1 if differed else 0)


def rewrite_pages(c):
    # The pages show what the catalogue holds, so they are written again when a compare changes it.
    # A fault here never fails the compare.
    try:
        import view
        view.write_pages(c)
    except Exception as e:
        print('The pages were not written again (' + (str(e) or type(e).__name__) + '). sudo dedupe view pages')


def safe_copy(c):
    # A copy the nightly backup can take safely, made with SQLite itself (README, Backup).
    d = os.path.join(DATA, 'backup')
    os.makedirs(d, exist_ok=True)
    tmp = os.path.join(d, 'catalogue.db.new')
    if os.path.exists(tmp):
        os.remove(tmp)
    b = sqlite3.connect(tmp)
    c.backup(b)
    b.close()
    os.replace(tmp, os.path.join(d, 'catalogue.db'))


if __name__ == '__main__':
    what = sys.argv[1] if len(sys.argv) > 1 else 'status'
    if what == 'import':
        cmd_import()
    elif what == 'check-import':
        cmd_check_import()
    elif what == 'read' and len(sys.argv) > 2:
        cmd_read(sys.argv[2])
    elif what == 'compare' and len(sys.argv) > 2:
        cmd_compare(sys.argv[2])
    elif what == 'recheck':
        cmd_recheck(int(sys.argv[2]) if len(sys.argv) > 2 and sys.argv[2].isdigit() else 500)
    elif what == 'progress':
        cmd_progress()
    elif what == 'status':
        cmd_status()
    elif what == 'view':
        import view
        c = catalogue()
        view.cmd_view(c, only_pages=len(sys.argv) > 2 and sys.argv[2] == 'pages')
        safe_copy(c)
    elif what == 'act':
        try:
            import bring
        except ImportError:
            sys.exit('STOPPED: presses are acted on only in the run that is given the inbox for writing: sudo dedupe act')
        c = catalogue()
        bring.cmd_act(c)
        safe_copy(c)
    else:
        sys.exit('Usage: dedupe import | check-import | read <place> | compare <drive> | recheck [how many] | progress | status | view [pages] | act')
