"""Browser studio server, standard library only.

Serves the static files in web/ plus two endpoints:
  /api/compose?seed=&mood=&key=&tempo=&bars=  -> song JSON
  /api/midi?seed=&mood=&key=&tempo=&bars=    -> Standard MIDI File download
"""

import json
import os
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from .compose import MOODS, compose
from .midi import to_midi_bytes

WEB_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")


def _song_from_query(query):
    params = parse_qs(query)
    def get(name, default=None):
        values = params.get(name)
        return values[0] if values else default
    seed = int(get("seed", "42"))
    mood = get("mood", "hopeful")
    key = get("key") or None
    tempo_raw = get("tempo")
    tempo = int(tempo_raw) if tempo_raw else None
    bars = int(get("bars", "16"))
    return compose(seed=seed, mood=mood, key=key, tempo=tempo, bars=bars)


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=WEB_DIR, **kwargs)

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/api/compose":
            try:
                song = _song_from_query(parsed.query)
            except ValueError as exc:
                self._send(400, str(exc).encode(), "text/plain")
                return
            self._send(200, json.dumps(song).encode(), "application/json")
        elif parsed.path == "/api/midi":
            try:
                song = _song_from_query(parsed.query)
            except ValueError as exc:
                self._send(400, str(exc).encode(), "text/plain")
                return
            body = to_midi_bytes(song)
            self.send_response(200)
            self.send_header("Content-Type", "audio/midi")
            self.send_header("Content-Disposition", "attachment; filename=cadence-%d.mid" % song["seed"])
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            super().do_GET()

    def _send(self, status, body, content_type):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass  # keep the studio console clean


def serve(host="127.0.0.1", port=8000):
    server = ThreadingHTTPServer((host, port), Handler)
    print("cadence studio at http://%s:%d (Ctrl-C to stop)" % (host, port))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0
