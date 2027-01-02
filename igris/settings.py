"""Settings, read from environment variables. See .env.example."""

import os
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

from igris.blocks import BlockLimits
from igris.patterns import PatternLimits


CONSOLE_HOST = "igris.localhost"  # browsers send this name to this computer; the console's login belongs to it alone


def load_env(path=".env"):
    """Adds KEY=value lines from a file to the environment. Variables that are already set win."""
    file = Path(path)
    if file.is_file():
        for line in file.read_text(encoding="utf-8").splitlines():
            name, separator, value = line.partition("=")
            if separator and not name.lstrip().startswith("#"):
                os.environ.setdefault(name.strip(), value.strip())


def secret(name: str) -> str:
    value = os.environ.get(name, "")
    if len(value) < 16 or not value.isascii() or not value.isprintable() or " " in value:
        raise ValueError(f"set {name} to a random value of at least 16 characters (see .env.example)")
    return value


@dataclass(frozen=True)
class Settings:
    mcp_token: str = field(repr=False)  # IGRIS shows this to the real MCP server; agents never see it
    app_secret: str = field(repr=False)  # IGRIS shows this to the web app; visitors never see it
    mcp_url: str = "http://127.0.0.1:8000/mcp"
    app_url: str = "http://127.0.0.1:8001"
    database: str = "igris.db"
    proxy_port: int = 8100
    guard_port: int = 8300
    console_port: int = 8200
    block_limits: BlockLimits = BlockLimits()
    pattern_limits: PatternLimits = PatternLimits()

    explainer: str = "off"  # or "api", or "claude-code" for our own testing
    llm_key: str = field(default="", repr=False)
    llm_url: str = "https://api.anthropic.com"
    explanations_per_day: int = 20
    explanations_per_incident: int = 3
    explain_timeout: float = 60

    # The web app's logins, and its answer to a wrong password, which visitors using a canary must get too.
    login_paths: tuple[str, ...] = ("/login",)
    login_failed: tuple[int, str] = (401, "Wrong user name or password")

    # Starting guesses, to be adjusted after measurement.
    requests_per_second: float = 50  # for each agent and each web address
    burst: int = 100
    max_request: int = 256 * 1024
    max_result: int = 1024 * 1024  # one tool result
    max_page: int = 10 * 1024 * 1024  # one web response
    timeout: float = 30

    def __post_init__(self):
        for url in (self.mcp_url, self.app_url):
            if urlsplit(url).scheme not in ("http", "https") or not urlsplit(url).hostname:
                raise ValueError(f"not a web address: {url!r}")
        if urlsplit(self.app_url).path.strip("/") or urlsplit(self.app_url).query:
            raise ValueError("the web app address must not contain a path")
        if not self.login_paths or not all(path.startswith("/") for path in self.login_paths):
            raise ValueError("IGRIS_LOGIN_PATH needs one or more paths that start with /")
        if self.explainer not in ("off", "api", "claude-code"):
            raise ValueError("IGRIS_EXPLAINER must be off, api or claude-code")
        if self.explainer == "api" and not self.llm_key:
            raise ValueError("set IGRIS_LLM_KEY to use the api explainer (see .env.example)")

    @classmethod
    def from_env(cls):
        load_env()
        get = os.environ.get
        return cls(
            mcp_token=secret("IGRIS_MCP_TOKEN"),
            app_secret=secret("IGRIS_APP_SECRET"),
            mcp_url=get("IGRIS_MCP_URL", cls.mcp_url),
            app_url=get("IGRIS_APP_URL", cls.app_url),
            database=get("IGRIS_DATABASE", cls.database),
            proxy_port=int(get("IGRIS_PROXY_PORT", cls.proxy_port)),
            guard_port=int(get("IGRIS_GUARD_PORT", cls.guard_port)),
            console_port=int(get("IGRIS_CONSOLE_PORT", cls.console_port)),
            login_paths=tuple(
                path.strip() for path in get("IGRIS_LOGIN_PATH", ",".join(cls.login_paths)).split(",") if path.strip()
            ),
            explainer=get("IGRIS_EXPLAINER", cls.explainer),
            llm_key=get("IGRIS_LLM_KEY", ""),
            explanations_per_day=int(get("IGRIS_EXPLANATIONS_PER_DAY", cls.explanations_per_day)),
            explanations_per_incident=int(get("IGRIS_EXPLANATIONS_PER_INCIDENT", cls.explanations_per_incident)),
            block_limits=BlockLimits(
                never_block=frozenset(a.strip() for a in get("IGRIS_NEVER_BLOCK", "").split(",") if a.strip())
            ),
        )
