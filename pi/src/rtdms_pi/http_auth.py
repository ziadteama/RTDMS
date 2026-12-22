"""THR-3. Authenticate before dispatch, including the imported MJPEG handler."""

from collections.abc import Callable
from http.server import BaseHTTPRequestHandler
from typing import Any

from .ownership import Ownership


class _GuardedIO:
    """Stop ongoing streams and incomplete POSTs at ownership changes."""

    def __init__(self, stream: Any, current: Callable[[], bool]) -> None:
        self.stream = stream
        self.current = current

    def __getattr__(self, name: str) -> Any:
        return getattr(self.stream, name)

    def write(self, data: bytes) -> int:
        if not self.current():
            raise ConnectionAbortedError
        return int(self.stream.write(data))

    def read(self, size: int) -> bytes:
        data = bytes(self.stream.read(size))
        if not self.current():
            raise ConnectionAbortedError
        return data


def protected(
    handler: type[BaseHTTPRequestHandler], owner: Ownership
) -> type[BaseHTTPRequestHandler]:
    class Protected(handler):  # type: ignore[valid-type,misc]
        wfile: Any
        rfile: Any

        def log_message(self, format: str, *args: object) -> None:
            pass  # including malformed requests and query strings

        def parse_request(self) -> bool:
            if not super().parse_request():
                return False
            generation = owner.generation
            headers = self.headers.get_all("Authorization", [])
            if len(headers) != 1 or not owner.bearer(headers[0]):
                self.close_connection = True
                self.send_response(401)
                self.send_header("WWW-Authenticate", "Bearer")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return False

            def current() -> bool:
                return generation == owner.generation

            self.wfile = _GuardedIO(self.wfile, current)
            self.rfile = _GuardedIO(self.rfile, current)
            return True

        def handle(self) -> None:
            try:
                super().handle()
            except ConnectionError:
                self.close_connection = True

    return Protected
