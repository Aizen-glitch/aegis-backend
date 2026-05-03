import os
import json
import hmac
import hashlib
import sqlite3
from datetime import datetime
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

# ── Risk Tier Definitions ──────────────────────────────────
# TIER 1 - SAFE: Read-only, informational, reversible
# TIER 2 - MODERATE: Opens apps, searches web, changes settings
# TIER 3 - CRITICAL: Deletes, modifies files, kills processes, system power

RISK_TIERS = {
    # TIER 1 - SAFE (execute immediately, no confirmation)
    "chat":              1,
    "system_info":       1,
    "list_files":        1,
    "list_running_apps": 1,
    "read_file":         1,
    "find_file":         1,
    "get_ip":            1,
    "wifi_networks":     1,
    "get_logs":          1,
    "get_startup":       1,
    "disk_info":         1,
    "installed_apps":    1,
    "get_clipboard":     1,
    "run_services":      1,
    "screenshot":        1,
    "weather":           1,

    # TIER 2 - MODERATE (execute with audit log)
    "open_app":          2,
    "close_app":         2,
    "close_window":      2,
    "minimize_window":   2,
    "maximize_window":   2,
    "switch_window":     2,
    "search_web":        2,
    "open_url":          2,
    "send_email":        2,
    "type_text":         2,
    "press_key":         2,
    "hotkey":            2,
    "click":             2,
    "move_mouse":        2,
    "scroll":            2,
    "set_clipboard":     2,
    "set_volume":        2,
    "set_brightness":    2,
    "mute":              2,
    "create_folder":     2,
    "write_file":        2,
    "zip_files":         2,
    "unzip_file":        2,
    "create_shortcut":   2,
    "set_wallpaper":     2,
    "toggle_wifi":       2,

    # TIER 3 - CRITICAL (requires PIN re-verification)
    "delete_file":       3,
    "rename_file":       3,
    "copy_file":         3,
    "move_file":         3,
    "kill_process":      3,
    "kill_pid":          3,
    "run_command":       3,
    "run_powershell":    3,
    "shutdown":          3,
    "empty_recycle_bin": 3,
}

TIER_LABELS = {
    1: "SAFE",
    2: "MODERATE",
    3: "CRITICAL"
}

# ── Audit Log Setup ────────────────────────────────────────

AUDIT_DB = "aegis_audit.db"
SECRET_KEY = os.getenv("SECRET_KEY", "aegis_default_secret").encode()


def init_audit_db():
    """Initialize the audit log database."""
    conn = sqlite3.connect(AUDIT_DB)
    c = conn.cursor()
    c.execute('''
        CREATE TABLE IF NOT EXISTS audit_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT NOT NULL,
            username TEXT NOT NULL,
            intent TEXT NOT NULL,
            parameters TEXT NOT NULL,
            risk_tier INTEGER NOT NULL,
            result TEXT NOT NULL,
            signature TEXT NOT NULL
        )
    ''')
    conn.commit()
    conn.close()


def sign_entry(data: str) -> str:
    """Create HMAC-SHA256 signature for an audit entry."""
    return hmac.new(SECRET_KEY, data.encode(), hashlib.sha256).hexdigest()


def log_action(username: str, intent: str, parameters: dict, risk_tier: int, result: dict):
    """Write a cryptographically signed entry to the audit log."""
    timestamp = datetime.now().isoformat()
    params_str = json.dumps(parameters, sort_keys=True)
    result_str = json.dumps(result, sort_keys=True)

    # Data to sign — any tampering will break the signature
    signable = f"{timestamp}|{username}|{intent}|{params_str}|{risk_tier}|{result_str}"
    signature = sign_entry(signable)

    conn = sqlite3.connect(AUDIT_DB)
    c = conn.cursor()
    c.execute('''
        INSERT INTO audit_log 
        (timestamp, username, intent, parameters, risk_tier, result, signature)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    ''', (timestamp, username, intent, params_str, risk_tier, result_str, signature))
    conn.commit()
    conn.close()


def get_audit_log(username: str = None, limit: int = 50) -> list:
    """Retrieve audit log entries."""
    conn = sqlite3.connect(AUDIT_DB)
    c = conn.cursor()
    if username:
        c.execute(
            'SELECT * FROM audit_log WHERE username = ? ORDER BY id DESC LIMIT ?',
            (username, limit))
    else:
        c.execute('SELECT * FROM audit_log ORDER BY id DESC LIMIT ?', (limit,))
    rows = c.fetchall()
    conn.close()

    return [
        {
            "id": r[0],
            "timestamp": r[1],
            "username": r[2],
            "intent": r[3],
            "parameters": json.loads(r[4]),
            "risk_tier": r[5],
            "tier_label": TIER_LABELS.get(r[5], "UNKNOWN"),
            "result": json.loads(r[6]),
            "signature": r[7]
        }
        for r in rows
    ]


def verify_audit_integrity(entry: dict) -> bool:
    """Verify that an audit log entry has not been tampered with."""
    params_str = json.dumps(entry["parameters"], sort_keys=True)
    result_str = json.dumps(entry["result"], sort_keys=True)
    signable = f"{entry['timestamp']}|{entry['username']}|{entry['intent']}|{params_str}|{entry['risk_tier']}|{result_str}"
    expected = sign_entry(signable)
    return hmac.compare_digest(expected, entry["signature"])


# ── Pending Commands Store ─────────────────────────────────
# Stores TIER 3 commands waiting for PIN re-verification

_pending_commands: dict = {}


def queue_critical_command(session_id: str, intent: str, parameters: dict) -> str:
    """Queue a critical command and return a confirmation token."""
    token = hashlib.sha256(
        f"{session_id}{intent}{datetime.now().isoformat()}".encode()
    ).hexdigest()[:16]

    _pending_commands[token] = {
        "session_id": session_id,
        "intent": intent,
        "parameters": parameters,
        "queued_at": datetime.now().isoformat()
    }
    return token


def get_pending_command(token: str) -> dict | None:
    return _pending_commands.get(token)


def clear_pending_command(token: str):
    if token in _pending_commands:
        del _pending_commands[token]


# ── Guardian Main Function ─────────────────────────────────

def assess_command(intent: str, parameters: dict, username: str) -> dict:
    """
    Assess a command before execution.
    Returns: {
        "allowed": bool,
        "risk_tier": int,
        "tier_label": str,
        "requires_confirmation": bool,
        "message": str
    }
    """
    init_audit_db()

    risk_tier = RISK_TIERS.get(intent, 2)
    tier_label = TIER_LABELS.get(risk_tier, "MODERATE")

    if risk_tier == 3:
        return {
            "allowed": False,
            "risk_tier": risk_tier,
            "tier_label": tier_label,
            "requires_confirmation": True,
            "message": f"This is a CRITICAL command ({intent}). PIN re-verification required before execution."
        }

    return {
        "allowed": True,
        "risk_tier": risk_tier,
        "tier_label": tier_label,
        "requires_confirmation": False,
        "message": f"Command cleared. Risk level: {tier_label}"
    }


# Initialize DB on import
init_audit_db()