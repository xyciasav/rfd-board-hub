# Keycloak sign-in for RFD tools

The connector accepts Keycloak access tokens in addition to private pilot bearer grants. An introspected token must be active, unexpired, a bearer access token, and have the configured issuer, audience and authorized party. The Keycloak subject determines the allowed Nootion pages and Kaneo assignee. A forwarded name or email header never grants access. Existing pilot bearer grants remain available while testing.

## Team onboarding in Keycloak

Once the login client, audience mapper and resource client are configured, use `keycloak.group_access` in place of individual `keycloak.grants` entries. The group policy applies to every verified Keycloak request when enabled, including previously mapped subjects. Private static grants are independent and must stay private.

1. Create the Keycloak group **RFD Assistant**. On the **open-webui** client's dedicated scope, add a **Group Membership** mapper for the `groups` claim with full group paths and token introspection enabled. Include it in the access token.
2. Define a single-valued `rfd_kaneo_user_id` attribute in **Realm settings → User profile**. Limit editing to administrators and prevent users from writing it during account registration or profile updates. Add a **User Attribute** mapper on the same client scope with that attribute and claim name, JSON type String, and access token and introspection enabled. Verify that the user's account console cannot change it.
3. Keep the existing Keycloak issuer, resource client credentials, audience, and authorized party. Add this property inside the `keycloak` object:

```json
"group_access": {
  "group": "/RFD Assistant",
  "kaneo_id_claim": "rfd_kaneo_user_id",
  "kaneo_all_workspace_projects": true,
  "nootion_folder_ids": ["APPROVED_SHARED_FOLDER_ID"]
}
```

This folder list is shared by every member of the group. Only include documents that all members may read. Set each member's exact Kaneo user ID on their Keycloak profile, then have them sign in again. Missing mappings deny personal task lookup while allowing shared Nootion reads. The Kaneo read token and project scope still control which boards can be checked. Adding users requires only a Keycloak group assignment and attribute update. When removing access immediately, revoke the user's Keycloak sessions as well as their group membership because already-issued tokens can carry old group claims until expiry.

## Approved Kaneo ticket creation

This pilot uses a separate Open WebUI Workspace Tool for creating tickets. Its browser confirmation keeps approval out of model-generated tool arguments, while the sidecar independently verifies the Keycloak token, editor group, and project scope. It does not expose a mutating MCP tool.

1. Create the Keycloak group **RFD Ticket Editors**. Add it to `keycloak.group_access` using `"kaneo_write_group": "/RFD Ticket Editors"`. An editor also needs the RFD Assistant group.
2. Add the following **top-level** config block. Generate a new high-entropy secret for the approval route and use a separate Kaneo API key with task creation permission. Workspace-wide mode includes new projects automatically. The read token and user's scope determine which boards the connector can discover, and Kaneo checks the write token when creating a ticket. Use `project_ids` instead of `all_workspace_projects` for a narrower configuration. The connector uses the To-do column if available, otherwise the first open column.

```json
"kaneo_writes": {
  "approval_secret": "NEW_PRIVATE_APPROVAL_SECRET",
  "token": "KANEO_WRITE_API_TOKEN",
  "all_workspace_projects": true,
  "audit_database": "/var/lib/rfd-mcp/audit.sqlite"
}
```

3. Mount a new named volume at `/var/lib/rfd-mcp`. The image prepares the mount directory for UID 10001. Keep this volume across redeploys. It stores creation status, project and task IDs, and the verified Keycloak subject. It does not store ticket descriptions or credentials. Restrict access to the volume and include it in backups.
4. Import [the Python tool](open_webui_kaneo_create.py) as an admin-created **Workspace → Tools** entry, put the approval secret in its admin **Valves**, and restrict the tool to the same editors. Attach it to the Keycloak-enabled RFD Assistant model. Add `list_kaneo_ticket_projects` to the Keycloak MCP connector's function filter if a filter is set. The assistant can then find project IDs by name. Keep the sidecar on the private Docker network. This tool imports trusted Python code and needs the browser's confirmation and Open WebUI's injected OAuth token.
5. Test cancel, approve, and unauthorized project access. Verify a new ticket is returned with a Kaneo link only after approval. Enable `search_unassigned_kaneo_tickets` in the connector filter if one is set. It searches by title in an authorized project and returns task IDs for claiming an existing unassigned ticket. This requires Kaneo's task assignment permission on the write key. The sidecar will not intentionally replace an existing assignee. Kaneo's assignment endpoint does not offer an atomic compare-and-set, so avoid simultaneous assignment of the same ticket. A timeout can leave the status uncertain. Check the board and audit record before initiating another approval. Other edits, deletes, and bulk actions are outside this pilot.

[Open WebUI confirmation events](https://docs.openwebui.com/reference/plugins/events-and-ui/) · [Open WebUI OAuth tool context](https://docs.openwebui.com/reference/plugins/arguments-and-valves/)

## Open WebUI is already using Keycloak SSO

1. In the existing Keycloak realm, create a confidential resource client named `rfd-mcp` with Client authentication enabled. Disable Standard Flow, Direct Access Grants and Service Accounts on this resource client. Its secret is used by the sidecar for token introspection.
2. On the Open WebUI **login client's** dedicated scope, add an **Audience** protocol mapper with Included Client Audience `rfd-mcp`. Include it in access tokens and token introspection output where the mapper exposes both options. Users must sign in again to obtain a new token. Use the existing login client ID for `authorized_party`.
3. Add the block below to the private config **at the top level**, beside `nootion`, `kaneo` and the existing static `grants`. Find each subject under **Keycloak Admin → Users → user → Details → ID**. Find the separate Kaneo ID on an assigned task under `assigneeId` or the assignment's `userId`. Keep the existing provider URLs and tokens in the config.

```json
{
  "keycloak": {
    "issuer": "https://sso.example.org/realms/rfd",
    "client_id": "rfd-mcp",
    "client_secret": "RESOURCE_CLIENT_SECRET",
    "audience": "rfd-mcp",
    "authorized_party": "ACTUAL_OPEN_WEBUI_KEYCLOAK_LOGIN_CLIENT_ID",
    "grants": [
      {
        "subject": "KEYCLOAK_USER_ID",
        "nootion_folder_ids": ["APPROVED_NOOTION_FOLDER_ID"],
        "kaneo_user_id": "KANEO_ASSIGNEE_ID",
        "kaneo_all_workspace_projects": true
      }
    ]
  }
}
```

4. Update the config helper, then redeploy the sidecar with the Keycloak-enabled image. Keep the existing private bearer connector in place. Add a separate MCP connector for the team pilot, same URL, with **Auth → OAuth**. This mode forwards the access token from the user's Open WebUI SSO session. Restrict access to the intended pilot group and test while signed in through Keycloak. An unmapped user gets a denial even if they can see the connector.

## Open WebUI uses local accounts

Use a separate **OAuth 2.1 (Static)** connector with Keycloak if you want to preserve local sign-in. Create a dedicated confidential Keycloak client for that OAuth login, enable Standard Flow and require PKCE S256. Give it the exact Open WebUI callback for the connector ID. Add the same `rfd-mcp` audience mapper to its dedicated scope and use that login client's ID for `authorized_party`. Keep the `rfd-mcp` introspection client separate. Set Open WebUI's OAuth Server URL to the realm issuer, register the client, and let pilot users authorize it from the chat tool picker. Confirm discovery and the exact redirect URI against your deployed Open WebUI version before changing any live sign-in settings.

## Acceptance checks

Run a known assigned-task lookup as each of two Keycloak users. Compare results with Kaneo and check that no task for the other person appears. Verify that an unmapped Keycloak user cannot retrieve Nootion content or tasks. Test removal of a grant and restart the sidecar. Before sharing the model, detach any private static-token connector from it so chat always uses each member's own user grant.

[Open WebUI MCP authorization](https://docs.openwebui.com/features/tools/mcp/) · [Keycloak OIDC endpoints](https://www.keycloak.org/securing-apps/oidc-layers) · [Open WebUI Keycloak setup](https://docs.openwebui.com/features/authentication-access/auth/sso/keycloak/)
