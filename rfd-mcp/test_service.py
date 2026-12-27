import unittest
from time import time
from unittest.mock import patch

from starlette.testclient import TestClient

from service import create_app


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


if __name__ == "__main__":
    unittest.main()
