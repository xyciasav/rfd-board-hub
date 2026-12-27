import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from time import time
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

from starlette.testclient import TestClient

from service import create_app, keycloak_grant
from open_webui_kaneo_create import Tools


class ReadToolsTest(unittest.TestCase):
    def test_streamable_http_and_access_boundaries(self):
        token = "a" * 32
        config = {
            "allowed_hosts": ["testserver"],
            "nootion": {"url": "https://docs.example", "token": "upstream-doc-secret"},
            "kaneo": {"url": "https://tasks.example", "token": "upstream-task-secret", "workspace_id": "work"},
            "grants": [{
                "token": token, "nootion_page_ids": ["approved"], "nootion_folder_ids": ["folder"],
                "kaneo_user_id": "user-a", "kaneo_project_ids": ["project-a"],
            }],
        }

        parent_id = "child"

        async def upstream(base, token, path, provider, params=None):
            if path == "/api/pages/approved/content":
                return {"title": "Marketing plan", "markdown": "Bring flyers"}
            if path == "/api/pages/folder":
                return {"page": {"id": "folder", "workspaceId": "workspace"}}
            if path == "/api/workspaces/workspace/pages":
                return {"pages": [
                    {"id": "child", "parentId": "folder"},
                    {"id": "voice", "parentId": parent_id},
                    {"id": "private", "parentId": "other-folder"},
                ]}
            if path == "/api/pages/folder/content":
                return {"title": "Folder", "markdown": "[Linked page](https://docs.example/page/private)"}
            if path == "/api/pages/child/content":
                return {"title": "Child", "markdown": ""}
            if path == "/api/pages/voice/content":
                return {"title": "Voice", "markdown": "Editorial guidance"}
            if path == "/api/project":
                return [{"id": "project-a", "name": "Marketing"}, {"id": "private"}]
            if path == "/api/task/tasks/project-a":
                return {"data": {"columns": [{"name": "To do", "tasks": [
                    {"id": "mine", "title": "Confirm venue", "assigneeId": "user-a", "status": "waiting-on-response"},
                    {"id": "also-mine", "title": "Draft flyer", "assigneeId": "user-a"},
                    {"id": "theirs", "title": "Other person's task", "assigneeId": "user-b"},
                ]}]}}
            if path == "/api/task/tasks/private":
                return {"columns": [{"tasks": [
                    {"id": "other-project", "title": "Another assignment", "assigneeId": "user-a"},
                    {"id": "other-account", "title": "Another account", "assigneeId": "user-b"},
                ]}]}
            self.fail(f"Unexpected upstream request: {path}")

        with patch("service.provider_get", upstream), TestClient(create_app(config)) as client:
            headers = {"Authorization": f"Bearer {token}", "Accept": "application/json, text/event-stream"}

            def rpc(method, params, **kwargs):
                return client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, **kwargs)

            self.assertEqual(rpc("tools/list", {}).status_code, 401)
            self.assertEqual(rpc("tools/list", {}, headers={**headers, "Host": "untrusted.example"}).status_code, 421)
            tools = rpc("tools/list", {}, headers=headers).json()["result"]["tools"]
            self.assertEqual(len(tools), 4)
            self.assertTrue(all(tool["annotations"]["readOnlyHint"] for tool in tools))

            def call(name, arguments=None):
                response = rpc("tools/call", {"name": name, "arguments": arguments or {}}, headers=headers)
                self.assertEqual(response.status_code, 200, response.text)
                return response.json()["result"]

            self.assertTrue(call("get_nootion_document", {"page_id": "private"})["isError"])
            result = call("get_nootion_document", {"page_id": "approved"})
            self.assertIn("structuredContent", result)
            page = result["structuredContent"]
            self.assertEqual(page["url"], "https://docs.example/page/approved")
            matches = call("search_nootion_documents", {"query": "flyers"})["structuredContent"]["items"]
            self.assertEqual([page["id"] for page in matches], ["approved"])
            matches = call("search_nootion_documents", {"query": "Voice"})["structuredContent"]["items"]
            self.assertEqual([page["id"] for page in matches], ["voice"])
            self.assertEqual(call("get_nootion_document", {"page_id": "voice"})["structuredContent"]["title"], "Voice")
            parent_id = "other-folder"
            self.assertTrue(call("get_nootion_document", {"page_id": "voice"})["isError"])
            tasks = call("list_my_kaneo_tasks")["structuredContent"]["items"]
            self.assertEqual({task["id"] for task in tasks}, {"mine", "also-mine"})
            followups = call("list_my_pending_kaneo_followups")["structuredContent"]["items"]
            self.assertEqual([task["id"] for task in followups], ["mine"])
            config["grants"][0]["kaneo_all_workspace_projects"] = True
            tasks = call("list_my_kaneo_tasks")["structuredContent"]["items"]
            self.assertEqual({task["id"] for task in tasks}, {"mine", "also-mine", "other-project"})

    def test_keycloak_subject_scopes(self):
        issuer = "https://sso.example/realms/rfd"
        config = {
            "allowed_hosts": ["testserver"],
            "nootion": {"url": "https://docs.example", "token": "test"},
            "kaneo": {"url": "https://tasks.example", "token": "test", "workspace_id": "work"},
            "keycloak": {
                "issuer": issuer, "client_id": "rfd-mcp", "client_secret": "test",
                "audience": "rfd-mcp", "authorized_party": "open-webui",
                "grants": [
                    {"subject": "person-a", "nootion_page_ids": ["page-a"]},
                    {"subject": "person-b", "nootion_page_ids": ["page-b"]},
                ],
            },
        }

        async def introspection(settings, token):
            claims = {
                "active": True, "iss": issuer, "aud": ["rfd-mcp"], "azp": "open-webui",
                "typ": "Bearer", "exp": int(time()) + 300, "sub": "person-a",
            }
            variants = {
                "b": {"sub": "person-b"}, "unmapped": {"sub": "unknown"},
                "wrong-audience": {"aud": ["account"]}, "wrong-issuer": {"iss": "https://other.example"},
                "wrong-client": {"azp": "other-client"}, "refresh": {"typ": "Refresh"},
                "expired": {"exp": 1}, "inactive": {"active": False},
            }
            return {**claims, **variants.get(token.split(".")[1], {})}

        async def upstream(base, token, path, provider):
            self.assertEqual(path, "/api/pages/page-a/content")
            return {"title": "Page A", "markdown": "Authorized"}

        with (
            patch("service.introspect_keycloak", introspection),
            patch("service.provider_get", upstream),
            TestClient(create_app(config)) as client,
        ):
            def get_page(token):
                return client.post(
                    "/mcp", headers={
                        "Authorization": f"Bearer test.{token}.test", "Accept": "application/json, text/event-stream",
                    }, json={
                        "jsonrpc": "2.0", "id": 1, "method": "tools/call",
                        "params": {"name": "get_nootion_document", "arguments": {"page_id": "page-a"}},
                    },
                )

            self.assertEqual(get_page("a").json()["result"]["structuredContent"]["title"], "Page A")
            self.assertTrue(get_page("b").json()["result"]["isError"])
            self.assertEqual(get_page("unmapped").status_code, 403)
            for invalid in ("wrong-audience", "wrong-issuer", "wrong-client", "refresh", "expired", "inactive"):
                with self.subTest(invalid=invalid):
                    self.assertEqual(get_page(invalid).status_code, 401)

    def test_group_access_and_ticket_creation_requires_approval(self):
        issuer = "https://sso.example/realms/rage"
        group = {"group": "/RFD Assistant", "kaneo_write_group": "/RFD Ticket Editors",
                 "kaneo_all_workspace_projects": True}
        config = {
            "allowed_hosts": ["testserver"],
            "nootion": {"url": "https://docs.example", "token": "test"},
            "kaneo": {"url": "https://tasks.example", "token": "test", "workspace_id": "work"},
            "keycloak": {
                "issuer": issuer, "client_id": "rfd-mcp", "client_secret": "test",
                "audience": "rfd-mcp", "authorized_party": "open-webui", "group_access": group,
            },
        }
        self.assertIsNone(keycloak_grant(config["keycloak"], {"old": {}}, "old", {"groups": []}))
        self.assertEqual(keycloak_grant(config["keycloak"], {}, "a", {
            "groups": ["/RFD Assistant"], "rfd_kaneo_user_id": "user-a",
        })["kaneo_user_id"], "user-a")
        self.assertEqual(keycloak_grant(config["keycloak"], {}, "b", {
            "groups": ["/RFD Assistant"], "rfd_kaneo_user_id": "user-b",
        })["kaneo_user_id"], "user-b")

        async def introspection(settings, token):
            groups = ["/RFD Assistant"]
            if token == "test.editor.test":
                groups.append("/RFD Ticket Editors")
            return {"active": True, "iss": issuer, "aud": "rfd-mcp", "azp": "open-webui",
                    "typ": "Bearer", "sub": "a", "exp": int(time()) + 60,
                    "groups": groups, "rfd_kaneo_user_id": "user-a"}

        current_owner = None

        async def upstream(*args):
            if args[2] == "/api/project":
                return [{"id": "project-a", "name": "First"}, {"id": "project-b", "name": "Second"}]
            if args[2] == "/api/task/existing":
                return {"id": "existing", "projectId": "project-b", "title": "Existing ticket", "userId": current_owner}
            return {"data": {"columns": [
                {"slug": "done", "isFinal": True, "tasks": [{"id": "closed", "title": "Test ticket"}]},
                {"slug": "intake", "tasks": [
                    {"id": "existing", "title": "Test ticket"},
                    {"id": "assigned", "title": "Test ticket", "userId": "someone-else"},
                ]},
            ]}}

        mock_response = MagicMock()
        mock_response.json.return_value = {"id": "ticket-id"}
        upstream_client = AsyncMock()
        upstream_client.__aenter__.return_value.post.return_value = mock_response
        upstream_client.__aenter__.return_value.put.return_value = mock_response
        with TemporaryDirectory() as directory:
            config["kaneo_writes"] = {
                "approval_secret": "a" * 32, "all_workspace_projects": True, "token": "write-token",
                "audit_database": str(Path(directory) / "audit.sqlite"),
            }
            with (
                patch("service.introspect_keycloak", introspection),
                patch("service.provider_get", upstream),
                patch("service.httpx.AsyncClient", return_value=upstream_client),
                TestClient(create_app(config)) as client,
            ):
                editor = {"Authorization": "Bearer test.editor.test"}
                approved = {**editor, "X-RFD-Approval": "a" * 32}
                payload = {
                    "request_id": str(uuid4()), "project_id": "project-a", "title": "Test ticket",
                    "assign_to_me": True,
                }
                url = "/approved/kaneo/tasks"
                project_result = client.post(
                    "/mcp", headers={**editor, "Accept": "application/json, text/event-stream"},
                    json={"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {
                        "name": "list_kaneo_ticket_projects", "arguments": {},
                    }},
                ).json()["result"]["structuredContent"]
                self.assertEqual([row["id"] for row in project_result["items"]], ["project-a", "project-b"])
                search = {
                    "jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {
                        "name": "search_unassigned_kaneo_tickets",
                        "arguments": {"project": "Second", "query": "test ticket"},
                    },
                }
                search_result = client.post(
                    "/mcp", headers={**editor, "Accept": "application/json, text/event-stream"}, json=search,
                ).json()["result"]["structuredContent"]
                self.assertEqual([row["id"] for row in search_result["items"]], ["existing"])
                reader_result = client.post(
                    "/mcp", headers={
                        "Authorization": "Bearer test.reader.test", "Accept": "application/json, text/event-stream",
                    }, json=search,
                ).json()["result"]
                self.assertTrue(reader_result["isError"])
                self.assertEqual(client.post(url, headers=editor, json=payload).status_code, 403)
                self.assertEqual(client.post(url, headers={
                    **approved, "Authorization": "Bearer test.reader.test",
                }, json=payload).status_code, 403)
                self.assertEqual(client.post(url, headers=approved, json={
                    **payload, "project_id": "other",
                }).status_code, 403)
                second_project = {**payload, "project_id": "project-b"}
                self.assertEqual(client.post(url, headers=approved, json=second_project).status_code, 201)
                self.assertEqual(client.post(url, headers=approved, json=second_project).status_code, 409)
                post = upstream_client.__aenter__.return_value.post
                post.assert_awaited_once()
                self.assertEqual(post.call_args.kwargs["json"]["userId"], "user-a")
                self.assertEqual(post.call_args.kwargs["json"]["status"], "intake")
                assignment_url = "/approved/kaneo/assign-to-me"
                assignment = {"request_id": str(uuid4()), "task_id": "existing"}
                self.assertEqual(client.post(assignment_url, headers=editor, json=assignment).status_code, 403)
                current_owner = "another-user"
                self.assertEqual(client.post(assignment_url, headers=approved, json=assignment).status_code, 409)
                current_owner = None
                mock_response.json.return_value = {"id": "existing", "userId": "user-a"}
                result = client.post(assignment_url, headers=approved, json=assignment)
                self.assertEqual(result.status_code, 200)
                self.assertEqual(result.json()["status"], "assigned")
                self.assertEqual(client.post(assignment_url, headers=approved, json=assignment).status_code, 409)
                upstream_client.__aenter__.return_value.put.assert_awaited_once_with(
                    "https://tasks.example/api/task/assignee/existing",
                    json={"userId": "user-a"}, headers={"Authorization": "Bearer write-token"},
                )


class BrowserApprovalTest(unittest.IsolatedAsyncioTestCase):
    async def test_cancel_never_contacts_sidecar(self):
        tools = Tools()
        tools.valves.APPROVAL_SECRET = "a" * 32
        confirm = AsyncMock(return_value=False)
        with patch("open_webui_kaneo_create.httpx.AsyncClient") as client:
            result = await tools.create_kaneo_ticket(
                "project-a", "Draft flyer", __oauth_token__={"access_token": "test"},
                __event_call__=confirm,
            )
        self.assertEqual(result, {"status": "cancelled"})
        confirm.assert_awaited_once()
        client.assert_not_called()


if __name__ == "__main__":
    unittest.main()
