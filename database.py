"""BoloBharo V2 — SQLite Relational Persistence Layer.

Provides relational schema management, transactional CRUD operations,
data integrity constraints, and audit logging.
"""
from __future__ import annotations

import contextlib
import json
import os
import sqlite3
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple


def _obs_value(stored):
    """Observation values are stored as JSON so True stays True and 2100 stays an int.
    Rows written before that (plain str) come back as-is."""
    try:
        return json.loads(stored)
    except (TypeError, ValueError):
        return {"True": True, "False": False}.get(stored, stored)


try:
    import psycopg2
    from psycopg2.extras import RealDictCursor
    HAVE_PSYCOPG2 = True
except ImportError:
    HAVE_PSYCOPG2 = False


def _translate_to_pg(sql: str) -> str:
    """Translates SQLite DDL/DML syntax to PostgreSQL compatible syntax."""
    s = sql.replace("INTEGER PRIMARY KEY AUTOINCREMENT", "SERIAL PRIMARY KEY")
    s = s.replace("AUTOINCREMENT", "")
    s = s.replace("?", "%s")
    return s


class PostgresCursorWrapper:
    def __init__(self, raw_cur):
        self._cur = raw_cur

    def execute(self, sql: str, params=None):
        if sql.strip().upper().startswith("PRAGMA"):
            return self
        pg_sql = _translate_to_pg(sql)
        if params is not None:
            self._cur.execute(pg_sql, params)
        else:
            self._cur.execute(pg_sql)
        return self

    def fetchone(self):
        return self._cur.fetchone()

    def fetchall(self):
        return self._cur.fetchall()

    def fetchmany(self, size=None):
        return self._cur.fetchmany(size) if size else self._cur.fetchmany()

    @property
    def rowcount(self):
        return self._cur.rowcount

    @property
    def description(self):
        return self._cur.description

    def close(self):
        self._cur.close()


class PostgresConnectionWrapper:
    def __init__(self, raw_conn):
        self._conn = raw_conn

    def cursor(self):
        return PostgresCursorWrapper(self._conn.cursor())

    def execute(self, sql: str, params=None):
        cur = self.cursor()
        cur.execute(sql, params)
        return cur

    def commit(self):
        self._conn.commit()

    def rollback(self):
        self._conn.rollback()

    def close(self):
        self._conn.close()

    def __enter__(self):
        self._conn.__enter__()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        return self._conn.__exit__(exc_type, exc_val, exc_tb)


DB_URL_OR_PATH = os.environ.get("DATABASE_URL") or os.environ.get("DATABASE_PATH") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "bolobharo.db")
DB_PATH = DB_URL_OR_PATH


class Database:
    """Manages SQLite or PostgreSQL database connection, relational schema, and transactional operations."""

    def __init__(self, db_path: str = DB_PATH):
        self.db_path = db_path
        self._is_postgres = str(db_path).startswith("postgres://") or str(db_path).startswith("postgresql://")
        self._mem_conn = None
        if self._is_postgres:
            if not HAVE_PSYCOPG2:
                raise RuntimeError("psycopg2 is required for PostgreSQL connections. Install it via pip install psycopg2-binary.")
            self.pg_url = str(db_path)
            if self.pg_url.startswith("postgres://"):
                self.pg_url = "postgresql://" + self.pg_url[len("postgres://"):]
        elif db_path == ":memory:":
            self._mem_conn = sqlite3.connect(":memory:")
            self._mem_conn.row_factory = sqlite3.Row
            self._mem_conn.execute("PRAGMA foreign_keys = ON;")
        else:
            file_path = str(db_path)
            if file_path.startswith("sqlite:///"):
                file_path = file_path[len("sqlite:///"): ]
            self.sqlite_file = file_path
            os.makedirs(os.path.dirname(os.path.abspath(file_path)), exist_ok=True)
        self.init_schema()

    @contextlib.contextmanager
    def get_connection(self):
        """Yields a connection that commits on success, rolls back on error, and closes cleanly."""
        if self._is_postgres:
            conn = psycopg2.connect(self.pg_url, cursor_factory=RealDictCursor)
            wrapper = PostgresConnectionWrapper(conn)
            try:
                with wrapper:
                    yield wrapper
            finally:
                wrapper.close()
            return

        if self._mem_conn:
            with self._mem_conn:
                yield self._mem_conn
            return
        conn = sqlite3.connect(getattr(self, "sqlite_file", self.db_path))
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def init_schema(self) -> None:
        """Create all V2 relational tables and indexes if they do not exist."""
        with self.get_connection() as conn:
            cursor = conn.cursor()

            # 1. Users
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id TEXT PRIMARY KEY,
                username TEXT UNIQUE NOT NULL,
                full_name TEXT NOT NULL,
                role TEXT NOT NULL, -- 'asha', 'anm', 'admin'
                village TEXT,
                phone TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            """)

            # 2. Households
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS households (
                id TEXT PRIMARY KEY,
                household_code TEXT UNIQUE NOT NULL,
                head_of_household TEXT NOT NULL,
                village TEXT NOT NULL,
                locality TEXT NOT NULL,
                address_desc TEXT,
                members_json TEXT DEFAULT '[]',
                relationships_json TEXT DEFAULT '{}',
                latitude REAL,
                longitude REAL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            """)

            # 3. Beneficiaries
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS beneficiaries (
                id TEXT PRIMARY KEY,
                household_id TEXT NOT NULL,
                first_name TEXT NOT NULL,
                last_name TEXT,
                spoken_name TEXT NOT NULL,
                gender TEXT NOT NULL,
                date_of_birth DATE,
                guardian_name TEXT NOT NULL,
                village TEXT NOT NULL,
                locality TEXT NOT NULL,
                status TEXT DEFAULT 'active',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (household_id) REFERENCES households(id) ON DELETE CASCADE
            );
            """)
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_ben_spoken ON beneficiaries(spoken_name);")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_ben_household ON beneficiaries(household_id);")

            # 4. Forms & Form Versions
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS forms (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                description TEXT,
                category TEXT DEFAULT 'clinical',
                current_version INTEGER DEFAULT 1,
                is_active INTEGER DEFAULT 1,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            """)

            cursor.execute("""
            CREATE TABLE IF NOT EXISTS form_versions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                form_id TEXT NOT NULL,
                version INTEGER NOT NULL,
                schema_json TEXT NOT NULL,
                published_by TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (form_id) REFERENCES forms(id) ON DELETE CASCADE,
                UNIQUE(form_id, version)
            );
            """)

            # 5. Visits
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS visits (
                id TEXT PRIMARY KEY,
                beneficiary_id TEXT,
                asha_name TEXT NOT NULL,
                form_id TEXT NOT NULL,
                form_version INTEGER DEFAULT 1,
                language_code TEXT NOT NULL,
                status TEXT NOT NULL, -- 'draft', 'confirmed', 'archived'
                narrative TEXT,
                notes_json TEXT DEFAULT '[]',
                edits_count INTEGER DEFAULT 0,
                zero_edit INTEGER DEFAULT 1,
                alerts_json TEXT DEFAULT '[]',
                registers_json TEXT DEFAULT '[]',
                dialogue_history_json TEXT DEFAULT '[]',
                confirmed_at TIMESTAMP,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (beneficiary_id) REFERENCES beneficiaries(id) ON DELETE SET NULL,
                FOREIGN KEY (form_id) REFERENCES forms(id)
            );
            """)
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_visit_status ON visits(status);")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_visit_ben ON visits(beneficiary_id);")

            # 6. Observations (Structured clinical observations from visits)
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS observations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                visit_id TEXT NOT NULL,
                field_key TEXT NOT NULL,
                value_raw TEXT,
                value_normalized TEXT,
                unit TEXT,
                is_abnormal INTEGER DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (visit_id) REFERENCES visits(id) ON DELETE CASCADE
            );
            """)
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_obs_visit ON observations(visit_id);")

            # 7. Referrals (Clinical triage tasks)
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS referrals (
                id TEXT PRIMARY KEY,
                visit_id TEXT NOT NULL,
                beneficiary_id TEXT,
                alert_id TEXT NOT NULL,
                label TEXT NOT NULL,
                urgency_level TEXT NOT NULL, -- 'urgent', 'refer', 'counsel'
                status TEXT DEFAULT 'pending_acknowledgement', -- 'pending_acknowledgement', 'acknowledged', 'in_progress', 'completed', 'cancelled'
                anm_notes TEXT,
                acknowledged_by TEXT,
                acknowledged_at TIMESTAMP,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (visit_id) REFERENCES visits(id) ON DELETE CASCADE,
                FOREIGN KEY (beneficiary_id) REFERENCES beneficiaries(id) ON DELETE SET NULL
            );
            """)
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_ref_status ON referrals(status);")

            # 8. Audit Events
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS audit_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                entity_type TEXT NOT NULL,
                entity_id TEXT NOT NULL,
                action TEXT NOT NULL,
                actor_name TEXT NOT NULL,
                details_json TEXT DEFAULT '{}',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            """)
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_audit_entity ON audit_events(entity_type, entity_id);")

            conn.commit()

    # ------------------ USERS ------------------
    def save_user(self, user_id: str, username: str, full_name: str, role: str, village: str = "", phone: str = "") -> None:
        with self.get_connection() as conn:
            conn.execute("""
            INSERT INTO users (id, username, full_name, role, village, phone)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                full_name=excluded.full_name,
                role=excluded.role,
                village=excluded.village,
                phone=excluded.phone;
            """, (user_id, username, full_name, role, village, phone))
            conn.commit()

    def get_user(self, user_id: str) -> Optional[Dict[str, Any]]:
        with self.get_connection() as conn:
            row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
            return dict(row) if row else None

    # ------------------ HOUSEHOLDS ------------------
    def save_household(self, h: Dict[str, Any]) -> None:
        with self.get_connection() as conn:
            conn.execute("""
            INSERT INTO households (id, household_code, head_of_household, village, locality, address_desc, members_json, relationships_json, latitude, longitude)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                household_code=excluded.household_code,
                head_of_household=excluded.head_of_household,
                village=excluded.village,
                locality=excluded.locality,
                address_desc=excluded.address_desc,
                members_json=excluded.members_json,
                relationships_json=excluded.relationships_json,
                latitude=excluded.latitude,
                longitude=excluded.longitude;
            """, (
                h["id"], h["household_code"], h["head_of_household"], h["village"], h["locality"],
                h.get("address_desc", ""),
                json.dumps(h.get("members", []), ensure_ascii=False),
                json.dumps(h.get("relationships", {}), ensure_ascii=False),
                h.get("coordinates", {}).get("lat") if h.get("coordinates") else h.get("latitude"),
                h.get("coordinates", {}).get("lon") if h.get("coordinates") else h.get("longitude"),
            ))
            conn.commit()

    def get_household(self, household_id: str) -> Optional[Dict[str, Any]]:
        with self.get_connection() as conn:
            row = conn.execute("SELECT * FROM households WHERE id = ?", (household_id,)).fetchone()
            if not row:
                return None
            d = dict(row)
            d["members"] = json.loads(d.pop("members_json") or "[]")
            d["relationships"] = json.loads(d.pop("relationships_json") or "{}")
            return d

    def list_households(self) -> List[Dict[str, Any]]:
        with self.get_connection() as conn:
            rows = conn.execute("SELECT * FROM households ORDER BY household_code ASC").fetchall()
            res = []
            for r in rows:
                d = dict(r)
                d["members"] = json.loads(d.pop("members_json") or "[]")
                d["relationships"] = json.loads(d.pop("relationships_json") or "{}")
                res.append(d)
            return res

    # ------------------ BENEFICIARIES ------------------
    def save_beneficiary(self, b: Dict[str, Any]) -> None:
        with self.get_connection() as conn:
            conn.execute("""
            INSERT INTO beneficiaries (id, household_id, first_name, last_name, spoken_name, gender, date_of_birth, guardian_name, village, locality, status)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                household_id=excluded.household_id,
                first_name=excluded.first_name,
                last_name=excluded.last_name,
                spoken_name=excluded.spoken_name,
                gender=excluded.gender,
                date_of_birth=excluded.date_of_birth,
                guardian_name=excluded.guardian_name,
                village=excluded.village,
                locality=excluded.locality,
                status=excluded.status;
            """, (
                b["id"], b["household_id"], b["first_name"], b.get("last_name", ""),
                b["spoken_name"], b["gender"], b.get("date_of_birth"), b["guardian_name"],
                b["village"], b["locality"], b.get("status", "active")
            ))
            conn.commit()

    def get_beneficiary(self, beneficiary_id: str) -> Optional[Dict[str, Any]]:
        with self.get_connection() as conn:
            row = conn.execute("SELECT * FROM beneficiaries WHERE id = ?", (beneficiary_id,)).fetchone()
            if not row:
                return None
            b = dict(row)
            b["full_name"] = f"{b['first_name']} {b.get('last_name', '')}".strip()
            # Fetch past confirmed visits
            v_rows = conn.execute("""
            SELECT id as visit_id, confirmed_at, alerts_json
            FROM visits
            WHERE beneficiary_id = ? AND status = 'confirmed'
            ORDER BY confirmed_at DESC;
            """, (beneficiary_id,)).fetchall()
            b["previous_visits"] = [
                {"visit_id": vr["visit_id"], "date": vr["confirmed_at"], "alerts": json.loads(vr["alerts_json"] or "[]")}
                for vr in v_rows
            ]
            return b

    def list_beneficiaries(self) -> List[Dict[str, Any]]:
        with self.get_connection() as conn:
            rows = conn.execute("SELECT * FROM beneficiaries ORDER BY spoken_name ASC").fetchall()
            res = []
            for r in rows:
                d = dict(r)
                d["full_name"] = f"{d['first_name']} {d.get('last_name', '')}".strip()
                res.append(d)
            return res

    # ------------------ FORMS & VERSIONS ------------------
    def save_form(self, form_id: str, title: str, description: str, schema_dict: Dict[str, Any], published_by: str = "Admin") -> None:
        with self.get_connection() as conn:
            existing = conn.execute("SELECT current_version FROM forms WHERE id = ?", (form_id,)).fetchone()
            if existing:
                new_ver = existing["current_version"] + 1
                conn.execute("UPDATE forms SET title=?, description=?, current_version=? WHERE id=?",
                             (title, description, new_ver, form_id))
            else:
                new_ver = 1
                conn.execute("INSERT INTO forms (id, title, description, current_version) VALUES (?, ?, ?, ?)",
                             (form_id, title, description, new_ver))

            conn.execute("""
            INSERT INTO form_versions (form_id, version, schema_json, published_by)
            VALUES (?, ?, ?, ?);
            """, (form_id, new_ver, json.dumps(schema_dict, ensure_ascii=False), published_by))
            conn.commit()

    def get_form(self, form_id: str, version: Optional[int] = None) -> Optional[Dict[str, Any]]:
        with self.get_connection() as conn:
            f_row = conn.execute("SELECT * FROM forms WHERE id = ?", (form_id,)).fetchone()
            if not f_row:
                return None
            f = dict(f_row)
            ver = version or f["current_version"]
            v_row = conn.execute("SELECT schema_json FROM form_versions WHERE form_id=? AND version=?",
                                 (form_id, ver)).fetchone()
            f["schema"] = json.loads(v_row["schema_json"]) if v_row else {}
            return f

    def list_forms(self) -> List[Dict[str, Any]]:
        with self.get_connection() as conn:
            rows = conn.execute("SELECT * FROM forms ORDER BY title ASC").fetchall()
            return [dict(r) for r in rows]

    # ------------------ VISITS ------------------
    def create_visit(self, visit_id: str, asha_name: str, form_id: str, language_code: str,
                     beneficiary_id: Optional[str] = None, form_version: int = 1) -> Dict[str, Any]:
        with self.get_connection() as conn:
            conn.execute("""
            INSERT INTO visits (id, beneficiary_id, asha_name, form_id, form_version, language_code, status)
            VALUES (?, ?, ?, ?, ?, ?, 'draft');
            """, (visit_id, beneficiary_id, asha_name, form_id, form_version, language_code))
            conn.commit()
            self.log_event("visit", visit_id, "create", asha_name, {"beneficiary_id": beneficiary_id, "form_id": form_id})
        return self.get_visit(visit_id) or {}

    def update_visit_turn(self, visit_id: str, narrative: str, values: Dict[str, Any], notes: List[str],
                          alerts: List[Dict[str, Any]], dialogue_history: List[Dict[str, Any]],
                          edits_count: int = 0, zero_edit: bool = True) -> None:
        with self.get_connection() as conn:
            conn.execute("""
            UPDATE visits SET
                narrative = ?,
                notes_json = ?,
                alerts_json = ?,
                dialogue_history_json = ?,
                edits_count = ?,
                zero_edit = ?
            WHERE id = ?;
            """, (
                narrative,
                json.dumps(notes, ensure_ascii=False),
                json.dumps(alerts, ensure_ascii=False),
                json.dumps(dialogue_history, ensure_ascii=False),
                edits_count,
                1 if zero_edit else 0,
                visit_id
            ))

            # Update observations
            conn.execute("DELETE FROM observations WHERE visit_id = ?", (visit_id,))
            for k, v in values.items():
                if v is not None:
                    conn.execute("""
                    INSERT INTO observations (visit_id, field_key, value_raw, value_normalized)
                    VALUES (?, ?, ?, ?);
                    """, (visit_id, k, str(v), json.dumps(v, ensure_ascii=False)))
            conn.commit()

    def confirm_visit(self, visit_id: str, registers: List[Dict[str, Any]], actor_name: str = "ASHA") -> Optional[Dict[str, Any]]:
        with self.get_connection() as conn:
            now = datetime.now().isoformat()
            conn.execute("""
            UPDATE visits SET
                status = 'confirmed',
                registers_json = ?,
                confirmed_at = ?
            WHERE id = ?;
            """, (json.dumps(registers, ensure_ascii=False), now, visit_id))

            # Fetch visit alerts and auto-create referral records
            row = conn.execute("SELECT beneficiary_id, alerts_json FROM visits WHERE id = ?", (visit_id,)).fetchone()
            if row:
                ben_id = row["beneficiary_id"]
                alerts = json.loads(row["alerts_json"] or "[]")
                for a in alerts:
                    ref_id = f"REF-{visit_id}-{a['id']}"
                    conn.execute("""
                    INSERT INTO referrals (id, visit_id, beneficiary_id, alert_id, label, urgency_level, status)
                    VALUES (?, ?, ?, ?, ?, ?, 'pending_acknowledgement')
                    ON CONFLICT(id) DO NOTHING;
                    """, (ref_id, visit_id, ben_id, a["id"], a["label"], a.get("level", "refer")))

            conn.commit()
            self.log_event("visit", visit_id, "confirm", actor_name, {"confirmed_at": now})
        return self.get_visit(visit_id)

    def get_visit(self, visit_id: str) -> Optional[Dict[str, Any]]:
        with self.get_connection() as conn:
            row = conn.execute("""
            SELECT v.*, b.spoken_name, b.guardian_name, b.locality, b.village
            FROM visits v
            LEFT JOIN beneficiaries b ON v.beneficiary_id = b.id
            WHERE v.id = ?;
            """, (visit_id,)).fetchone()
            if not row:
                return None
            d = dict(row)
            d["notes"] = json.loads(d.pop("notes_json") or "[]")
            d["alerts"] = json.loads(d.pop("alerts_json") or "[]")
            d["registers"] = json.loads(d.pop("registers_json") or "[]")
            d["dialogue_history"] = json.loads(d.pop("dialogue_history_json") or "[]")

            # Fetch observations
            obs_rows = conn.execute("SELECT field_key, value_normalized FROM observations WHERE visit_id = ?", (visit_id,)).fetchall()
            d["observations"] = {r["field_key"]: _obs_value(r["value_normalized"]) for r in obs_rows}
            return d

    def list_visits(self, status: Optional[str] = None, alerts_only: bool = False, limit: int = 100) -> List[Dict[str, Any]]:
        with self.get_connection() as conn:
            query = """
            SELECT v.*, b.spoken_name, b.guardian_name, b.locality, b.village
            FROM visits v
            LEFT JOIN beneficiaries b ON v.beneficiary_id = b.id
            WHERE 1=1
            """
            params: List[Any] = []
            if status:
                query += " AND v.status = ?"
                params.append(status)
            if alerts_only:
                query += " AND v.alerts_json != '[]' AND v.alerts_json IS NOT NULL"
            query += " ORDER BY v.created_at DESC LIMIT ?"
            params.append(limit)

            rows = conn.execute(query, params).fetchall()
            res = []
            for r in rows:
                d = dict(r)
                d["notes"] = json.loads(d.pop("notes_json") or "[]")
                d["alerts"] = json.loads(d.pop("alerts_json") or "[]")
                d["registers"] = json.loads(d.pop("registers_json") or "[]")
                d["dialogue_history"] = json.loads(d.pop("dialogue_history_json") or "[]")
                res.append(d)

            # Batch fetch observations for these visits
            visit_ids = [d["id"] for d in res]
            if visit_ids:
                placeholders = ",".join("?" for _ in visit_ids)
                obs_rows = conn.execute(f"SELECT visit_id, field_key, value_normalized FROM observations WHERE visit_id IN ({placeholders})", visit_ids).fetchall()
                obs_map = {}
                for o in obs_rows:
                    obs_map.setdefault(o["visit_id"], {})[o["field_key"]] = _obs_value(o["value_normalized"])
                for d in res:
                    d["observations"] = obs_map.get(d["id"], {})
            else:
                for d in res:
                    d["observations"] = {}

            return res

    # ------------------ REFERRALS ------------------
    def create_referral(self, id: str, visit_id: str, alert_id: str, label: str, urgency_level: str, beneficiary_id: Optional[str] = None) -> None:
        with self.get_connection() as conn:
            conn.execute("""
            INSERT INTO referrals (id, visit_id, beneficiary_id, alert_id, label, urgency_level, status)
            VALUES (?, ?, ?, ?, ?, ?, 'pending_acknowledgement')
            ON CONFLICT(id) DO NOTHING;
            """, (id, visit_id, beneficiary_id, alert_id, label, urgency_level))
            conn.commit()

    def update_referral_status(self, referral_id: str, status: str, actor_name: str, notes: Optional[str] = None) -> Optional[Dict[str, Any]]:
        with self.get_connection() as conn:
            now = datetime.now().isoformat()
            conn.execute("""
            UPDATE referrals SET
                status = ?,
                acknowledged_by = ?,
                acknowledged_at = ?,
                anm_notes = COALESCE(?, anm_notes)
            WHERE id = ?;
            """, (status, actor_name, now, notes, referral_id))
            conn.commit()
            self.log_event("referral", referral_id, f"status_{status}", actor_name, {"notes": notes})

            row = conn.execute("SELECT * FROM referrals WHERE id = ?", (referral_id,)).fetchone()
            return dict(row) if row else None

    def list_referrals(self, status: Optional[str] = None) -> List[Dict[str, Any]]:
        with self.get_connection() as conn:
            query = """
            SELECT r.*, b.spoken_name as beneficiary_name, b.guardian_name, b.locality, b.village, v.asha_name
            FROM referrals r
            LEFT JOIN beneficiaries b ON r.beneficiary_id = b.id
            LEFT JOIN visits v ON r.visit_id = v.id
            WHERE 1=1
            """
            params: List[Any] = []
            if status:
                query += " AND r.status = ?"
                params.append(status)
            query += " ORDER BY r.created_at DESC;"
            rows = conn.execute(query, params).fetchall()
            return [dict(r) for r in rows]

    # ------------------ AUDIT EVENTS ------------------
    def log_event(self, entity_type: str, entity_id: str, action: str, actor_name: str, details: Optional[Dict[str, Any]] = None) -> None:
        try:
            with self.get_connection() as conn:
                conn.execute("""
                INSERT INTO audit_events (entity_type, entity_id, action, actor_name, details_json)
                VALUES (?, ?, ?, ?, ?);
                """, (entity_type, entity_id, action, actor_name, json.dumps(details or {}, ensure_ascii=False)))
                conn.commit()
        except Exception:
            pass

    def list_audit_events(self, entity_type: Optional[str] = None, entity_id: Optional[str] = None, limit: int = 50) -> List[Dict[str, Any]]:
        with self.get_connection() as conn:
            query = "SELECT * FROM audit_events WHERE 1=1"
            params: List[Any] = []
            if entity_type:
                query += " AND entity_type = ?"
                params.append(entity_type)
            if entity_id:
                query += " AND entity_id = ?"
                params.append(entity_id)
            query += " ORDER BY id DESC LIMIT ?"
            params.append(limit)
            rows = conn.execute(query, params).fetchall()
            res = []
            for r in rows:
                d = dict(r)
                d["details"] = json.loads(d.pop("details_json") or "{}")
                res.append(d)
            return res

    # ------------------ SEED SYNTHETIC DATA ------------------
    def seed_synthetic_data(self) -> None:
        """Seed initial users, households, beneficiaries, and HBNC form if empty."""
        with self.get_connection() as conn:
            user_count = conn.execute("SELECT COUNT(*) as c FROM users").fetchone()["c"]
            if user_count > 0:
                return

        # Users
        self.save_user("ASHA-001", "kamla", "Kamla Devi", "asha", "Rampur", "+91 98765 43210")
        self.save_user("ASHA-002", "sarita", "Sarita Kumari", "asha", "Rampur", "+91 98765 43211")
        self.save_user("ASHA-003", "selvi", "Selvi Ganesan", "asha", "Madurai", "+91 98765 43212")
        self.save_user("ANM-001", "sunita", "Sunita Sharma", "anm", "Rampur PHC", "+91 98765 11111")

        # Load synthetic beneficiaries from BeneficiaryIntelligenceEngine
        from beneficiary_intelligence import BeneficiaryIntelligenceEngine
        engine = BeneficiaryIntelligenceEngine.load_synthetic_demo_registry()

        for hh in engine.households.values():
            self.save_household(hh.to_dict())

        for ben in engine.beneficiaries.values():
            self.save_beneficiary(ben.to_dict())

        # Load default HBNC form schema from forms/hbnc.json
        hbnc_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "forms", "hbnc.json")
        if os.path.exists(hbnc_path):
            with open(hbnc_path, encoding="utf-8") as f:
                hbnc_json = json.load(f)
            self.save_form("hbnc", "HBNC Newborn Home Visit",
                           "Home Based Newborn Care operational guidelines (2014) checklist for infant and mother.",
                           hbnc_json, published_by="NHM Admin")
