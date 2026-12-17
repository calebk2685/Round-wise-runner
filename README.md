# Roundwise free GitHub runner

This public-repository GitHub Actions package runs the private Roundwise historical paper-replay refresh at :05, :20, :35 and :50 America/Chicago time, then sends the report through ntfy. It does not place trades or access Robinhood.

## Phone setup

1. Unzip this package in the iPhone Files app.
2. Upload the Python files to the public `roundwise-runner` repository.
3. Put the included workflow at `.github/workflows/roundwise.yml`. If the phone upload loses that folder, use GitHub's **Actions** tab, choose **set up a workflow yourself**, and replace its contents with `roundwise_workflow.yml`.
4. In repository **Settings > Secrets and variables > Actions**, create these repository secrets:
   - `ROUNDWISE_SITE_TOKEN`
   - `NTFY_TOPIC`
   - optional `NTFY_ACCESS_TOKEN` for a protected ntfy topic
5. Open **Actions > Roundwise free schedule > Run workflow** once to test it.

## Cost and timing limits

Standard GitHub-hosted runners are free for public repositories. GitHub states that scheduled jobs can be delayed or dropped during heavy load, and public-repository schedules are disabled after 60 days with no repository activity. Do not treat the timing as exact or as an executable market fill.

Never put a real token or ntfy access token in a public file, commit, screenshot, or chat message. Store them only as encrypted GitHub Actions secrets.
