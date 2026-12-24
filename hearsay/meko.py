"""Two ways to reach Meko, with one method: call(tool, **arguments).

HostedMeko talks to Meko over MCP. OfflineMeko is a stand-in for tests and demos;
its tool names, arguments and replies follow Meko's open source (github.com/yugabyte/meko,
src/meko/internal/mcp and internal/wire, commit 073f3bb). It is not Meko: search is
word overlap and nothing is kept after the process ends.
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import json
import re
import time
import uuid
from datetime import datetime, timezone
from typing import Any

try:
    import httpx
except ImportError:         # the demo that runs inside a web page has no network client and needs none
    httpx = None

# The arguments each tool takes, from a running Meko's own list. Meko ignores others and Meko Cloud may
# refuse them, so the stand-in refuses them too.
_ID = "conversation_id datapack_id"
TAKES = {tool: set(names.split()) for tool, names in {
    "datapack_search": f"{_ID} cursor grant include_total limit name query sort",
    "datapack_create": f"{_ID} folder_id name",
    "conversation_create": "agent_id datapack_id metadata run_id session_id title",
    "conversation_add_message": f"{_ID} agent_id input metadata output plan reasoning seed",
    "conversation_get": f"{_ID} agent_id include_messages limit offset",
    "conversation_list": f"{_ID} agent_id limit offset",
    "memory_add": f"{_ID} agent_id messages metadata run_id text",
    "context_search": f"{_ID} agent_id filters force_source limit query",
    "memory_get_all": f"{_ID} agent_id promoted run_id",
    "memory_promote": f"{_ID} agent_id memory_ids",
    "artifact_put": f"{_ID} agent_id content_base64 content_type filename",
    "artifact_get": f"{_ID} agent_id content_hash"}.items()}

CLOUD_URL = "https://mcp.mekodata.ai/mcp"


class MekoError(RuntimeError):
    def __init__(self, tool: str, code: str, detail: str = ""):
        super().__init__(f"Meko {tool} failed: {code} {detail}".strip())
        self.tool, self.code = tool, code


class HostedMeko:
    """Meko Cloud, or a Meko you run yourself. Works with either; only the URL and key differ."""

    def __init__(self, api_key: str, url: str = CLOUD_URL, client: httpx.Client | None = None,
                 sleep=time.sleep):
        self._http = client or httpx.Client(timeout=httpx.Timeout(60, connect=5))
        self._url, self._sleep = url, sleep
        # Meko's docs say requests without this User-Agent are rejected.
        self._headers = {"Authorization": f"Bearer {api_key}", "User-Agent": "meko-mcp-installer/1.0",
                         "Accept": "application/json, text/event-stream"}
        self._id = 0
        self._ready = False
        self.calls: list[str] = []

    def _post(self, method: str, params: dict | None, notify: bool = False) -> dict:
        body: dict[str, Any] = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            body["params"] = params
        if not notify:
            self._id += 1
            body["id"] = self._id
        try:
            reply = self._http.post(self._url, json=body, headers=self._headers)
        except httpx.HTTPError as problem:
            raise MekoError(method, "unreachable", str(problem)) from problem
        if reply.status_code >= 400:
            raise MekoError(method, f"http_{reply.status_code}", reply.text[:200])
        if session := reply.headers.get("mcp-session-id"):
            self._headers["Mcp-Session-Id"] = session
        if notify:
            return {}
        try:
            message = self._message(reply, body["id"])
        except ValueError:          # for example, a proxy's error page
            raise MekoError(method, "unexpected_reply", reply.text[:200]) from None
        if "error" in message:
            raise MekoError(method, str(message["error"].get("code")), message["error"].get("message", ""))
        return message.get("result", {})

    @staticmethod
    def _message(reply: httpx.Response, wanted: int) -> dict:
        if "text/event-stream" not in reply.headers.get("content-type", ""):
            return reply.json()
        for event in re.split(r"\r?\n\r?\n", reply.text):
            data = "\n".join(line[5:].lstrip() for line in event.splitlines() if line.startswith("data:"))
            if data and (message := json.loads(data)).get("id") == wanted:
                return message
        raise MekoError("mcp", "no_reply", "the stream ended without an answer")

    def call(self, tool: str, **arguments: Any) -> Any:
        if not self._ready:
            started = self._post("initialize", {
                "protocolVersion": "2025-06-18", "capabilities": {},
                "clientInfo": {"name": "hearsay", "version": "0.1"}})
            self._headers["MCP-Protocol-Version"] = started.get("protocolVersion", "2025-06-18")
            self._post("notifications/initialized", None, notify=True)
            self._ready = True
        arguments = {k: v for k, v in arguments.items() if v is not None}
        for attempt in range(3):
            self.calls.append(tool)
            result = self._post("tools/call", {"name": tool, "arguments": arguments})
            out = self._unwrap(tool, result)
            if isinstance(out, dict) and out.get("error"):
                # Asked to slow down: nothing was done, so repeating is safe. Other errors are not retried.
                wait = re.search(r"retry after (\d+)", str(out.get("detail", "")))
                if out["error"] == "PAT_RATE_LIMITED" and attempt < 2:
                    self._sleep(int(wait.group(1)) + 1 if wait else 60)
                    continue
                raise MekoError(tool, str(out["error"]), str(out.get("detail", "")))
            return out

    @staticmethod
    def _unwrap(tool: str, result: dict) -> Any:
        out: Any = (result.get("structuredContent") or {}).get("result")
        if out is None:
            out = "".join(c.get("text", "") for c in result.get("content", []) if c.get("type") == "text")
        if isinstance(out, str):
            try:
                out = json.loads(out)
            except json.JSONDecodeError:
                raise MekoError(tool, "unexpected_reply", out[:200]) from None
        if result.get("isError"):
            raise MekoError(tool, "call_failed", str(out)[:200])
        return out


class OfflineMeko:
    def __init__(self) -> None:
        self._packs: dict[str, dict] = {}
        self.calls: list[str] = []

    def call(self, tool: str, **a: Any) -> Any:
        self.calls.append(tool)
        a = {k: v for k, v in a.items() if v is not None}
        # Every tool used here except these takes a conversation id.
        if extra := a.keys() - TAKES[tool]:
            raise MekoError(tool, "unknown_argument", ", ".join(sorted(extra)))
        if (tool not in ("conversation_create", "conversation_list", "datapack_search", "datapack_create")
                and not a.get("conversation_id")):
            raise MekoError(tool, "conversation_id_required")
        return getattr(self, "_" + tool)(tool, a)

    def _pack(self, tool: str, a: dict) -> dict:
        if a.get("datapack_id") not in self._packs:
            raise MekoError(tool, "datapack_access_denied")
        return self._packs[a["datapack_id"]]

    def _datapack_search(self, tool: str, a: dict) -> dict:
        rows = [{"datapack_id": k, "name": p["name"]} for k, p in self._packs.items()
                if a.get("name", "").lower() in p["name"].lower()]
        return {"datapacks": rows, "has_more": False, "next_cursor": "", "total": None}

    def _datapack_create(self, tool: str, a: dict) -> dict:
        if any(p["name"] == a["name"] for p in self._packs.values()):
            raise MekoError(tool, "CONFLICT", "A datapack with that name already exists.")
        key = str(uuid.uuid4())
        self._packs[key] = {"name": a["name"], "memories": [], "promoted": [], "chats": {}, "files": {}}
        return {"datapack_id": key, "agent_id": "meko_agent", "name": a["name"]}

    def _conversation_create(self, tool: str, a: dict) -> dict:
        chats = self._pack(tool, a)["chats"]
        agent, session = a.get("agent_id", "meko_agent"), a.get("session_id") or uuid.uuid4().hex
        key = hashlib.sha256(f"{agent}|{session}".encode()).hexdigest()[:32]
        chats.setdefault(key, {"id": key, "agent_id": agent, "title": a.get("title", ""), "messages": []})
        return {k: v for k, v in chats[key].items() if k != "messages"}

    def _conversation_add_message(self, tool: str, a: dict) -> dict:
        chat = self._pack(tool, a)["chats"].get(a["conversation_id"])
        if not chat:
            raise MekoError(tool, "not_found", "Conversation not found")
        if chat["agent_id"] != a.get("agent_id", "meko_agent"):
            raise MekoError(tool, "agent_id_mismatch")
        chat["messages"].append({"message_id": uuid.uuid4().hex, "input": a["input"], "output": a["output"],
                                 "reasoning": a.get("reasoning", ""), "plan": a.get("plan", []),
                                 "metadata": json.loads(a.get("metadata", "{}"))})
        return {"message_id": chat["messages"][-1]["message_id"], "conversation_id": chat["id"]}

    def _conversation_get(self, tool: str, a: dict) -> dict:
        chat = self._pack(tool, a)["chats"].get(a["conversation_id"])
        if not chat:
            raise MekoError(tool, "not_found", "Conversation not found")
        if chat["agent_id"] != a.get("agent_id", "meko_agent"):
            raise MekoError(tool, "agent_id_mismatch")
        start = int(a.get("offset", 0))
        turns = {"messages": chat["messages"][start:start + int(a.get("limit", 100))]} if a.get("include_messages") else {}
        return {**self._about(chat), **turns}

    def _conversation_list(self, tool: str, a: dict) -> dict:
        chats, start = list(self._pack(tool, a)["chats"].values()), int(a.get("offset", 0))
        end = start + min(int(a.get("limit", 20)), 200)
        return {"conversations": [self._about(c) for c in chats[start:end]], "has_more": end < len(chats)}

    @staticmethod
    def _about(chat: dict) -> dict:
        return {k: v for k, v in chat.items() if k != "messages"} | {"message_count": len(chat["messages"])}

    def _memory_add(self, tool: str, a: dict) -> dict:
        row = {"id": str(uuid.uuid4()), "memory": a["text"], "metadata": json.loads(a.get("metadata", "{}")),
               "agent_id": a.get("agent_id", "meko_agent"), "run_id": a["conversation_id"],
               "created_at": datetime.now(timezone.utc).isoformat()}
        self._pack(tool, a)["memories"].append(row)
        return {"results": [{"id": row["id"], "memory": row["memory"], "event": "ADD", "actor_id": None,
                             "role": "user"}]}

    def _context_search(self, tool: str, a: dict) -> dict:
        """As in Meko, a promoted memory is found in the knowledge base and no longer among the memories."""
        def words(text: str) -> set[str]:
            return set(re.findall(r"[a-z0-9]{2,}", text.lower()))
        query, pack = words(a["query"]), self._pack(tool, a)

        def best(rows: list[dict]) -> list[dict]:
            scored = [(len(query & words(m["memory"])) / max(len(query), 1), m) for m in rows]
            scored = sorted((s for s in scored if s[0] >= 0.2), key=lambda s: -s[0])
            return [m for _, m in scored[:int(a.get("limit", 10))]]
        only = a.get("force_source", "auto")        # a source that wasn't asked for comes back as null
        return {"results": {"memory": best(pack["memories"]) if only in ("auto", "memory") else None, "conversation": None,
                            "knowledge_base": [
            {"chunk_text": m["memory"], "metadata_filters": {"source": "memory", "memory_id": m["id"]}}
            for m in best(pack["promoted"])] if only in ("auto", "knowledge_base") else None}}

    def _memory_get_all(self, tool: str, a: dict) -> dict:
        promoted = a.get("promoted", False)
        rows = self._pack(tool, a)["promoted" if promoted else "memories"][::-1]
        # As in Meko: only the 20 newest, with no way to ask for the rest, and without their metadata.
        items = [{"id": m["id"], "data": m["memory"], "agent_id": m["agent_id"], "created_at": m["created_at"]}
                 for m in rows[:20]]
        return {"promoted_memories" if promoted else "memories": items, "total": len(rows), "page": 1,
                "page_size": 20, "total_pages": max(1, -(-len(rows) // 20))}

    def _memory_promote(self, tool: str, a: dict) -> dict:
        pack, done, lost = self._pack(tool, a), [], []
        for key in a["memory_ids"]:
            row = next((m for m in pack["memories"] if m["id"] == key), None)
            if row:
                pack["memories"].remove(row)
                pack["promoted"].append(row)
            (done if row else lost).append(key)
        return {"inserted_ids": done, "updated_ids": [], "not_found_ids": lost}

    def _artifact_put(self, tool: str, a: dict) -> dict:
        try:
            raw = base64.b64decode(a["content_base64"], validate=True)
        except binascii.Error:
            raise MekoError(tool, "invalid_base64") from None
        key = hashlib.sha256(raw).hexdigest()
        self._pack(tool, a)["files"].setdefault(key, (a["filename"], a["content_type"], raw))
        return {"artifact_id": key[:32], "content_hash": key, "filename": a["filename"],
                "content_type": a["content_type"], "size_bytes": len(raw), "stored_in": "db"}

    def _artifact_get(self, tool: str, a: dict) -> dict:
        kept = self._pack(tool, a)["files"].get(a["content_hash"])
        if not kept:
            raise MekoError(tool, "ARTIFACT_NOT_FOUND")
        return {"content_hash": a["content_hash"], "filename": kept[0], "content_type": kept[1],
                "content_base64": base64.b64encode(kept[2]).decode()}
