"""Windows-only local FACEIT profile. Keep the browser on the existing Steam origin."""
import json
import logging
import os
from pathlib import Path
import ssl
import sys
from threading import Event, Thread

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "out" / "native"
CALLBACK = "/api/v1/auth/faceit/callback"
ORIGIN = "https://localhost:3000"
FIELDS = ("FACEIT_CLIENT_ID", "FACEIT_CLIENT_SECRET", "FACEIT_API_KEY")


def decrypt(name):
    sys.path.insert(0, str(ROOT / "services/render-agent"))
    import secure_store
    secure_store.ENTROPY = b"demolens-local-v1"
    return secure_store._crypt((DATA / name).read_bytes(), False)


def api_config():
    values = json.loads(decrypt("faceit.dpapi"))
    if set(values) != set(FIELDS) or not all(isinstance(v, str) and v.strip() for v in values.values()):
        raise ValueError("Incomplete FACEIT configuration")
    if (DATA / "downloads.dpapi").is_file():
        token = decrypt("downloads.dpapi").decode("ascii").strip()
        if not token or not token.isprintable():
            raise ValueError("Invalid Downloads token")
        values.update(FACEIT_DOWNLOADS_TOKEN=token, FACEIT_AUTO_IMPORT_ENABLED="1")
    return dict(values, FACEIT_LEGACY_DOWNLOADS="0", FACEIT_REDIRECT_URI=ORIGIN + CALLBACK, DJANGO_ALLOWED_HOSTS="127.0.0.1,localhost",
                DJANGO_DEBUG="0", SECURE_SSL_REDIRECT="0", SECURE_HSTS_SECONDS="0")


def isolated_env():
    if __package__:
        from . import native
    else:
        import native
    api, _ = native.runtime_env(DATA, native.load_secret(DATA), use_saved=True)
    api.update(api_config())
    return api


def callback_only(app):
    def handle(environ, start_response):
        if (environ.get("HTTP_HOST") != "localhost:3000" or environ.get("PATH_INFO") != CALLBACK
                or environ.get("REQUEST_METHOD") != "GET"):
            start_response("404 Not Found", [("Content-Length", "0")])
            return [b""]
        environ["wsgi.url_scheme"] = "https"
        environ["HTTPS"] = "on"
        return app(environ, start_response)
    return handle


def steam_history_loop(stop, discover, close_connections, interval=120):
    """Run Valve discovery in the local API process so manual checks share its lock."""
    while not stop.is_set():
        try:
            close_connections()
            discover()
        except Exception:
            logging.getLogger(__name__).warning("Local Steam discovery could not complete")
        finally:
            close_connections()
        if stop.wait(interval):
            break


def serve(api_port=18000, tls_port=3000):
    # Both ports share the same in-memory PKCE cache and one-time login codes.
    sys.path.insert(0, str(ROOT / "services/core-api"))
    from config.wsgi import application
    from django.conf import settings
    from django.db import close_old_connections
    from django.core.servers.basehttp import ThreadedWSGIServer, WSGIRequestHandler

    class QuietHandler(WSGIRequestHandler):
        def log_message(self, *args):
            pass  # never log OAuth query strings

    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(DATA / "localhost.pem", DATA / "localhost.key", decrypt("localhost.dpapi"))

    class CallbackServer(ThreadedWSGIServer):
        def get_request(self):
            sock, addr = super().get_request()
            sock.settimeout(15)
            return context.wrap_socket(sock, server_side=True, do_handshake_on_connect=False), addr

    with (
        CallbackServer(("127.0.0.1", tls_port), QuietHandler, allow_reuse_address=False) as tls,
        ThreadedWSGIServer(("127.0.0.1", api_port), QuietHandler, allow_reuse_address=False) as api,
    ):
        tls.set_app(callback_only(application))
        api.set_app(application)
        Thread(target=tls.serve_forever, daemon=True).start()
        stop = Event()
        if settings.STEAM_HISTORY_AUTO_DISCOVERY_ENABLED and settings.STEAM_WEB_API_KEY:
            from matches.steam_access import discover_steam_history

            Thread(
                target=steam_history_loop, args=(stop, discover_steam_history, close_old_connections),
                daemon=True, name="steam-history",
            ).start()
        try:
            api.serve_forever()
        finally:
            stop.set()


if __name__ == "__main__":
    environment = isolated_env()
    os.environ.clear()
    os.environ.update(environment)
    serve()
