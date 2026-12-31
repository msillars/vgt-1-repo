#!/usr/bin/env python3
# De-dupe, acting on a press. docs/de-dupe.md, View.
# The view writes each press down as one line (press.py). This reads the lines it has not
# handled yet, and does what each one says:
#
#   Bring in       copy that folder's missing photos, and the sidecar files beside them,
#                  from the drive into the inbox on the NAS, then read each one back from
#                  the inbox and check it against its fingerprint
#   Leave behind   record that the folder is being left on the drive on purpose
#   Undo           take back a Leave behind, or a Bring in that has not started
#
# Add only. It never overwrites a file, and nothing in this file deletes: a file already
# in the inbox is left exactly as it is. It writes nowhere on the NAS but the inbox.
# It runs only in the one run that is given the inbox for writing (de-dupe-bring-in).
import datetime, fcntl, hashlib, os, re, signal, sys, time

import view

DATA = os.environ.get('DEDUPE_DATA', '/data')
DRIVES = os.environ.get('DEDUPE_DRIVES', '/drives')
INBOX = os.environ.get('DEDUPE_INBOX', '/nas/photosinbox')
REQUESTS = os.path.join(DATA, 'presses', 'requests')
SPARE = 2e9              # room that must be left on the NAS after a folder is brought in
LINE = re.compile(r'(\S+)\t(bring-in|leave-behind|undo)\t([0-9a-f]{16})')


class Stop(Exception):
    pass


def now():
    return datetime.datetime.now().isoformat(timespec='seconds')


def n(x):
    return format(x or 0, ',')


LOG = None


def say(text):
    global LOG
    print(text, flush=True)
    if LOG is None:
        os.makedirs(os.path.join(DATA, 'log'), exist_ok=True)
        LOG = open(os.path.join(DATA, 'log', 'act.log'), 'a')
    LOG.write(now() + '  ' + text + chr(10))
    LOG.flush()


# ---- the presses written down ------------------------------------------------

def take_in(c):
    # Every line not handled yet becomes a row, with what was done about it.
    # Returns how many new lines there were.
    try:
        with open(REQUESTS, encoding='utf-8', errors='replace') as f:
            text = f.read()
    except OSError:
        return 0
    lines = text.split('\n')[:-1]          # a last line still being written has no ending yet, and waits
    handled = c.execute('select coalesce(max(line), 0) from presses').fetchone()[0]
    new = 0
    for number, line in enumerate(lines, 1):
        if number <= handled:
            continue
        new += 1
        m = LINE.fullmatch(line)
        at, what, token = m.groups() if m else (None, None, None)
        o = c.execute('select place, folder from offered where token=?', (token,)).fetchone() if m else None
        place, folder = (o['place'], o['folder']) if o else (None, None)
        if not m:
            outcome = 'refused: not a press'
        elif not o:
            outcome = 'refused: not a folder on the page'
        else:
            outcome = decide(c, what, place, folder)
        with c:
            c.execute('insert into presses values (?,?,?,?,?,?,?,?)', (number, at, what, token, place, folder, outcome, now()))
        say('press ' + str(number) + ': ' + (what or 'not understood') + (' ' + place + ': ' + folder if o else '') + ' -> ' + outcome)
    return new


def decide(c, what, place, folder):
    d = c.execute('select decision, state from decisions where place=? and folder=?', (place, folder)).fetchone()
    waiting = d and d['decision'] == 'bring in' and d['state'] in ('asked', 'being brought in')
    done = d and d['decision'] == 'bring in' and d['state'] == 'in the inbox'
    with c:
        if what == 'bring-in':
            if waiting:
                return 'already asked'
            if done:
                return 'refused: it is in the inbox already'
            if d and d['decision'] == 'leave behind':
                return 'refused: it is left behind. Undo that first'
            c.execute('insert or replace into decisions(place, folder, decision, state, said, at) values (?,?,?,?,?,?)',
                      (place, folder, 'bring in', 'asked', None, now()))
            return 'asked'
        if what == 'leave-behind':
            if d and d['decision'] == 'leave behind':
                return 'already left behind'
            if waiting or done:
                return 'refused: it is being brought in, or is in the inbox'
            c.execute('insert or replace into decisions(place, folder, decision, state, said, at) values (?,?,?,?,?,?)',
                      (place, folder, 'leave behind', 'left behind', None, now()))
            return 'left behind'
        if d and d['decision'] == 'leave behind':
            c.execute('delete from decisions where place=? and folder=?', (place, folder))
            return 'undone: no longer left behind'
        if d and d['decision'] == 'bring in' and d['state'] == 'asked':
            c.execute('delete from decisions where place=? and folder=?', (place, folder))
            return 'undone: it will not be brought in'
        return 'refused: there is nothing to undo'


# ---- bring in ----------------------------------------------------------------

def fingerprint(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(1048576), b''):
            h.update(block)
    return h.hexdigest()


def copy_and_check(src, dest, want):
    # Copies src to a part file beside dest, reads what landed back from the inbox, and gives
    # the file its name only when that matches the fingerprint. Returns None, or why not.
    part = os.path.join(os.path.dirname(dest), '.de-dupe-' + want[:16] + '.part')
    h = hashlib.sha256()
    st = os.stat(src)
    with open(src, 'rb') as f, open(part, 'wb') as out:
        for block in iter(lambda: f.read(1048576), b''):
            h.update(block)
            out.write(block)
        out.flush()
        os.fsync(out.fileno())
        try:                                # so the check reads the NAS, not this server's memory of the file
            os.posix_fadvise(out.fileno(), 0, 0, os.POSIX_FADV_DONTNEED)
        except OSError:
            pass
    if h.hexdigest() != want:
        return 'the file on the drive no longer matches its fingerprint; a part file was left in the inbox'
    if fingerprint(part) != want:
        return 'what landed in the inbox does not match its fingerprint; it was left as a part file'
    os.utime(part, ns=(st.st_atime_ns, st.st_mtime_ns))
    if os.path.lexists(dest):
        return 'a file of this name appeared in the inbox while it was being copied; it was left as it is'
    os.rename(part, dest)
    return None


def wanted(c, place, folder):
    # The folder's photos, and the sidecar files beside them, that are not on the NAS: each different file once.
    kinds = view.kinds_for([r[0] for r in c.execute('select path from files where place=? and present=1', (place,))])
    seen, out = set(), []
    for r in c.execute('select path, size, hash from not_on_nas where place=? order by path', (place,)):
        if view.top(r['path']) == folder and kinds.get(r['path']) == 'Photos' and r['hash'] not in seen:
            seen.add(r['hash'])
            out.append((r['path'], r['size'] or 0, r['hash']))
    return out


def in_inbox_already(c, place, path, h, size):
    # The same file, brought in from another drive or another folder, and still in the inbox.
    for r in c.execute("select place, path, inbox_path from brought where hash=? and state='in the inbox' "
                       'and inbox_path is not null and not (place=? and path=?)', (h, place, path)):
        full = os.path.join(INBOX, r['inbox_path'])
        try:
            if os.path.getsize(full) == size:
                return r
        except OSError:
            pass
    return None


def bring_in(c, place, folder, pages):
    def state(s, said=None, **more):
        with c:
            c.execute('update decisions set state=?, said=?, at=? where place=? and folder=?', (s, said, now(), place, folder))
            for k, v in more.items():
                c.execute('update decisions set ' + k + '=? where place=? and folder=?', (v, place, folder))

    def note(path, h, size, s, why, where):
        with c:
            c.execute('insert or replace into brought values (?,?,?,?,?,?,?,?)', (place, path, h, size, s, why, now(), where))

    say('Bring in ' + place + ': ' + folder)
    todo = wanted(c, place, folder)
    state('being brought in', None, total=len(todo), done=0, bytes=sum(t[1] for t in todo))
    if not view.in_dock(place):
        state('not brought in', 'The drive is not plugged in.')
        return say('  refused: the drive is not plugged in')
    try:
        st = os.statvfs(INBOX)
        os.listdir(INBOX)
        free = int(os.environ.get('DEDUPE_TEST_FREE', st.f_bavail * st.f_frsize))    # the test of room sets this
    except OSError as e:
        state('not brought in', 'The inbox on the NAS could not be reached.')
        return say('  refused: the inbox could not be reached (' + str(e) + ')')
    need = 0
    for path, size, h in todo:
        if not os.path.lexists(os.path.join(INBOX, place, path)) and not in_inbox_already(c, place, path, h, size):
            need += size
    if need + SPARE > free:
        state('not brought in', 'It will not fit: it needs ' + view.size_text(need) + ', and the NAS has '
              + view.size_text(free) + ' free. ' + view.size_text(SPARE) + ' is always left spare.')
        return say('  refused: it will not fit (' + view.size_text(need) + ' needed, ' + view.size_text(free) + ' free)')
    pages()
    stop_after = int(os.environ.get('DEDUPE_TEST_STOP_AFTER', '0'))   # used only by the test of carrying on
    copied = there = other = failed = 0
    last = time.time()
    for i, (path, size, h) in enumerate(todo, 1):
        dest = os.path.join(INBOX, place, path)
        src = os.path.join(DRIVES, place, path)
        try:
            twin = in_inbox_already(c, place, path, h, size)
            if os.path.lexists(dest):
                if os.path.isfile(dest) and not os.path.islink(dest) and fingerprint(dest) == h:
                    there += 1
                    note(path, h, size, 'in the inbox', 'it was in the inbox already, and matches', os.path.join(place, path))
                else:
                    failed += 1
                    note(path, h, size, 'not brought in', 'a different file of this name is in the inbox already; it was left as it is', None)
                    say('  NOT BROUGHT IN: ' + path + ' (a different file of this name is in the inbox already)')
            elif twin:
                other += 1
                note(path, h, size, 'in the inbox', 'the same file is in the inbox already, from ' + twin['place'], twin['inbox_path'])
            else:
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                why = copy_and_check(src, dest, h)
                if why:
                    failed += 1
                    note(path, h, size, 'not brought in', why, None)
                    say('  NOT BROUGHT IN: ' + path + ' (' + why + ')')
                else:
                    copied += 1
                    note(path, h, size, 'in the inbox', 'copied, read back and matches', os.path.join(place, path))
        except Stop:
            raise
        except OSError as e:
            failed += 1
            note(path, h, size, 'not brought in', 'it could not be copied: ' + str(e), None)
            say('  NOT BROUGHT IN: ' + path + ' (' + str(e) + ')')
        with c:
            c.execute('update decisions set done=? where place=? and folder=?', (i, place, folder))
        if stop_after and i >= stop_after:
            raise Stop
        if time.time() - last > 45:
            last = time.time()
            say('  ' + n(i) + ' of ' + n(len(todo)))
            pages()
    said = ', '.join(x for x in (
        n(copied) + ' copied and checked' if copied or not (there or other) else '',
        n(there) + (' was there already and matches' if there == 1 else ' were there already and match') if there else '',
        n(other) + ' in the inbox already from another drive or folder' if other else '') if x)
    if failed:
        state('part brought in', said[0].upper() + said[1:] + '. ' + n(failed) + ' could not be brought in, named below.')
    else:
        state('in the inbox', said[0].upper() + said[1:] + '.')
    say('  ' + said + ', ' + n(failed) + ' could not be brought in')


# ---- the run -----------------------------------------------------------------

def look(c):
    # New presses taken in, and the next folder waiting to be brought in.
    new = take_in(c)
    return new, c.execute("select place, folder from decisions where decision='bring in' and state='asked' order by at").fetchone()


def cmd_act(c):
    view.tables(c)
    lock = open(os.path.join(DATA, 'act.lock'), 'w')
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        print('Presses are being acted on already.')
        return

    def stop(*a):
        raise Stop
    signal.signal(signal.SIGTERM, stop)

    def pages():
        try:
            view.write_pages(c, say=lambda text: None)
        except Exception as e:
            say('The pages were not written again (' + (str(e) or type(e).__name__) + ')')

    # A Bring in that was stopped part way carries on.
    with c:
        c.execute("update decisions set state='asked' where decision='bring in' and state='being brought in'")
    did = 0
    try:
        while True:
            new, job = look(c)
            if not new and not job:
                time.sleep(2)               # a press written just as this run ends is not left waiting
                new, job = look(c)
                if not new and not job:
                    break
            did += new + bool(job)
            if job:
                bring_in(c, job['place'], job['folder'], pages)
            pages()
    except (Stop, KeyboardInterrupt):
        say('STOPPED part way, because it was asked to. The next press, or sudo dedupe act, carries on.')
        pages()
        sys.exit(1)
    if not did:
        print('No press is waiting.')
