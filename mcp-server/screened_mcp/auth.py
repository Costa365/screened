from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from screened_mcp.client import InvalidKeyError, ScreenedClient, ScreenedError

KEY_PREFIX = "scr_"
PUBLIC_PATHS = {"/health"}


def get_api_key(authorization: str | None) -> str | None:
    scheme, _, token = (authorization or "").partition(" ")
    token = token.strip()
    if scheme.lower() != "bearer" or not token.startswith(KEY_PREFIX):
        return None
    return token


class ApiKeyMiddleware:
    """Refuse requests that don't carry a working Screened API key.

    The 401 deliberately has no resource_metadata pointer, and the server publishes
    no OAuth metadata: clients would otherwise start a sign-in flow that doesn't exist.
    """

    def __init__(self, app: ASGIApp, client: ScreenedClient):
        self.app = app
        self.client = client

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["path"] in PUBLIC_PATHS:
            await self.app(scope, receive, send)
            return

        api_key = get_api_key(Headers(scope=scope).get("authorization"))
        response = None
        if api_key is None:
            response = self._unauthorized("Send a Screened API key as 'Authorization: Bearer scr_...'.")
        else:
            try:
                await self.client.check_key(api_key)
            except InvalidKeyError as exc:
                response = self._unauthorized(str(exc))
            except ScreenedError as exc:
                response = JSONResponse({"error": str(exc)}, status_code=503)

        await (response or self.app)(scope, receive, send)

    @staticmethod
    def _unauthorized(message: str) -> JSONResponse:
        return JSONResponse(
            {"error": message}, status_code=401, headers={"WWW-Authenticate": "Bearer"}
        )
