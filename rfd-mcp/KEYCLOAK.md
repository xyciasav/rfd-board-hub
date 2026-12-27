# Keycloak sign-in for RFD tools

The connector accepts Keycloak access tokens in addition to private pilot bearer grants. An introspected token must be active, unexpired, a bearer access token, and have the configured issuer, audience and authorized party. The Keycloak subject determines the allowed Nootion pages and Kaneo assignee. A forwarded name or email header never grants access. Existing pilot bearer grants remain available while testing.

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
