"""Input handling shared by the tools: the date type, and readable errors for bad input."""

import re
from datetime import date
from typing import Annotated, Any

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError, UnexpectedToolError
from pydantic import BeforeValidator, ValidationError


def parse_date(value: Any) -> date:
    # Other formats are refused, not guessed: 01/12/2026 is two different dates.
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise ValueError("must be a date in YYYY-MM-DD format, such as 2026-12-31")
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise ValueError("is not a real date. Check the month and day") from None


IsoDate = Annotated[date, BeforeValidator(parse_date)]


def describe_errors(exc: ValidationError) -> str:
    problems = []
    for error in exc.errors(include_url=False, include_input=False):
        field = ".".join(str(part) for part in error["loc"])
        if error["type"] == "value_error":
            message = str(error["ctx"]["error"])
        elif error["type"] == "missing":
            message = "is required"
        else:
            message = error["msg"].replace("Input should be", "must be", 1)
        problems.append(f"{field} {message}.")
    return " ".join(problems)


class ReadableMCPServer(MCPServer):
    """Replaces raw pydantic errors with a sentence for each input that is wrong."""

    async def call_tool(self, name: str, arguments: dict[str, Any], *args: Any, **kwargs: Any) -> Any:
        try:
            return await super().call_tool(name, arguments, *args, **kwargs)
        except UnexpectedToolError:
            raise
        except ToolError as exc:
            if isinstance(exc.__cause__, ValidationError):
                raise ToolError(describe_errors(exc.__cause__)) from exc.__cause__
            raise
