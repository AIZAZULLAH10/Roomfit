"""
Serve the frontend for development, telling browsers never to cache.

`python -m http.server` sends no cache headers, so browsers reuse an old copy
of a page for a while and keep showing features that have since changed.
This behaves the same but adds `Cache-Control: no-store`.

Run from the frontend folder:   python dev_server.py
"""

from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer


class NoCacheHandler(SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header("Cache-Control", "no-store, max-age=0")
        super().end_headers()


if __name__ == "__main__":
    server = ThreadingHTTPServer(("127.0.0.1", 5500), NoCacheHandler)
    print("Serving the frontend at http://127.0.0.1:5500 (no caching)")
    server.serve_forever()
