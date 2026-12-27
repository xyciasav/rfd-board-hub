"""Read-only RFD connectors for Open WebUI."""

import asyncio
import json
import os
import secrets
from contextvars import ContextVar
from collections import defaultdict, deque
from datetime import datetime, timezone
from time import time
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


async def introspect_keycloak(settings, token):
    try:
        async with httpx.AsyncClient(timeout=5, follow_redirects=False) as client:
            response = await client.post(
                settings["issuer"] + "/protocol/openid-connect/token/introspect",
                auth=(settings["client_id"], settings["client_secret"]),
                data={"token": token, "token_type_hint": "access_token"},
            )
        response.raise_for_status()
        claims = response.json()
    except (httpx.HTTPError, ValueError):
        return None
    return claims if isinstance(claims, dict) else None


def keycloak_subject(settings, claims):
    if not claims or claims.get("active") is not True or claims.get("iss") != settings["issuer"]:
        return None
    audiences = claims.get("aud")
    if isinstance(audiences, str):
        audiences = [audiences]
    expires = claims.get("exp")
    subject = claims.get("sub")
    if (
        not isinstance(audiences, list) or settings["audience"] not in audiences
        or claims.get("azp") != settings["authorized_party"]
        or claims.get("typ") != "Bearer"
        or type(expires) is not int or expires <= time()
        or not isinstance(subject, str) or not subject
    ):
        return None
    return subject


def create_app(config):
    grants = config.get("grants", [])
    tokens = [entry["token"] for entry in grants]
    if any(not token.isascii() or len(token) < 32 for token in tokens) or len(set(tokens)) != len(tokens):
        raise ValueError("Configure unique, random bearer tokens of at least 32 ASCII characters")
    keycloak = config.get("keycloak")
    user_grants = {}
    if keycloak:
        issuer = base_url(keycloak["issuer"])
        if not issuer.startswith("https://"):
            raise ValueError("The Keycloak issuer must use HTTPS")
        keycloak = {**keycloak, "issuer": issuer}
        for field in ("client_id", "client_secret", "audience", "authorized_party"):
            if not keycloak.get(field):
                raise ValueError(f"Configure Keycloak {field}")
        for entry in keycloak.get("grants", []):
            subject = entry["subject"]
            if not subject or subject in user_grants:
                raise ValueError("Keycloak grants must have unique subject IDs")
            user_grants[subject] = entry
    if not grants and not user_grants:
        raise ValueError("Configure at least one bearer or Keycloak user grant")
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

    async def nootion_scope():
        access = grant.get()
        allowed = dict.fromkeys(access.get("nootion_page_ids", []))
        workspaces = {}
        for root in dict.fromkeys(access.get("nootion_folder_ids", [])):
            metadata = await provider_get(
                nootion_base, nootion["token"], f"/api/pages/{quote(root, safe='')}", "Nootion"
            )
            workspace_id = (metadata.get("page") or {}).get("workspaceId")
            if not workspace_id:
                raise ValueError("Nootion did not identify the approved folder's workspace")
            if workspace_id not in workspaces:
                listing = await provider_get(
                    nootion_base, nootion["token"],
                    f"/api/workspaces/{quote(workspace_id, safe='')}/pages", "Nootion",
                )
                if not isinstance(listing.get("pages"), list):
                    raise ValueError("Nootion did not return a readable folder hierarchy")
                children = defaultdict(list)
                for page in listing["pages"]:
                    if page.get("id") and page.get("parentId"):
                        children[page["parentId"]].append(page["id"])
                workspaces[workspace_id] = children
            children = workspaces[workspace_id]
            pending, visited = deque([root]), set()
            while pending:
                page_id = pending.popleft()
                if page_id in visited:
                    continue
                visited.add(page_id)
                allowed[page_id] = None
                pending.extend(children.get(page_id, ()))
        return list(allowed)

    async def nootion_page(page_id):
        safe_id = quote(page_id, safe="")
        data = await provider_get(nootion_base, nootion["token"], f"/api/pages/{safe_id}/content", "Nootion")
        return {
            **resource("Nootion", page_id, data.get("title") or "Untitled",
                       f"{nootion_base}/page/{safe_id}", data.get("updatedAt")),
            "markdown": str(data.get("markdown") or ""),
        }

    @server.tool(annotations=read_only, structured_output=True)
    async def search_nootion_documents(query: str, offset: int = 0) -> dict[str, Any]:
        """Search approved Nootion pages and folder descendants by title or text. If next_offset is present, use it to search more pages."""
        query = query.strip().casefold()
        if not query or len(query) > 200:
            raise ValueError("Enter a search term up to 200 characters")
        if offset < 0:
            raise ValueError("Search offset must be zero or greater")
        allowed = await nootion_scope()
        selected = allowed[offset:offset + 25]
        limiter = asyncio.Semaphore(6)

        async def read(page_id):
            try:
                async with limiter:
                    return await nootion_page(page_id)
            except ValueError:
                return None

        matches, unavailable = [], 0
        for page in await asyncio.gather(*(read(page_id) for page_id in selected)):
            if page is None:
                unavailable += 1
                continue
            markdown = page.pop("markdown")
            position = markdown.casefold().find(query)
            if position >= 0 or query in page["title"].casefold():
                page["excerpt"] = markdown[max(0, position - 70):max(0, position - 70) + 240]
                matches.append(page)
        next_offset = offset + len(selected)
        return {
            "items": matches, "unavailable_pages": unavailable, "scoped_pages": len(allowed),
            "next_offset": next_offset if next_offset < len(allowed) else None,
        }

    @server.tool(annotations=read_only, structured_output=True)
    async def get_nootion_document(page_id: str) -> dict[str, Any]:
        """Read the Markdown and source link for a Nootion page in the approved scope."""
        access = grant.get()
        if page_id not in access.get("nootion_page_ids", []) and page_id not in await nootion_scope():
            raise ValueError("Document unavailable for this connection")
        page = await nootion_page(page_id)
        page["truncated"] = len(page["markdown"]) > 24000
        page["markdown"] = page["markdown"][:24000]
        return page

    async def kaneo_tasks(followups_only):
        access = grant.get()
        assignee = access.get("kaneo_user_id")
        if not assignee:
            raise ValueError("This connection has no Kaneo account mapping")
        if "@" in assignee:
            raise ValueError("Set the Kaneo account mapping to the task's assignee ID instead of an email address")
        workspace = kaneo["workspace_id"]
        projects = await provider_get(kaneo_base, kaneo["token"], "/api/project", "Kaneo", {"workspaceId": workspace})
        if not isinstance(projects, list):
            raise ValueError("Kaneo returned an unexpected project list")
        items = {}
        for project in projects:
            project_id = project.get("id")
            if not project_id:
                continue
            if access.get("kaneo_all_workspace_projects") is not True and project_id not in access.get("kaneo_project_ids", []):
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
            if keycloak and token.count(".") == 2 and len(token) <= 16384:
                claims = await introspect_keycloak(keycloak, token)
                subject = keycloak_subject(keycloak, claims)
                if subject:
                    entry = user_grants.get(subject)
                    if entry is None:
                        return await JSONResponse({"error": "No RFD tool access for this account"}, status_code=403)(scope, receive, send)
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
