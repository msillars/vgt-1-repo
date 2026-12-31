#!/usr/bin/env python3
# De-dupe, the view: small pictures of what a drive holds that the NAS does not, and
# the pages that show them. docs/de-dupe.md, View.
# It writes plain files into the service's own data folder (page/). A second small
# service, de-dupe-view, is given that folder only, read-only, and serves it through
# the web server. Nothing here changes a photo, the NAS or a drive.
#
#   dedupe.py view          make the pictures still to be made for each drive in the dock, then write the pages
#   dedupe.py view pages    write the pages only
#
# A drive's page is in four parts, masters first (31 Dec 2026): masters not on the NAS; needs my
# eye; made from a master; not counted as photos. A master is a camera raw or DNG. sort() says
# which part each file is in, and is the one place that does.
#
# Each group on the pages can be pressed: Bring in, Leave behind, Undo (31 Dec 2026). A group is
# the masters, or the files that need an eye, in one real folder of the drive; and all the masters
# on a drive are one more. A press is a small form. The view service writes it down (press.py)
# and the run it starts acts on it (bring.py). The pages only say what the catalogue holds.
import collections, datetime, hashlib, html, io, os, struct, time, urllib.parse

DATA = os.environ.get('DEDUPE_DATA', '/data')
DRIVES = os.environ.get('DEDUPE_DRIVES', '/drives')
PAGE = os.path.join(DATA, 'page')
PICTURES = os.path.join(PAGE, 'pictures')
SIZE = 640               # the longest side of a small picture, in pixels
SHOWN = 5                # pictures shown for a group on the drive's page; the rest are behind a count

# How a file gets its kind: by its type (Matthew, 30 Dec 2026). A sidecar file (XMP, THM)
# follows the photo or film of the same name beside it.
RAW = {'.cr2', '.cr3', '.crw', '.dng', '.nef', '.arw', '.raf', '.orf', '.rw2', '.pef', '.srw'}
IMAGE = {'.jpg', '.jpeg', '.tif', '.tiff', '.png', '.psd', '.heic', '.gif', '.bmp', '.thm'}
SIDECAR = {'.xmp', '.thm'}
KINDS = {
    'Music': {'.mp3', '.m4a', '.flac', '.wav', '.aif', '.aiff', '.aac', '.ogg', '.wma', '.m4p'},
    'Films': {'.mov', '.mp4', '.m4v', '.avi', '.mkv', '.mpg', '.mpeg', '.wmv', '.mts'},
    'Work': {'.doc', '.docx', '.xls', '.xlsx', '.ppt', '.pptx', '.pdf', '.pages', '.numbers', '.key', '.rtf', '.txt', '.odt'},
}
ORDER = ['Photos', 'Music', 'Films', 'Work', 'Other']
MAKEABLE = RAW | (IMAGE - {'.psd', '.heic'})


def ext_of(path):
    return os.path.splitext(path)[1].lower()


def plain_kind(ext):
    if ext in RAW or ext in IMAGE:
        return 'Photos'
    for k, exts in KINDS.items():
        if ext in exts:
            return k
    return 'Other'


def kinds_for(paths):
    # The kind of each path, given every path on the drive (so a sidecar finds what it sits beside).
    beside = collections.defaultdict(set)
    for p in paths:
        e = ext_of(p)
        if e not in SIDECAR:
            beside[os.path.splitext(p)[0].lower()].add(plain_kind(e))
    out = {}
    for p in paths:
        e = ext_of(p)
        if e in SIDECAR:
            b = beside.get(os.path.splitext(p)[0].lower(), set())
            out[p] = 'Photos' if 'Photos' in b else 'Films' if 'Films' in b else ('Photos' if e == '.thm' else 'Other')
        else:
            out[p] = plain_kind(e)
    return out

# ---- the four parts ----------------------------------------------------------
# What a master is, for de-dupe (Matthew, 31 Dec 2026): a camera raw or DNG. A JPG, TIF, PSD or
# HEIC with no raw of its name on the drive or the NAS might be a master and needs his eye; with
# one, it was made from a master. A DNG inside a Lightroom folder (one ending .lrdata) is not a
# master: it is a Smart Preview, named by a code, and is counted only.
PIC = {'.jpg', '.jpeg', '.tif', '.tiff', '.psd', '.heic'}
EDIT = {'.tif', '.tiff', '.psd'}       # made from a master by editing it, not by exporting it
GRAPHIC = {'.png', '.gif', '.bmp'}
ALL = 'All masters'                    # the one group that is every master on a drive
PART_ORDER = {'masters': 0, 'eye': 1, 'made': 2, 'not': 3}
NOT_ORDER = ['Lightroom Smart Previews', 'Other Lightroom files', 'Pieces of a disk image',
             'Graphics (PNG, GIF, BMP)', 'Music', 'Films', 'Work', 'Other']
MADE = 'Made from a master'


def in_lightroom(path):
    return '.lrdata/' in path.lower()


def in_disk_image(path):
    return '.sparsebundle/' in path.lower()


def stem_of(path):
    return os.path.splitext(os.path.basename(path))[0].lower()


def folder_of(path):
    # The folder a file is actually in, however deep.
    return os.path.dirname(path) or '(the top of the drive)'


def key_of(part, folder):
    # The name a group is known by: on the page, in a decision, and in the log of presses.
    return ('Masters: ' if part == 'masters' else 'Needs my eye: ') + folder


def nas_raws(c):
    # Every camera raw and DNG on the NAS, by its name without the ending.
    out = collections.defaultdict(list)
    for r in c.execute("select path, size, modified from files where place='nas' and present=1"):
        if ext_of(r[0]) in RAW and not in_lightroom(r[0]):
            out[stem_of(r[0])].append((r[0], r[1], r[2]))
    return out


def sort(c, place, nas=None):
    # Every different file on the drive that is not on the NAS, each in exactly one part.
    nas = nas_raws(c) if nas is None else nas
    on_drive = [r[0] for r in c.execute('select path from files where place=? and present=1', (place,))]
    raw_here = set(stem_of(p) for p in on_drive if ext_of(p) in RAW and not in_lightroom(p))
    film_here = set(os.path.splitext(p)[0].lower() for p in on_drive if ext_of(p) in KINDS['Films'])

    def has_raw(p):
        return stem_of(p) in raw_here or stem_of(p) in nas

    found, beside = [], {}
    for r in c.execute('select path, size, hash from not_on_nas where place=? order by path', (place,)).fetchall():
        p, e, what = r[0], ext_of(r[0]), None
        if in_lightroom(p):
            part, what = 'not', NOT_ORDER[0] if 'smart previews.lrdata/' in p.lower() else NOT_ORDER[1]
        elif in_disk_image(p):
            part, what = 'not', NOT_ORDER[2]
        elif e in SIDECAR:
            part = None                 # it goes where the file beside it goes: below
        elif e in RAW:
            part = 'masters'
        elif e in PIC:
            part = 'made' if has_raw(p) else 'eye'
        elif e in GRAPHIC:
            part, what = 'not', NOT_ORDER[3]
        else:
            part, what = 'not', plain_kind(e)
        if part in ('masters', 'eye'):
            b = os.path.splitext(p)[0].lower()
            if beside.get(b) != 'masters':
                beside[b] = part
        found.append([p, r[1] or 0, r[2], part, what])
    for f in found:
        if f[3] is None:
            b = os.path.splitext(f[0])[0].lower()
            if b in beside:
                f[3] = beside[b]        # a sidecar travels with its master, or with what needs an eye
            elif has_raw(f[0]):
                f[3] = 'made'           # its master is on the NAS already, or elsewhere on the drive
            elif b in film_here:
                f[3], f[4] = 'not', 'Films'
            else:
                f[3], f[4] = 'not', 'Other'
    out, seen = [], set()
    for p, size, h, part, what in sorted(found, key=lambda f: (PART_ORDER[f[3]], f[0])):
        if h in seen:
            continue                    # a further copy on this drive of a file already counted
        seen.add(h)
        out.append(dict(path=p, size=size, hash=h, part=part, what=what, folder=folder_of(p), sidecar=ext_of(p) in SIDECAR))
    return out


def members(c, place, key, items=None):
    # The files a group holds. All masters leaves out any folder of masters that was left behind.
    items = sort(c, place) if items is None else items
    if key == ALL:
        left = set(r[0] for r in c.execute("select folder from decisions where place=? and decision='leave behind'", (place,)))
        return [i for i in items if i['part'] == 'masters' and key_of('masters', i['folder']) not in left]
    return [i for i in items if i['part'] in ('masters', 'eye') and key_of(i['part'], i['folder']) == key]


def in_inbox(c):
    # The fingerprint of every file a Bring in has put in the inbox, from any drive.
    return set(r[0] for r in c.execute("select hash from brought where state='in the inbox'"))


def outstanding(c, place, key):
    # The files of a group that are not in the inbox yet.
    have = in_inbox(c)
    return [i for i in members(c, place, key) if i['hash'] not in have]


def n(x):
    return format(x or 0, ',')


def files(x):
    return '1 file' if x == 1 else n(x) + ' files'


def size_text(b):
    b = b or 0
    for unit, d in (('TB', 1e12), ('GB', 1e9), ('MB', 1e6), ('KB', 1e3)):
        if b >= d:
            return format(b / d, ',.1f') + ' ' + unit
    return n(b) + ' bytes'


def day(text):
    # 2026-12-30T17:50:05 as 30 Dec 2026
    try:
        d = datetime.datetime.fromisoformat(text)
        return str(d.day) + d.strftime(' %b %Y')
    except (TypeError, ValueError):
        return 'not known'


def day_time(text):
    try:
        d = datetime.datetime.fromisoformat(text)
        return str(d.day) + d.strftime(' %b %Y, ') + str((d.hour - 1) % 12 + 1) + d.strftime(':%M') + ('am' if d.hour < 12 else 'pm')
    except (TypeError, ValueError):
        return 'not known'


def capacity_text(b):
    # The size on the box: the nearest size drives are sold in.
    if not b:
        return ''
    sold = [120, 160, 250, 320, 500, 640, 750, 1000, 1500, 2000, 3000, 4000, 5000, 6000, 8000, 10000, 12000, 16000]
    g = min(sold, key=lambda s: abs(s * 1e9 - b))
    return (format(g / 1000, 'g') + ' TB') if g >= 1000 else (str(g) + ' GB')


def tables(c):
    c.executescript("""
        -- One row for each small picture made, or that could not be made, by the file's fingerprint.
        create table if not exists pictures (
            hash text primary key, state text, why text, made text, seconds real
        );
        -- What is known about a drive that the drive itself has to be plugged in to say.
        create table if not exists drives (
            name text primary key, capacity integer, seen text
        );
        -- The folders on the pages now, each with the mark a press carries.
        create table if not exists offered (
            token text primary key, place text, folder text
        );
        -- Every press written down by the view, by its line in that file, and what was done about it.
        create table if not exists presses (
            line integer primary key, at text, what text, token text, place text, folder text,
            outcome text, handled text
        );
        -- What has been decided for a folder: bring in, or leave behind. No row: not decided.
        create table if not exists decisions (
            place text not null, folder text not null, decision text, state text, said text, at text,
            total integer, done integer, bytes integer,
            primary key (place, folder)
        );
        -- Each file a Bring in dealt with: in the inbox (and where), or not brought in (and why).
        create table if not exists brought (
            place text not null, path text not null, hash text, size integer, state text, why text,
            at text, inbox_path text,
            primary key (place, path)
        );
        create index if not exists brought_hash on brought(hash);
    """)


def in_dock(name):
    try:
        return bool(os.listdir(os.path.join(DRIVES, name)))
    except OSError:
        return False


# ---- small pictures ----------------------------------------------------------

def picture_path(h):
    return os.path.join(PICTURES, h[:2], h + '.jpg')


def inside_raw(path):
    # A camera's original carries a full picture of itself, as a JPEG. In a CR2 (and other
    # originals laid out as a TIFF) the first list of tags says where it is and which way up.
    with open(path, 'rb') as f:
        head = f.read(8)
        if head[:2] not in (b'II', b'MM'):
            return None, 1
        e = '<' if head[:2] == b'II' else '>'
        if struct.unpack(e + 'H', head[2:4])[0] != 42:
            return None, 1
        f.seek(struct.unpack(e + 'I', head[4:8])[0])
        count = struct.unpack(e + 'H', f.read(2))[0]
        tags = {}
        for _ in range(min(count, 200)):
            tag, typ, cnt, val = struct.unpack(e + 'HHI4s', f.read(12))
            if cnt == 1 and typ == 3:
                tags[tag] = struct.unpack(e + 'H', val[:2])[0]
            elif cnt == 1 and typ == 4:
                tags[tag] = struct.unpack(e + 'I', val)[0]
        turn = tags.get(0x112) or 1
        where, length = tags.get(0x111), tags.get(0x117)
        if where and length and length < 60e6:
            f.seek(where)
            data = f.read(length)
            if data[:3] == b'\xff\xd8\xff':
                return data, turn
        return None, turn


def largest_jpeg_inside(path):
    # For an original not laid out that way: look for the pictures inside it and take the largest.
    from PIL import Image
    if os.path.getsize(path) > 150e6:
        return None
    with open(path, 'rb') as f:
        data = f.read()
    best, best_area, at, tried = None, 0, 0, 0
    while tried < 12:
        at = data.find(b'\xff\xd8\xff', at)
        if at < 0:
            break
        tried += 1
        try:
            im = Image.open(io.BytesIO(data[at:]))
            area = im.size[0] * im.size[1]
            if area > best_area:
                best, best_area = data[at:], area
        except Exception:
            pass
        at += 3
    return best


def make_picture(path, out):
    from PIL import Image, ImageOps, ImageCms
    ext = ext_of(path)
    turn = 1
    if ext in RAW:
        data, turn = inside_raw(path)
        if data is None:
            data = largest_jpeg_inside(path)
        if data is None:
            raise ValueError('no picture was found inside the original')
        im = Image.open(io.BytesIO(data))
    else:
        im = Image.open(path)
    im.draft('RGB', (SIZE * 2, SIZE * 2))      # a JPEG is opened at a smaller size straight away
    profile = im.info.get('icc_profile')
    if ext not in RAW:
        try:
            turn = im.getexif().get(0x112) or 1
        except Exception:
            turn = 1
    if im.mode not in ('RGB', 'L'):
        im = im.convert('RGB')
    im.thumbnail((SIZE, SIZE))
    if profile and im.mode == 'RGB':
        # Colours as they should look on a screen, when the file says what its colours are.
        try:
            im = ImageCms.profileToProfile(im, ImageCms.ImageCmsProfile(io.BytesIO(profile)),
                                           ImageCms.createProfile('sRGB'), outputMode='RGB')
        except Exception:
            pass
    spin = {3: Image.Transpose.ROTATE_180, 6: Image.Transpose.ROTATE_270, 8: Image.Transpose.ROTATE_90,
            2: Image.Transpose.FLIP_LEFT_RIGHT, 4: Image.Transpose.FLIP_TOP_BOTTOM}.get(turn)
    if spin is not None:
        im = im.transpose(spin)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    tmp = out + '.new'
    im.save(tmp, 'JPEG', quality=80)
    os.replace(tmp, out)


def make_pictures(c, say=print):
    made = already = 0
    failed = []
    began = time.time()
    for place in [r[0] for r in c.execute('select place from compares order by place')]:
        if not in_dock(place):
            continue
        st = os.statvfs(os.path.join(DRIVES, place))
        with c:
            c.execute('insert or replace into drives values (?,?,?)',
                      (place, st.f_blocks * st.f_frsize, datetime.datetime.now().isoformat(timespec='seconds')))
        # Pictures are made for the first three parts. What is not counted as photos is counted only.
        todo = {}
        for i in sort(c, place):
            if i['part'] != 'not' and ext_of(i['path']) in MAKEABLE:
                todo[i['hash']] = i['path']
        have = dict(c.execute('select hash, state from pictures').fetchall())
        wanted = [(h, p) for h, p in todo.items()
                  if not (have.get(h) == 'none' or (have.get(h) == 'made' and os.path.exists(picture_path(h))))]
        already += len(todo) - len(wanted)
        say(place + ': ' + n(len(todo)) + ' different pictures not on the NAS, ' + n(len(wanted)) + ' pictures to make')
        for i, (h, p) in enumerate(wanted, 1):
            t = time.time()
            try:
                make_picture(os.path.join(DRIVES, place, p), picture_path(h))
                row = (h, 'made', None)
                made += 1
            except Exception as e:
                why = 'it is not a picture this service can open' if 'cannot identify image' in str(e) else (str(e) or type(e).__name__)[:200]
                row = (h, 'none', why)
                failed.append((place, p, row[2]))
            with c:
                c.execute('insert or replace into pictures values (?,?,?,?,?)',
                          row + (datetime.datetime.now().isoformat(timespec='seconds'), round(time.time() - t, 2)))
            if i % 100 == 0:
                say('    ' + n(i) + ' of ' + n(len(wanted)))
    for place, p, why in failed:
        say('NO PICTURE: ' + place + ': ' + p + '  (' + why + ')')
    say(n(made) + ' pictures made in ' + format(time.time() - began, ',.0f') + ' seconds, '
        + n(already) + ' were there already, ' + n(len(failed)) + ' could not be made'
        + (', named above' if failed else ''))


# ---- what the pages say ------------------------------------------------------

def gather(c):
    # Everything the pages show, from the catalogue alone (and whether each drive is in the dock).
    places = [dict(r) for r in c.execute("select * from places where name<>'nas' order by started, name")]
    hashes = {p['name']: set(r[0] for r in c.execute(
        'select hash from files where place=? and present=1 and hash is not null', (p['name'],))) for p in places}
    nas = nas_raws(c)
    pics = dict(c.execute('select hash, state from pictures').fetchall())
    whys = dict(c.execute("select hash, why from pictures where state='none'").fetchall())
    cap = dict(c.execute('select name, capacity from drives').fetchall())
    decided = {(r['place'], r['folder']): dict(r) for r in c.execute('select * from decisions')}
    have = in_inbox(c)
    not_brought = {(r['place'], r['path']): r['why'] for r in c.execute("select place, path, why from brought where state='not brought in'")}
    drives = []
    for p in places:
        name = p['name']
        d = dict(name=name, dock=in_dock(name), state=p['state'], read=p['finished'], capacity=capacity_text(cap.get(name)),
                 time_machine='Backups.backupdb' in (p['left_out'] or ''), groups=[], all=None, made=None, nots=[],
                 parts=collections.Counter(), masters=0, compare=None, masters_missing=0, eye_missing=0, photos_missing=0, pending=0)
        rows = c.execute('select path, size, modified from files where place=? and present=1', (name,)).fetchall()
        kinds = kinds_for([r['path'] for r in rows])
        modified = {r['path']: r['modified'] for r in rows}
        d['files'] = len(rows)
        d['bytes'] = sum(r['size'] or 0 for r in rows)
        d['by_kind'] = collections.Counter(kinds.values())
        cmp_ = c.execute('select * from compares where place=?', (name,)).fetchone()
        if cmp_:
            d['compare'] = dict(cmp_)
            d['stale'] = cmp_['place_read'] != p['finished']
            groups, nots = {}, {}
            made = dict(name=MADE, files=0, bytes=0, edits=[], others=[], sidecars=0,
                        page='folder-' + name + '-' + hashlib.sha1(MADE.encode()).hexdigest()[:10] + '.html')
            for i in sort(c, name, nas):
                d['parts'][i['part']] += 1
                i['modified'] = modified.get(i['path'])
                i['picture'] = pics.get(i['hash']) == 'made' and os.path.exists(picture_path(i['hash']))
                i['why'] = whys.get(i['hash'])
                i['inbox'] = i['hash'] in have
                i['nas'] = nas.get(stem_of(i['path']), []) if i['part'] == 'masters' and not i['sidecar'] else []
                if i['part'] == 'not':
                    x = nots.setdefault(i['what'], [0, 0])
                    x[0] += 1
                    x[1] += i['size']
                elif i['part'] == 'made':
                    made['files'] += 1
                    made['bytes'] += i['size']
                    if i['sidecar']:
                        made['sidecars'] += 1
                    else:
                        made['edits' if ext_of(i['path']) in EDIT else 'others'].append(i)
                else:
                    key = key_of(i['part'], i['folder'])
                    f = groups.setdefault(key, dict(name=key, part=i['part'], folder=i['folder'], files=0, bytes=0,
                                                    types=collections.Counter(), items={}))
                    f['files'] += 1
                    f['bytes'] += i['size']
                    f['types'][ext_of(i['path'])] += 1
                    f['items'][i['hash']] = i
                    if i['part'] == 'masters' and not i['sidecar']:
                        d['masters'] += 1
            for f in groups.values():
                f['elsewhere'] = {o: sum(1 for h in f['items'] if h in hashes[o]) for o in hashes if o != name}
                f['elsewhere'] = {o: v for o, v in f['elsewhere'].items() if v}
                f['same_name'] = sum(1 for i in f['items'].values() if i['nas'])
                f['new_name'] = sum(1 for i in f['items'].values() if not i['nas'] and not i['sidecar'])
                f['page'] = 'folder-' + name + '-' + hashlib.sha1(f['name'].encode()).hexdigest()[:10] + '.html'
                f['token'] = token(name, f['name'])
                f['decision'] = decided.get((name, f['name']))
                f['failed'] = sorted((i['path'], not_brought[(name, i['path'])]) for i in f['items'].values() if (name, i['path']) in not_brought)
            # Masters before what needs an eye. In each: what is left behind last; folders holding a
            # master whose name the NAS does not have before the rest; then biggest first.
            d['groups'] = sorted(groups.values(), key=lambda f: (PART_ORDER[f['part']], where(f) == 'left behind',
                                                                 f['part'] == 'masters' and not f['new_name'], -f['bytes'], f['name']))
            masters = [f for f in d['groups'] if f['part'] == 'masters']
            if masters:
                taken = [f for f in masters if where(f) != 'left behind']
                a = dict(name=ALL, part='masters', all=True, folder=None, folders=len(taken), types=collections.Counter(),
                         items={h: i for f in taken for h, i in f['items'].items()}, elsewhere={}, same_name=0)
                for i in a['items'].values():
                    a['types'][ext_of(i['path'])] += 1
                a['same_name'] = sum(1 for i in a['items'].values() if i['nas'])
                a['page'] = 'folder-' + name + '-' + hashlib.sha1(ALL.encode()).hexdigest()[:10] + '.html'
                a['files'] = len(a['items'])
                a['bytes'] = sum(i['size'] for i in a['items'].values())
                a['token'] = token(name, ALL)
                a['decision'] = decided.get((name, ALL))
                a['failed'] = []
                d['all'] = a
            d['made'] = made
            d['nots'] = [(w, nots[w][0], nots[w][1]) for w in NOT_ORDER if w in nots]

            def waiting(f):
                if where(f) not in ('not decided', 'not brought in', 'part brought in'):
                    return 0
                return sum(1 for i in f['items'].values() if not i['inbox'])
            d['masters_missing'] = sum(waiting(f) for f in masters)
            d['eye_missing'] = sum(waiting(f) for f in d['groups'] if f['part'] == 'eye')
            d['photos_missing'] = d['masters_missing'] + d['eye_missing']
            d['pending'] = sum(1 for f in d['groups'] + ([d['all']] if d['all'] else []) if where(f) in ('asked', 'being brought in'))
        drives.append(d)
    return drives


def token(place, folder):
    # The mark a press carries for a group. It is not the group's name, so a press holds no text of anyone's.
    return hashlib.sha1((place + chr(10) + folder).encode()).hexdigest()[:16]


def where(f):
    # Where a group stands: not decided, asked, being brought in, in the inbox, part brought in,
    # not brought in, or left behind. In the inbox is said of the files themselves: a group is
    # there when every file of it is, whichever press or drive put them there.
    d = f.get('decision')
    s = d['state'] if d else None
    if s in ('asked', 'being brought in', 'left behind'):
        return s
    if f['items'] and all(i['inbox'] for i in f['items'].values()):
        return 'in the inbox'
    if s in ('part brought in', 'not brought in'):
        return s
    return 'not decided'


def presses_for(d, f):
    # The presses a group offers now. Bring in needs the drive in the dock. All masters is brought
    # in or not; to leave masters behind, leave their folder behind.
    w = where(f)
    if w in ('left behind', 'asked'):
        return ['undo']
    if w in ('not decided', 'not brought in', 'part brought in') and f['items']:
        return (['bring-in'] if d['dock'] else []) + (['leave-behind'] if w != 'part brought in' and not f.get('all') else [])
    return []


BUTTON = {'bring-in': 'Bring in', 'leave-behind': 'Leave behind', 'undo': 'Undo'}


def state_block(d, f, back):
    # What the page says about a group, and the presses it offers.
    w = where(f)
    dec = f.get('decision') or {}
    said = dec.get('said') or ''
    there = sum(1 for i in f['items'].values() if i['inbox'])
    if w == 'not decided':
        pill = '<span class="pill no">Not decided</span>'
        note = (n(there) + ' of ' + n(len(f['items'])) + ' in the inbox already.') if there else ''
    elif w == 'asked':
        pill, note = '<span class="pill now">Bring in: asked</span>', 'It starts by itself.'
    elif w == 'being brought in':
        pill = '<span class="pill now">Being brought in: ' + n(dec.get('done')) + ' of ' + n(dec.get('total')) + '</span>'
        note = 'This page says more as it goes.'
    elif w == 'in the inbox':
        pill = '<span class="pill ok">In the inbox and checked</span><span class="pill now">Not yet in Photos</span>'
        note = ((said + ' ' + day_time(dec.get('at')) + '. ') if dec.get('state') == 'in the inbox' and said else '') \
            + 'In the inbox on the NAS. Move it into Photos on the NAS; when the NAS has been read again it leaves this list.'
    elif w == 'part brought in':
        pill, note = '<span class="pill now">Part brought in</span>', said
    elif w == 'not brought in':
        pill, note = '<span class="pill now">Not brought in</span>', said
    else:
        pill, note = '<span class="pill no">Left behind</span>', 'Left on the drive on purpose, ' + day_time(dec.get('at')) + '.'
    forms = ''.join(
        '<form method="post" action="press"><input type="hidden" name="what" value="' + p + '">'
        '<input type="hidden" name="folder" value="' + f['token'] + '">'
        '<input type="hidden" name="from" value="' + esc(back) + '"><button>' + BUTTON[p] + '</button></form>'
        for p in presses_for(d, f))
    if not d['dock'] and w in ('not decided', 'not brought in', 'part brought in'):
        note = (note + ' ' if note else '') + 'To bring it in, plug the drive in.'
    return ('<div class="act"><div>' + pill + '</div>' + forms + '</div>'
            + ('<div class="mut">' + esc(note) + '</div>' if note else ''))


def types_text(types, most=4):
    out = [n(v) + ' ' + (k[1:].upper() if k else 'with no ending') for k, v in sorted(types.items(), key=lambda kv: (-kv[1], kv[0]))]
    return ', '.join(out[:most]) + (' and other types' if len(out) > most else '')


# ---- the pages ---------------------------------------------------------------

STYLE = """
body{font-family:Helvetica,Arial,sans-serif;font-size:15px;color:#1a1a1a;background:#f5f5f3;margin:0;padding:16px}
main{max-width:760px;margin:0 auto}
a{color:inherit}
h1{font-size:20px;font-weight:500;margin:10px 0}
.note{color:#555;font-size:13px;line-height:1.6}
.card{background:#fff;border:1px solid #ddd;border-radius:12px;padding:12px 14px;display:block;text-decoration:none}
.card.on{border-color:#777}
.mut{color:#666;font-size:13px}
.pill{font-size:12px;padding:2px 8px;border-radius:8px;display:inline-block;margin:2px 2px 0 0}
.ok{background:#e1f5ee;color:#085041}.now{background:#e6f1fb;color:#0c447c}.no{background:#eee;color:#555}
.th{aspect-ratio:3/2;background:#e8e8e6;border-radius:4px;display:flex;align-items:center;justify-content:center;color:#888;font-size:11px;overflow:hidden;text-decoration:none;text-align:center}
.th img{width:100%;height:100%;object-fit:cover;display:block}
.lab{font-weight:500;font-size:13px;color:#555;margin:20px 0 8px}
.row{display:flex;justify-content:space-between;gap:8px;padding:8px 0;border-top:1px solid #e5e5e5}
.tabs{display:flex;gap:8px;flex-wrap:wrap;margin:6px 0 14px}
.tabs a{background:#fff;border:1px solid #bbb;border-radius:8px;padding:6px 12px;text-decoration:none}
.tabs a.on{background:#ddd;border-color:#777}
.g6{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:6px;margin-top:10px}
.g4{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:10px;margin-top:10px}
.g4 .cap{font-size:11px;color:#666;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;margin-top:2px}
.drives{display:grid;grid-template-columns:repeat(auto-fill,minmax(210px,1fr));gap:10px}
.grid{display:grid;gap:12px}
.mono{font-family:Menlo,monospace;font-size:13px}
.steps span{white-space:nowrap}
.act{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:8px 0 2px}
.act form{margin:0}
.act button{font:inherit;font-size:14px;background:#fff;border:1px solid #777;border-radius:8px;padding:6px 14px;cursor:pointer}
.act button:active{background:#ddd}
"""


def esc(x):
    return html.escape(str(x))


def link(x):
    return urllib.parse.quote(x)


def shell(title, tab, body, again=False):
    tabs = ''.join('<a href="%s"%s>%s</a>' % (h, ' class="on"' if t == tab else '', t)
                   for t, h in (('In the dock', 'index.html'), ('On the shelf', 'shelf.html')))
    return ('<!doctype html>\n<!-- Written by the de-dupe service (view.py). Do not edit: it is written again from the catalogue. -->\n'
            '<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
            + ('<meta http-equiv="refresh" content="15">' if again else '')
            + '<title>' + esc(title) + '</title><style>' + STYLE + '</style></head><body><main>\n'
            '<div class="mut">De-dupe: are all originals and exports on the NAS? Bring in adds to the inbox on the NAS. '
            'Nothing here can change or remove what is already on the NAS.</div>\n'
            '<div class="tabs">' + tabs + '</div>\n' + body + '\n</main></body></html>\n')


def photos_pill(d):
    if d['state'] != 'finished':
        return '<span class="pill now">Being read, or stopped part way</span>'
    if not d['compare']:
        return '<span class="pill now">Photos: read, not compared yet</span>'
    if d['masters_missing']:
        return '<span class="pill now">Masters: ' + n(d['masters_missing']) + ' to bring in</span>'
    if d.get('pending'):
        return '<span class="pill now">Photos: being brought in</span>'
    if d['eye_missing']:
        return '<span class="pill now">Needs my eye: ' + n(d['eye_missing']) + '</span>'
    if d['groups']:
        return '<span class="pill now">Photos: decided, not yet all on the NAS</span>'
    return '<span class="pill ok">Masters: all on the NAS</span>'


def drive_card(d, chosen):
    kinds = ''.join('<span class="pill no">' + k + '</span>' for k in ORDER[1:4])
    if d['time_machine']:
        kinds += '<span class="pill no">Time Machine</span>'
    return ('<a class="card' + (' on' if d['name'] == chosen else '') + '" href="drive-' + link(d['name']) + '.html">'
            '<div style="font-weight:500">' + esc(d['name']) + '</div>'
            '<div class="mut">' + esc(', '.join(x for x in (d['capacity'], 'in the dock' if d['dock'] else 'on the shelf',
                                                             files(d['files'])) if x)) + '</div>'
            + photos_pill(d) + '<br>' + kinds + '</a>')


def stamp(ts):
    try:
        m = datetime.datetime.fromtimestamp(ts)
        return str(m.day) + m.strftime(' %b %Y')
    except (TypeError, ValueError, OSError):
        return ''


def thumb(i, big=False, mark=''):
    name = os.path.basename(i['path'])
    if i['picture']:
        src = 'pictures/' + i['hash'][:2] + '/' + i['hash'] + '.jpg'
        cell = '<a class="th" href="' + src + '" title="' + esc(name) + '"><img loading="lazy" src="' + src + '" alt="' + esc(name) + '"></a>'
    else:
        cell = '<div class="th" title="' + esc(i['why'] or '') + '">' + esc(ext_of(i['path'])[1:].upper() or 'file') + '<br>no picture</div>'
    if not big:
        return cell
    when = stamp(i['modified'])
    cap = '<div class="cap">' + esc(mark) + esc(name) + esc(' · ' + when if when else '') + esc(' · ' + size_text(i['size'])) + '</div>'
    if i.get('nas'):
        p, size, mod = i['nas'][0]
        more = len(i['nas']) - 1
        text = 'On the NAS: ' + p + ', ' + size_text(size) + (', ' + stamp(mod) if stamp(mod) else '') + ((' and ' + n(more) + ' more of this name') if more else '')
        cap += '<div class="cap" style="white-space:normal" title="' + esc(text) + '">' + esc(text) + '</div>'
    return '<div>' + cell + cap + '</div>'


def group_line(f):
    line = files(f['files']) + ', ' + size_text(f['bytes']) + (': ' + types_text(f['types']) if f['types'] else '')
    extra = []
    for o, v in sorted(f['elsewhere'].items()):
        extra.append(('all' if v == len(f['items']) else n(v)) + ' also on ' + o)
    if f['same_name']:
        extra.append('the NAS has a raw of the same name for ' + n(f['same_name']) + ', a different file each time')
    return line + ('. ' + '. '.join(x[0].upper() + x[1:] for x in extra) + '.' if extra else '.')


def all_line(a):
    line = files(a['files']) + ', ' + size_text(a['bytes']) + ', in ' + n(a['folders']) + (' folder' if a['folders'] == 1 else ' folders') + ': ' + types_text(a['types'])
    if a['same_name']:
        line += '. The NAS has a raw of the same name for ' + n(a['same_name']) + ', a different file each time'
    return line + '. A folder that is left behind is not taken.'


def group_card(d, f, back):
    items = shown(f)
    more = len(items) - SHOWN
    cells = ''.join(thumb(i) for i in items[:SHOWN])
    if more > 0:
        cells += '<a class="th" href="' + link(f['page']) + '">+' + n(more) + '</a>'
    return ('<div class="card"><a href="' + link(f['page']) + '" style="font-weight:500">' + esc(f['folder']) + '</a>'
            '<div class="mut">' + esc(group_line(f)) + '</div>' + state_block(d, f, back)
            + '<div class="g6">' + cells + '</div></div>')


def drive_page(d, drives):
    name = d['name']
    back = 'drive-' + name + '.html'
    here = [x for x in drives if x['dock'] == d['dock']]
    out = ['<div class="lab">' + ('Drives in the dock' if d['dock'] else 'Drives on the shelf') + '</div>',
           '<div class="drives">' + ''.join(drive_card(x, name) for x in here) + '</div>']
    cmp_ = d['compare']
    out.append('<h1>' + esc(name) + ': where it is</h1>')
    out.append('<div class="mut">' + esc('. '.join(x for x in (
        d['capacity'], 'In the dock' if d['dock'] else 'On the shelf, not plugged in',
        ('Read ' + day(d['read'])) if d['state'] == 'finished' else 'Its read has not finished',
        files(d['files']) + ', ' + size_text(d['bytes'])) if x)) + '.</div>')
    read_ok = d['state'] == 'finished'
    compared = bool(cmp_) and not d.get('stale')
    steps = [('Read', 'ok' if read_ok else 'now'),
             ('Compared', 'ok' if compared else ('now' if read_ok else 'no')),
             ('Review', 'now' if compared and d['photos_missing'] else ('ok' if compared else 'no')),
             ('Bring in', 'no' if not compared or d['photos_missing'] else ('now' if d['groups'] else 'ok')),
             ('Photos done', 'no'), ('Label and shelve', 'no')]
    out.append('<div class="steps" style="margin:10px 0">' + ' → '.join(
        '<span class="pill ' + s + '">' + t + '</span>' for t, s in steps) + '</div>')
    out.append('<div class="mut">Photos done and Label and shelve are not built yet.</div>')
    if cmp_:
        parts = d['parts']
        out.append('<p>' + n(cmp_['on_nas']) + ' already on the NAS. ' + n(cmp_['not_on_nas']) + ' not on the NAS ('
                   + n(cmp_['different']) + ' different files, ' + size_text(cmp_['different_bytes']) + '). '
                   + n(cmp_['empty']) + ' empty.</p>')
        out.append('<p class="mut" id="parts">Of the ' + n(sum(parts.values())) + ' different files not on the NAS: '
                   + n(parts['masters']) + ' are masters and their sidecars, ' + n(parts['eye']) + ' need my eye, '
                   + n(parts['made']) + ' were made from a master, ' + n(parts['not']) + ' are not counted as photos.</p>')
        out.append('<div class="mut">Compared ' + esc(day_time(cmp_['compared'])) + ', with the NAS as read ' + esc(day_time(cmp_['nas_read']))
                   + ('. THE DRIVE HAS BEEN READ AGAIN SINCE: compare it again.' if d.get('stale') else '.') + '</div>')

        masters = [f for f in d['groups'] if f['part'] == 'masters']
        eyes = [f for f in d['groups'] if f['part'] == 'eye']
        out.append('<div class="lab">1. Masters not on the NAS</div>')
        out.append('<div class="mut">A master is a camera raw or DNG. Its sidecar travels with it. '
                   + n(d['masters']) + (' master' if d['masters'] == 1 else ' masters') + ' in ' + n(len(masters))
                   + (' folder' if len(masters) == 1 else ' folders') + '. Folders with a master whose name the NAS does not have come first.</div>')
        out.append('<div class="grid" style="margin-top:8px">')
        if d['all']:
            a = d['all']
            items = shown(a)
            more = len(items) - SHOWN
            cells = ''.join(thumb(i) for i in items[:SHOWN])
            if more > 0:
                cells += '<a class="th" href="' + link(a['page']) + '">+' + n(more) + '</a>'
            out.append('<div class="card"><a href="' + link(a['page']) + '" style="font-weight:500">All masters on this drive</a>'
                       '<div class="mut">' + esc(all_line(a)) + '</div>'
                       + state_block(d, a, back) + '<div class="g6">' + cells + '</div></div>')
        for f in masters:
            out.append(group_card(d, f, back))
        if not masters:
            out.append('<div class="card">Every master on this drive is on the NAS already.</div>')
        out.append('</div>')

        out.append('<div class="lab">2. Needs my eye</div>')
        out.append('<div class="mut">A JPG, TIF, PSD or HEIC with no raw of its name on this drive or on the NAS. It might be a master.</div>')
        out.append('<div class="grid" style="margin-top:8px">')
        for f in eyes:
            out.append(group_card(d, f, back))
        if not eyes:
            out.append('<div class="card">Nothing on this drive needs an eye.</div>')
        out.append('</div>')

        m = d['made']
        out.append('<div class="lab">3. Made from a master</div><div class="grid">')
        if m['files']:
            out.append('<div class="card"><a href="' + link(m['page']) + '" style="font-weight:500">' + esc(files(m['files']) + ', ' + size_text(m['bytes'])) + '</a>'
                       '<div class="mut">' + esc(n(len(m['edits'])) + ' edited TIFs and PSDs, listed first. ' + n(len(m['others'])) + ' JPGs and HEICs. '
                                                  + n(m['sidecars']) + ' sidecars whose master is not in part 1. '
                                                  'Each has a raw of its name on this drive or on the NAS. That is matched by name only: '
                                                  'two different shots that share a name would be here wrongly. Nothing here can be pressed yet.') + '</div></div>')
        else:
            out.append('<div class="card">Nothing made from a master is missing from the NAS.</div>')
        out.append('</div>')

        out.append('<div class="lab">4. Not counted as photos</div><div class="card">')
        out.append('<div class="mut">Counted only. Not shown as pictures, and not brought in from this page.</div>')
        for w, count, size in d['nots']:
            out.append('<div class="row"><span>' + esc(w) + '</span><span class="mut">' + esc(files(count) + ', ' + size_text(size)) + '</span></div>')
        if not d['nots']:
            out.append('<div class="row"><span>Nothing</span></div>')
        out.append('</div>')
    elif read_ok:
        out.append('<p class="card">Read, and waiting to be compared with the NAS: sudo dedupe compare ' + esc(name) + '</p>')
    out.append('<div class="lab">What is on the whole drive, by kind</div><div class="card">')
    for k in ORDER:
        if k == 'Photos':
            state = photos_pill(d)
        else:
            state = '<span class="pill no">Not looked at</span>'
        out.append('<div class="row"' + (' style="border-top:0"' if k == 'Photos' else '') + '><span>' + k
                   + ' <span class="mut">' + files(d['by_kind'][k]) + '</span></span>' + state + '</div>')
    if d['time_machine']:
        out.append('<div class="row"><span>Time Machine backup</span><span class="pill no">Not read yet</span></div>')
    out.append('</div>')
    out.append('<div class="lab">When photos are done, write on the drive</div>')
    out.append('<div class="card mono">' + esc(' · '.join(x for x in (name, d['capacity'], 'read ' + day(d['read']), 'photos done') if x)) + '</div>')
    out.append('<div class="lab">Can it be wiped?</div><div class="card">No: no kind of content on it is marked done yet. '
               'Marking a kind done is not built.</div>')
    return shell('De-dupe: ' + name, 'In the dock' if d['dock'] else 'On the shelf', '\n'.join(out), again=bool(d.get('pending')))


def shown(f):
    # What is shown as a picture: every different file but the XMP sidecars, which are counted in
    # the line above. Files with no picture go last.
    items = [i for i in f['items'].values() if ext_of(i['path']) != '.xmp']
    return [i for i in items if i['picture']] + [i for i in items if not i['picture']]


def group_page(d, f):
    items = shown(f)
    out = ['<a href="drive-' + link(d['name']) + '.html">← ' + esc(d['name']) + '</a>',
           '<h1>' + esc(f['name']) + '</h1>',
           '<div class="mut">' + esc(all_line(f) if f.get('all') else group_line(f)) + '</div>',
           state_block(d, f, f['page']),
           ''.join('<div class="mut">Not brought in: ' + esc(p) + ' (' + esc(w or '') + ')</div>' for p, w in f['failed'])]
    first = [i for i in items if not i.get('nas')]
    second = [i for i in items if i.get('nas')]
    if first:
        out.append('<div class="g4">' + ''.join(thumb(i, big=True) for i in first) + '</div>')
    if second:
        out.append('<div class="lab">The NAS has a raw of the same name: ' + n(len(second)) + '. A different file each time</div>')
        out.append('<div class="mut">Under each: the file of that name on the NAS, with its size and date, to compare.</div>')
        out.append('<div class="g4">' + ''.join(thumb(i, big=True) for i in second) + '</div>')
    out.append('<div class="mut" style="margin-top:12px">' + n(len(items)) + ' shown. Tap a picture to see it larger.</div>')
    return shell('De-dupe: ' + f['name'], 'In the dock' if d['dock'] else 'On the shelf', '\n'.join(out),
                 again=where(f) in ('asked', 'being brought in'))


def made_page(d):
    m = d['made']
    order = lambda items: [i for i in items if i['picture']] + [i for i in items if not i['picture']]
    out = ['<a href="drive-' + link(d['name']) + '.html">← ' + esc(d['name']) + '</a>',
           '<h1>' + esc(MADE) + '</h1>',
           '<div class="mut">' + esc(files(m['files']) + ', ' + size_text(m['bytes']) + ', on ' + d['name']
                                      + ' and not on the NAS. Each has a raw of its name on this drive or on the NAS, matched by name only. '
                                      'Nothing here can be pressed yet.') + '</div>']
    if m['edits']:
        out.append('<div class="lab">Edits: ' + n(len(m['edits'])) + ' edited TIFs and PSDs</div>')
        out.append('<div class="g4">' + ''.join(thumb(i, big=True, mark='Edit · ') for i in order(m['edits'])) + '</div>')
    if m['others']:
        out.append('<div class="lab">' + n(len(m['others'])) + ' JPGs and HEICs</div>')
        out.append('<div class="g4">' + ''.join(thumb(i, big=True) for i in order(m['others'])) + '</div>')
    if m['sidecars']:
        out.append('<div class="mut" style="margin-top:12px">And ' + n(m['sidecars']) + ' sidecars whose master is not in part 1, not shown.</div>')
    return shell('De-dupe: ' + MADE, 'In the dock' if d['dock'] else 'On the shelf', '\n'.join(out))


def list_page(drives, dock):
    here = [d for d in drives if d['dock'] == dock]
    out = ['<div class="lab">' + ('Drives in the dock' if dock else 'Drives on the shelf') + '</div>']
    if here:
        out.append('<div class="drives">' + ''.join(drive_card(d, None) for d in here) + '</div>')
    else:
        out.append('<div class="card">' + ('No drive that has been read is in the dock.' if dock
                                           else 'No drive that has been read is on the shelf: each one is still in the dock.') + '</div>')
    if dock:
        out.append('<div class="lab">Next drive</div><div class="card mut">Plug it in and give it a name. Naming a drive from this page is not built yet.</div>')
    return shell('De-dupe', 'In the dock' if dock else 'On the shelf', '\n'.join(out))


def write_pages(c, say=print):
    tables(c)
    drives = gather(c)
    pages = {'shelf.html': list_page(drives, False)}
    for d in drives:
        pages['drive-' + d['name'] + '.html'] = drive_page(d, drives)
        for f in d['groups'] + ([d['all']] if d['all'] else []):
            pages[f['page']] = group_page(d, f)
        if d['made'] and d['made']['files']:
            pages[d['made']['page']] = made_page(d)
    docked = [d for d in drives if d['dock']]
    # The front of the view is the drive in hand: the first drive in the dock that has something to review.
    first = next((d for d in docked if d.get('photos_missing')), docked[0] if docked else None)
    pages['index.html'] = pages['drive-' + first['name'] + '.html'] if first else list_page(drives, True)
    os.makedirs(PAGE, exist_ok=True)
    # The presses the pages offer now. The view service takes no other (press.py), and the run a
    # press starts looks a group up by its mark here (bring.py).
    pressable = [(d, f) for d in drives for f in d['groups'] + ([d['all']] if d['all'] else [])]
    with c:
        c.execute('delete from offered')
        c.executemany('insert or replace into offered values (?,?,?)', [(f['token'], d['name'], f['name']) for d, f in pressable])
    pages['offered.txt'] = ''.join(p + ' ' + f['token'] + chr(10) for d, f in pressable for p in presses_for(d, f))
    for name, text in pages.items():
        tmp = os.path.join(PAGE, name + '.new')
        with open(tmp, 'w', encoding='utf-8') as f:
            f.write(text)
        os.replace(tmp, os.path.join(PAGE, name))
    for old in os.listdir(PAGE):
        if old.endswith('.html') and old not in pages:
            os.remove(os.path.join(PAGE, old))
    for d in drives:
        if d['compare']:
            say(d['name'] + ': ' + n(d['masters']) + ' masters and ' + n(d['parts']['masters'] - d['masters']) + ' sidecars with them; '
                + n(d['parts']['eye']) + ' need my eye; ' + n(d['parts']['made']) + ' made from a master; '
                + n(d['parts']['not']) + ' not counted as photos; ' + n(sum(d['parts'].values())) + ' different files not on the NAS')
    say(n(len(pages) - 1) + ' pages written for ' + n(len(drives)) + ' drives ('
        + n(len(docked)) + ' in the dock). They are at /de-dupe/ on the home server.')


def cmd_view(c, only_pages=False):
    tables(c)
    if not only_pages:
        make_pictures(c)
    write_pages(c)
