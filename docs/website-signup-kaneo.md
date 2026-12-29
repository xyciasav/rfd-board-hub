# Website signup follow-up in Kaneo

The Hub queues an **Add to Substack** ticket when a new website signup opts into email updates. A repeat submission of the same contact does not queue another ticket. Hub kiosk signups, existing contacts, and volunteer-only website signups do not trigger it.

Configure the Hub's Kaneo URL in Settings, then set these variables in the **Board Hub** stack:

| Variable | Value |
| --- | --- |
| `WEBSITE_SIGNUP_KANEO_ENABLED` | `true` |
| `WEBSITE_SIGNUP_KANEO_TOKEN` | A Kaneo API token with permission to create tasks in Marketing; keep it private |
| `WEBSITE_SIGNUP_KANEO_PROJECT_ID` | Kaneo project ID for Marketing, not the workspace ID or display name |
| `WEBSITE_SIGNUP_KANEO_ASSIGNEE_ID` | Mike's internal Kaneo user ID, not his email |
| `WEBSITE_SIGNUP_KANEO_COLUMN` | To Do column slug; defaults to `to-do` |

The ticket includes the person's name, email and website opt-in date, so only enable this where Marketing project members are authorized to see subscriber emails. It does not add the person to Substack.

After deployment, submit one new controlled website signup with email updates checked and verify the ticket lands in Marketing → To Do, assigned to Mike. Check the Hub logs if the task is missing. Pending jobs are retried by the Hub, using a stable Kaneo creation ID; confirm how the deployed Kaneo handles that ID before relying on upstream deduplication after an ambiguous failure such as a timeout.
