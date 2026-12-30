#!/usr/bin/env python3
# De-dupe: a running list of what is in the Photos folder on the NAS, so a drive
# can be checked against it quickly. docs/de-dupe.md.
# It only reads photos. It never changes, moves or deletes one.
#
#   dedupe.py import         bring in the earlier scans, whole
#   dedupe.py check-import   prove the earlier scans are in the catalogue, row for row
#   dedupe.py status         what the catalogue holds
import collections, datetime, os, sqlite3, sys

DATA = os.environ.get('DEDUPE_DATA', '/data')
SCANS = os.environ.get('DEDUPE_SCANS', '/nas/scans')
CATALOGUE = os.path.join(DATA, 'catalogue.db')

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


def catalogue():
    os.makedirs(DATA, exist_ok=True)
    c = sqlite3.connect(CATALOGUE, timeout=30)
    c.row_factory = sqlite3.Row
    c.executescript('''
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
    ''')
    return c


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
        print(e['source'] + ': ' + format(len(out), ',') + ' rows brought in')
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
        print(('WHOLE  ' if same else 'DIFFERENT  ') + e['source'] + ': ' + format(ours[0], ',') + ' rows'
              + ('' if same else '  (the scan has ' + str(theirs) + ', the catalogue ' + str(ours) + ')'))
    print('The earlier scans are in the catalogue whole.' if not bad else 'NOT WHOLE: ' + str(bad) + ' of ' + str(len(EARLIER)))
    sys.exit(1 if bad else 0)


def cmd_status(c=None):
    c = c or catalogue()
    print()
    print('The earlier scans')
    any_rows = False
    for r in c.execute("""select source, place, count(*) n, sum(kind='') photos, sum(kind='made by the NAS') nas, sum(kind='made by a Mac or Windows') mac, sum(hash is null or hash='') unread from earlier group by source order by min(scanned)"""):
        any_rows = True
        print('  ' + r['source'] + '  (' + r['place'] + ')')
        print('      ' + format(r['n'], ',') + ' rows: ' + format(r['photos'], ',') + ' files, '
              + format(r['nas'], ',') + ' made by the NAS, ' + format(r['mac'], ',') + ' made by a Mac or Windows, '
              + format(r['unread'], ',') + ' not read then')
    if not any_rows:
        print('  none brought in yet: sudo dedupe import')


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
    elif what == 'status':
        cmd_status()
    else:
        sys.exit('Usage: dedupe import | check-import | status')
