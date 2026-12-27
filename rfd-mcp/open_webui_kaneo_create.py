"""
title: RFD Kaneo Ticket Creation
description: Create an authorized Kaneo ticket after a browser confirmation.
version: 1.0.0
requirements: httpx
"""

from uuid import uuid4

import httpx
from pydantic import BaseModel, Field


class Tools:
    class Valves(BaseModel):
        APPROVAL_SECRET: str = Field(default="", description="Private RFD sidecar approval secret")

    def __init__(self):
        self.valves = self.Valves()

    async def create_kaneo_ticket(
        self,
        project_id: str,
        title: str,
        description: str = "",
        assign_to_me: bool = False,
        __oauth_token__: dict | None = None,
        __event_call__=None,
    ) -> dict:
        """Ask the signed-in user to approve a new Kaneo ticket, then create it.

        :param project_id: Exact Kaneo project ID. Use list_kaneo_ticket_projects to look it up by name.
        :param title: Ticket title.
        :param description: Ticket details to include in the approval.
        :param assign_to_me: Assign to the signed-in user when explicitly requested.
        """
        token = (__oauth_token__ or {}).get("access_token")
        if not token or __event_call__ is None or not self.valves.APPROVAL_SECRET:
            return {"error": "Ticket creation requires Keycloak sign-in and a browser approval"}
        if not project_id or len(project_id) > 100 or not title.strip() or len(title) > 200 or len(description) > 4000:
            return {"error": "Provide a valid project ID, title, and description"}
        approved = await __event_call__({
            "type": "confirmation",
            "data": {
                "title": "Create this Kaneo ticket?",
                "message": (
                    f"Project ID: {project_id}\nTitle: {title.strip()}\n"
                    f"Assignee: {'You' if assign_to_me else 'Unassigned'}\n\n{description}"
                ),
            },
        })
        if approved is not True:
            return {"status": "cancelled"}
        try:
            async with httpx.AsyncClient(timeout=40, follow_redirects=False) as client:
                response = await client.post(
                    "http://rfd-mcp:8000/approved/kaneo/tasks",
                    headers={"Authorization": f"Bearer {token}", "X-RFD-Approval": self.valves.APPROVAL_SECRET},
                    json={
                        "request_id": str(uuid4()), "project_id": project_id,
                        "title": title.strip(), "description": description, "assign_to_me": assign_to_me,
                    },
                )
            return response.json()
        except (httpx.HTTPError, ValueError):
            return {"error": "Creation could not be verified. Check Kaneo before retrying."}
