"""Lab only: the small web app that IGRIS protects. Run with: python -m lab.web_app"""

from urllib.parse import parse_qs

import uvicorn
from starlette.applications import Starlette
from starlette.responses import HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse
from starlette.routing import Route

from igris.settings import load_env, secret

PRODUCTS = {1: "Desk lamp", 2: "Office chair", 3: "Notebook"}
USER, PASSWORD = "demo", "demo-password"  # invented, valid only in this lab app


async def home(request):
    links = "".join(f'<li><a href="/products/{n}">{name}</a></li>' for n, name in request.app.state.products.items())
    return HTMLResponse(f'<h1>Lab shop</h1><ul>{links}</ul><a href="/login">Log in</a>')


async def product(request):
    name = request.app.state.products.get(request.path_params["number"])
    return JSONResponse({"name": name}) if name else PlainTextResponse("Not found", 404)


async def login(request):
    if request.method == "GET":
        return HTMLResponse('<form method="post"><input name="user"><input name="password" type="password"><button>Log in</button></form>')
    form = parse_qs((await request.body()).decode("utf-8", "replace"))
    if (form.get("user"), form.get("password")) != ([USER], [PASSWORD]):
        return PlainTextResponse("Wrong user name or password", 401)
    reply = RedirectResponse(request.url_for("account"), 303)
    reply.set_cookie("session", "lab-session", httponly=True, samesite="lax")
    reply.set_cookie("theme", "light")
    return reply


async def account(request):
    if request.cookies.get("session") != "lab-session":
        return RedirectResponse(request.url_for("login"), 303)
    return HTMLResponse("<h1>Your account</h1>")


class LabWebApp:
    """An ASGI application that accepts only the guard's credential."""

    def __init__(self, app_secret: str, products=PRODUCTS):
        self.requests = []  # the scope of every request that really arrived
        self._expected = [app_secret.encode()]
        self.products = products
        self._app = Starlette(routes=[
            Route("/", home),
            Route("/products/{number:int}", product),
            Route("/login", login, methods=["GET", "POST"]),
            Route("/account", account),
        ])
        self._app.state.products = products

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            if [value for name, value in scope["headers"] if name == b"x-igris-guard"] != self._expected:
                return await PlainTextResponse("Forbidden", 403)(scope, receive, send)
            self.requests.append(scope)
        await self._app(scope, receive, send)


if __name__ == "__main__":
    load_env()
    uvicorn.run(LabWebApp(secret("IGRIS_APP_SECRET")), host="127.0.0.1", port=8001, log_level="warning")
