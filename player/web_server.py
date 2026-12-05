"""The Player build's page server: the built Nuxt 4 pages plus the same /api allow-list as
web/server/api/[...path].ts, so the Player build needs no Node.

The pages are generated once (`nuxi generate`; the app is ssr: false) into a folder of static files.
The browser only talks to this server. It forwards only allowed /api paths to the gateway on
127.0.0.1, keeps the session cookies HttpOnly, and removes the `server` header.

    python player/web_server.py --pages web/.output/public --gateway http://127.0.0.1:8300 --port 3100
"""
import argparse
import contextlib
import re
from pathlib import Path

import httpx
from starlette.applications import Starlette
from starlette.background import BackgroundTask
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, Response, StreamingResponse
from starlette.routing import Route

# Keep in step with web/server/api/[...path].ts (tests/test_player.py checks they match).
ALLOWED = [
    ("GET", re.compile(r"^health$")),
    ("POST", re.compile(r"^auth/(register|login|logout|logout-all|forgot|reset|refresh)$")),
    ("GET", re.compile(r"^me$")),
    ("GET", re.compile(r"^me/stats$")),
    ("POST", re.compile(r"^me/(password|username|delete)$")),
    ("GET", re.compile(r"^leaderboard/(mystery|kitchen|quiz)$")),
    ("GET", re.compile(r"^games/(mystery|kitchen|quiz)/[a-z0-9/]{1,80}$")),
    ("POST", re.compile(r"^games/(mystery|kitchen|quiz)/[a-z0-9/]{1,80}$")),
]
SEND = {"cookie", "content-type", "accept", "user-agent"}
DROP_BACK = {"server", "x-powered-by", "transfer-encoding", "connection", "keep-alive"}
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}
NOT_FOUND = {"error": {"code": "not_found", "message": "That page does not exist."}}
GATEWAY_DOWN = {"error": {"code": "gateway_down", "message": "The arcade server is not answering. Please try again in a moment."}}


def allowed(method, path):
    return ".." not in path and any(m == method and pattern.match(path) for m, pattern in ALLOWED)


def create_app(pages, gateway):
    pages = Path(pages).resolve()
    client = httpx.AsyncClient(base_url=gateway, timeout=httpx.Timeout(120.0, connect=3.0))

    async def api(request: Request):
        path = request.path_params["path"].lstrip("/")
        if not allowed(request.method, path):
            return JSONResponse(NOT_FOUND, status_code=404, headers={"Cache-Control": "no-store", **SECURITY_HEADERS})
        headers = {k: v for k, v in request.headers.items() if k.lower() in SEND}
        # Overwrite anything the browser sent; the gateway trusts it only when told to.
        headers["x-forwarded-for"] = request.client.host if request.client else "127.0.0.1"
        body = await request.body()
        try:
            upstream = await client.send(client.build_request(request.method, "/" + path, content=body or None, headers=headers), stream=True)
        except httpx.HTTPError:
            return JSONResponse(GATEWAY_DOWN, status_code=503, headers={"Cache-Control": "no-store", **SECURITY_HEADERS})
        response = StreamingResponse(upstream.aiter_raw(), status_code=upstream.status_code, background=BackgroundTask(upstream.aclose))
        raw = [(k.encode("latin-1"), v.encode("latin-1")) for k, v in upstream.headers.multi_items() if k.lower() not in DROP_BACK]
        raw += [(b"cache-control", b"no-store")] if "cache-control" not in upstream.headers else []
        raw += [(k.lower().encode(), v.encode()) for k, v in SECURITY_HEADERS.items() if k.lower() not in upstream.headers]
        response.raw_headers = raw  # keeps every Set-Cookie line
        return response

    async def page(request: Request):
        relative = request.path_params.get("path", "").lstrip("/")
        target = (pages / relative).resolve()
        if relative and target.is_file() and pages in target.parents:
            cache = "public, max-age=31536000, immutable" if relative.startswith("_nuxt/") else "no-cache"
            return FileResponse(target, headers={"Cache-Control": cache, **SECURITY_HEADERS})
        if relative.startswith("_nuxt/") or "." in relative.rsplit("/", 1)[-1]:
            return Response("Not found", status_code=404, headers=SECURITY_HEADERS)
        # Every other path is a page of the single-page app.
        shell = pages / "200.html" if (pages / "200.html").exists() else pages / "index.html"
        return FileResponse(shell, headers={"Cache-Control": "no-cache", **SECURITY_HEADERS})

    routes = [
        Route("/api/{path:path}", api, methods=["GET", "POST", "PUT", "DELETE", "PATCH"]),
        Route("/{path:path}", page, methods=["GET", "HEAD"]),
    ]
    @contextlib.asynccontextmanager
    async def lifespan(app):
        yield
        await client.aclose()

    return Starlette(routes=routes, lifespan=lifespan)


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--pages", required=True)
    parser.add_argument("--gateway", default="http://127.0.0.1:8300")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=3100)
    args = parser.parse_args(argv)
    import uvicorn
    uvicorn.run(create_app(args.pages, args.gateway), host=args.host, port=args.port,
                server_header=False, proxy_headers=False, log_level="warning", access_log=False)


if __name__ == "__main__":
    main()
