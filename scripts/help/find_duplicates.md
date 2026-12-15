# Find Duplicates

Lists files with the same content, and the space the extra copies take.

## How it compares

By content, not name: first by size, then the first 64 KB, then the whole file's SHA-256. A big folder (a media library) takes a while, because every file of a shared size is read.

## Moving copies

Read-only unless you pick **Move extra copies**:

1. It first shows what would move, and moves nothing.
2. Set **Confirm** to move them. One copy of each file stays where it was.
3. Moved copies go to `.duplicates_quarantine/<time>/` inside the folder. **Nothing is ever deleted.**

**Undo the last move** puts them back. If any part of the folder couldn't be read, it refuses to move anything.
