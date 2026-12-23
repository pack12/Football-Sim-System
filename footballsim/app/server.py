"""A small web server for one player. It only listens on this computer."""
from __future__ import annotations

import json
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from ..league.page import PAGE
from ..league.talks import ContractOffer
from .game import Busy, Game

HERE = Path(__file__).parent
FILES = {"/app.js": ("app.js", "text/javascript"), "/app.css": ("app.css", "text/css")}
PORT = 8137


def number(sent: dict, key: str, kind: type = int):
    """A number from the page, which could be anything."""
    try:
        value = float(sent[key])
        if value != value or abs(value) > 1e9 or isinstance(sent[key], bool):
            raise ValueError
        return kind(value)
    except (KeyError, TypeError, ValueError):
        raise KeyError(f"The {key} should be a number.") from None


def read_deal(sent: dict) -> ContractOffer:
    return ContractOffer(number(sent, "years"), round(number(sent, "pay", float), 2), number(sent, "guaranteed", float) / 100)


def ids(sent: dict, key: str) -> list[int]:
    men = sent.get(key)
    if not isinstance(men, list) or not all(type(m) is int for m in men):
        raise KeyError("Which players?")
    return men


def shell(state: dict) -> str:
    """The league page, with the game's own screens on top."""
    data = json.dumps(state["league"], separators=(",", ":")).replace("</", "<\\/")
    page = PAGE.read_text(encoding="utf-8").replace("__DATA__", data)
    page = page.replace("</head>", '<link rel="stylesheet" href="/app.css"><script>window.APP = true</script></head>')
    return page.replace("</body>", '<script src="/app.js"></script></body>')


class Handler(BaseHTTPRequestHandler):
    game: Game
    protocol_version = "HTTP/1.1"

    def log_message(self, *args) -> None:
        pass

    def _send(self, status: int, body: str | bytes, kind: str = "application/json") -> None:
        body = body.encode() if isinstance(body, str) else body
        self.send_response(status)
        self.send_header("Content-Type", f"{kind}; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "SAMEORIGIN")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status: int, data: dict) -> None:
        self._send(status, json.dumps(data, separators=(",", ":")))

    def _trusted(self) -> bool:
        """Another web site must not be able to reach the game through your browser."""
        port = self.server.server_address[1]
        return self.headers.get("Host") in (f"127.0.0.1:{port}", f"localhost:{port}")

    def do_GET(self) -> None:
        if not self._trusted():
            return self._json(403, {"error": "Not allowed."})
        url = urlsplit(self.path)
        try:
            if url.path == "/":
                self._send(200, shell(self.game.state()), "text/html")
            elif url.path in FILES:
                name, kind = FILES[url.path]
                self._send(200, (HERE / name).read_bytes(), kind)
            elif url.path == "/api/state":
                self._json(200, self.game.state())
            elif url.path == "/api/saves":
                self._json(200, self.game.list_saves())
            elif url.path == "/api/job":
                self._json(200, {"job": self.game.job})
            elif url.path in ("/api/result", "/api/history", "/api/review"):
                asked = {k: v[0] for k, v in parse_qs(url.query).items()}
                year = number(asked, "year") if "year" in asked else None
                self._json(200, self.game.result(number(asked, "week"), year) if url.path == "/api/result"
                           else self.game.history(year) if url.path == "/api/history" else self.game.review())
            elif url.path in ("/api/player", "/api/shop", "/api/preview"):
                asked = {k: v[0] for k, v in parse_qs(url.query).items()}
                id = number(asked, "player")
                self._json(200, self.game.player(id) if url.path == "/api/player" else self.game.shop(id) if url.path == "/api/shop"
                           else self.game.preview(id, read_deal(asked)))
            elif url.path == "/game":
                week = parse_qs(url.query).get("week", [""])[0]
                if not week.isdigit():
                    raise KeyError("Which week?")
                self._send(200, self.game.watch(int(week)).read_bytes(), "text/html")
            else:
                self._json(404, {"error": "There is nothing here."})
        except KeyError as problem:
            self._json(400, {"error": str(problem.args[0])})
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_POST(self) -> None:
        # The extra header cannot be sent from another site without this server's permission.
        if not self._trusted() or self.headers.get("X-Footballsim") != "1":
            return self._json(403, {"error": "Not allowed."})
        try:
            length = int(self.headers.get("Content-Length") or 0)
            if length > 100_000:
                raise ValueError
            sent = json.loads(self.rfile.read(length) or b"{}")
            if not isinstance(sent, dict):
                raise ValueError
        except ValueError:
            self.close_connection = True
            return self._json(400, {"error": "That request makes no sense."})
        game = self.game
        actions = {"/api/pick": lambda: game.pick(str(sent.get("team"))), "/api/play": game.play, "/api/watch": game.watch_now, "/api/spring": game.spring,
                   "/api/fill": game.fill, "/api/seen": game.seen, "/api/accept": lambda: game.accept(sent.get("offer") or {}),
                   "/api/extend": lambda: game.extend(number(sent, "player"), read_deal(sent)),
                   "/api/cut": lambda: game.cut(number(sent, "player")),
                   "/api/restructure": lambda: game.restructure(number(sent, "player")),
                   "/api/saves/load": lambda: game.load_save(str(sent.get("name"))),
                   "/api/saves/new": lambda: game.new_save(str(sent.get("name") or ""), number(sent, "seed") if sent.get("seed") not in (None, "") else None, sent.get("viewing")),
                   "/api/viewing": lambda: game.set_viewing(sent.get("viewing")),
                   "/api/saves/copy": lambda: game.copy_save(str(sent.get("name"))),
                   "/api/saves/rename": lambda: game.rename_save(str(sent.get("name")), str(sent.get("to") or "")),
                   "/api/saves/delete": lambda: game.delete_save(str(sent.get("name"))),
                   "/api/trade": lambda: game.trade(ids(sent, "sends"), ids(sent, "gets"))}
        action = actions.get(urlsplit(self.path).path)
        if action is None:
            return self._json(404, {"error": "There is nothing here."})
        try:
            self._json(200, action())
        except KeyError as problem:
            self._json(400, {"error": str(problem.args[0])})
        except Busy:
            self._json(409, {"error": "One moment: the last thing you started is still running."})


def make_server(game: Game, port: int = PORT) -> ThreadingHTTPServer:
    """On this port, or the next free one."""
    handler = type("BoundHandler", (Handler,), {"game": game})
    for n in range(port, port + 20) if port else (0,):
        try:
            return ThreadingHTTPServer(("127.0.0.1", n), handler)
        except OSError:
            continue
    raise KeyError(f"No free port between {port} and {port + 19}.")


def play(file: Path, port: int = PORT, browser: bool = True) -> str | None:
    try:
        game = Game(file, ahead=True)
        server = make_server(game, port)
    except KeyError as problem:
        return str(problem.args[0])
    address = f"http://127.0.0.1:{server.server_address[1]}"
    print(f"The game is running at {address}\nKeep this window open while you play. Press Ctrl+C here to stop. "
          "Everything is saved as you go.", flush=True)
    if browser:
        webbrowser.open(address)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nSee you next time.")
    finally:
        server.server_close()
        game.close()
    return None
