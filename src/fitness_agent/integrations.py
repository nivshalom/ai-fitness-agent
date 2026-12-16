"""Real HTTP and browser transports backed by a synthetic loopback service."""

from collections.abc import Iterator
from contextlib import contextmanager
from html import escape
from http.client import HTTPConnection, HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files
from string import Template
from threading import Thread

from pydantic import ValidationError

from .fixtures import CLIENT_BY_ID, checkins_for, telemetry_for
from .models import CheckIn, Telemetry
from .sources import SourceError

HOST = "127.0.0.1"
_BODY_LIMIT = 64 * 1024


def _render_portal(client_id: str) -> str:
    entries = []
    for index, item in enumerate(checkins_for(client_id)):
        day = item.day.isoformat()
        entries.append(
            f'<article><h2><button aria-expanded="false" aria-controls="entry-{index}">'
            f'Check-in {day}</button></h2><div id="entry-{index}" hidden>'
            f'<time datetime="{day}">{day}</time>'
            f'<p class="highlight">{escape(item.highlight)}</p>'
            f'<p class="barrier">{escape(item.barrier)}</p></div></article>'
        )
    template = Template(files(__package__).joinpath("checkin.html").read_text(encoding="utf-8"))
    return template.substitute(
        client_id=escape(client_id), label=escape(CLIENT_BY_ID[client_id].label),
        entries="\n".join(entries) or "<p>No submitted check-ins.</p>",
    )


class _FixtureHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        route, _, client_id = self.path.rpartition("/")
        if client_id not in CLIENT_BY_ID:
            self._send(404, "text/plain", "Unknown demo profile.")
        elif route == "/v1/telemetry":
            self._send(200, "application/json", telemetry_for(client_id).model_dump_json())
        elif route == "/check-ins":
            self._send(200, "text/html", _render_portal(client_id))
        else:
            self._send(404, "text/plain", "Unknown route.")

    def _send(self, status: int, content_type: str, value: str) -> None:
        body = value.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", f"{content_type}; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:
        # Keep raw paths and HTTP activity out of the workflow log.
        pass


@contextmanager
def fixture_server() -> Iterator[int]:
    try:
        server = ThreadingHTTPServer((HOST, 0), _FixtureHandler)
    except OSError:
        raise SourceError("Could not start the loopback fixture service.") from None
    with server:
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        thread.start()
        try:
            yield server.server_port
        finally:
            server.shutdown()
            thread.join()


class HttpTracking:
    def __init__(self, port: int) -> None:
        self.port = port

    def telemetry(self, client_id: str) -> Telemetry:
        conn = HTTPConnection(HOST, self.port, timeout=5)
        try:
            conn.request("GET", f"/v1/telemetry/{client_id}", headers={"Accept": "application/json"})
            with conn.getresponse() as response:
                if response.status != 200 or response.headers.get_content_type() != "application/json":
                    raise SourceError("Tracking API returned an unexpected response.")
                body = response.read(_BODY_LIMIT + 1)
            if len(body) > _BODY_LIMIT:
                raise SourceError("Tracking API response exceeded the size limit.")
            return Telemetry.model_validate_json(body)
        except (OSError, HTTPException):
            raise SourceError("Could not reach the loopback tracking API.") from None
        except ValidationError:
            raise SourceError("Tracking API payload failed schema validation.") from None
        finally:
            conn.close()


class BrowserCheckIns:
    def __init__(self, port: int) -> None:
        self.origin = f"http://{HOST}:{port}"

    def checkins(self, client_id: str) -> tuple[CheckIn, ...]:
        try:
            from playwright.sync_api import Error, Route, sync_playwright
        except ImportError:
            raise SourceError("Install the browser extra to run integration mode.") from None

        def allow_local(route: Route) -> None:
            if route.request.url.startswith(f"{self.origin}/"):
                route.continue_()
            else:
                route.abort()

        try:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch()
                try:
                    with browser.new_context(service_workers="block") as context:
                        context.route("**/*", allow_local)
                        page = context.new_page()
                        page.set_default_timeout(5_000)
                        response = page.goto(f"{self.origin}/check-ins/{client_id}", wait_until="domcontentloaded")
                        if response is None or not response.ok:
                            raise SourceError("The fixture portal returned an unexpected response.")
                        if page.locator("main").get_attribute("data-client") != client_id:
                            raise SourceError("The fixture portal returned the wrong demo profile.")

                        checkins = []
                        for article in page.locator("article").all():
                            article.get_by_role("button").click()
                            day = article.locator("time")
                            day.wait_for(state="visible")
                            checkins.append(CheckIn.model_validate({
                                "day": day.get_attribute("datetime"),
                                "highlight": article.locator(".highlight").inner_text(),
                                "barrier": article.locator(".barrier").inner_text(),
                            }))
                        return tuple(checkins)
                finally:
                    browser.close()
        except Error:
            raise SourceError(
                "Could not read the local portal with Chromium. Run 'python -m playwright install chromium'."
            ) from None
        except ValidationError:
            raise SourceError("Check-in fields did not match the expected schema.") from None
