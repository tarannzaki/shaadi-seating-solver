"""Runs the website and the Lambda code on your own PC:  python local_server.py

POST requests go to the same lambda_handler that AWS will call, so what works
here works on Lambda. Open http://localhost:8000 and press Ctrl+C to stop.
"""

import sys
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "backend"))

from lambda_function import lambda_handler


class Handler(SimpleHTTPRequestHandler):
    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        event = {"body": self.rfile.read(length).decode("utf-8")}
        result = lambda_handler(event, None)
        body = result["body"].encode("utf-8")
        self.send_response(result["statusCode"])
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    website = partial(Handler, directory=str(ROOT / "frontend"))
    print("Open http://localhost:8000  (Ctrl+C to stop)")
    ThreadingHTTPServer(("127.0.0.1", 8000), website).serve_forever()
