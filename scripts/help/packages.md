# Packages

Extra programs and Python modules your scripts can use.

## What's where

- **In the image**: built in, always there.
- **Can be installed**: listed in `conf/capabilities.json` as optional. Tap **Install**.
- **Installed**: what's on this container now.

## How long an install lasts

- **Python modules** (pip) are installed into `/app/data/.deps/python` and are **kept** when the container is recreated.
- **Programs** (apt) are **lost** when the container is recreated. Scripts that need one install it again by themselves on their next run, so this rarely matters. To keep one for good, it has to be added to the image.

## Scripts install what they need

You don't have to install things for a script first: scripts check for what they need and install it on first run. This page is for trying things out, or installing ahead of time.

**View Capabilities** shows the same lists as a report.
