from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path
import shutil
import sqlite3
import sys
import uuid

# Database file path (works both in PyCharm and packaged .exe)
if getattr(sys, "frozen", False):
    BASE_DIR = Path(sys.executable).resolve().parent / "database"
    BASE_DIR.mkdir(parents=True, exist_ok=True)
    BUNDLE_DIR = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
    SCHEMA_PATH = BUNDLE_DIR / "database" / "schema.sql"
else:
    BASE_DIR = Path(__file__).resolve().parent
    SCHEMA_PATH = BASE_DIR / "schema.sql"

DB_PATH = BASE_DIR / "event_ticketing.db"

# Default application settings (identical to original Evently business rules)
DEFAULT_SETTINGS = {
    # Ticketing Rules
    "vip_capacity_pct": 10,
    "early_bird_discount_pct": 20,
    "early_bird_allocation_pct": 20,
    "max_tickets_per_attendee": 4,
    "enforce_sales_cutoff": True,
    "sales_cutoff_hours": 1,
    "enforce_cancellation_window": True,
    "cancellation_hours_before": 24,
    "enforce_checkin_window": True,
    "checkin_open_hours_before": 2,
    "currency_symbol": "$",
    "service_fee_pct": 0.0,
    # Performance & Display
    "venue_3d_mode": "auto",           # "auto" | "native"
    "show_3d_restaurants": True,
    "animations_enabled": True,
    "default_startup_page": "Dashboard",  # "Dashboard" | "Events" | "Tickets" | "Check-in" | "Reports"
    "table_density": "comfortable",    # "comfortable" | "compact"
    # Check-in & Ticket Operations
    "checkin_autofocus": True,
    "scan_sound_enabled": True,
    "auto_open_ticket_after_purchase": False,
    "confirm_before_delete": True,
    # Database & Backup
    "auto_backup_on_exit": False,
    "backup_folder": "",
    "default_export_folder": "",
    # Branding
    "brand_name": "EVENTLY",
    "default_city": "Cairo",
    "default_venue": "",
}

_SETTINGS_BOUNDS = {
    "vip_capacity_pct": (1, 50),
    "early_bird_discount_pct": (0, 80),
    "early_bird_allocation_pct": (0, 100),
    "max_tickets_per_attendee": (1, 20),
    "sales_cutoff_hours": (0, 72),
    "cancellation_hours_before": (0, 168),
    "checkin_open_hours_before": (0, 72),
    "service_fee_pct": (0.0, 30.0),
}

_SETTINGS_CHOICES = {
    "venue_3d_mode": ("auto", "native"),
    "default_startup_page": ("Dashboard", "Events", "Tickets", "Check-in", "Check in", "Reports"),
    "table_density": ("comfortable", "compact"),
}

_SETTINGS_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS app_settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
)
"""

# Idempotent index DDL applied automatically to both new and existing .db files
_INDEX_STATEMENTS = (
    "CREATE INDEX IF NOT EXISTS idx_events_start_at ON Events(start_at)",
    "CREATE INDEX IF NOT EXISTS idx_tickets_event ON Tickets(event_id)",
    "CREATE INDEX IF NOT EXISTS idx_tickets_attendee ON Tickets(attendee_id)",
    "CREATE INDEX IF NOT EXISTS idx_tickets_status ON Tickets(status)",
    "CREATE INDEX IF NOT EXISTS idx_tickets_event_status ON Tickets(event_id, status)",
    "CREATE INDEX IF NOT EXISTS idx_tickets_event_type_status ON Tickets(event_id, ticket_type, status)",
    "CREATE INDEX IF NOT EXISTS idx_tickets_event_attendee_status ON Tickets(event_id, attendee_id, status)",
    "CREATE INDEX IF NOT EXISTS idx_tickets_code_upper ON Tickets(UPPER(ticket_code))",
    "CREATE INDEX IF NOT EXISTS idx_tickets_purchased_at ON Tickets(purchased_at)",
    "CREATE INDEX IF NOT EXISTS idx_tickets_checked_in_at ON Tickets(checked_in_at)",
)

# Tracks DB paths already migrated (WAL + indexes + app_settings) in the current process
_INITIALIZED_DB_PATHS = set()


def _coerce_setting(key, raw_value, fallback=None):
    """Safely coerce a stored string setting into the expected Python type with bounds."""
    default = DEFAULT_SETTINGS.get(key, fallback)
    if raw_value is None:
        return default

    if isinstance(default, bool):
        if isinstance(raw_value, bool):
            return raw_value
        text = str(raw_value).strip().lower()
        if text in ("1", "true", "yes", "on"):
            return True
        if text in ("0", "false", "no", "off"):
            return False
        return default

    if isinstance(default, int):
        try:
            val = int(float(raw_value))
        except (TypeError, ValueError):
            return default
        if key in _SETTINGS_BOUNDS:
            lo, hi = _SETTINGS_BOUNDS[key]
            val = max(int(lo), min(int(hi), val))
        return val

    if isinstance(default, float):
        try:
            val = float(raw_value)
        except (TypeError, ValueError):
            return default
        if key in _SETTINGS_BOUNDS:
            lo, hi = _SETTINGS_BOUNDS[key]
            val = max(float(lo), min(float(hi), val))
        return val

    text = str(raw_value)
    if key in _SETTINGS_CHOICES and text not in _SETTINGS_CHOICES[key]:
        return default
    if key == "default_startup_page" and text == "Check in":
        return "Check-in"
    return text


def _serialize_setting(value):
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def _apply_pragmas(connection, enable_wal=False):
    """Apply fast, safe SQLite pragmas for desktop performance."""
    connection.execute("PRAGMA foreign_keys = ON;")
    if enable_wal:
        connection.execute("PRAGMA journal_mode = WAL;")
    connection.execute("PRAGMA synchronous = NORMAL;")
    connection.execute("PRAGMA temp_store = MEMORY;")
    connection.execute("PRAGMA cache_size = -8000;")
    connection.execute("PRAGMA busy_timeout = 5000;")


def ensure_indexes(connection=None):
    """Create missing performance indexes idempotently on existing databases."""
    if connection is not None:
        for stmt in _INDEX_STATEMENTS:
            connection.execute(stmt)
        return

    with closing(sqlite3.connect(DB_PATH, timeout=10.0)) as conn:
        _apply_pragmas(conn, enable_wal=True)
        for stmt in _INDEX_STATEMENTS:
            conn.execute(stmt)
        conn.commit()


def init_settings_table(connection=None):
    """Create app_settings table idempotently and seed missing default keys."""
    def _setup(conn):
        conn.execute(_SETTINGS_TABLE_SQL)
        for key, value in DEFAULT_SETTINGS.items():
            conn.execute(
                "INSERT OR IGNORE INTO app_settings (key, value) VALUES (?, ?)",
                (key, _serialize_setting(value)),
            )

    if connection is not None:
        _setup(connection)
        return

    with closing(sqlite3.connect(DB_PATH, timeout=10.0)) as conn:
        _apply_pragmas(conn, enable_wal=True)
        _setup(conn)
        conn.commit()


def initialize_database():
    """Creates tables from schema.sql if new/empty and ensures WAL + indexes + settings exist."""
    with closing(sqlite3.connect(DB_PATH, timeout=10.0)) as connection:
        _apply_pragmas(connection, enable_wal=True)
        if SCHEMA_PATH.exists():
            schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
            connection.executescript(schema_sql)
        ensure_indexes(connection)
        init_settings_table(connection)
        connection.commit()
    _INITIALIZED_DB_PATHS.add(str(DB_PATH))


def get_connection():
    """Open a configured SQLite connection; auto-initializes new DBs and upgrades existing ones once."""
    db_key = str(DB_PATH)
    is_new_db = not DB_PATH.exists() or DB_PATH.stat().st_size == 0

    if is_new_db:
        initialize_database()
    elif db_key not in _INITIALIZED_DB_PATHS:
        with closing(sqlite3.connect(DB_PATH, timeout=10.0)) as init_conn:
            _apply_pragmas(init_conn, enable_wal=True)
            ensure_indexes(init_conn)
            init_settings_table(init_conn)
            init_conn.commit()
        _INITIALIZED_DB_PATHS.add(db_key)

    connection = sqlite3.connect(DB_PATH, timeout=10.0)
    _apply_pragmas(connection, enable_wal=False)
    connection.row_factory = sqlite3.Row
    return connection


# --- Typed Settings API ---

def get_setting(key, default=None):
    """Fetch a single setting value with safe type coercion."""
    fallback = DEFAULT_SETTINGS.get(key, default)
    with closing(get_connection()) as connection:
        row = connection.execute(
            "SELECT value FROM app_settings WHERE key = ?",
            (key,),
        ).fetchone()
    if row is None:
        return fallback
    return _coerce_setting(key, row["value"], fallback=fallback)


def get_all_settings():
    """Return all settings merged with DEFAULT_SETTINGS and safely typed."""
    settings = dict(DEFAULT_SETTINGS)
    with closing(get_connection()) as connection:
        rows = connection.execute("SELECT key, value FROM app_settings").fetchall()
    for row in rows:
        key = row["key"]
        settings[key] = _coerce_setting(key, row["value"], fallback=DEFAULT_SETTINGS.get(key))
    return settings


def set_setting(key, value):
    """Persist a single setting key/value into app_settings."""
    coerced = _coerce_setting(key, value, fallback=value)
    with closing(get_connection()) as connection:
        connection.execute(
            """
            INSERT INTO app_settings (key, value, updated_at)
            VALUES (?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(key) DO UPDATE SET
                value = excluded.value,
                updated_at = CURRENT_TIMESTAMP
            """,
            (key, _serialize_setting(coerced)),
        )
        connection.commit()
    return coerced


def update_settings(mapping):
    """Atomically save multiple settings in a single transaction."""
    if not mapping:
        return get_all_settings()
    with closing(get_connection()) as connection:
        try:
            connection.execute("BEGIN IMMEDIATE")
            for key, value in mapping.items():
                coerced = _coerce_setting(key, value, fallback=value)
                connection.execute(
                    """
                    INSERT INTO app_settings (key, value, updated_at)
                    VALUES (?, ?, CURRENT_TIMESTAMP)
                    ON CONFLICT(key) DO UPDATE SET
                        value = excluded.value,
                        updated_at = CURRENT_TIMESTAMP
                    """,
                    (key, _serialize_setting(coerced)),
                )
            connection.commit()
        except Exception:
            connection.rollback()
            raise
    return get_all_settings()


def reset_settings_to_defaults():
    """Reset all known settings back to DEFAULT_SETTINGS."""
    return update_settings(DEFAULT_SETTINGS)


def _get_settings_on_conn(connection):
    """Internal helper to read typed settings inside an existing transaction."""
    settings = dict(DEFAULT_SETTINGS)
    rows = connection.execute("SELECT key, value FROM app_settings").fetchall()
    for row in rows:
        key = row["key"]
        settings[key] = _coerce_setting(key, row["value"], fallback=DEFAULT_SETTINGS.get(key))
    return settings


# --- WAL-Safe Backup, Restore & Diagnostics ---

def backup_database(dest_path):
    """Create a safe, consistent SQLite backup using Connection.backup() (WAL-safe)."""
    dest = Path(dest_path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with closing(get_connection()) as src_conn:
        with closing(sqlite3.connect(dest, timeout=10.0)) as dst_conn:
            src_conn.backup(dst_conn)
    return str(dest)


def restore_database(src_path):
    """
    Validate source SQLite integrity before restoring over the active DB.
    Creates a .pre_restore.bak safety copy first.
    """
    src = Path(src_path)
    if not src.exists() or not src.is_file():
        raise ValueError("Selected backup file does not exist.")

    # Validate SQLite file & integrity before touching active DB
    try:
        with closing(sqlite3.connect(src, timeout=10.0)) as test_conn:
            result = test_conn.execute("PRAGMA integrity_check").fetchone()
            if not result or str(result[0]).lower() != "ok":
                raise ValueError(f"Backup failed integrity check: {result[0] if result else 'unknown'}")
    except sqlite3.DatabaseError as exc:
        raise ValueError(f"Selected file is not a valid SQLite database: {exc}")

    # Safety backup of current DB (if present)
    if DB_PATH.exists() and DB_PATH.stat().st_size > 0:
        safety_path = DB_PATH.with_suffix(".pre_restore.bak")
        backup_database(safety_path)

    # Restore cleanly via SQLite backup API (handles WAL cleanly)
    with closing(sqlite3.connect(src, timeout=10.0)) as src_conn:
        with closing(sqlite3.connect(DB_PATH, timeout=10.0)) as dst_conn:
            src_conn.backup(dst_conn)

    # Ensure new indexes + app_settings table exist on restored DB
    _INITIALIZED_DB_PATHS.discard(str(DB_PATH))
    with closing(get_connection()) as conn:
        _apply_pragmas(conn, enable_wal=True)
        ensure_indexes(conn)
        init_settings_table(conn)
        conn.commit()
    return True


def get_db_diagnostics():
    """Return database path, file size, integrity status, and row counts."""
    size_bytes = DB_PATH.stat().st_size if DB_PATH.exists() else 0
    with closing(get_connection()) as conn:
        integrity_row = conn.execute("PRAGMA integrity_check").fetchone()
        integrity = str(integrity_row[0]) if integrity_row else "unknown"
        events_count = conn.execute("SELECT COUNT(*) FROM Events").fetchone()[0]
        attendees_count = conn.execute("SELECT COUNT(*) FROM Attendees").fetchone()[0]
        tickets_count = conn.execute("SELECT COUNT(*) FROM Tickets").fetchone()[0]
        checkins_count = conn.execute(
            "SELECT COUNT(*) FROM Tickets WHERE status = 'USED'"
        ).fetchone()[0]
    return {
        "path": str(DB_PATH),
        "size_bytes": size_bytes,
        "integrity": integrity,
        "events": events_count,
        "attendees": attendees_count,
        "tickets": tickets_count,
        "checkins": checkins_count,
    }


def _validate_event_fields(
    title,
    venue,
    start_at,
    capacity,
    vip_capacity,
    general_price_cents,
    vip_price_cents,
    vip_capacity_pct=None,
):
    title = (title or "").strip()
    venue = (venue or "").strip()
    start_at = (start_at or "").strip()

    if not title or not venue:
        raise ValueError("Event title and venue are required.")

    try:
        datetime.strptime(start_at, "%Y-%m-%d %H:%M:%S")
    except ValueError:
        raise ValueError("Invalid event date format. Use YYYY-MM-DD HH:MM:SS.")

    if not isinstance(capacity, int) or isinstance(capacity, bool) or capacity <= 0:
        raise ValueError("Total capacity must be a positive integer.")

    if vip_capacity_pct is None:
        vip_capacity_pct = get_setting("vip_capacity_pct", 10)

    if (
        not isinstance(vip_capacity, int)
        or isinstance(vip_capacity, bool)
        or vip_capacity < 0
        or vip_capacity * 100 > capacity * vip_capacity_pct
    ):
        raise ValueError(
            f"VIP capacity must be between 0 and {vip_capacity_pct}% of total capacity."
        )

    if (
        not isinstance(general_price_cents, int)
        or isinstance(general_price_cents, bool)
        or not isinstance(vip_price_cents, int)
        or isinstance(vip_price_cents, bool)
        or general_price_cents < 0
        or vip_price_cents < 0
    ):
        raise ValueError("Ticket prices must be non-negative integers.")

    return title, venue, start_at


# 1. Add a new event
def add_event(
    title,
    venue,
    start_at,
    capacity,
    vip_capacity,
    general_price_cents,
    vip_price_cents
):
    title, venue, start_at = _validate_event_fields(
        title, venue, start_at, capacity, vip_capacity, general_price_cents, vip_price_cents
    )

    if datetime.strptime(start_at, "%Y-%m-%d %H:%M:%S") <= datetime.now():
        raise ValueError("Event start time must be in the future.")

    with closing(get_connection()) as connection:
        cursor = connection.execute("""
            INSERT INTO Events (
                title,
                venue,
                start_at,
                capacity,
                vip_capacity,
                general_price_cents,
                vip_price_cents
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            title,
            venue,
            start_at,
            capacity,
            vip_capacity,
            general_price_cents,
            vip_price_cents
        ))
        connection.commit()
        return cursor.lastrowid


# 2. Get all events
def get_events():
    with closing(get_connection()) as connection:
        events = connection.execute("""
            SELECT *
            FROM Events
            ORDER BY event_id
        """).fetchall()
        return [dict(event) for event in events]


# 3. Add a new attendee (reuses and updates existing attendee if email matches)
def add_attendee(full_name, email):
    full_name = (full_name or "").strip()
    email = (email or "").strip()

    if not full_name or not email:
        raise ValueError("Name and email are required.")
    if "@" not in email or "." not in email.split("@")[-1]:
        raise ValueError("Please enter a valid email address.")

    with closing(get_connection()) as connection:
        try:
            connection.execute("BEGIN IMMEDIATE")

            connection.execute("""
                INSERT INTO Attendees (full_name, email)
                VALUES (?, ?)
                ON CONFLICT(email) DO UPDATE SET full_name = excluded.full_name
            """, (full_name, email))

            attendee = connection.execute("""
                SELECT attendee_id
                FROM Attendees
                WHERE email = ?
            """, (email,)).fetchone()

            if attendee is None:
                raise ValueError("Could not find or create attendee.")

            connection.commit()
            return attendee["attendee_id"]
        except Exception:
            connection.rollback()
            raise


# 4. Add a new ticket (reads live ticketing rules from app_settings)
def add_ticket(event_id, attendee_id, ticket_type):
    ticket_type = (ticket_type or "").strip().upper()

    if ticket_type not in ("GENERAL", "VIP"):
        raise ValueError("Invalid ticket type.")

    with closing(get_connection()) as connection:
        try:
            connection.execute("BEGIN IMMEDIATE")
            cursor = connection.cursor()
            cfg = _get_settings_on_conn(connection)

            # 1. Check if event exists
            event = cursor.execute("""
                SELECT *
                FROM Events
                WHERE event_id = ?
            """, (event_id,)).fetchone()

            if event is None:
                raise ValueError("Event does not exist.")

            try:
                event_start = datetime.strptime(event["start_at"], "%Y-%m-%d %H:%M:%S")
            except ValueError:
                raise ValueError("Invalid event date format. Use YYYY-MM-DD HH:MM:SS.")

            if cfg["enforce_sales_cutoff"]:
                cutoff_hours = cfg["sales_cutoff_hours"]
                if datetime.now() >= event_start - timedelta(hours=cutoff_hours):
                    raise ValueError(
                        f"Ticket sales are closed. Sales stop {cutoff_hours} hour(s) before the event."
                    )

            # 2. Check if attendee exists
            attendee = cursor.execute("""
                SELECT attendee_id
                FROM Attendees
                WHERE attendee_id = ?
            """, (attendee_id,)).fetchone()

            if attendee is None:
                raise ValueError("Attendee does not exist.")

            # 3. Single aggregate scan replaces 4 separate COUNT(*) queries
            counts = cursor.execute("""
                SELECT
                    COALESCE(SUM(CASE WHEN attendee_id = ? THEN 1 ELSE 0 END), 0) AS attendee_count,
                    COALESCE(SUM(CASE WHEN ticket_type = ? THEN 1 ELSE 0 END), 0) AS type_count,
                    COUNT(*) AS total_sold
                FROM Tickets
                WHERE event_id = ?
                  AND status != 'CANCELLED'
            """, (attendee_id, ticket_type, event_id)).fetchone()

            attendee_ticket_count = counts["attendee_count"]
            sold_tickets = counts["type_count"]
            total_sold = counts["total_sold"]

            max_per_attendee = cfg["max_tickets_per_attendee"]
            if attendee_ticket_count >= max_per_attendee:
                raise ValueError(
                    f"Each attendee can purchase a maximum of {max_per_attendee} tickets per event."
                )

            if ticket_type == "VIP":
                base_price = event["vip_price_cents"]
                ticket_capacity = event["vip_capacity"]
            else:
                base_price = event["general_price_cents"]
                ticket_capacity = event["capacity"] - event["vip_capacity"]

            if sold_tickets >= ticket_capacity:
                raise ValueError("No tickets available for this type.")

            if total_sold >= event["capacity"]:
                raise ValueError("Event is sold out.")

            # 4. Early Bird eligibility (dynamic allocation & discount from app_settings)
            eb_alloc_pct = cfg["early_bird_allocation_pct"]
            eb_disc_pct = cfg["early_bird_discount_pct"]
            early_bird_limit = (event["capacity"] * eb_alloc_pct) // 100
            is_early_bird = eb_disc_pct > 0 and total_sold < early_bird_limit
            discount_percent = eb_disc_pct if is_early_bird else 0

            # 5. Calculate final price (optional service fee % applied when > 0)
            discounted_price = base_price - (base_price * discount_percent // 100)
            fee_pct = cfg["service_fee_pct"]
            if fee_pct > 0.0:
                final_price = round(discounted_price * (1.0 + fee_pct / 100.0))
            else:
                final_price = discounted_price

            # 6. Generate guaranteed unique ticket code
            while True:
                ticket_code = uuid.uuid4().hex[:12].upper()
                if cursor.execute(
                    "SELECT 1 FROM Tickets WHERE ticket_code = ?",
                    (ticket_code,)
                ).fetchone() is None:
                    break

            # 7. Insert ticket
            cursor.execute("""
                INSERT INTO Tickets (
                    event_id,
                    attendee_id,
                    ticket_code,
                    ticket_type,
                    base_price_cents,
                    discount_percent,
                    is_early_bird,
                    final_price_cents
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                event_id,
                attendee_id,
                ticket_code,
                ticket_type,
                base_price,
                discount_percent,
                int(is_early_bird),
                final_price
            ))

            ticket_id = cursor.lastrowid
            connection.commit()
            return ticket_id

        except Exception:
            connection.rollback()
            raise


# 5. Get tickets for an event (includes attendee full_name and email)
def get_tickets(event_id):
    with closing(get_connection()) as connection:
        tickets = connection.execute("""
            SELECT
                Tickets.*,
                Attendees.full_name,
                Attendees.email
            FROM Tickets
            JOIN Attendees
                ON Tickets.attendee_id = Attendees.attendee_id
            WHERE Tickets.event_id = ?
            ORDER BY Tickets.ticket_id
        """, (event_id,)).fetchall()
        return [dict(ticket) for ticket in tickets]


# 6. Cancel a ticket (respects enforce_cancellation_window & cancellation_hours_before)
def cancel_ticket(ticket_id):
    with closing(get_connection()) as connection:
        try:
            connection.execute("BEGIN IMMEDIATE")
            cursor = connection.cursor()
            cfg = _get_settings_on_conn(connection)

            ticket = cursor.execute("""
                SELECT Tickets.status, Events.start_at
                FROM Tickets
                JOIN Events ON Tickets.event_id = Events.event_id
                WHERE Tickets.ticket_id = ?
            """, (ticket_id,)).fetchone()

            if ticket is None:
                raise ValueError("Ticket does not exist.")

            if ticket["status"] != "VALID":
                raise ValueError("Ticket cannot be cancelled.")

            try:
                event_start = datetime.strptime(ticket["start_at"], "%Y-%m-%d %H:%M:%S")
            except ValueError:
                raise ValueError("Invalid event date format. Use YYYY-MM-DD HH:MM:SS.")

            if cfg["enforce_cancellation_window"]:
                cancel_hours = cfg["cancellation_hours_before"]
                if datetime.now() >= event_start - timedelta(hours=cancel_hours):
                    raise ValueError(
                        "Cancellation is closed. Tickets can only be cancelled "
                        f"at least {cancel_hours} hour(s) before the event."
                    )

            cursor.execute("""
                UPDATE Tickets
                SET status = 'CANCELLED',
                    cancelled_at = CURRENT_TIMESTAMP
                WHERE ticket_id = ?
            """, (ticket_id,))

            connection.commit()
            return True

        except Exception:
            connection.rollback()
            raise


# 7. Check in a ticket (respects enforce_checkin_window & checkin_open_hours_before)
def check_in_ticket(ticket_code):
    ticket_code = (ticket_code or "").strip().upper()
    if not ticket_code:
        raise ValueError("Ticket code is required.")

    with closing(get_connection()) as connection:
        try:
            connection.execute("BEGIN IMMEDIATE")
            cursor = connection.cursor()
            cfg = _get_settings_on_conn(connection)

            ticket = cursor.execute("""
                SELECT Tickets.ticket_id, Tickets.status, Events.start_at
                FROM Tickets
                JOIN Events ON Tickets.event_id = Events.event_id
                WHERE UPPER(Tickets.ticket_code) = ?
            """, (ticket_code,)).fetchone()

            if ticket is None:
                raise ValueError("Ticket does not exist.")

            if ticket["status"] != "VALID":
                raise ValueError(f"Ticket cannot be used. Current status: {ticket['status']}")

            try:
                event_start = datetime.strptime(ticket["start_at"], "%Y-%m-%d %H:%M:%S")
            except ValueError:
                raise ValueError("Invalid event date format. Use YYYY-MM-DD HH:MM:SS.")

            if cfg["enforce_checkin_window"]:
                open_hours = cfg["checkin_open_hours_before"]
                check_in_opens = event_start - timedelta(hours=open_hours)
                if datetime.now() < check_in_opens:
                    raise ValueError(
                        f"Check-in is not open yet. It opens {open_hours} hour(s) before the event."
                    )

            check_in_closes = event_start + timedelta(hours=6)
            if datetime.now() > check_in_closes:
                raise ValueError("Check-in is closed. This event has already ended.")

            cursor.execute("""
                UPDATE Tickets
                SET status = 'USED',
                    checked_in_at = CURRENT_TIMESTAMP
                WHERE ticket_id = ?
            """, (ticket["ticket_id"],))

            connection.commit()
            return True

        except Exception:
            connection.rollback()
            raise


# 7b. Lookup ticket details by ticket_code (for Check-in Gate preview; uses idx_tickets_code_upper)
def get_ticket_by_code(ticket_code):
    ticket_code = (ticket_code or "").strip().upper()
    if not ticket_code:
        raise ValueError("Ticket code is required.")

    with closing(get_connection()) as connection:
        ticket = connection.execute("""
            SELECT
                Tickets.*,
                Attendees.full_name,
                Attendees.email,
                Events.title AS event_title,
                Events.venue,
                Events.start_at
            FROM Tickets
            JOIN Attendees ON Tickets.attendee_id = Attendees.attendee_id
            JOIN Events ON Tickets.event_id = Events.event_id
            WHERE UPPER(Tickets.ticket_code) = ?
        """, (ticket_code,)).fetchone()
        if ticket is None:
            raise ValueError("Ticket not found.")
        return dict(ticket)


# 8. Report for every event (single GROUP BY scan computes both overall & per-type stats)
def get_event_report(event_id):
    with closing(get_connection()) as connection:
        event = connection.execute("""
            SELECT *
            FROM Events
            WHERE event_id = ?
        """, (event_id,)).fetchone()

        if event is None:
            raise ValueError("Event does not exist.")

        type_stats = connection.execute("""
            SELECT
                ticket_type,
                COUNT(*) AS total_issued,
                COALESCE(SUM(CASE WHEN status = 'VALID' THEN 1 ELSE 0 END), 0) AS valid_tickets,
                COALESCE(SUM(CASE WHEN status = 'USED' THEN 1 ELSE 0 END), 0) AS used_tickets,
                COALESCE(SUM(CASE WHEN status = 'CANCELLED' THEN 1 ELSE 0 END), 0) AS cancelled_tickets,
                COALESCE(SUM(CASE WHEN status != 'CANCELLED' THEN 1 ELSE 0 END), 0) AS active_tickets,
                COALESCE(SUM(CASE WHEN status != 'CANCELLED' THEN final_price_cents ELSE 0 END), 0) AS revenue_cents,
                COALESCE(SUM(CASE WHEN is_early_bird = 1 AND status != 'CANCELLED' THEN 1 ELSE 0 END), 0) AS early_bird_tickets
            FROM Tickets
            WHERE event_id = ?
            GROUP BY ticket_type
        """, (event_id,)).fetchall()

        total_issued = 0
        valid_tickets = 0
        used_tickets = 0
        cancelled_tickets = 0
        active_tickets = 0
        revenue_cents = 0
        early_bird_tickets = 0
        ticket_types = {}

        for row in type_stats:
            item = dict(row)
            eb_count = item.pop("early_bird_tickets")
            item["revenue_usd"] = item["revenue_cents"] / 100
            ticket_types[item["ticket_type"]] = item

            total_issued += item["total_issued"]
            valid_tickets += item["valid_tickets"]
            used_tickets += item["used_tickets"]
            cancelled_tickets += item["cancelled_tickets"]
            active_tickets += item["active_tickets"]
            revenue_cents += item["revenue_cents"]
            early_bird_tickets += eb_count

        report = dict(event)
        report.update({
            "total_issued": total_issued,
            "valid_tickets": valid_tickets,
            "used_tickets": used_tickets,
            "cancelled_tickets": cancelled_tickets,
            "active_tickets": active_tickets,
            "revenue_cents": revenue_cents,
            "early_bird_tickets": early_bird_tickets,
            "remaining_tickets": event["capacity"] - active_tickets,
            "revenue_usd": revenue_cents / 100,
            "ticket_types": ticket_types,
        })

        report["ticket_types"]["GENERAL_REMAINING"] = (
            event["capacity"] - event["vip_capacity"]
            - ticket_types.get("GENERAL", {"active_tickets": 0})["active_tickets"]
        )
        report["ticket_types"]["VIP_REMAINING"] = (
            event["vip_capacity"]
            - ticket_types.get("VIP", {"active_tickets": 0})["active_tickets"]
        )

        return report


# 9. Get Ticket Details
def get_ticket_details(ticket_id):
    with closing(get_connection()) as connection:
        ticket = connection.execute("""
            SELECT
                Tickets.*,
                Attendees.full_name,
                Attendees.email,
                Events.title AS event_title,
                Events.venue,
                Events.start_at
            FROM Tickets
            JOIN Attendees ON Tickets.attendee_id = Attendees.attendee_id
            JOIN Events ON Tickets.event_id = Events.event_id
            WHERE Tickets.ticket_id = ?
        """, (ticket_id,)).fetchone()

        if ticket is None:
            raise ValueError("Ticket does not exist.")

        return dict(ticket)


# 10. Update an existing event
def update_event(
    event_id,
    title,
    venue,
    start_at,
    capacity,
    vip_capacity,
    general_price_cents,
    vip_price_cents
):
    title, venue, start_at = _validate_event_fields(
        title, venue, start_at, capacity, vip_capacity, general_price_cents, vip_price_cents
    )

    with closing(get_connection()) as connection:
        try:
            connection.execute("BEGIN IMMEDIATE")
            cursor = connection.cursor()

            counts = cursor.execute("""
                SELECT
                    COUNT(*) AS active_total,
                    COALESCE(SUM(CASE WHEN ticket_type = 'VIP' THEN 1 ELSE 0 END), 0) AS active_vip,
                    COALESCE(SUM(CASE WHEN ticket_type = 'GENERAL' THEN 1 ELSE 0 END), 0) AS active_general
                FROM Tickets
                WHERE event_id = ? AND status != 'CANCELLED'
            """, (event_id,)).fetchone()

            active_total = counts["active_total"]
            active_vip = counts["active_vip"]
            active_general = counts["active_general"]

            if capacity < active_total:
                raise ValueError(
                    f"Cannot reduce total capacity below active sold tickets ({active_total})."
                )

            if vip_capacity < active_vip:
                raise ValueError(
                    f"Cannot reduce VIP capacity below active VIP tickets ({active_vip})."
                )

            if (capacity - vip_capacity) < active_general:
                raise ValueError(
                    f"Cannot reduce General capacity below active General tickets ({active_general})."
                )

            cursor.execute("""
                UPDATE Events
                SET title = ?,
                    venue = ?,
                    start_at = ?,
                    capacity = ?,
                    vip_capacity = ?,
                    general_price_cents = ?,
                    vip_price_cents = ?
                WHERE event_id = ?
            """, (
                title,
                venue,
                start_at,
                capacity,
                vip_capacity,
                general_price_cents,
                vip_price_cents,
                event_id
            ))

            if cursor.rowcount == 0:
                raise ValueError("Event does not exist.")

            connection.commit()
            return True

        except Exception:
            connection.rollback()
            raise


# 11. Delete an event and its associated tickets
def delete_event(event_id):
    with closing(get_connection()) as connection:
        try:
            connection.execute("BEGIN IMMEDIATE")
            cursor = connection.cursor()

            cursor.execute("DELETE FROM Tickets WHERE event_id = ?", (event_id,))
            cursor.execute("DELETE FROM Events WHERE event_id = ?", (event_id,))

            if cursor.rowcount == 0:
                raise ValueError("Event does not exist.")

            connection.commit()
            return True

        except Exception:
            connection.rollback()
            raise