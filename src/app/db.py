import json
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

DB_PATH = Path("data/db.sqlite")


def get_connection() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS uploaded_files (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                filename TEXT,
                stored_path TEXT,
                mime_type TEXT,
                created_at TEXT,
                parse_status TEXT,
                note TEXT DEFAULT ''
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS categories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                system TEXT NOT NULL,
                name TEXT NOT NULL,
                UNIQUE(system, name)
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS group_classification (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                file_id INTEGER,
                direction TEXT,
                group_key TEXT,
                opiu_category_name TEXT,
                dds_category_name TEXT,
                confidence REAL,
                source TEXT,
                created_at TEXT,
                updated_at TEXT,
                UNIQUE(file_id, direction, group_key)
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS classification_rules (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                scope TEXT NOT NULL,
                file_id INTEGER,
                direction TEXT,
                pattern TEXT NOT NULL,
                opiu_category_name TEXT,
                dds_category_name TEXT,
                priority INTEGER DEFAULT 100,
                created_at TEXT
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS reports (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT,
                scope TEXT,
                opiu_path TEXT,
                dds_path TEXT
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS chat_state (
                id INTEGER PRIMARY KEY,
                stage TEXT,
                context TEXT,
                updated_at TEXT
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                file_id INTEGER,
                tx_date TEXT,
                amount REAL,
                direction TEXT,
                description TEXT,
                counterparty TEXT NULL,
                currency TEXT NULL,
                raw_json TEXT
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS business_profile (
                id INTEGER PRIMARY KEY,
                business_name TEXT,
                business_type TEXT,
                tax_mode TEXT,
                vat_enabled INTEGER,
                currency TEXT DEFAULT 'KZT',
                has_cash INTEGER,
                cash_withdrawals_meaning TEXT,
                transfers_between_own_accounts TEXT,
                acquiring_used INTEGER,
                acquiring_provider TEXT,
                payroll_paid INTEGER,
                key_suppliers TEXT,
                key_customers TEXT,
                notes TEXT,
                updated_at TEXT
            )
            """
        )
        _ensure_note_column(conn)


def _ensure_note_column(conn: sqlite3.Connection) -> None:
    columns = conn.execute("PRAGMA table_info(uploaded_files)").fetchall()
    names = {row[1] for row in columns}
    if "note" not in names:
        conn.execute("ALTER TABLE uploaded_files ADD COLUMN note TEXT DEFAULT ''")


def insert_uploaded_file(
    filename: str,
    stored_path: str,
    mime_type: str,
    parse_status: str,
    overwrite_id: int | None = None,
    note: str = "",
) -> int:
    created_at = datetime.utcnow().isoformat(timespec="seconds")
    with get_connection() as conn:
        if overwrite_id is None:
            cursor = conn.execute(
                """
                INSERT INTO uploaded_files
                (filename, stored_path, mime_type, created_at, parse_status, note)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (filename, stored_path, mime_type, created_at, parse_status, note),
            )
            return int(cursor.lastrowid)

        conn.execute(
            """
            UPDATE uploaded_files
            SET filename = ?, stored_path = ?, mime_type = ?, parse_status = ?, note = ?
            WHERE id = ?
            """,
            (filename, stored_path, mime_type, parse_status, note, overwrite_id),
        )
        return overwrite_id


def add_transactions(file_id: int, rows: Iterable[dict[str, Any]]) -> int:
    with get_connection() as conn:
        count = 0
        for row in rows:
            conn.execute(
                """
                INSERT INTO transactions
                (file_id, tx_date, amount, direction, description, counterparty, currency, raw_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    file_id,
                    row["tx_date"],
                    row["amount"],
                    row["direction"],
                    row["description"],
                    row.get("counterparty"),
                    row.get("currency"),
                    json.dumps(row["raw_json"], ensure_ascii=True),
                ),
            )
            count += 1
        return count


def list_uploaded_files() -> list[dict[str, Any]]:
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT id, filename, stored_path, mime_type, created_at, parse_status, note
            FROM uploaded_files
            ORDER BY id DESC
            """
        ).fetchall()
        return [dict(row) for row in rows]


def get_uploaded_file(file_id: int) -> dict[str, Any] | None:
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT id, filename, stored_path, mime_type, created_at, parse_status, note
            FROM uploaded_files
            WHERE id = ?
            """,
            (file_id,),
        ).fetchone()
        return dict(row) if row else None


def update_uploaded_file_note(file_id: int, note: str) -> None:
    with get_connection() as conn:
        conn.execute(
            """
            UPDATE uploaded_files
            SET note = ?
            WHERE id = ?
            """,
            (note, file_id),
        )


def get_transactions_count(file_id: int) -> int:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT COUNT(*) AS cnt FROM transactions WHERE file_id = ?",
            (file_id,),
        ).fetchone()
        return int(row["cnt"]) if row else 0


def reset_data() -> None:
    with get_connection() as conn:
        conn.execute("DELETE FROM transactions")
        conn.execute("DELETE FROM uploaded_files")


def reset_all_data() -> None:
    with get_connection() as conn:
        conn.execute("DELETE FROM transactions")
        conn.execute("DELETE FROM uploaded_files")
        conn.execute("DELETE FROM group_classification")
        conn.execute("DELETE FROM reports")
        conn.execute("DELETE FROM chat_state")
        conn.execute("DELETE FROM business_profile")


def delete_transactions(file_id: int) -> None:
    with get_connection() as conn:
        conn.execute(
            """
            DELETE FROM transactions
            WHERE file_id = ?
            """,
            (file_id,),
        )


def get_transactions(file_id: int, limit: int = 200) -> list[dict[str, Any]]:
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT id, file_id, tx_date, amount, direction, description, counterparty, currency, raw_json
            FROM transactions
            WHERE file_id = ?
            ORDER BY id ASC
            LIMIT ?
            """,
            (file_id, limit),
        ).fetchall()
        return [dict(row) for row in rows]


def list_all_transactions() -> list[dict[str, Any]]:
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT id, file_id, tx_date, amount, direction, description
            FROM transactions
            ORDER BY id ASC
            """
        ).fetchall()
        return [dict(row) for row in rows]


def get_transactions_for_summary(file_id: int | None = None) -> list[dict[str, Any]]:
    with get_connection() as conn:
        if file_id is None:
            rows = conn.execute(
                """
                SELECT file_id, tx_date, amount, direction, description
                FROM transactions
                ORDER BY id ASC
                """
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT file_id, tx_date, amount, direction, description
                FROM transactions
                WHERE file_id = ?
                ORDER BY id ASC
                """,
                (file_id,),
            ).fetchall()
        return [dict(row) for row in rows]


def categories_count() -> int:
    with get_connection() as conn:
        row = conn.execute("SELECT COUNT(*) AS cnt FROM categories").fetchone()
        return int(row["cnt"]) if row else 0


def insert_categories(system: str, names: Iterable[str]) -> None:
    with get_connection() as conn:
        for name in names:
            conn.execute(
                """
                INSERT OR IGNORE INTO categories (system, name)
                VALUES (?, ?)
                """,
                (system, name),
            )


def get_categories(system: str) -> list[str]:
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT name
            FROM categories
            WHERE system = ?
            ORDER BY id ASC
            """,
            (system,),
        ).fetchall()
        return [row["name"] for row in rows]


def list_classifications(file_id: int) -> list[dict[str, Any]]:
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT file_id, direction, group_key, opiu_category_name, dds_category_name,
                   confidence, source, created_at, updated_at
            FROM group_classification
            WHERE file_id = ?
            ORDER BY id ASC
            """,
            (file_id,),
        ).fetchall()
        return [dict(row) for row in rows]


def get_classification(
    file_id: int, direction: str, group_key: str
) -> dict[str, Any] | None:
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT file_id, direction, group_key, opiu_category_name, dds_category_name,
                   confidence, source
            FROM group_classification
            WHERE file_id = ? AND direction = ? AND group_key = ?
            """
            ,
            (file_id, direction, group_key),
        ).fetchone()
        return dict(row) if row else None


def upsert_classification(payload: dict[str, Any]) -> None:
    now = datetime.utcnow().isoformat(timespec="seconds")
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO group_classification
            (file_id, direction, group_key, opiu_category_name, dds_category_name,
             confidence, source, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(file_id, direction, group_key) DO UPDATE SET
                opiu_category_name = excluded.opiu_category_name,
                dds_category_name = excluded.dds_category_name,
                confidence = excluded.confidence,
                source = excluded.source,
                updated_at = excluded.updated_at
            """,
            (
                payload.get("file_id"),
                payload.get("direction"),
                payload.get("group_key"),
                payload.get("opiu_category_name"),
                payload.get("dds_category_name"),
                payload.get("confidence"),
                payload.get("source"),
                now,
                now,
            ),
        )


def insert_rule(payload: dict[str, Any]) -> None:
    now = datetime.utcnow().isoformat(timespec="seconds")
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO classification_rules
            (scope, file_id, direction, pattern, opiu_category_name, dds_category_name,
             priority, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                payload.get("scope"),
                payload.get("file_id"),
                payload.get("direction"),
                payload.get("pattern"),
                payload.get("opiu_category_name"),
                payload.get("dds_category_name"),
                payload.get("priority", 100),
                now,
            ),
        )


def list_rules(file_id: int | None = None) -> list[dict[str, Any]]:
    with get_connection() as conn:
        if file_id is None:
            rows = conn.execute(
                """
                SELECT scope, file_id, direction, pattern, opiu_category_name,
                       dds_category_name, priority
                FROM classification_rules
                ORDER BY priority ASC, id ASC
                """
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT scope, file_id, direction, pattern, opiu_category_name,
                       dds_category_name, priority
                FROM classification_rules
                WHERE (scope = 'file' AND file_id = ?) OR scope = 'global'
                ORDER BY priority ASC, id ASC
                """,
                (file_id,),
            ).fetchall()
        return [dict(row) for row in rows]


def insert_report(scope: str, opiu_path: str, dds_path: str) -> int:
    created_at = datetime.utcnow().isoformat(timespec="seconds")
    with get_connection() as conn:
        cursor = conn.execute(
            """
            INSERT INTO reports (created_at, scope, opiu_path, dds_path)
            VALUES (?, ?, ?, ?)
            """,
            (created_at, scope, opiu_path, dds_path),
        )
        return int(cursor.lastrowid)


def get_latest_report() -> dict[str, Any] | None:
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT id, created_at, scope, opiu_path, dds_path
            FROM reports
            ORDER BY id DESC
            LIMIT 1
            """
        ).fetchone()
        return dict(row) if row else None


def get_report(report_id: int) -> dict[str, Any] | None:
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT id, created_at, scope, opiu_path, dds_path
            FROM reports
            WHERE id = ?
            """
            ,
            (report_id,),
        ).fetchone()
        return dict(row) if row else None


def get_chat_state() -> dict[str, Any] | None:
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT id, stage, context, updated_at
            FROM chat_state
            WHERE id = 1
            """
        ).fetchone()
        return dict(row) if row else None


def upsert_chat_state(stage: str, context: str) -> None:
    updated_at = datetime.utcnow().isoformat(timespec="seconds")
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO chat_state (id, stage, context, updated_at)
            VALUES (1, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                stage = excluded.stage,
                context = excluded.context,
                updated_at = excluded.updated_at
            """,
            (stage, context, updated_at),
        )


def get_business_profile() -> dict[str, Any] | None:
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT id, business_name, business_type, tax_mode, vat_enabled, currency,
                   has_cash, cash_withdrawals_meaning, transfers_between_own_accounts,
                   acquiring_used, acquiring_provider, payroll_paid, key_suppliers,
                   key_customers, notes, updated_at
            FROM business_profile
            WHERE id = 1
            """
        ).fetchone()
        return dict(row) if row else None


def upsert_business_profile(payload: dict[str, Any]) -> None:
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO business_profile
            (id, business_name, business_type, tax_mode, vat_enabled, currency,
             has_cash, cash_withdrawals_meaning, transfers_between_own_accounts,
             acquiring_used, acquiring_provider, payroll_paid, key_suppliers,
             key_customers, notes, updated_at)
            VALUES
            (1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                business_name = excluded.business_name,
                business_type = excluded.business_type,
                tax_mode = excluded.tax_mode,
                vat_enabled = excluded.vat_enabled,
                currency = excluded.currency,
                has_cash = excluded.has_cash,
                cash_withdrawals_meaning = excluded.cash_withdrawals_meaning,
                transfers_between_own_accounts = excluded.transfers_between_own_accounts,
                acquiring_used = excluded.acquiring_used,
                acquiring_provider = excluded.acquiring_provider,
                payroll_paid = excluded.payroll_paid,
                key_suppliers = excluded.key_suppliers,
                key_customers = excluded.key_customers,
                notes = excluded.notes,
                updated_at = excluded.updated_at
            """,
            (
                payload.get("business_name"),
                payload.get("business_type"),
                payload.get("tax_mode"),
                payload.get("vat_enabled"),
                payload.get("currency", "KZT"),
                payload.get("has_cash"),
                payload.get("cash_withdrawals_meaning"),
                payload.get("transfers_between_own_accounts"),
                payload.get("acquiring_used"),
                payload.get("acquiring_provider"),
                payload.get("payroll_paid"),
                payload.get("key_suppliers"),
                payload.get("key_customers"),
                payload.get("notes"),
                payload.get("updated_at"),
            ),
        )
