from pathlib import Path

from aiohttp import web

from app.search.engine import SearchEngine

IMAGES = (
    Path(__file__).resolve().parent.parent
    / "search"
    / "templates"
    / "se_2000"
    / "images"
)

routes = web.RouteTableDef()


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
    captures = engine.perform_query(query)
    pages = engine.paginate_results(captures)
    results = engine.stitch_results(pages)
    frontend = engine.substitute_frontend({"query": query})
    html = engine.substitute_results(frontend, results[page])

    return web.Response(text=html.getvalue(), content_type="text/html")


app = web.Application()
app.add_routes(routes)
app.router.add_static("/images/", IMAGES)

if __name__ == "__main__":
    web.run_app(app)
