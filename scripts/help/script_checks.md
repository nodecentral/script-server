# Checking scripts

## MOTD

The container's vital signs (uptime, load, memory, free space, folders), and a check of every runner: does its script, banner script and guide exist? Shown as soon as the page opens.

## Lua Version Check

Script Server 2 runs Lua 5.1 and Script Server 3 runs Lua 5.4. For every Lua script installed here, this says:

- whether it compiles on both;
- functions removed in 5.4, or only in 5.4, and what to change;
- which imported repo it came from.

It matches patterns, so it can miss things or raise a false alarm: running the script under both is still the real test. Execute checks again, can list every file, and updates the Script Server Overview.

## Disk Usage

The banner checks the `conf`, `scripts`, `data` and `logs` folders are connected and shows free space. Pick a folder, then Execute, for a tree of what uses the space, or its 20 biggest folders. A big folder is slow.
