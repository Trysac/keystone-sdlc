import json
from http.server import BaseHTTPRequestHandler, HTTPServer


def serve(place_order, port: int = 8080) -> None:
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            order = place_order(body["sku"], int(body["qty"]))
            self.send_response(201)
            self.end_headers()
            self.wfile.write(json.dumps({"id": order.id}).encode())

    HTTPServer(("127.0.0.1", port), Handler).serve_forever()
