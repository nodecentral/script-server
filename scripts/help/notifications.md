# Notifications and email

## Services

Notifications go through whichever services are set up in Secrets Manager:

- **Pushover**: `pushover | TOKEN` and `pushover | USER_KEY`.
- **Prowl**: `prowl | TOKEN`.
- **Email**: `smtp | HOST`, `USERNAME`, `PASSWORD` and `TO` (optionally `FROM`). Port 465 uses SSL; others must offer STARTTLS.

The banner shows which are set up, and your Pushover devices.

## Send Notification

Sends a test or a real message through one service, or all of them. Only the fields for the service you pick are shown. Priority 2 (emergency) on Pushover repeats until you acknowledge it.

## Send Email

Sends a message you type, or the last output of any script as a report. A page (HTML output) arrives as it looks on screen, and is attached; terminal output arrives as text.

## From your own scripts

Scripts send alerts with the shared `notify_send.py`, and formatted reports with `email_send.py`. See SCRIPTING.md.
