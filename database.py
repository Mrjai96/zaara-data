"""SQLite storage layer for Zaara World.

The database path can be configured with ZAARA_DB_PATH. By default the file
lives beside the application source. On ephemeral hosts, use the Settings page
to download backups regularly and restore them after a redeployment if needed.
"""
from __future__ import annotations

import os
import sqlite3
import tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

BASE_DIR = Path(__file__).resolve().parent
_configured_path = os.environ.get("ZAARA_DB_PATH", "zaara_world.db")
DB_PATH = Path(_configured_path).expanduser()
if not DB_PATH.is_absolute():
    DB_PATH = BASE_DIR / DB_PATH
DB_PATH = DB_PATH.resolve()
DB_PATH.parent.mkdir(parents=True, exist_ok=True)


def connect() -> sqlite3.Connection:
    """Open a configured SQLite connection. Caller is responsible for closing it."""
    con = sqlite3.connect(str(DB_PATH), timeout=30, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    con.execute("PRAGMA busy_timeout=30000")
    return con


@contextmanager
def db_connection() -> Iterator[sqlite3.Connection]:
    con = connect()
    try:
        yield con
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()


def init_db() -> None:
    schema = """
    CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY AUTOINCREMENT,full_name TEXT NOT NULL,email TEXT UNIQUE NOT NULL,password_hash TEXT NOT NULL,role TEXT NOT NULL DEFAULT 'Employee',created_at TEXT DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS employees(id INTEGER PRIMARY KEY AUTOINCREMENT,employee_code TEXT,full_name TEXT NOT NULL,email TEXT,phone TEXT,department TEXT,designation TEXT,joining_date TEXT,employment_status TEXT DEFAULT 'Active');
    CREATE TABLE IF NOT EXISTS departments(id INTEGER PRIMARY KEY AUTOINCREMENT,name TEXT NOT NULL,manager TEXT,description TEXT);
    CREATE TABLE IF NOT EXISTS attendance(id INTEGER PRIMARY KEY AUTOINCREMENT,employee_name TEXT,attendance_date TEXT,check_in TEXT,check_out TEXT,status TEXT,notes TEXT);
    CREATE TABLE IF NOT EXISTS leaves(id INTEGER PRIMARY KEY AUTOINCREMENT,employee_name TEXT,leave_type TEXT,start_date TEXT,end_date TEXT,reason TEXT,status TEXT DEFAULT 'Pending');
    CREATE TABLE IF NOT EXISTS projects(id INTEGER PRIMARY KEY AUTOINCREMENT,name TEXT,client TEXT,manager TEXT,start_date TEXT,due_date TEXT,status TEXT,progress TEXT);
    CREATE TABLE IF NOT EXISTS tasks(id INTEGER PRIMARY KEY AUTOINCREMENT,title TEXT,project TEXT,assigned_to TEXT,due_date TEXT,priority TEXT,status TEXT,description TEXT);
    CREATE TABLE IF NOT EXISTS clients(id INTEGER PRIMARY KEY AUTOINCREMENT,company_name TEXT,contact_person TEXT,email TEXT,phone TEXT,address TEXT);
    CREATE TABLE IF NOT EXISTS payroll(id INTEGER PRIMARY KEY AUTOINCREMENT,employee_name TEXT,pay_month TEXT,basic_salary REAL DEFAULT 0,allowances REAL DEFAULT 0,deductions REAL DEFAULT 0,payment_status TEXT);
    CREATE TABLE IF NOT EXISTS invoices(id INTEGER PRIMARY KEY AUTOINCREMENT,invoice_number TEXT,client TEXT,issue_date TEXT,due_date TEXT,amount REAL DEFAULT 0,status TEXT);
    CREATE TABLE IF NOT EXISTS expenses(id INTEGER PRIMARY KEY AUTOINCREMENT,category TEXT,description TEXT,expense_date TEXT,amount REAL DEFAULT 0,paid_to TEXT);
    CREATE TABLE IF NOT EXISTS meetings(id INTEGER PRIMARY KEY AUTOINCREMENT,title TEXT,meeting_date TEXT,meeting_time TEXT,participants TEXT,location TEXT,agenda TEXT);
    CREATE TABLE IF NOT EXISTS activity_logs(id INTEGER PRIMARY KEY AUTOINCREMENT,user_id INTEGER,action TEXT,created_at TEXT DEFAULT CURRENT_TIMESTAMP);
    """
    with db_connection() as con:
        con.execute("PRAGMA journal_mode=WAL")
        con.executescript(schema)
        if con.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
            from auth import hash_password
            email = os.environ.get("ZAARA_ADMIN_EMAIL", "admin@zaaraworld.com")
            password = os.environ.get("ZAARA_ADMIN_PASSWORD", "ChangeMe123!")
            con.execute(
                "INSERT INTO users(full_name,email,password_hash,role) VALUES(?,?,?,'Super Admin')",
                ("Zaara World Admin", email.strip().lower(), hash_password(password)),
            )


def query(sql: str, params=()):
    with db_connection() as con:
        return con.execute(sql, params).fetchall()


def execute(sql: str, params=()):
    with db_connection() as con:
        cur = con.execute(sql, params)
        return cur.lastrowid


def scalar(sql: str, params=()):
    rows = query(sql, params)
    return rows[0][0] if rows else 0


def log_action(uid, action):
    execute("INSERT INTO activity_logs(user_id,action) VALUES(?,?)", (uid, action))


def database_stats() -> dict:
    with db_connection() as con:
        table_count = con.execute(
            "SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
        ).fetchone()[0]
        user_count = con.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    return {"path": str(DB_PATH), "size_bytes": DB_PATH.stat().st_size if DB_PATH.exists() else 0,
            "table_count": table_count, "user_count": user_count}


def create_backup() -> bytes:
    """Return a consistent SQLite backup, including committed WAL data."""
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tmp:
        backup_path = Path(tmp.name)
    try:
        source = connect()
        destination = sqlite3.connect(str(backup_path))
        try:
            source.backup(destination)
        finally:
            destination.close()
            source.close()
        return backup_path.read_bytes()
    finally:
        backup_path.unlink(missing_ok=True)


def restore_backup(data: bytes) -> None:
    """Validate an uploaded SQLite backup, then copy it safely into the live DB."""
    if not data or len(data) > 100 * 1024 * 1024:
        raise ValueError("The backup is empty or larger than the 100 MB upload limit.")
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False, dir=str(DB_PATH.parent)) as tmp:
        temp_path = Path(tmp.name)
        tmp.write(data)
    try:
        source = sqlite3.connect(str(temp_path))
        try:
            integrity = source.execute("PRAGMA integrity_check").fetchone()[0]
            if integrity != "ok":
                raise ValueError("This file is not a healthy SQLite database.")
            tables = {row[0] for row in source.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()}
            required = {"users", "employees", "departments", "attendance", "leaves", "projects",
                        "tasks", "clients", "payroll", "invoices", "expenses", "meetings", "activity_logs"}
            if not required.issubset(tables):
                raise ValueError("The backup does not contain all required Zaara World tables.")
            target = connect()
            try:
                source.backup(target)
            finally:
                target.close()
        finally:
            source.close()
    finally:
        temp_path.unlink(missing_ok=True)
