#!/bin/bash
# Name: backup.sh
# Version: 1.4.0
# Description: Backs up conf/ and scripts/ (and optionally data/) into a
#              timestamped tarball under /app/data/backups, offered as a
#              download. Run standalone (./backup.sh) or from
#              Script-Server.
#              1.4.0: encrypted with the password in "backup | PASSWORD"
#              (Secrets Manager) when it is set (--encrypt auto, the
#              default), always (--encrypt yes) or never (--encrypt no).
#              Encrypted backups end in .tar.gz.enc (openssl AES-256, see
#              shared/backup_files.py for opening one by hand). Each backup
#              gets a .sha256 checksum beside it, which Backup's banner and
#              Restore a Backup check.

set -euo pipefail

DEBUG="${DEBUG:-false}"
log_debug() {
  if [ "$DEBUG" = "true" ]; then
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] DEBUG: $*"
  fi
}

APP="${SCRIPT_SERVER_APP_ROOT:-/app}"
SHARED="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/shared"
include_data="${PARAM_INCLUDE_DATA:-false}"
encrypt="${PARAM_ENCRYPT:-auto}"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --include-data) include_data=true; shift ;;
    --encrypt) encrypt="${2:-auto}"; shift 2 ;;
    *) shift ;;
  esac
done

log_debug "include_data=$include_data encrypt=$encrypt"

password=""
if [ "$encrypt" != "no" ]; then
  password="$(python3 "$SHARED/secrets_store.py" get backup PASSWORD "used by Backup to encrypt backups" 2>/dev/null)" || password=""
  if [ "$encrypt" = "yes" ] && [ -z "$password" ]; then
    echo "ERROR Encryption needs a password: in Settings > Secrets Manager, pick \"backup | PASSWORD\" and set it." >&2
    exit 1
  fi
fi

backup_dir="$APP/data/backups"
mkdir -p "$backup_dir"

timestamp="$(date '+%Y%m%d_%H%M%S')"
base="$backup_dir/script-server-backup_${timestamp}"
n=1
while compgen -G "${base}.tar.gz*" >/dev/null; do   # a second backup in the same second
  n=$((n + 1))
  base="$backup_dir/script-server-backup_${timestamp}-${n}"
done
backup_path="${base}.tar.gz"

members=(conf scripts)
if [ "$include_data" = "true" ]; then
  members+=(data)
fi

# A folder that is itself a symlink (rather than a bind mount) would be saved as just the link:
# follow links then, or the backup would hold nothing.
follow=()
for m in "${members[@]}"; do
  if [ -L "$APP/$m" ]; then follow=(--dereference); fi
done

if [ -n "$password" ]; then
  backup_path="${backup_path}.enc"
  tar -cz ${follow[@]+"${follow[@]}"} -C "$APP" --exclude='data/backups' --exclude='data/.deps' "${members[@]}" \
    | BACKUP_PASSWORD="$password" openssl enc -e -aes-256-cbc -pbkdf2 -iter 200000 -md sha256 -salt \
        -pass env:BACKUP_PASSWORD -out "$backup_path"
  chmod 600 "$backup_path" 2>/dev/null || true
  echo "Encrypted with the password in \"backup | PASSWORD\" - keep a copy of it somewhere safe."
else
  tar -czf "$backup_path" ${follow[@]+"${follow[@]}"} -C "$APP" --exclude='data/backups' --exclude='data/.deps' "${members[@]}"
  if [ "$include_data" = "true" ]; then
    echo "WARN Not encrypted, and data/ includes secrets.json in plain text. Set \"backup | PASSWORD\" in Secrets Manager to encrypt backups."
  fi
fi

python3 - "$backup_path" "$SHARED" <<'PY'
import sys
sys.path.insert(0, sys.argv[2])
from backup_files import write_checksum
print('Checksum (sha256): ' + write_checksum(sys.argv[1]))
PY

size="$(du -h "$backup_path" | cut -f1)"
echo "Backed up: ${members[*]}"
echo "Size: $size"
echo "$backup_path"
