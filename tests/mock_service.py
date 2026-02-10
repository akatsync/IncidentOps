"""Minimal HTTP server for testing: /health and /ready. Can be toggled to fail (503)."""
import os
import threading
from http.server import HTTPServer, BaseHTTPRequestHandler

PORT = int(os.environ.get("PORT", "8080"))
FAIL = os.environ.get("FAIL", "0") == "1"  # Set FAIL=1 to return 503


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path in ("/health", "/ready", "/"):
            code = 503 if FAIL else 200
            self.send_response(code)
            self.send_header("Content-Type", "text/plain")
            self.end_headers()
            self.wfile.write(b"ok" if code == 200 else b"unhealthy")
        elif self.path == "/metrics":
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; version=0.0.4")
            self.end_headers()
            val = 0 if FAIL else 1
            self.wfile.write(f"# HELP mock_up Mock service up (1=healthy)\nmock_up {val}\n".encode())
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, format, *args):
        pass


def main():
    server = HTTPServer(("0.0.0.0", PORT), Handler)
    print(f"Mock service on :{PORT} (FAIL={FAIL})")
    server.serve_forever()


if __name__ == "__main__":
    main()
