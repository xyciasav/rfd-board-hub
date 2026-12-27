"""Read-only RFD connectors for Open WebUI."""

import asyncio
import json
import logging
import os
import secrets
import sqlite3
from contextvars import ContextVar
from contextlib import closing
from collections import defaultdict, deque
from datetime import datetime, timezone
from time import time
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlsplit
from uuid import UUID

import httpx
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ToolAnnotations
from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.routing import Route
from pydantic import BaseModel, Field, ValidationError


grant = ContextVar("grant")
logger = logging.getLogger("uvicorn.error")
read_only = ToolAnnotations(readOnlyHint=True, destructiveHint=False)


class TicketRequest(BaseModel):
    request_id: UUID
    project_id: str = Field(min_length=1, max_length=100)
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=4000)
    assign_to_me: bool = False


class TicketAssignment(BaseModel):
    request_id: UUID
    task_id: str = Field(min_length=1, max_length=100)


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
    except httpx.HTTPStatusError as error:
        logger.warning("Keycloak introspection returned HTTP %s", error.response.status_code)
        return None
    except (httpx.HTTPError, ValueError) as error:
        logger.warning("Keycloak introspection failed (%s)", type(error).__name__)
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


def keycloak_grant(settings, user_grants, subject, claims):
    group_access = settings.get("group_access")
    if not group_access:
        return user_grants.get(subject)
    groups = claims.get("groups")
    if not isinstance(groups, list) or group_access["group"] not in groups:
        return None
    kaneo_id = claims.get(group_access.get("kaneo_id_claim", "rfd_kaneo_user_id"))
    if not isinstance(kaneo_id, str) or not kaneo_id.strip() or "@" in kaneo_id:
        kaneo_id = ""
    return {
        "nootion_page_ids": group_access.get("nootion_page_ids", []),
        "nootion_folder_ids": group_access.get("nootion_folder_ids", []),
        "kaneo_user_id": kaneo_id,
        "kaneo_project_ids": group_access.get("kaneo_project_ids", []),
        "kaneo_all_workspace_projects": group_access.get("kaneo_all_workspace_projects", False),
        "can_create_kaneo_task": bool(group_access.get("kaneo_write_group") in groups),
    }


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
        group_access = keycloak.get("group_access")
        if group_access and (not isinstance(group_access.get("group"), str) or not group_access["group"].startswith("/")):
            raise ValueError("Configure a full Keycloak group path")
    if not grants and not user_grants and not (keycloak and keycloak.get("group_access")):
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

    async def open_board_tasks(project_id):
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
                        status = str(task.get("status") or column.get("name") or "Planned")
                        normalized = status.casefold().replace("-", " ").replace("_", " ")
                        if not task.get("id") or column.get("isFinal") or normalized in {"done", "completed", "cancelled", "canceled"}:
                            continue
                        owner = task.get("assigneeId") or task.get("userId") or (task.get("assignee") or {}).get("id")
                        yield task, owner, status, normalized
                related_page += 1
            page += 1

    def kaneo_task_link(project_id, task_id):
        workspace = quote(kaneo["workspace_id"], safe="")
        project = quote(project_id, safe="")
        return f"{kaneo_base}/dashboard/workspace/{workspace}/project/{project}/board?taskId={quote(task_id, safe='')}"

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
            async for task, owner, status, normalized in open_board_tasks(project_id):
                if owner != assignee:
                    continue
                task_id = task["id"]
                labels = [str(label.get("name") or label.get("title") or "") for label in task.get("labels") or []]
                waiting = normalized in {"waiting on response", "waiting for response", "awaiting response"}
                tagged = any(label.casefold().replace("-", " ") in {"external follow up", "external followup"} for label in labels)
                if followups_only and not (waiting or tagged):
                    continue
                link = kaneo_task_link(project_id, task_id)
                items[project_id, task_id] = {
                    **resource("Kaneo", task_id, task.get("title") or "Untitled task", link, task.get("updatedAt")),
                    "project_id": project_id, "project": project.get("name"), "status": status,
                    "due_at": task.get("dueDate"), "labels": labels,
                    "followup_basis": "waiting status" if waiting else "external follow-up label" if tagged else None,
                }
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
    writes = config.get("kaneo_writes")
    if writes:
        if not keycloak or not keycloak.get("group_access") or not keycloak["group_access"].get("kaneo_write_group"):
            raise ValueError("Kaneo writes require a Keycloak editor group")
        if len(writes.get("approval_secret", "")) < 32 or not writes.get("token"):
            raise ValueError("Kaneo writes require a private approval secret and a write token")
        if writes.get("all_workspace_projects") is not True and not writes.get("project_ids"):
            raise ValueError("Kaneo writes require a project scope")
        if not writes["approval_secret"].isascii():
            raise ValueError("Kaneo approval secret must use ASCII characters")
        audit_path = writes["audit_database"]
        with closing(sqlite3.connect(audit_path)) as audit, audit:
            audit.execute(
                "CREATE TABLE IF NOT EXISTS task_creations "
                "(request_id TEXT PRIMARY KEY, actor TEXT, project TEXT, timestamp TEXT, outcome TEXT, task_id TEXT)"
            )
            audit.execute(
                "CREATE TABLE IF NOT EXISTS task_assignments "
                "(request_id TEXT PRIMARY KEY, actor TEXT, project TEXT, timestamp TEXT, outcome TEXT, task_id TEXT)"
            )

        async def writable_projects(actor):
            projects = await provider_get(
                kaneo_base, kaneo["token"], "/api/project", "Kaneo", {"workspaceId": kaneo["workspace_id"]},
            )
            if not isinstance(projects, list):
                raise ValueError("Kaneo returned an unexpected project list")
            return {
                project["id"]: project for project in projects
                if project.get("id")
                and (writes.get("all_workspace_projects") is True or project["id"] in writes.get("project_ids", []))
                and (actor.get("kaneo_all_workspace_projects") is True or project["id"] in actor.get("kaneo_project_ids", []))
            }

        @server.tool(annotations=read_only, structured_output=True)
        async def list_kaneo_ticket_projects() -> dict[str, Any]:
            """Find Kaneo project names and IDs for approved ticket creation. Kaneo enforces write key permissions."""
            actor = grant.get()
            if not actor.get("can_create_kaneo_task"):
                raise ValueError("Ticket creation requires editor access")
            projects = await writable_projects(actor)
            return {"items": [{"id": project_id, "name": project["name"]} for project_id, project in projects.items()]}

        @server.tool(annotations=read_only, structured_output=True)
        async def search_unassigned_kaneo_tickets(project: str, query: str) -> dict[str, Any]:
            """Find open, unassigned tickets by title in an authorized project. Use the returned task ID for self-assignment. Ask the user to choose if multiple tickets match."""
            actor = grant.get()
            if not actor.get("can_create_kaneo_task"):
                raise ValueError("Ticket lookup for assignment requires editor access")
            search = query.strip().casefold()
            if not search or len(search) > 200:
                raise ValueError("Enter a ticket title or phrase up to 200 characters")
            projects = await writable_projects(actor)
            matches = [item for item in projects.values() if str(item.get("name", "")).casefold() == project.strip().casefold()]
            board = projects.get(project) or (matches[0] if len(matches) == 1 else None)
            if not board:
                raise ValueError("Use the exact name or ID of an authorized Kaneo project")
            project_id = board["id"]
            items = {}
            async for task, owner, status, _ in open_board_tasks(project_id):
                title = str(task.get("title") or "")
                task_id = task["id"]
                if not owner and search in title.casefold():
                    items[task_id] = {
                        **resource("Kaneo", task_id, title, kaneo_task_link(project_id, task_id), task.get("updatedAt")),
                        "project": board.get("name"), "status": status,
                    }
            return {"items": list(items.values())[:20], "truncated": len(items) > 20}

        def approve_request(request):
            supplied = request.headers.get("x-rfd-approval", "")
            actor = grant.get()
            return (
                supplied.isascii() and secrets.compare_digest(supplied, writes["approval_secret"])
                and actor.get("can_create_kaneo_task") is True
            )

        async def create_ticket(request):
            if not approve_request(request):
                return JSONResponse({"error": "Ticket creation requires editor access and browser approval"}, status_code=403)
            actor = grant.get()
            try:
                ticket = TicketRequest.model_validate(await request.json())
                if not ticket.title.strip():
                    raise ValueError()
            except (ValidationError, ValueError):
                return JSONResponse({"error": "Invalid ticket details"}, status_code=400)
            if ticket.assign_to_me and not actor.get("kaneo_user_id"):
                return JSONResponse({"error": "Your Kaneo account is not mapped"}, status_code=400)
            try:
                projects = await writable_projects(actor)
            except ValueError:
                return JSONResponse({"error": "Could not verify the Kaneo workspace"}, status_code=502)
            if ticket.project_id not in projects:
                return JSONResponse({"error": "Project is outside your workspace or write scope"}, status_code=403)
            project_id = quote(ticket.project_id, safe="")
            column = writes.get("project_columns", {}).get(ticket.project_id)
            if not column:
                try:
                    result = await provider_get(
                        kaneo_base, kaneo["token"], f"/api/task/tasks/{project_id}", "Kaneo", {"limit": 1},
                    )
                    board = result.get("data", result)
                    columns = [
                        item.get("slug") or item.get("id") for item in board.get("columns", [])
                        if not item.get("isFinal")
                    ]
                    columns = [slug for slug in columns if slug]
                    column = "to-do" if "to-do" in columns else next(iter(columns), None)
                except (ValueError, AttributeError):
                    column = None
                if not column:
                    return JSONResponse({"error": "Could not identify an open column on this Kaneo board"}, status_code=502)
            request_id = str(ticket.request_id)
            with closing(sqlite3.connect(audit_path)) as audit, audit:
                inserted = audit.execute(
                    "INSERT OR IGNORE INTO task_creations VALUES (?, ?, ?, ?, 'started', NULL)",
                    (request_id, actor["subject"], ticket.project_id, datetime.now(timezone.utc).isoformat()),
                ).rowcount
            if not inserted:
                return JSONResponse({"error": "This approval has already been used. Check Kaneo before retrying."}, status_code=409)
            payload = {
                "title": ticket.title.strip(), "description": ticket.description,
                "status": column,
                "priority": "no-priority", "creationId": ticket.request_id.hex,
            }
            if ticket.assign_to_me:
                payload["userId"] = actor["kaneo_user_id"]
            task_id = None
            outcome = "upstream_error"
            try:
                async with httpx.AsyncClient(timeout=10, follow_redirects=False) as client:
                    response = await client.post(
                        f"{kaneo_base}/api/task/{project_id}", json=payload,
                        headers={"Authorization": f"Bearer {writes['token']}"},
                    )
                    response.raise_for_status()
                    task_id = response.json().get("id")
                if isinstance(task_id, str) and task_id:
                    outcome = "created"
            except (httpx.HTTPError, ValueError, AttributeError):
                pass
            with closing(sqlite3.connect(audit_path)) as audit, audit:
                audit.execute("UPDATE task_creations SET outcome=?, task_id=? WHERE request_id=?", (outcome, task_id, request_id))
            if outcome != "created":
                return JSONResponse({"error": "Creation could not be verified. Check Kaneo before retrying."}, status_code=502)
            workspace = quote(kaneo["workspace_id"], safe="")
            link = f"{kaneo_base}/dashboard/workspace/{workspace}/project/{project_id}/board?taskId={quote(task_id, safe='')}"
            return JSONResponse(resource("Kaneo", task_id, payload["title"], link), status_code=201)

        app.routes.append(Route("/approved/kaneo/tasks", create_ticket, methods=["POST"]))

        async def assign_ticket(request):
            if not approve_request(request):
                return JSONResponse({"error": "Ticket assignment requires editor access and browser approval"}, status_code=403)
            actor = grant.get()
            owner = actor.get("kaneo_user_id")
            if not owner:
                return JSONResponse({"error": "Your Kaneo account is not mapped"}, status_code=400)
            try:
                assignment = TicketAssignment.model_validate(await request.json())
            except (ValidationError, ValueError):
                return JSONResponse({"error": "Invalid ticket ID"}, status_code=400)
            task_path = quote(assignment.task_id, safe="")
            try:
                projects = await writable_projects(actor)
                ticket = await provider_get(kaneo_base, kaneo["token"], f"/api/task/{task_path}", "Kaneo")
                project = ticket.get("projectId")
            except (ValueError, AttributeError):
                return JSONResponse({"error": "Could not verify the Kaneo ticket"}, status_code=502)
            if ticket.get("id") != assignment.task_id or project not in projects:
                return JSONResponse({"error": "Ticket is outside your workspace or write scope"}, status_code=403)
            current_owner = ticket.get("assigneeId") or ticket.get("userId") or (ticket.get("assignee") or {}).get("id")
            project_path = quote(project, safe="")
            workspace = quote(kaneo["workspace_id"], safe="")
            link = f"{kaneo_base}/dashboard/workspace/{workspace}/project/{project_path}/board?taskId={task_path}"
            result = resource("Kaneo", assignment.task_id, ticket.get("title") or "Kaneo ticket", link)
            if current_owner == owner:
                return JSONResponse({**result, "status": "already_assigned_to_you"})
            if current_owner:
                return JSONResponse({"error": "This ticket already has an assignee. Change it directly in Kaneo."}, status_code=409)
            request_id = str(assignment.request_id)
            with closing(sqlite3.connect(audit_path)) as audit, audit:
                inserted = audit.execute(
                    "INSERT OR IGNORE INTO task_assignments VALUES (?, ?, ?, ?, 'started', ?)",
                    (request_id, actor["subject"], project, datetime.now(timezone.utc).isoformat(), assignment.task_id),
                ).rowcount
            if not inserted:
                return JSONResponse({"error": "This approval has already been used. Check Kaneo before retrying."}, status_code=409)
            outcome = "upstream_error"
            try:
                async with httpx.AsyncClient(timeout=10, follow_redirects=False) as client:
                    response = await client.put(
                        f"{kaneo_base}/api/task/assignee/{task_path}", json={"userId": owner},
                        headers={"Authorization": f"Bearer {writes['token']}"},
                    )
                    response.raise_for_status()
                    updated = response.json()
                if updated.get("id") == assignment.task_id and (updated.get("assigneeId") or updated.get("userId")) == owner:
                    outcome = "assigned"
            except (httpx.HTTPError, ValueError, AttributeError):
                pass
            with closing(sqlite3.connect(audit_path)) as audit, audit:
                audit.execute("UPDATE task_assignments SET outcome=? WHERE request_id=?", (outcome, request_id))
            if outcome != "assigned":
                return JSONResponse({"error": "Assignment could not be verified. Check Kaneo before retrying."}, status_code=502)
            return JSONResponse({**result, "status": outcome})

        app.routes.append(Route("/approved/kaneo/assign-to-me", assign_ticket, methods=["POST"]))

    async def authenticate(scope, receive, send):
        if scope["type"] != "http":
            return await app(scope, receive, send)
        scheme, _, token = Headers(scope=scope).get("authorization", "").partition(" ")
        if scheme.lower() == "bearer" and token.isascii():
            for entry in grants:
                if secrets.compare_digest(entry["token"], token):
                    identity = grant.set({**entry, "can_create_kaneo_task": False})
                    try:
                        return await app(scope, receive, send)
                    finally:
                        grant.reset(identity)
            if keycloak and token.count(".") == 2 and len(token) <= 16384:
                claims = await introspect_keycloak(keycloak, token)
                subject = keycloak_subject(keycloak, claims)
                if subject:
                    entry = keycloak_grant(keycloak, user_grants, subject, claims)
                    if entry is None:
                        logger.warning("RFD MCP access denied: no matching Keycloak grant or required group")
                        return await JSONResponse({"error": "No RFD tool access for this account"}, status_code=403)(scope, receive, send)
                    identity = grant.set({**entry, "subject": subject})
                    try:
                        return await app(scope, receive, send)
                    finally:
                        grant.reset(identity)
                if claims and claims.get("active") is True:
                    logger.warning("RFD MCP token rejected: active token failed issuer, audience, client, type, expiry or subject checks")
                elif claims:
                    logger.warning("RFD MCP token rejected: Keycloak did not mark token active")
            elif scheme.lower() == "bearer" and token:
                logger.warning("RFD MCP token rejected: %s", "token is not an accepted Keycloak JWT" if keycloak else "Keycloak is not configured")
        elif not token:
            logger.warning("RFD MCP request rejected: no bearer token received")
        response = JSONResponse({"error": "Unauthorized"}, status_code=401, headers={"WWW-Authenticate": "Bearer"})
        return await response(scope, receive, send)

    return authenticate


def from_config_file():
    return create_app(json.loads(Path(os.environ.get("RFD_MCP_CONFIG", "/run/secrets/rfd-mcp.json")).read_text(encoding="utf-8")))
