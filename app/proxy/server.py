from __future__ import annotations

import asyncio
import os
import time
from email.utils import formatdate
from pathlib import Path
from urllib.parse import urlencode

from aiohttp import web

from app.cache.resources import load_resource
from app.renderer.rewrite import append_query, canonical_url
from app.scheduler.manager import MAX_RESOURCE_BYTES
from app.search.engine import SearchEngine
from app.search.meta import RealtimeMetadata

IMAGES = (
    Path(__file__).resolve().parent.parent
    / "search"
    / "templates"
    / "se_2000"
    / "images"
)

routes = web.RouteTableDef()
engine = SearchEngine()


def _clamp(value: float, min_value: float, max_value: float) -> float:
    return max(min_value, min(value, max_value))


@routes.get("/")
async def landing(request: web.Request) -> web.Response:
    return web.Response(
        text=engine.return_landing_page().getvalue(), content_type="text/html"
    )


@routes.get("/search")
async def handle_search(request: web.Request) -> web.Response:
    query = request.query.get("q", "")
    page = int(request.query.get("page", 1))

    query_metadata, captures = engine.perform_query(query)

    if len(captures) > 0:
        pages = engine.paginate_results(captures)
        page = _clamp(page, 1, len(pages))

        realtime_metadata = RealtimeMetadata.from_dict(
            {
                "results_offset": 1
                + (page - 1) * int(os.getenv("RESULTS_PER_PAGE", "10")),
                "results_on_page": len(pages[page - 1])
                + ((page - 1) * int(os.getenv("RESULTS_PER_PAGE", "10"))),
                "next_page": _clamp(1 + page, 1, len(pages)),
            }
        )

        results = engine.stitch_results(pages)
        html = engine.redraw(results[page - 1], query_metadata, realtime_metadata)
    else:
        html = engine.return_no_results(query_metadata)

    return web.Response(text=html.getvalue(), content_type="text/html")


def _submitted_query(request: web.Request) -> str:
    pairs = []
    skipped_target = False

    for key, value in request.query.items():
        if key == "url" and not skipped_target:
            skipped_target = True
            continue
        pairs.append((key, value))

    return urlencode(pairs)


def _replay_target(request: web.Request) -> str | None:
    canon = canonical_url(request.query.get("url", ""))
    if canon is None:
        return None

    submitted = _submitted_query(request)
    if not submitted:
        return canon

    return canonical_url(append_query(canon, submitted))


def _resource_response(body: bytes, content_type: str) -> web.Response:
    media = content_type.split(";", 1)[0].strip().lower()
    headers = {"Content-Type": content_type}
    if media in {"text/html", "application/xhtml+xml"}:
        headers["Cache-Control"] = "no-cache"
        headers["Pragma"] = "no-cache"
    else:
        headers["Cache-Control"] = "public, max-age=86400"
        headers["Expires"] = formatdate(time.time() + 86400, usegmt=True)

    return web.Response(body=body, headers=headers)


@routes.get("/replay")
@routes.post("/replay")
async def replay(request: web.Request) -> web.Response:
    target = _replay_target(request)
    if target is None:
        return web.Response(
            status=400, text="Missing or invalid url", content_type="text/plain"
        )

    method = "GET"
    submission = None
    submission_type = ""
    if request.method == "POST":
        if (
            request.content_length is not None
            and request.content_length > MAX_RESOURCE_BYTES
        ):
            return web.Response(
                status=413,
                text="The form submission is too large.",
                content_type="text/plain",
            )

        submission = await request.read()
        if len(submission) > MAX_RESOURCE_BYTES:
            return web.Response(
                status=413,
                text="The form submission is too large.",
                content_type="text/plain",
            )
        method = "POST"
        submission_type = request.headers.get("Content-Type", "")

    loaded = await asyncio.to_thread(
        load_resource, target, method, submission, submission_type
    )
    if loaded is None:
        return web.Response(
            status=502,
            text="The gateway could not retrieve this file.",
            content_type="text/plain",
        )

    body, content_type = loaded
    return _resource_response(body, content_type)


def create_app() -> web.Application:
    app = web.Application()
    app.add_routes(routes)
    app.router.add_static("/images/", IMAGES)
    print("Web app started")
    return app
