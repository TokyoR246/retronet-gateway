import os
from pathlib import Path

from aiohttp import web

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


def _clamp(value: float, min_value: float, max_value: float) -> float:
    return max(min_value, min(value, max_value))


@routes.get("/")
async def hello(request: web.Request) -> web.Response:
    greeting_msg = (
        "Hello from the modern computer's web server! "
        "If you can see this message, that means the proxy is correctly "
        "serving webpage content over the LAN connection, and no Internet "
        "connection is involved on the vintage computer's side."
    )
    return web.Response(text=greeting_msg)


@routes.get("/search")
async def handle_search(request: web.Request) -> web.Response:
    query = request.query.get("q", "")
    page = int(request.query.get("page", 1))

    engine = SearchEngine()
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


def create_app() -> web.Application:
    app = web.Application()
    app.add_routes(routes)
    app.router.add_static("/images/", IMAGES)
    print("Web app started")
    return app
