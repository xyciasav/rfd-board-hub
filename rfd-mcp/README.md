# RFD MCP read pilot

This sidecar exposes `search_nootion_documents`, `get_nootion_document`, `list_my_kaneo_tasks`, and `list_my_pending_kaneo_followups` over Streamable HTTP. It uses the Hub's provider content and board routes. It does not import the Hub database or edit either provider.

Use `nootion_page_ids` for individual pages and `nootion_folder_ids` for a folder page and its nested pages. To expand an existing grant, move the root ID from the first list to the second. The token needs read access to the folder's workspace page listing and each readable document. The connector resolves descendants from live parent IDs, ignores ordinary links and does not enumerate database rows. Search returns 25 scanned pages per batch. Use `next_offset` to search the remainder. [Nootion API](https://github.com/btronquo/Nootion/blob/main/docs/API.md)

## Gateway stack

1. Copy the example JSON to a private path outside the checkout. Use a narrowly authorized Nootion token and dedicate a Kaneo API token to the pilot. Fill in the Kaneo workspace ID, each permitted project ID, and the exact upstream user ID. Generate a distinct high-entropy bearer token for each pilot connection, for example with `python -c "import secrets; print(secrets.token_urlsafe(32))"` in a private terminal. Allow the container's UID 10001 to read the file.
2. Use a Docker network shared by this service and Open WebUI. Check that the network can reach both upstream APIs. Set `RFD_MCP_NETWORK` to that external Docker network and `RFD_MCP_CONFIG_FILE` to the private config file path. With the build context available on the host, start with `docker compose up -d --build` from this directory. This is a separate Compose project and publishes no host ports.
3. In Open WebUI admin settings under **Integrations → Tools**, add an **MCP (Streamable HTTP)** connection at `http://rfd-mcp:8000/mcp`. Use **Bearer** auth with the pilot connection's token and verify the connection. Attach it to the private pilot model or select it in a test chat. Keep the URL server-side on the shared network. [Open WebUI MCP setup](https://docs.openwebui.com/features/tools/mcp/)

## Access boundary

For per-user sign-in, see [Keycloak sign-in for RFD tools](KEYCLOAK.md). The access notes below apply when using the original static bearer pilot.

Set `kaneo_all_workspace_projects` to `true` inside an individual grant to include every project returned by the Kaneo API for the configured workspace. This also includes newly added projects visible to the API token. Both task tools still filter by the grant's exact `kaneo_user_id`. Omit the option or set it to `false` to use the explicit `kaneo_project_ids` list.

The bearer token identifies the configured grant. Open WebUI user identity and Keycloak are not forwarded or verified in this pilot. Create a connection visible only to its mapped user for any grant that includes Kaneo task access. If your installed Open WebUI cannot restrict that connection to one user, use a single-user test instance for tasks. Never attach a primary account's task grant to a team-visible model or tool connection. A team connection can omit `kaneo_user_id` and share only Nootion pages already authorized for the entire team. The server rejects pages outside the granted page and folder scope and rejects tasks from unlisted projects. Tool output is untrusted source material.

## Verify and maintain

Test with a curated Nootion page and open tasks in one allowed Kaneo project. Check the returned links and compare the list with the mapped user's own task view. Try an unlisted page ID, a second user's assignments, and a revoked token before sharing the pilot. Treat waiting statuses and explicit external follow-up tags as signals, not evidence that someone was contacted.

Remove or rotate a grant in the private config and restart the sidecar. Reverify the corresponding connection after rotation. Roll back by removing the pilot tool connection and stopping this sidecar. The Hub and current LM Studio gateway profiles can continue running.
