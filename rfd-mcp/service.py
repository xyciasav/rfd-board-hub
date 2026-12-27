"""Read-only RFD connectors for Open WebUI."""

import json
import os
import secrets
from contextvars import ContextVar
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlsplit

import httpx
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ToolAnnotations
from starlette.datastructures import Headers
from starlette.responses import JSONResponse


grant = ContextVar("grant")
read_only = ToolAnnotations(readOnlyHint=True, destructiveHint=False)


def base_url(value):
    url = urlsplit(value)
    if url.scheme not in {"http", "https"} or not url.hostname or url.username or url.password or url.query or url.fragment:
        raise ValueError("Invalid provider URL")
    return value.rstrip("/")


def resource(provider, resource_id, title, url, updated_at=None):
    return {
        "id": resource_id, "title": title, "source": provider, "url": url,
        "updated_at": updated_at, "retrieved_at": datetime.now(timezone.utc).isoformat(),
    }


async def provider_get(base, token, path, provider, params=None):
    try:
        async with httpx.AsyncClient(timeout=10, follow_redirects=False) as client:
            response = await client.get(base + path, headers={"Authorization": f"Bearer {token}"}, params=params)
        response.raise_for_status()
        return response.json()
    except (httpx.HTTPError, ValueError):
        raise ValueError(f"{provider} did not return readable data. Check service access and configuration.") from None


def create_app(config):
    grants = config["grants"]
    tokens = [entry["token"] for entry in grants]
    if not tokens or any(not token.isascii() or len(token) < 32 for token in tokens) or len(set(tokens)) != len(tokens):
        raise ValueError("Configure unique, random bearer tokens of at least 32 ASCII characters")
    nootion = config["nootion"]
    kaneo = config["kaneo"]
    nootion_base = base_url(nootion["url"])
    kaneo_base = base_url(kaneo["url"]).removesuffix("/api")
    allowed_hosts = config["allowed_hosts"]
    if not allowed_hosts or any(not host or host == "*" for host in allowed_hosts):
        raise ValueError("Configure explicit allowed hosts")
    server = FastMCP(
        "RFD Assistant Reads", stateless_http=True, json_response=True,
        transport_security=TransportSecuritySettings(
            enable_dns_rebinding_protection=True, allowed_hosts=allowed_hosts,
            allowed_origins=config.get("allowed_origins", []),
        ),
    )

    async def nootion_page(page_id):
        if page_id not in grant.get().get("nootion_page_ids", []):
            raise ValueError("Document unavailable for this connection")
        safe_id = quote(page_id, safe="")
        data = await provider_get(nootion_base, nootion["token"], f"/api/pages/{safe_id}/content", "Nootion")
        return {
            **resource("Nootion", page_id, data.get("title") or "Untitled",
                       f"{nootion_base}/page/{safe_id}", data.get("updatedAt")),
            "markdown": str(data.get("markdown") or ""),
        }

    @server.tool(annotations=read_only, structured_output=True)
    async def search_nootion_documents(query: str) -> dict[str, Any]:
        """Find documents by title or body within the pages approved for this connection."""
        query = query.strip().casefold()
        if not query or len(query) > 200:
            raise ValueError("Enter a search term up to 200 characters")
        matches, unavailable = [], 0
        for page_id in dict.fromkeys(grant.get().get("nootion_page_ids", [])):
            try:
                page = await nootion_page(page_id)
            except ValueError:
                unavailable += 1
                continue
            markdown = page.pop("markdown")
            position = markdown.casefold().find(query)
            if position >= 0 or query in page["title"].casefold():
                page["excerpt"] = markdown[max(0, position - 70):max(0, position - 70) + 240]
                matches.append(page)
        return {"items": matches[:20], "truncated": len(matches) > 20, "unavailable_pages": unavailable}

    @server.tool(annotations=read_only, structured_output=True)
    async def get_nootion_document(page_id: str) -> dict[str, Any]:
        """Read the Markdown and source link for an approved Nootion document ID."""
        page = await nootion_page(page_id)
        page["truncated"] = len(page["markdown"]) > 24000
        page["markdown"] = page["markdown"][:24000]
        return page

    async def kaneo_tasks(followups_only):
        access = grant.get()
        assignee = access.get("kaneo_user_id")
        if not assignee:
            raise ValueError("This connection has no Kaneo account mapping")
        workspace = kaneo["workspace_id"]
        projects = await provider_get(kaneo_base, kaneo["token"], "/api/project", "Kaneo", {"workspaceId": workspace})
        if not isinstance(projects, list):
            raise ValueError("Kaneo returned an unexpected project list")
        items = {}
        for project in projects:
            project_id = project.get("id")
            if project_id not in access.get("kaneo_project_ids", []):
                continue
            safe_project_id = quote(project_id, safe="")
            page, total = 1, 1
            while page <= total:
                related_page, related_total = 1, 1
                while related_page <= related_total:
                    result = await provider_get(
                        kaneo_base, kaneo["token"], f"/api/task/tasks/{safe_project_id}", "Kaneo",
                        {"limit": 100, "page": page, "relatedPage": related_page},
                    )
                    board = result.get("data", result)
                    columns = board.get("columns")
                    if not isinstance(columns, list):
                        raise ValueError("Kaneo returned an unexpected task board")
                    pagination = result.get("pagination") or {}
                    total = int(result.get("totalPages") or pagination.get("totalPages") or 1)
                    related_total = int(pagination.get("relatedTotalPages") or 1)
                    if total > 30 or related_total > 30 or total * related_total > 60:
                        raise ValueError("Kaneo project exceeds the supported page limit")
                    for column in [*columns, {"tasks": board.get("plannedTasks") or []}]:
                        for task in column.get("tasks") or []:
                            task_id = task.get("id")
                            owner = task.get("assigneeId") or task.get("userId") or (task.get("assignee") or {}).get("id")
                            status = str(task.get("status") or column.get("name") or "Planned")
                            normalized = status.casefold().replace("-", " ").replace("_", " ")
                            if not task_id or owner != assignee or column.get("isFinal") or normalized in {"done", "completed", "cancelled", "canceled"}:
                                continue
                            labels = [str(label.get("name") or label.get("title") or "") for label in task.get("labels") or []]
                            waiting = normalized in {"waiting on response", "waiting for response", "awaiting response"}
                            tagged = any(label.casefold().replace("-", " ") in {"external follow up", "external followup"} for label in labels)
                            if followups_only and not (waiting or tagged):
                                continue
                            link = f"{kaneo_base}/dashboard/workspace/{quote(workspace, safe='')}/project/{safe_project_id}/board?taskId={quote(task_id, safe='')}"
                            items[project_id, task_id] = {
                                **resource("Kaneo", task_id, task.get("title") or "Untitled task", link, task.get("updatedAt")),
                                "project_id": project_id, "project": project.get("name"), "status": status,
                                "due_at": task.get("dueDate"), "labels": labels,
                                "followup_basis": "waiting status" if waiting else "external follow-up label" if tagged else None,
                            }
                    related_page += 1
                page += 1
        ordered = sorted(items.values(), key=lambda task: (task["due_at"] or "9999", task["title"]))
        return {"items": ordered[:100], "truncated": len(ordered) > 100}

    @server.tool(annotations=read_only, structured_output=True)
    async def list_my_kaneo_tasks() -> dict[str, Any]:
        """List open tasks assigned to the Kaneo user mapped to this connection."""
        return await kaneo_tasks(False)

    @server.tool(annotations=read_only, structured_output=True)
    async def list_my_pending_kaneo_followups() -> dict[str, Any]:
        """List assigned open tasks marked as waiting for a response or tagged external follow-up."""
        return await kaneo_tasks(True)

    app = server.streamable_http_app()

    async def authenticate(scope, receive, send):
        if scope["type"] != "http":
            return await app(scope, receive, send)
        scheme, _, token = Headers(scope=scope).get("authorization", "").partition(" ")
        if scheme.lower() == "bearer" and token.isascii():
            for entry in grants:
                if secrets.compare_digest(entry["token"], token):
                    identity = grant.set(entry)
                    try:
                        return await app(scope, receive, send)
                    finally:
                        grant.reset(identity)
        response = JSONResponse({"error": "Unauthorized"}, status_code=401, headers={"WWW-Authenticate": "Bearer"})
        return await response(scope, receive, send)

    return authenticate


def from_config_file():
    return create_app(json.loads(Path(os.environ.get("RFD_MCP_CONFIG", "/run/secrets/rfd-mcp.json")).read_text(encoding="utf-8")))
