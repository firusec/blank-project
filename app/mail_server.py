import os
import re
import shutil
import subprocess
import crypt
from pathlib import Path
from typing import List, Dict, Optional

import app.config as cfg


def _run_cmd(cmd: List[str]) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True)


def generate_password_hash(password: str) -> str:
    """
    Generate a Dovecot-compatible password hash.
    Prefer 'doveadm pw -s SHA512-CRYPT -p <password>', fallback to Python's crypt.
    Returns the full string including scheme, e.g., '{SHA512-CRYPT}$6$...'
    """
    # Try doveadm
    try:
        proc = _run_cmd([cfg.DOVEADM_BIN, "pw", "-s", "SHA512-CRYPT", "-p", password])
        if proc.returncode == 0:
            # doveadm outputs only the hash with scheme, strip whitespace
            return proc.stdout.strip()
    except FileNotFoundError:
        pass

    # Fallback to crypt with SHA512
    salt = crypt.mksalt(crypt.METHOD_SHA512)
    hashed = crypt.crypt(password, salt)
    if not hashed.startswith("$6$"):
        # crypt outputs "$6$" for SHA512-CRYPT, wrap to Dovecot's expected format
        return "{SHA512-CRYPT}" + hashed
    # Dovecot accepts scheme-less if configured, but include scheme for clarity
    return "{SHA512-CRYPT}" + hashed


def _format_extra_fields(quota_mb: Optional[int]) -> str:
    fields = [
        f"userdb_uid={cfg.VMAIL_UID}",
        f"userdb_gid={cfg.VMAIL_GID}",
        f"userdb_home={cfg.VMAIL_BASE_DIR}/%d/%n",
    ]
    if quota_mb:
        fields.append(f"userdb_quota_rule=*:storage={int(quota_mb)}M")
    return " ".join(fields)


def _maildir_path(username: str) -> Path:
    return (cfg.VMAIL_BASE_DIR / cfg.DEFAULT_DOMAIN / username / "Maildir").resolve()


def _ensure_maildir(path: Path) -> None:
    # Create Maildir structure: cur, new, tmp
    for sub in ["", "cur", "new", "tmp"]:
        (path / sub) if sub else path
    path.mkdir(parents=True, exist_ok=True)
    (path / "cur").mkdir(parents=True, exist_ok=True)
    (path / "new").mkdir(parents=True, exist_ok=True)
    (path / "tmp").mkdir(parents=True, exist_ok=True)

    # Attempt to set ownership; may require privileges
    try:
        for root, dirs, files in os.walk(path):
            for d in dirs:
                os.chown(os.path.join(root, d), cfg.VMAIL_UID, cfg.VMAIL_GID)
            for f in files:
                os.chown(os.path.join(root, f), cfg.VMAIL_UID, cfg.VMAIL_GID)
        os.chown(path, cfg.VMAIL_UID, cfg.VMAIL_GID)
    except PermissionError:
        # Non-fatal in development environments
        pass


def _write_postfix_mapping(email: str, username: str) -> None:
    if not cfg.POSTFIX_VMAILBOX_FILE:
        return
    mapping_path = Path(cfg.POSTFIX_VMAILBOX_FILE)
    mapping_path.parent.mkdir(parents=True, exist_ok=True)
    maildir_rel = f"{cfg.DEFAULT_DOMAIN}/{username}/"
    lines: List[str] = []
    if mapping_path.exists():
        lines = mapping_path.read_text(encoding="utf-8").splitlines()

    # Remove any existing lines for the email
    lines = [ln for ln in lines if not ln.strip().startswith(f"{email} ")]
    # Add mapping
    lines.append(f"{email} {maildir_rel}")
    mapping_path.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")

    if cfg.POSTFIX_POSTMAP_ENABLED:
        _run_cmd(["postmap", str(mapping_path)])


def _parse_passwd_line(line: str) -> Optional[Dict]:
    """
    Parses a Dovecot passwd-file style line:
      user@domain:{SCHEME}hash::extra_fields
    Returns dict with keys: email, hash, extras (dict)
    """
    line = line.strip()
    if not line or line.startswith("#"):
        return None
    # Split first two ':' segments: email and password hash
    parts = line.split(":")
    if len(parts) < 2:
        return None
    email = parts[0].strip()
    pw_hash = parts[1].strip()
    # Extras may be after two colons, rebuild from parts[3:] or look for '::'
    extras_str = ""
    # Find the first occurrence of '::' to get extras
    m = re.search(r"::(.*)$", line)
    if m:
        extras_str = m.group(1).strip()
    extras: Dict[str, str] = {}
    if extras_str:
        for kv in extras_str.split():
            if "=" in kv:
                k, v = kv.split("=", 1)
                extras[k.strip()] = v.strip()
    return {"email": email, "hash": pw_hash, "extras": extras}


def list_accounts() -> List[Dict]:
    """
    Reads the configured DOVECOT_PASSWD_FILE and returns a list of accounts.
    Each account dict includes: email, username, domain, quota_mb (optional).
    """
    accounts: List[Dict] = []
    if not cfg.DOVECOT_PASSWD_FILE.exists():
        return accounts
    for line in cfg.DOVECOT_PASSWD_FILE.read_text(encoding="utf-8").splitlines():
        parsed = _parse_passwd_line(line)
        if not parsed:
            continue
        email = parsed["email"]
        username, domain = email.split("@", 1) if "@" in email else (email, cfg.DEFAULT_DOMAIN)
        quota_mb: Optional[int] = None
        extras = parsed.get("extras", {})
        quota_rule = extras.get("userdb_quota_rule", "")
        # Expect format "*:storage=100M"
        m = re.search(r"storage=(\d+)([KMGTP]?)(B)?", quota_rule)
        if m:
            qty = int(m.group(1))
            unit = (m.group(2) or "").upper()
            # Normalize to MB
            factor = {"K": 1 / 1024, "M": 1, "G": 1024, "T": 1024 * 1024}.get(unit, 1)
            quota_mb = int(qty * factor)
        accounts.append(
            {
                "email": email,
                "username": username,
                "domain": domain,
                "quota_mb": quota_mb,
            }
        )
    return accounts


def account_exists(email: str) -> bool:
    for acc in list_accounts():
        if acc["email"] == email:
            return True
    return False


def create_account(username: str, password: str, quota_mb: Optional[int] = None) -> str:
    """
    Creates a mailbox account. Returns the email address.
    - Generates a password hash (doveadm or crypt)
    - Appends to Dovecot passwd-file
    - Creates Maildir structure
    - Optionally updates Postfix virtual mapping and runs postmap
    """
    username = username.strip()
    if not username:
        raise ValueError("Username is required")
    email = f"{username}@{cfg.DEFAULT_DOMAIN}"
    if account_exists(email):
        raise ValueError(f"Account {email} already exists")

    pw_hash = generate_password_hash(password)
    extras = _format_extra_fields(quota_mb)
    line = f"{email}:{pw_hash}::{extras}\n"

    # Append to passwd-file
    with cfg.DOVECOT_PASSWD_FILE.open("a", encoding="utf-8") as f:
        f.write(line)

    # Create maildir
    maildir = _maildir_path(username)
    _ensure_maildir(maildir)

    # Update postfix mapping if configured
    _write_postfix_mapping(email, username)

    return email


def delete_account(username: str) -> None:
    """
    Deletes a mailbox account:
    - Removes entry from Dovecot passwd-file
    - Removes Maildir from disk
    - Optionally removes Postfix mapping and runs postmap
    """
    username = username.strip()
    if not username:
        raise ValueError("Username is required")
    email = f"{username}@{cfg.DEFAULT_DOMAIN}"

    # Rewrite passwd-file without the account line
    if cfg.DOVECOT_PASSWD_FILE.exists():
        lines = cfg.DOVECOT_PASSWD_FILE.read_text(encoding="utf-8").splitlines()
        new_lines = [ln for ln in lines if not ln.strip().startswith(f"{email}:")]
        cfg.DOVECOT_PASSWD_FILE.write_text("\n".join(new_lines) + ("\n" if new_lines else ""), encoding="utf-8")

    # Remove maildir
    maildir = _maildir_path(username)
    if maildir.exists():
        shutil.rmtree(maildir, ignore_errors=True)

    # Remove postfix mapping
    if cfg.POSTFIX_VMAILBOX_FILE:
        mapping_path = Path(cfg.POSTFIX_VMAILBOX_FILE)
        if mapping_path.exists():
            lines = mapping_path.read_text(encoding="utf-8").splitlines()
            new_lines = [ln for ln in lines if not ln.strip().startswith(f"{email} ")]
            mapping_path.write_text("\n".join(new_lines) + ("\n" if new_lines else ""), encoding="utf-8")
            if cfg.POSTFIX_POSTMAP_ENABLED:
                _run_cmd(["postmap", str(mapping_path)])