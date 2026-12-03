from aiohttp import web

from app.cache.database import initialize_database
from app.proxy.server import create_app

initialize_database()

if __name__ == "__main__":
    app = create_app()
    web.run_app(app)
