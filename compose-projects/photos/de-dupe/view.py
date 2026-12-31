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
# Each folder on the pages can be pressed: Bring in, Leave behind, Undo (31 Dec 2026). A press is
# a small form. The view service writes it down (press.py) and the run it starts acts on it
# (bring.py). The pages only say what the catalogue holds: what was asked and what happened.
import collections, datetime, hashlib, html, io, os, struct, time, urllib.parse

DATA = os.environ.get('DEDUPE_DATA', '/data')
DRIVES = os.environ.get('DEDUPE_DRIVES', '/drives')
PAGE = os.path.join(DATA, 'page')
PICTURES = os.path.join(PAGE, 'pictures')
SIZE = 640               # the longest side of a small picture, in pixels
SHOWN = 5                # pictures shown for a folder on the drive's page; the rest are behind a count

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
        kinds = kinds_for([r[0] for r in c.execute('select path from files where place=? and present=1', (place,))])
        todo = {}
        for r in c.execute('select path, hash from not_on_nas where place=? order by path', (place,)):
            if kinds.get(r['path']) == 'Photos' and ext_of(r['path']) in MAKEABLE and r['hash'] not in todo:
                todo[r['hash']] = r['path']
        have = dict(c.execute('select hash, state from pictures').fetchall())
        wanted = [(h, p) for h, p in todo.items()
                  if not (have.get(h) == 'none' or (have.get(h) == 'made' and os.path.exists(picture_path(h))))]
        already += len(todo) - len(wanted)
        say(place + ': ' + n(len(todo)) + ' different photos not on the NAS, ' + n(len(wanted)) + ' pictures to make')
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
    nas_names = collections.defaultdict(collections.Counter)      # a file name without its ending: the endings the NAS holds
    for r in c.execute("select path from files where place='nas' and present=1"):
        stem, e = os.path.splitext(os.path.basename(r[0]))
        nas_names[stem.lower()][e.lower()] += 1
    pics = dict(c.execute('select hash, state from pictures').fetchall())
    whys = dict(c.execute("select hash, why from pictures where state='none'").fetchall())
    cap = dict(c.execute('select name, capacity from drives').fetchall())
    decided = {(r['place'], r['folder']): dict(r) for r in c.execute('select * from decisions')}
    not_brought = collections.defaultdict(list)
    for r in c.execute("select place, path, why from brought where state='not brought in' order by path"):
        not_brought[(r['place'], top(r['path']))].append((r['path'], r['why']))
    drives = []
    for p in places:
        name = p['name']
        d = dict(name=name, dock=in_dock(name), state=p['state'], read=p['finished'], capacity=capacity_text(cap.get(name)),
                 time_machine='Backups.backupdb' in (p['left_out'] or ''), folders=[], other=collections.Counter(),
                 other_bytes=0, compare=None)
        rows = c.execute('select path, size, modified from files where place=? and present=1', (name,)).fetchall()
        kinds = kinds_for([r['path'] for r in rows])
        modified = {r['path']: r['modified'] for r in rows}
        d['files'] = len(rows)
        d['bytes'] = sum(r['size'] or 0 for r in rows)
        d['by_kind'] = collections.Counter(kinds.values())
        in_folder = collections.Counter(top(r['path']) for r in rows)
        cmp_ = c.execute('select * from compares where place=?', (name,)).fetchone()
        if cmp_:
            d['compare'] = dict(cmp_)
            d['stale'] = cmp_['place_read'] != p['finished']
            folders = {}
            for r in c.execute('select path, size, hash, copies from not_on_nas where place=? order by path', (name,)):
                if kinds.get(r['path']) != 'Photos':
                    d['other'][kinds.get(r['path'], 'Other')] += 1
                    d['other_bytes'] += r['size'] or 0
                    continue
                f = folders.setdefault(top(r['path']), dict(name=top(r['path']), files=0, bytes=0, types=collections.Counter(), items={}))
                f['files'] += 1
                f['bytes'] += r['size'] or 0
                f['types'][ext_of(r['path'])] += 1
                if r['hash'] not in f['items']:
                    f['items'][r['hash']] = dict(hash=r['hash'], path=r['path'], size=r['size'], modified=modified.get(r['path']),
                                                 picture=pics.get(r['hash']) == 'made' and os.path.exists(picture_path(r['hash'])),
                                                 why=whys.get(r['hash']))
            for f in folders.values():
                f['on_drive'] = in_folder[f['name']]
                f['elsewhere'] = {o: sum(1 for h in f['items'] if h in hashes[o]) for o in hashes if o != name}
                f['elsewhere'] = {o: v for o, v in f['elsewhere'].items() if v}
                stems = set(os.path.splitext(os.path.basename(i['path']))[0].lower() for i in f['items'].values()
                            if ext_of(i['path']) not in SIDECAR)
                f['same_name'] = sum(1 for s in stems if s in nas_names)
                f['same_name_types'] = collections.Counter()
                for s in stems:
                    f['same_name_types'].update(nas_names.get(s, {}))
                f['page'] = 'folder-' + name + '-' + hashlib.sha1(f['name'].encode()).hexdigest()[:10] + '.html'
                f['token'] = token(name, f['name'])
                f['decision'] = decided.get((name, f['name']))
                f['failed'] = not_brought.get((name, f['name']), [])
            d['folders'] = sorted(folders.values(), key=lambda f: (where(f) == 'left behind', -f['bytes'], f['name']))
            d['photos_missing'] = sum(f['files'] for f in d['folders'] if where(f) in ('not decided', 'not brought in', 'part brought in'))
            d['pending'] = sum(1 for f in d['folders'] if where(f) in ('asked', 'being brought in'))
            d['photos_different'] = len(set(h for f in d['folders'] for h in f['items']))
        drives.append(d)
    return drives


def token(place, folder):
    # The mark a press carries for a folder. It is not the folder's name, so a press holds no text of anyone's.
    return hashlib.sha1((place + chr(10) + folder).encode()).hexdigest()[:16]


def where(f):
    # Where a folder stands: not decided, asked, being brought in, in the inbox, part brought in,
    # not brought in, or left behind.
    d = f.get('decision')
    return d['state'] if d else 'not decided'


def presses_for(d, f):
    # The presses a folder offers now. Bring in needs the drive in the dock.
    w = where(f)
    if w == 'left behind':
        return ['undo']
    if w == 'asked':
        return ['undo']
    if w in ('not decided', 'not brought in', 'part brought in'):
        return (['bring-in'] if d['dock'] else []) + (['leave-behind'] if w != 'part brought in' else [])
    return []


BUTTON = {'bring-in': 'Bring in', 'leave-behind': 'Leave behind', 'undo': 'Undo'}


def state_block(d, f, back):
    # What the page says about a folder, and the presses it offers.
    w = where(f)
    dec = f.get('decision') or {}
    said = dec.get('said') or ''
    if w == 'not decided':
        pill, note = '<span class="pill no">Not decided</span>', ''
    elif w == 'asked':
        pill, note = '<span class="pill now">Bring in: asked</span>', 'It starts by itself.'
    elif w == 'being brought in':
        pill = '<span class="pill now">Being brought in: ' + n(dec.get('done')) + ' of ' + n(dec.get('total')) + '</span>'
        note = 'This page says more as it goes.'
    elif w == 'in the inbox':
        pill = '<span class="pill ok">In the inbox and checked</span><span class="pill now">Not yet in Photos</span>'
        note = (said + ' ' + day_time(dec.get('at')) + '. It is in the inbox on the NAS under ' + d['name']
                + '. Move it into Photos on the NAS; when the NAS has been read again it leaves this list.')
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


def top(path):
    # The folder a file is listed under: its first two levels, as the compare lists them.
    parts = path.split('/')
    return '/'.join(parts[:min(2, len(parts) - 1)]) or '(the top of the drive)'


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
    if d['photos_missing']:
        return '<span class="pill now">Photos: review ' + n(d['photos_missing']) + '</span>'
    if d.get('pending'):
        return '<span class="pill now">Photos: being brought in</span>'
    if d['folders']:
        return '<span class="pill now">Photos: every folder decided, not yet all on the NAS</span>'
    return '<span class="pill ok">Photos: all on the NAS</span>'


def drive_card(d, chosen):
    kinds = ''.join('<span class="pill no">' + k + '</span>' for k in ORDER[1:4])
    if d['time_machine']:
        kinds += '<span class="pill no">Time Machine</span>'
    return ('<a class="card' + (' on' if d['name'] == chosen else '') + '" href="drive-' + link(d['name']) + '.html">'
            '<div style="font-weight:500">' + esc(d['name']) + '</div>'
            '<div class="mut">' + esc(', '.join(x for x in (d['capacity'], 'in the dock' if d['dock'] else 'on the shelf',
                                                             files(d['files'])) if x)) + '</div>'
            + photos_pill(d) + '<br>' + kinds + '</a>')


def thumb(i, big=False):
    name = os.path.basename(i['path'])
    if i['picture']:
        src = 'pictures/' + i['hash'][:2] + '/' + i['hash'] + '.jpg'
        cell = '<a class="th" href="' + src + '" title="' + esc(name) + '"><img loading="lazy" src="' + src + '" alt="' + esc(name) + '"></a>'
    else:
        cell = '<div class="th" title="' + esc(i['why'] or '') + '">' + esc(ext_of(i['path'])[1:].upper() or 'file') + '<br>no picture</div>'
    if not big:
        return cell
    when = ''
    if i['modified']:
        m = datetime.datetime.fromtimestamp(i['modified'])
        when = ' · ' + str(m.day) + m.strftime(' %b %Y')
    return '<div>' + cell + '<div class="cap">' + esc(name) + esc(when) + '</div></div>'


def folder_line(f):
    line = files(f['files']) + ', ' + size_text(f['bytes']) + ': ' + types_text(f['types'])
    extra = []
    if f['files'] > len(f['items']):
        extra.append(n(len(f['items'])) + ' different, the rest further copies on this drive')
    for o, v in sorted(f['elsewhere'].items()):
        extra.append(('all' if v == len(f['items']) else n(v)) + ' also on ' + o)
    if f['same_name']:
        extra.append('the NAS has files of the same name for ' + n(f['same_name']) + ' (' + types_text(f['same_name_types']) + ')')
    return line + ('. ' + '. '.join(x[0].upper() + x[1:] for x in extra) + '.' if extra else '.')


def drive_page(d, drives):
    name = d['name']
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
             ('Bring in', 'no' if not compared or d['photos_missing'] else ('now' if d['folders'] else 'ok')),
             ('Photos done', 'no'), ('Label and shelve', 'no')]
    out.append('<div class="steps" style="margin:10px 0">' + ' → '.join(
        '<span class="pill ' + s + '">' + t + '</span>' for t, s in steps) + '</div>')
    out.append('<div class="mut">Photos done and Label and shelve are not built yet.</div>')
    if cmp_:
        out.append('<p>' + n(cmp_['on_nas']) + ' already on the NAS. ' + n(cmp_['not_on_nas']) + ' not on the NAS ('
                   + n(cmp_['different']) + ' different files, ' + size_text(cmp_['different_bytes']) + '). '
                   + n(cmp_['empty']) + ' empty.</p>')
        out.append('<div class="mut">Compared ' + esc(day_time(cmp_['compared'])) + ', with the NAS as read ' + esc(day_time(cmp_['nas_read']))
                   + ('. THE DRIVE HAS BEEN READ AGAIN SINCE: compare it again.' if d.get('stale') else '.') + '</div>')
        out.append('<div class="lab">Photos not on the NAS, biggest first</div><div class="grid">')
        for f in d['folders']:
            items = shown(f)
            more = len(items) - SHOWN
            cells = ''.join(thumb(i) for i in items[:SHOWN])
            if more > 0:
                cells += '<a class="th" href="' + link(f['page']) + '">+' + n(more) + '</a>'
            out.append('<div class="card"><a href="' + link(f['page']) + '" style="font-weight:500">' + esc(f['name']) + '</a>'
                       '<div class="mut">' + esc(folder_line(f)) + '</div>' + state_block(d, f, 'drive-' + name + '.html')
                       + '<div class="g6">' + cells + '</div></div>')
        if not d['folders']:
            out.append('<div class="card">Every photo on this drive is on the NAS already.</div>')
        if d['other']:
            out.append('<div class="card"><span style="font-weight:500">Not photos</span><div class="mut">'
                       + files(sum(d['other'].values())) + ', ' + size_text(d['other_bytes']) + ', not on the NAS in the Photos folder: '
                       + ', '.join(n(d['other'][k]) + ' ' + k.lower() for k in ORDER if d['other'][k])
                       + '. These kinds have no home on the NAS to compare with yet.</div></div>')
        out.append('</div>')
    elif read_ok:
        out.append('<p class="card">Read, and waiting to be compared with the NAS: sudo dedupe compare ' + esc(name) + '</p>')
    out.append('<div class="lab">What is on it, by kind</div><div class="card">')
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


def folder_page(d, f):
    items = shown(f)
    out = ['<a href="drive-' + link(d['name']) + '.html">← ' + esc(d['name']) + '</a>',
           '<h1>' + esc(f['name']) + '</h1>',
           '<div class="mut">' + esc(folder_line(f)) + ' The folder holds ' + files(f['on_drive']) + ' on the drive.</div>',
           state_block(d, f, f['page']),
           ''.join('<div class="mut">Not brought in: ' + esc(p) + ' (' + esc(w or '') + ')</div>' for p, w in f['failed']),
           '<div class="g4">' + ''.join(thumb(i, big=True) for i in items) + '</div>',
           '<div class="mut" style="margin-top:12px">' + n(len(items)) + ' shown. Tap a picture to see it larger.</div>']
    return shell('De-dupe: ' + f['name'], 'In the dock' if d['dock'] else 'On the shelf', '\n'.join(out),
                 again=where(f) in ('asked', 'being brought in'))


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
        for f in d['folders']:
            pages[f['page']] = folder_page(d, f)
    docked = [d for d in drives if d['dock']]
    # The front of the view is the drive in hand: the first drive in the dock that has something to review.
    first = next((d for d in docked if d.get('photos_missing')), docked[0] if docked else None)
    pages['index.html'] = pages['drive-' + first['name'] + '.html'] if first else list_page(drives, True)
    os.makedirs(PAGE, exist_ok=True)
    # The presses the pages offer now. The view service takes no other (press.py), and the run a
    # press starts looks a folder up by its mark here (bring.py).
    offer = [(p, d['name'], f) for d in drives for f in d['folders'] for p in presses_for(d, f)]
    with c:
        c.execute('delete from offered')
        c.executemany('insert or replace into offered values (?,?,?)',
                      [(f['token'], d['name'], f['name']) for d in drives for f in d['folders']])
    pages['offered.txt'] = ''.join(p + ' ' + f['token'] + chr(10) for p, _, f in offer)
    for name, text in pages.items():
        tmp = os.path.join(PAGE, name + '.new')
        with open(tmp, 'w', encoding='utf-8') as f:
            f.write(text)
        os.replace(tmp, os.path.join(PAGE, name))
    for old in os.listdir(PAGE):
        if old.endswith('.html') and old not in pages:
            os.remove(os.path.join(PAGE, old))
    say(n(len(pages) - 1) + ' pages written for ' + n(len(drives)) + ' drives ('
        + n(len(docked)) + ' in the dock). They are at /de-dupe/ on the home server.')


def cmd_view(c, only_pages=False):
    tables(c)
    if not only_pages:
        make_pictures(c)
    write_pages(c)
