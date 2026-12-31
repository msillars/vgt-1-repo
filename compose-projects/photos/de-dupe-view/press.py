#!/usr/bin/env python3
# The de-dupe view: serves the pages the de-dupe service writes, and takes a press.
# docs/de-dupe.md, View.
#
# A press is a choice from a list, never text that gets run. It carries one of three
# words and the mark of a folder the de-dupe service itself put on the page. It is
# written down as one line in one file, and that is all this service can write.
# What is done about it is decided elsewhere, by the run a press starts (bring.py).
#
# A press is refused when:
#   - it does not come from this page itself (another site open in the browser)
#   - it is not one of the presses the pages offer now (offered.txt, written with the pages)
import datetime, functools, http.server, os, re, urllib.parse

PAGE = os.environ.get('DEDUPE_PAGE', '/page')
REQUESTS = os.environ.get('DEDUPE_REQUESTS', '/presses/requests')
WHAT = {'bring-in': 'Bring in', 'leave-behind': 'Leave behind', 'undo': 'Undo'}
MOST = 1000000          # the file of presses is never let grow past this many bytes
BACK = re.compile(r'(index|shelf|drive-[a-z0-9-]+|folder-[a-z0-9-]+-[0-9a-f]{10})\.html')


def offered():
    try:
        with open(os.path.join(PAGE, 'offered.txt'), encoding='utf-8') as f:
            return set(line.strip() for line in f)
    except OSError:
        return set()


class View(http.server.SimpleHTTPRequestHandler):
    server_version = 'de-dupe-view'
    sys_version = ''

    def list_directory(self, path):
        self.send_error(404, 'Nothing at this address')

    def say(self, code, title, text, back='index.html', wait=None):
        body = ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
                '<meta name="viewport" content="width=device-width, initial-scale=1">'
                + ('<meta http-equiv="refresh" content="%d;url=%s">' % (wait, back) if wait else '')
                + '<title>De-dupe</title></head>'
                '<body style="font-family:Helvetica,Arial,sans-serif;font-size:15px;padding:16px;max-width:760px;margin:0 auto">'
                '<h1 style="font-size:20px;font-weight:500">' + title + '</h1><p>' + text + '</p>'
                '<p><a href="' + back + '">Back to the page</a></p></body></html>').encode()
        self.send_response(code)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        if self.path.split('?')[0] != '/press':
            return self.say(404, 'Nothing at this address', 'A press goes to the page it was pressed on.')
        try:
            length = int(self.headers.get('Content-Length') or 0)
        except ValueError:
            length = -1
        if not 0 < length <= 400:
            return self.say(400, 'Not taken', 'That is not a press this page makes.')
        body = self.rfile.read(length).decode('ascii', 'replace')
        # Only this page itself may press: the browser says where a press came from.
        origin = self.headers.get('Origin') or ''
        host = self.headers.get('Host') or ''
        site = self.headers.get('Sec-Fetch-Site')
        if not host or urllib.parse.urlsplit(origin).netloc != host or (site and site != 'same-origin'):
            return self.say(403, 'Not taken', 'A press is only taken from this page itself.')
        got = urllib.parse.parse_qs(body, max_num_fields=5)
        what = (got.get('what') or [''])[0]
        folder = (got.get('folder') or [''])[0]
        back = (got.get('from') or [''])[0]
        back = back if BACK.fullmatch(back) else 'index.html'
        if what not in WHAT or not re.fullmatch(r'[0-9a-f]{16}', folder) or (what + ' ' + folder) not in offered():
            return self.say(400, 'Not taken', 'That is not something this page offers now. '
                            'The page may have changed since it was opened.', back)
        try:
            if os.path.getsize(REQUESTS) > MOST:
                return self.say(503, 'Not taken', 'Too many presses are waiting.', back)
            line = datetime.datetime.now().isoformat(timespec='seconds') + '\t' + what + '\t' + folder + '\n'
            fd = os.open(REQUESTS, os.O_WRONLY | os.O_APPEND)
            try:
                os.write(fd, line.encode())
            finally:
                os.close(fd)
        except OSError:
            return self.say(500, 'Not taken', 'The press could not be written down.', back)
        self.say(200, 'Asked: ' + WHAT[what], 'It has been written down and is acted on now. '
                 'The page says what happened. It opens again by itself in a moment.', back, wait=6)


if __name__ == '__main__':
    handler = functools.partial(View, directory=PAGE)
    http.server.ThreadingHTTPServer(('0.0.0.0', 8080), handler).serve_forever()
