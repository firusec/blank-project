import os
from pathlib import Path

# Core mail settings
DEFAULT_DOMAIN = os.getenv("MAIL_DEFAULT_DOMAIN", "example.com")

# Where virtual mailboxes will live (for development defaults to ./data/vmail)
VMAIL_BASE_DIR = Path(os.getenv("VMAIL_BASE_DIR", "data/vmail")).resolve()

# Dovecot passwd-file used for passdb/userdb. In production point this at the file Dovecot reads.
# See: https://doc.dovecot.org/configuration_manual/authentication/passwd_file/
DOVECOT_PASSWD_FILE = Path(os.getenv("DOVECOT_PASSWD_FILE", "data/dovecot-users")).resolve()

# Optional: Postfix virtual mailbox mapping file (e.g., /etc/postfix/vmailbox). If set, we'll update it.
POSTFIX_VMAILBOX_FILE = os.getenv("POSTFIX_VMAILBOX_FILE", "")  # e.g., "/etc/postfix/vmailbox"

# Optional: run `postmap` on the Postfix mapping file after changes (requires proper privileges)
POSTFIX_POSTMAP_ENABLED = os.getenv("POSTFIX_POSTMAP_ENABLED", "0") in {"1", "true", "yes"}

# UID/GID for mailbox ownership. In many setups a dedicated 'vmail' user (e.g., uid/gid 5000) owns mailboxes.
# Default to current user's UID/GID for development.
try:
    VMAIL_UID = int(os.getenv("VMAIL_UID", str(os.getuid())))
except Exception:
    VMAIL_UID = os.getuid()

try:
    VMAIL_GID = int(os.getenv("VMAIL_GID", str(os.getgid())))
except Exception:
    VMAIL_GID = os.getgid()

# If doveadm is not available, we fall back to Python's crypt SHA512-CRYPT to generate password hashes.
DOVEADM_BIN = os.getenv("DOVEADM_BIN", "doveadm")

# Ensure data paths exist on import for smoother local runs
def ensure_paths():
    VMAIL_BASE_DIR.mkdir(parents=True, exist_ok=True)
    DOVECOT_PASSWD_FILE.parent.mkdir(parents=True, exist_ok=True)
    # Touch the passwd-file if it doesn't exist
    if not DOVECOT_PASSWD_FILE.exists():
        DOVECOT_PASSWD_FILE.write_text("", encoding="utf-8")

ensure_paths()