# Service Health

Checks the services your scripts rely on still answer.

## What it checks

- Every address stored in the Secrets Store as a `URL` (`gitea | URL`, `paperless | URL`, ...), plus any you type in.
- Whether each answers, and how fast. Any answer below HTTP 500 counts as up.
- How many days an `https` certificate has left.
- Optionally, the NAS's public IP address.

The banner re-checks the stored addresses each time you open the page. Each run saves its result for the Script Server Overview's Services tile.

## Alerts

Schedule it hourly with **Alert** on. A notification is sent only when something changes: a service goes down or comes back, a certificate reaches 14, 7, 3 or 1 days, or the public IP moves. A service being down doesn't make the run fail, so the schedule's own failure alert doesn't repeat it.
