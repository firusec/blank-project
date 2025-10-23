Email Account Lifecycle Management
==================================

This project provides a minimal web UI and backend automation for creating, viewing, and deleting email accounts for a Postfix/Dovecot mail server.

Features
- List existing accounts
- Create new accounts (username, password, optional quota)
- Delete accounts and remove mailbox contents
- Generates Dovecot-compatible password hashes
- Optional Postfix virtual mailbox map updates

Quick Start (local/dev)
1) Install dependencies:
   pip install -r requirements.txt

2) Run the app:
   python app/app.py
   - Open http://localhost:5000

By default, accounts are stored in a local passwd-file at data/dovecot-users and mailboxes are created in data/vmail/<domain>/<username>/Maildir. This is suitable for development and does not require root privileges.

Configuration
You can configure behavior via environment variables:

- MAIL_DEFAULT_DOMAIN: Domain for email addresses (default: example.com)
- VMAIL_BASE_DIR: Base directory where Maildir mailboxes are created (default: ./data/vmail)
- DOVECOT_PASSWD_FILE: Path to the Dovecot passwd-file (default: ./data/dovecot-users)
- VMAIL_UID/VMAIL_GID: UID/GID to set on mailbox files (default: current user)
- DOVEADM_BIN: Path to doveadm executable (default: doveadm)
- POSTFIX_VMAILBOX_FILE: Path to Postfix virtual mailbox map (e.g., /etc/postfix/vmailbox) (optional)
- POSTFIX_POSTMAP_ENABLED: If set to 1/true/yes, runs 'postmap' on POSTFIX_VMAILBOX_FILE after changes

Example:
   MAIL_DEFAULT_DOMAIN=example.com \
   VMAIL_BASE_DIR=/var/vmail \
   DOVECOT_PASSWD_FILE=/etc/dovecot/users \
   VMAIL_UID=5000 VMAIL_GID=5000 \
   python app/app.py

Dovecot Integration
This app writes entries in a format compatible with Dovecot's passwd-file:

Line format:
   user@domain:{SCHEME}hash::userdb_uid=UID userdb_gid=GID userdb_home=/var/vmail/%d/%n [userdb_quota_rule=*:storage=100M]

Configure Dovecot to use the passwd-file for both passdb and userdb. Example snippet (adjust to your environment):

passdb {
  driver = passwd-file
  args = /etc/dovecot/users
}

userdb {
  driver = passwd-file
  args = /etc/dovecot/users
}

# You may also set default_fields in Dovecot, but since we write userdb_* fields per-user,
# defaults are optional.

Postfix Integration (optional)
If you set POSTFIX_VMAILBOX_FILE, the app will maintain a simple mapping:
   user@domain domain/user/

Point Postfix at that file via:
   virtual_mailbox_domains = example.com
   virtual_mailbox_maps = hash:/etc/postfix/vmailbox

If POSTFIX_POSTMAP_ENABLED is true, the app will run 'postmap /etc/postfix/vmailbox' after changes.

Notes and Caveats
- Writing to system paths like /etc/dovecot/users or /var/vmail may require root privileges or specific users/groups. Run the app with appropriate permissions or expose a controlled file path that Dovecot/Postfix use.
- Password hashing uses 'doveadm pw -s SHA512-CRYPT' if available; otherwise it falls back to Python's SHA512-CRYPT via crypt.
- Quotas are set via the 'userdb_quota_rule' field. Ensure the Dovecot quota plugin is enabled and configured.
- The UI is intentionally minimal. Enhance authentication and access controls before exposing this in production.
- Deletion removes the mailbox directory. This is irreversible. Ensure backups and retention policies are in place if required.

Development
- The data directory is auto-created on start (see app/config.py).
- You can extend mail_server.py to support alternative backends (SQL, LDAP, etc.) if your environment uses them.