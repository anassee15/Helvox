"""Skilder MCP client: gives the agent the tools of our Skilder workspace.

Skilder exposes a workspace over MCP (Streamable HTTP). Its protocol is a chain
of meta-tools: init_skilder (returns a session id), learn a role, learn its
skills (each lists its tools and their JSON schemas), then run_read_tool. In
our tests Apertus skipped init_skilder and invented the session id, so the
backend runs that chain itself on each request (about 1 s):

- the read tools of the configured skills become native functions for Apertus,
  and a call is sent to run_read_tool with the session id added;
- the skills' instructions are appended to the system prompt;
- a commune's skill is learned only once the conversation names the commune or
  a tool result gives the plot's municipality (see "Communes" below);
- `learn` (skill resources) and `execute_script` (skill scripts) stay available
  to the model, with the session id added, and so does `open_app` (Skilder Apps).

MCP Apps (extension io.modelcontextprotocol/ui): the client advertises it, so
Skilder's tools carry a `ui://` view (an HTML page) in `_meta.ui.resourceUri`:
a learned skill's card, an App opened by `open_app`. A call to such a tool also
returns an AppView, which the agent forwards to the web app; the web app renders
it in a sandboxed iframe, and the view's own calls come back through
read_ui_resource() and call_from_view(). See
https://modelcontextprotocol.io/specification/draft/extensions/apps

Communes: Helvox covers a commune when the role lists a skill named
"<Commune> <REGULATION>", e.g. "Lausanne RPGA". A commune adds itself by
publishing such a skill in the role: no Helvox code or config changes.

Docs: https://docs.skilder.ai/basics/tool. Skilder is optional: without
SKILDER_MCP_URL and SKILDER_API_KEY the agent answers without tools.
"""

import json
import os
import re
import time
from collections.abc import AsyncIterator, Awaitable
from contextlib import AsyncExitStack, asynccontextmanager
from dataclasses import dataclass
from typing import Any

import httpx2
from mcp import ClientSession
from mcp.client.streamable_http import create_mcp_http_client, streamable_http_client

from backend import tracing
from backend.schemas import AppView

CONNECT_TIMEOUT_S = 15.0
CALL_TIMEOUT_S = 45.0
MAX_RESULT_CHARS = 12000  # keeps one tool result from filling the model's context

# Skill tools not given to the model. The swisstopo server answers these ÖREB tools
# only for canton ZH ("Kanton VD wird nicht unterstützt. Verfügbar: ['ZH']", checked
# 2026-12-05), and Apertus kept calling them for Lausanne plots, up to 5 times per
# answer. The parcel lookup (swisstopo_map_query) already gives the EGRID.
HIDDEN_TOOLS = frozenset({"swisstopo_get_egrid", "swisstopo_oereb_at", "swisstopo_get_oereb_extract"})

# MCP Apps: advertised at initialize, so the server attaches its `ui://` views.
APPS_EXTENSION = "io.modelcontextprotocol/ui"
APP_MIME_TYPE = "text/html;profile=mcp-app"
CLIENT_EXTENSIONS = {APPS_EXTENSION: {"mimeTypes": [APP_MIME_TYPE]}}
# Views shown in the answer itself; the others (a learned skill's card) go with their step.
INLINE_VIEWS = frozenset({"open_app"})
# The tools a view may call through the backend: `app_action` loads an App and runs its
# tools when the user clicks, `learn` is read-only. Not `display_action`: it publishes
# workspace content, and Helvox never shows the cards that offer it.
VIEW_TOOLS = frozenset({"app_action", "learn"})
# A view's result keeps its `_meta` whole (the card reads it) but not a learned skill's
# 30k characters of text: the web app stores the views with the conversation.
VIEW_TEXT_CHARS = 2000
# Asking open_app for an App that does not exist lists them: "... Available Apps: A, B"
AVAILABLE_APPS = re.compile(r"Available Apps:\s*(.+?)\s*$", re.S)
APPS_TTL_S = 600.0  # an App published on Skilder shows up within 10 minutes
_apps: tuple[float, list[str]] | None = None  # (when, names)

DEFAULT_ROLE = "Land Development Feasibility"
# Learned for every request. Communal skills are not listed: they are learned when needed.
DEFAULT_SKILLS = "Swiss parcel and cadastre lookup"
# init_skilder takes "one agent-authored sentence, never the user's verbatim message",
# which labels the session and steers the role Skilder suggests. The agent writes it
# from the conversation (agent._task_summary); this fixed one is the fallback.
TASK_SUMMARY = (
    "Answer a resident's question on whether a plot in Switzerland can be built on: "
    "parcel and cadastre lookup, zoning, communal building rules, with cited sources."
)

SESSION_ID = re.compile(r"sks-[A-Za-z0-9-]+")
# In a learned skill: "### swisstopo_geocode (read)" ... **Input Schema:** ```json {...} ```
TOOL_SECTION = re.compile(
    r"^### (?P<name>[A-Za-z0-9_-]+) \((?P<mode>read|write)\)\n(?P<body>.*?)"
    r"\*\*Input Schema:\*\*\s*```json\n(?P<schema>.*?)\n```",
    re.M | re.S,
)


# The role lists its skills as "### <Skill name>" under "## Available Skills".
ROLE_SKILL = re.compile(r"^### (.+?)\s*$", re.M)
# A communal skill is named "<Commune> <REGULATION>": "Lausanne RPGA", "Vevey PGA".
COMMUNAL_SKILL = re.compile(r"^(?P<commune>.+?) (?P<regulation>[A-Z][A-Z0-9]+[A-Za-z]*)$")
# Where a tool result names the plot's municipality. Read as text, not JSON: a long
# result (swisstopo_geocode) is truncated to MAX_RESULT_CHARS and no longer parses.
# swisstopo_zoning_at, swisstopo_municipality_at, ...: "municipality": "Lausanne"
MUNICIPALITY_FIELD = re.compile(r'"municipality":\s*"([^"]+)"')
# swisstopo_geocode, address results: "detail": "chemin des fleurettes 1 1007 lausanne 5586
# lausanne ch vd" (street, postcode, locality, BFS number, municipality, "ch", canton).
GEOCODE_DETAIL = re.compile(r'"detail":\s*"[^"]* \d{4} [^"]+? \d{3,4} ([^"]+?) ch [a-z]{2}"')


def municipalities(tool_result: str) -> list[str]:
    """The municipalities a tool result places the plot in, best match first."""
    found = MUNICIPALITY_FIELD.findall(tool_result) or GEOCODE_DETAIL.findall(tool_result)[:1]
    return list(dict.fromkeys(found))


class SkilderUnavailable(Exception):
    """Skilder is not configured, cannot be reached or returned something unusable."""


def is_configured() -> bool:
    return bool(os.getenv("SKILDER_MCP_URL") and os.getenv("SKILDER_API_KEY"))


def _allows_write() -> bool:
    return os.getenv("SKILDER_ALLOW_WRITE", "").strip().lower() == "true"


def _skills() -> list[str]:
    raw = os.getenv("SKILDER_SKILLS") or DEFAULT_SKILLS
    # ";" because some skill names contain commas, e.g. "(LATC, PDCn)".
    return [s.strip().strip("/") for s in raw.split(";") if s.strip()]


@dataclass
class _Route:
    """How a function the model sees maps to a Skilder MCP call."""

    mcp_tool: str  # run_read_tool, run_write_tool, learn, execute_script or open_app
    tool_name: str | None = None  # the workspace tool, for run_*_tool
    skill: str | None = None  # the skill that gave the tool
    wrapper: str | None = None  # the single object argument the model sees flattened, e.g. "params"


def _unwrap(schema: dict) -> tuple[dict, str | None]:
    """Flatten a schema whose only argument is an object, e.g. {"params": {...}}.

    Apertus writes calls as `[{"tool": {args}}]`. With the extra level the
    swisstopo tools have, it often drops a closing brace: measured 2026-12-05
    on the real prompt and tools, 3/5 broken calls with `params`, 5/5 valid
    flattened. The model sees the inner object; call() wraps it again.
    """
    properties = schema.get("properties") or {}
    if len(properties) != 1:
        return schema, None
    (key, inner), = properties.items()
    if not isinstance(inner, dict) or inner.get("type") != "object" or "properties" not in inner:
        return schema, None
    inner = {k: v for k, v in inner.items() if k != "title"}
    return inner, key


def _inline_refs(schema: Any, defs: dict) -> Any:
    """Replace local {"$ref": "#/$defs/X"} by the definition: not every provider resolves refs."""
    if isinstance(schema, dict):
        ref = schema.get("$ref", "")
        if ref.startswith("#/$defs/") and ref.split("/")[-1] in defs:
            return _inline_refs(defs[ref.split("/")[-1]], defs)
        return {k: _inline_refs(v, defs) for k, v in schema.items() if k != "$defs"}
    if isinstance(schema, list):
        return [_inline_refs(v, defs) for v in schema]
    return schema


def _function(name: str, description: str, parameters: dict) -> dict:
    parameters = dict(parameters)
    parameters.setdefault("type", "object")
    parameters.setdefault("properties", {})
    return {
        "type": "function",
        "function": {"name": name, "description": description, "parameters": parameters},
    }


def _short_description(body: str) -> str:
    # Keep the summary line and the <use_case> hint, drop long notes.
    text = re.sub(r"<important_notes>.*?</important_notes>", "", body, flags=re.S)
    text = re.sub(r"</?use_case>", "", text)
    return " ".join(text.split())[:600]


def _result_text(result, limit: int | None = MAX_RESULT_CHARS) -> str:
    """Flatten an MCP tool result into the text the model reads."""
    parts: list[str] = []
    for item in getattr(result, "content", None) or []:
        text = getattr(item, "text", None)
        parts.append(text if text is not None else f"[{getattr(item, 'type', 'content')} omitted]")
    if not parts and getattr(result, "structured_content", None) is not None:
        parts.append(json.dumps(result.structured_content, ensure_ascii=False))
    text = "\n".join(parts) or "(empty result)"
    if getattr(result, "is_error", False):
        text = "ERROR: " + text
    if limit and len(text) > limit:
        text = text[:limit] + "\n[truncated]"
    return text


def _view_result(result) -> dict:
    """An MCP tool result as JSON for a view, its long texts shortened."""
    dumped = result.model_dump(by_alias=True, exclude_none=True, mode="json")
    for item in dumped.get("content", []):
        if isinstance(item.get("text"), str) and len(item["text"]) > VIEW_TEXT_CHARS:
            item["text"] = item["text"][:VIEW_TEXT_CHARS] + "\n[shortened]"
    return dumped


class Toolbox:
    """An open Skilder session: the functions the model may call, and the skills' instructions."""

    def __init__(self, session: ClientSession):
        self._session = session
        self._session_id = ""
        # MCP Apps: the server's tools that have a view, name -> their listing (with _meta.ui).
        self.ui_tools: dict[str, dict] = {}
        self._routes: dict[str, _Route] = {}
        self._skills: list[str] = []
        self._sections: list[str] = []
        # Communal skills the role offers: commune name (lower case) -> skill name.
        self.communes: dict[str, str] = {}
        # The workspace's Skilder Apps, if the server has open_app.
        self.apps: list[str] = []
        self.openai_tools: list[dict] = []

    @property
    def instructions(self) -> str:
        """The learned skills' instructions, for the system prompt."""
        return "\n\n".join(self._sections)

    async def _raw(
        self,
        tool: str,
        arguments: dict[str, Any],
        *,
        label: str,
        shown_input: Any,
        skill: str | None = None,
        limit: int | None = MAX_RESULT_CHARS,
    ) -> tuple[str, bool, AppView | None]:
        """One MCP call, traced as a Langfuse tool. Returns (text, ok, view).

        The trace shows `shown_input` (what the model asked for) rather than the
        MCP payload, which only adds the session id. `view` is set when the tool
        has an MCP Apps view and the call succeeded.
        """
        with tracing.langfuse().start_as_current_observation(
            name=label,
            as_type="tool",
            input=shown_input,
            metadata={"mcp_server": "Skilder", "mcp_tool": tool, "skill": skill},
        ) as observation:
            try:
                result = await self._session.call_tool(
                    tool, arguments, read_timeout_seconds=CALL_TIMEOUT_S
                )
            except Exception as e:  # the model reads the error and can try something else
                error = f"ERROR: {type(e).__name__}: {e}"
                observation.update(level="ERROR", status_message=error)
                return error, False, None
            text = _result_text(result, limit)
            ok = not getattr(result, "is_error", False)
            observation.update(output=text, **({} if ok else {"level": "ERROR", "status_message": text[:300]}))
            return text, ok, self._view(tool, arguments, result) if ok else None

    def _view(self, tool: str, arguments: dict[str, Any], result) -> AppView | None:
        listing = self.ui_tools.get(tool)
        uri = ((listing or {}).get("_meta") or {}).get("ui", {}).get("resourceUri")
        if not uri:
            return None
        return AppView(
            resource_uri=uri,
            tool={k: v for k, v in listing.items() if k in ("name", "title", "inputSchema", "_meta")},
            arguments=arguments,
            result=_view_result(result),
            session_id=self._session_id,
            inline=tool in INLINE_VIEWS,
        )

    async def _learn(self, path: str, label: str) -> tuple[str, AppView | None]:
        text, ok, view = await self._raw(
            "learn", {"sessionId": self._session_id, "path": path},
            label=label, shown_input={"path": path}, limit=None,
        )
        if not ok:
            raise SkilderUnavailable(f"learn {path!r} failed: {text[:300]}")
        return text, view

    async def bootstrap(self, available: set[str], task_summary: Awaitable[str] | None = None) -> None:
        """init_skilder, learn the role and the skills, and build the model's functions.

        `task_summary` is awaited only now, so the agent can write it while the MCP
        session opens.
        """
        missing = {"init_skilder", "learn", "run_read_tool"} - available
        if missing:
            raise SkilderUnavailable(f"Skilder tools missing: {sorted(missing)}")
        summary = await task_summary if task_summary is not None else TASK_SUMMARY
        init, _, _ = await self._raw(
            "init_skilder", {"task_summary": summary},
            label="init_skilder", shown_input={"task_summary": summary}, limit=None,
        )
        match = SESSION_ID.search(init)
        if not match:
            raise SkilderUnavailable(f"no session id in init_skilder result: {init[:300]}")
        self._session_id = match.group(0)

        role = os.getenv("SKILDER_ROLE") or DEFAULT_ROLE
        role_text, _ = await self._learn(f"/roles/{role}", label=f"Learn role · {role}")
        for name in ROLE_SKILL.findall(role_text):
            if m := COMMUNAL_SKILL.match(name):
                self.communes[m.group("commune").lower()] = name
        for skill in _skills():
            await self.learn_skill(skill)

        self._routes["learn"] = _Route("learn")
        self.openai_tools.append(_function(
            "learn",
            "Read a resource of a learned skill, e.g. /Lausanne RPGA/references/07-zones-mixtes.md, "
            "or learn another skill a skill names, e.g. /Swiss Solar Potential: its instructions and "
            "tools are then added. Use the exact path given in the skill instructions.",
            {"properties": {"path": {"type": "string", "description": "Resource path, or /<skill name>"}},
             "required": ["path"]},
        ))
        if "execute_script" in available:
            self._routes["execute_script"] = _Route("execute_script")
            self.openai_tools.append(_function(
                "execute_script",
                "Run a script of a learned skill with CLI-style arguments, e.g. "
                "/Lausanne RPGA/pga_lookup.ts article 101",
                {"properties": {"path": {"type": "string", "description": "Script path and arguments"}},
                 "required": ["path"]},
            ))
        if "open_app" in self.ui_tools:
            apps = self.apps = await self._app_names()
            self._routes["open_app"] = _Route("open_app")
            self.openai_tools.append(_function(
                "open_app",
                "Open a Skilder App for the user: an interactive panel shown under your answer, which "
                "the user fills in and drives without you. Open one when the user asks for it, or when a "
                "learned skill says to. Then say in one sentence that it is shown below, without "
                "describing its fields or content: only the App knows them. "
                + (f"Available Apps: {', '.join(apps)}." if apps else ""),
                {"properties": {
                    "name": {"type": "string", "description": "The App name, exactly as listed"},
                    "args": {"type": "string", "description": "Optional CLI-style arguments the skill names"},
                 },
                 "required": ["name"]},
            ))

    async def _app_names(self) -> list[str]:
        """The workspace's Skilder Apps, cached for APPS_TTL_S. There is no listing tool:
        asking open_app for an App that does not exist returns the list in its error."""
        global _apps
        if _apps and time.monotonic() - _apps[0] < APPS_TTL_S:
            return _apps[1]
        try:
            result = await self._session.call_tool(
                "open_app", {"name": "-", "sessionId": self._session_id}, read_timeout_seconds=CALL_TIMEOUT_S
            )
        except Exception:  # the model can still open an App the user names
            return []
        match = AVAILABLE_APPS.search(_result_text(result))
        names = [a.strip() for a in match.group(1).split(",") if a.strip()] if match else []
        _apps = (time.monotonic(), names)
        return names

    async def _learn_named_skill(self, skill: str) -> tuple[str, AppView | None]:
        """learn("/<skill>") from the model: a skill points to another one (the RPGA
        skill to "Swiss Solar Potential" and "Financing Potential (Swiss criteria)").
        Learning it adds its tools and instructions; the agent refreshes its prompt."""
        if skill in self._skills:
            return f'The skill "{skill}" is already learned: follow its instructions.', None
        before = {t["function"]["name"] for t in self.openai_tools}
        try:
            view = await self.learn_skill(skill)
        except SkilderUnavailable as e:
            return f"ERROR: {e}", None
        added = [t["function"]["name"] for t in self.openai_tools if t["function"]["name"] not in before]
        return (
            f'The skill "{skill}" is now learned: its instructions are in your system prompt, follow them.'
            + (f" New tools: {', '.join(added)}." if added else "")
        ), view

    async def learn_skill(self, skill: str) -> AppView | None:
        """Learn a skill: its tools become functions, its instructions join the prompt.

        Returns the skill's card (MCP Apps view), if the server has one."""
        text, view = await self._learn(f"/{skill}", label=f"Learn skill · {skill}")
        self._skills.append(skill)
        self._add_tools(text, skill)
        # The tool schemas are given as functions: keep only the instructions and resources.
        self._sections.append(re.sub(r"\n## Available Tools\n.*?(?=\n## |\Z)", "\n", text, flags=re.S))
        return view

    def communes_named_in(self, text: str) -> list[str]:
        """The covered communes a text names, e.g. "Lausanne" but not "Mont-sur-Lausanne"."""
        return [
            commune for commune in self.communes
            if re.search(rf"(?<![\w-]){re.escape(commune)}(?![\w-])", text, re.I)
        ]

    def _add_tools(self, skill_text: str, skill: str) -> None:
        for m in TOOL_SECTION.finditer(skill_text):
            name, mode = m.group("name"), m.group("mode")
            if name in self._routes or name in HIDDEN_TOOLS or (mode == "write" and not _allows_write()):
                continue
            try:
                schema = json.loads(m.group("schema"))
            except json.JSONDecodeError:
                continue  # a tool we can't describe is a tool the model can't call correctly
            schema = _inline_refs(schema, schema.get("$defs", {}))
            schema.pop("title", None)
            schema, wrapper = _unwrap(schema)
            self._routes[name] = _Route(f"run_{mode}_tool", name, skill, wrapper)
            self.openai_tools.append(_function(name, _short_description(m.group("body")), schema))

    async def call(self, name: str, arguments: dict[str, Any]) -> tuple[str, AppView | None]:
        """Run a function the model called: (result text, view for the user or None)."""
        route = self._routes.get(name)
        if route is None:
            return f"ERROR: unknown tool {name!r}. Available: {', '.join(sorted(self._routes))}", None
        skill = route.skill
        if route.mcp_tool == "open_app":
            payload = {"name": str(arguments.get("name", ""))}
            if arguments.get("args"):
                payload["args"] = str(arguments["args"])
        elif route.tool_name:
            # The skill instructions still show the wrapped form ({"params": {...}}):
            # a call that copies it is passed on as is.
            wrapped = route.wrapper is None or list(arguments) == [route.wrapper]
            tool_input = arguments if wrapped else {route.wrapper: arguments}
            payload = {"tool_name": route.tool_name, "tool_input": tool_input}
        else:
            path = str(arguments.get("path", ""))
            if route.mcp_tool == "learn" and (name_ := path.strip().strip("/")) and "/" not in name_:
                return await self._learn_named_skill(name_)
            skill = next((s for s in self._skills if path.startswith(f"/{s}/")), None)
            if skill is None:
                return "ERROR: the path must start with a learned skill: " + ", ".join(self._skills), None
            payload = {"path": path}
        text, _, view = await self._raw(
            route.mcp_tool, {**payload, "sessionId": self._session_id},
            label=name, shown_input=arguments, skill=skill,
        )
        return text, view

    @property
    def skills(self) -> list[str]:
        return list(self._skills)


@asynccontextmanager
async def connect(task_summary: Awaitable[str] | None = None) -> AsyncIterator[Toolbox]:
    """Open a Skilder session for one chat request, with its skills already learned.

    `task_summary` resolves to the sentence sent to init_skilder (TASK_SUMMARY if None).

    Any failure before the toolbox is ready raises SkilderUnavailable. The MCP
    transport runs in an anyio task group, which wraps errors (including the
    caller's) in ExceptionGroups: they are unwrapped so that callers can catch
    LLMUnavailable or SkilderUnavailable as usual.
    """
    if not is_configured():
        raise SkilderUnavailable("SKILDER_MCP_URL or SKILDER_API_KEY is missing in .env")
    opened = False
    try:
        async with _open(task_summary) as toolbox:
            opened = True
            yield toolbox
    except Exception as e:  # ExceptionGroup is an Exception too
        leaves = _leaves(e)
        if not opened:  # network, auth, protocol: the agent answers without tools
            raise SkilderUnavailable("; ".join(f"{type(x).__name__}: {x}" for x in leaves)) from e
        if len(leaves) == 1:
            raise leaves[0] from None
        raise


def _leaves(error: BaseException) -> list[BaseException]:
    if not isinstance(error, BaseExceptionGroup):
        return [error]
    return [leaf for e in error.exceptions for leaf in _leaves(e)]


@asynccontextmanager
async def _session() -> AsyncIterator[ClientSession]:
    """An MCP connection to Skilder, not yet initialized, advertising MCP Apps."""
    async with AsyncExitStack() as stack:
        http = await stack.enter_async_context(
            create_mcp_http_client(
                headers={"Authorization": f"Bearer {os.environ['SKILDER_API_KEY']}"},
                timeout=httpx2.Timeout(CONNECT_TIMEOUT_S, read=CALL_TIMEOUT_S),
            )
        )
        read, write = await stack.enter_async_context(
            streamable_http_client(os.environ["SKILDER_MCP_URL"], http_client=http)
        )
        yield await stack.enter_async_context(
            ClientSession(read, write, read_timeout_seconds=CALL_TIMEOUT_S, extensions=CLIENT_EXTENSIONS)
        )


@asynccontextmanager
async def _open(task_summary: Awaitable[str] | None) -> AsyncIterator[Toolbox]:
    async with _session() as session:
        with tracing.langfuse().start_as_current_observation(
            name="Skilder · session setup",
            as_type="chain",
            input={"server": httpx2.URL(os.environ["SKILDER_MCP_URL"]).host,
                   "role": os.getenv("SKILDER_ROLE") or DEFAULT_ROLE, "skills": _skills()},
        ) as setup:
            try:
                await session.initialize()
                listed = await session.list_tools()
                toolbox = Toolbox(session)
                toolbox.ui_tools = {
                    t.name: t.model_dump(by_alias=True, exclude_none=True, mode="json")
                    for t in listed.tools
                    if ((t.meta or {}).get("ui") or {}).get("resourceUri")
                }
                await toolbox.bootstrap({t.name for t in listed.tools}, task_summary)
            except BaseException as e:  # a transport failure arrives here as a cancellation
                setup.update(level="ERROR", status_message=f"{type(e).__name__}: {e}")
                raise
            setup.update(output={
                "tools_for_the_model": [t["function"]["name"] for t in toolbox.openai_tools],
                "instructions_chars": len(toolbox.instructions),
            })
        yield toolbox


# The views' HTML, by URI. Skilder's URIs end with a content hash, so a cached page never
# goes stale; there are a handful of them, about 0.8 MB each.
_ui_resources: dict[str, dict] = {}


async def read_ui_resource(uri: str) -> dict:
    """A view's page for the web app: {"html", "csp", "permissions", "prefers_border"}.

    Raises SkilderUnavailable if Skilder is not configured, cannot be reached, or
    has no such `ui://` resource.
    """
    if not uri.startswith("ui://"):
        raise SkilderUnavailable(f"not a ui:// resource: {uri!r}")
    if uri in _ui_resources:
        return _ui_resources[uri]
    try:
        async with _connected() as session:
            result = await session.read_resource(uri)
    except Exception as e:
        raise SkilderUnavailable("; ".join(f"{type(x).__name__}: {x}" for x in _leaves(e))) from e
    content = next(
        (c for c in result.contents if getattr(c, "text", None) and (c.mime_type or "").startswith("text/html")),
        None,
    )
    if content is None:
        raise SkilderUnavailable(f"no HTML in {uri!r}")
    ui = (content.meta or {}).get("ui") or {}
    page = {
        "html": content.text,
        "csp": ui.get("csp") or {},
        "permissions": ui.get("permissions") or {},
        "prefers_border": ui.get("prefersBorder"),
    }
    _ui_resources[uri] = page
    return page


async def call_from_view(name: str, arguments: dict[str, Any], session_id: str) -> dict:
    """A tool call a view makes (an App's button): the MCP result as JSON.

    Only VIEW_TOOLS may be called. The view's Skilder session (the one of the
    answer that showed it) is added if the view did not pass it. Raises
    PermissionError for another tool, SkilderUnavailable if Skilder fails.
    """
    if name not in VIEW_TOOLS:
        raise PermissionError(f"a view may not call {name!r}")
    if not SESSION_ID.fullmatch(session_id):
        raise PermissionError("invalid Skilder session id")
    arguments = {**arguments, "sessionId": arguments.get("sessionId") or session_id}
    with tracing.langfuse().start_as_current_observation(
        name=f"View · {name}", as_type="tool",
        input={k: v for k, v in arguments.items() if k != "sessionId"},
        metadata={"mcp_server": "Skilder", "mcp_tool": name, "from": "MCP Apps view"},
    ) as observation:
        try:
            async with _connected() as session:
                result = await session.call_tool(name, arguments, read_timeout_seconds=CALL_TIMEOUT_S)
        except Exception as e:
            error = "; ".join(f"{type(x).__name__}: {x}" for x in _leaves(e))
            observation.update(level="ERROR", status_message=error)
            raise SkilderUnavailable(error) from e
        dumped = result.model_dump(by_alias=True, exclude_none=True, mode="json")
        observation.update(output=_result_text(result))
        return dumped


@asynccontextmanager
async def _connected() -> AsyncIterator[ClientSession]:
    """An initialized MCP connection, for the views' calls (a Skilder session id outlives it)."""
    if not is_configured():
        raise SkilderUnavailable("SKILDER_MCP_URL or SKILDER_API_KEY is missing in .env")
    async with _session() as session:
        await session.initialize()
        yield session
