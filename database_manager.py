import sqlite3
import sys
import uuid
from datetime import datetime, timedelta
from pathlib import Path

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


def initialize_database():
    """Creates tables from schema.sql if the database is new or empty."""
    connection = sqlite3.connect(DB_PATH)
    try:
        connection.execute("PRAGMA foreign_keys = ON")
        if SCHEMA_PATH.exists():
            schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
            connection.executescript(schema_sql)
            connection.commit()
    finally:
        connection.close()


def get_connection():
    is_new_db = not DB_PATH.exists() or DB_PATH.stat().st_size == 0

    connection = sqlite3.connect(DB_PATH)
    connection.execute("PRAGMA foreign_keys = ON")
    connection.row_factory = sqlite3.Row

    if is_new_db:
        connection.close()
        initialize_database()
        connection = sqlite3.connect(DB_PATH)
        connection.execute("PRAGMA foreign_keys = ON")
        connection.row_factory = sqlite3.Row

    return connection


def _validate_event_fields(
    title,
    venue,
    start_at,
    capacity,
    vip_capacity,
    general_price_cents,
    vip_price_cents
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

    if (
        not isinstance(vip_capacity, int)
        or isinstance(vip_capacity, bool)
        or vip_capacity < 0
        or vip_capacity * 10 > capacity
    ):
        raise ValueError("VIP capacity must be between 0 and 10% of total capacity.")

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

    connection = get_connection()

    try:
        cursor = connection.cursor()
        cursor.execute("""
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
    finally:
        connection.close()


# 2. Get all events
def get_events():
    connection = get_connection()

    try:
        cursor = connection.cursor()
        cursor.execute("""
            SELECT *
            FROM Events
            ORDER BY event_id
        """)
        events = cursor.fetchall()
        return [dict(event) for event in events]
    finally:
        connection.close()


# 3. Add a new attendee (reuses and updates existing attendee if email matches)
def add_attendee(full_name, email):
    full_name = (full_name or "").strip()
    email = (email or "").strip()

    if not full_name or not email:
        raise ValueError("Name and email are required.")
    if "@" not in email or "." not in email.split("@")[-1]:
        raise ValueError("Please enter a valid email address.")

    connection = get_connection()

    try:
        connection.execute("BEGIN IMMEDIATE")
        cursor = connection.cursor()

        cursor.execute("""
            INSERT INTO Attendees (full_name, email)
            VALUES (?, ?)
            ON CONFLICT(email) DO UPDATE SET full_name = excluded.full_name
        """, (full_name, email))

        cursor.execute("""
            SELECT attendee_id
            FROM Attendees
            WHERE email = ?
        """, (email,))

        attendee = cursor.fetchone()
        if attendee is None:
            raise ValueError("Could not find or create attendee.")

        connection.commit()
        return attendee["attendee_id"]
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


# 4. Add a new ticket
def add_ticket(event_id, attendee_id, ticket_type):
    ticket_type = (ticket_type or "").strip().upper()

    if ticket_type not in ("GENERAL", "VIP"):
        raise ValueError("Invalid ticket type.")

    connection = get_connection()

    try:
        connection.execute("BEGIN IMMEDIATE")
        cursor = connection.cursor()

        # 1. Check if event exists
        cursor.execute("""
            SELECT *
            FROM Events
            WHERE event_id = ?
        """, (event_id,))
        event = cursor.fetchone()

        if event is None:
            raise ValueError("Event does not exist.")

        # Prevent ticket sales during the last hour before the event
        try:
            event_start = datetime.strptime(event["start_at"], "%Y-%m-%d %H:%M:%S")
        except ValueError:
            raise ValueError("Invalid event date format. Use YYYY-MM-DD HH:MM:SS.")

        if datetime.now() >= event_start - timedelta(hours=1):
            raise ValueError("Ticket sales are closed. Sales stop one hour before the event.")

        # 2. Check if attendee exists
        cursor.execute("""
            SELECT attendee_id
            FROM Attendees
            WHERE attendee_id = ?
        """, (attendee_id,))
        attendee = cursor.fetchone()

        if attendee is None:
            raise ValueError("Attendee does not exist.")

        # Check maximum 4 active tickets per attendee per event
        cursor.execute("""
            SELECT COUNT(*)
            FROM Tickets
            WHERE event_id = ?
              AND attendee_id = ?
              AND status != 'CANCELLED'
        """, (event_id, attendee_id))
        attendee_ticket_count = cursor.fetchone()[0]

        if attendee_ticket_count >= 4:
            raise ValueError("Each attendee can purchase a maximum of 4 tickets per event.")

        # 3. Determine ticket price and capacity
        if ticket_type == "VIP":
            base_price = event["vip_price_cents"]
            ticket_capacity = event["vip_capacity"]
        else:
            base_price = event["general_price_cents"]
            ticket_capacity = event["capacity"] - event["vip_capacity"]

        # 4. Count active tickets of this type
        cursor.execute("""
            SELECT COUNT(*)
            FROM Tickets
            WHERE event_id = ?
              AND ticket_type = ?
              AND status != 'CANCELLED'
        """, (event_id, ticket_type))
        sold_tickets = cursor.fetchone()[0]

        if sold_tickets >= ticket_capacity:
            raise ValueError("No tickets available for this type.")

        # 5. Check total event capacity
        cursor.execute("""
            SELECT COUNT(*)
            FROM Tickets
            WHERE event_id = ?
              AND status != 'CANCELLED'
        """, (event_id,))
        total_sold = cursor.fetchone()[0]

        if total_sold >= event["capacity"]:
            raise ValueError("Event is sold out.")

        # 6. Calculate Early Bird eligibility (Active tickets only)
        early_bird_limit = event["capacity"] // 5

        cursor.execute("""
            SELECT COUNT(*)
            FROM Tickets
            WHERE event_id = ?
              AND status != 'CANCELLED'
        """, (event_id,))
        active_issued = cursor.fetchone()[0]

        is_early_bird = active_issued < early_bird_limit
        discount_percent = 20 if is_early_bird else 0

        # 7. Calculate final price
        final_price = base_price - (base_price * discount_percent // 100)

        # 8. Generate guaranteed unique ticket code
        while True:
            ticket_code = uuid.uuid4().hex[:12].upper()
            cursor.execute("SELECT 1 FROM Tickets WHERE ticket_code = ?", (ticket_code,))
            if cursor.fetchone() is None:
                break

        # 9. Insert ticket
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
    finally:
        connection.close()


# 5. Get tickets for an event (includes attendee full_name and email)
def get_tickets(event_id):
    connection = get_connection()

    try:
        cursor = connection.cursor()
        cursor.execute("""
            SELECT
                Tickets.*,
                Attendees.full_name,
                Attendees.email
            FROM Tickets
            JOIN Attendees
                ON Tickets.attendee_id = Attendees.attendee_id
            WHERE Tickets.event_id = ?
            ORDER BY Tickets.ticket_id
        """, (event_id,))
        tickets = cursor.fetchall()
        return [dict(ticket) for ticket in tickets]
    finally:
        connection.close()


# 6. Cancel a ticket
def cancel_ticket(ticket_id):
    connection = get_connection()

    try:
        connection.execute("BEGIN IMMEDIATE")
        cursor = connection.cursor()

        cursor.execute("""
            SELECT Tickets.status, Events.start_at
            FROM Tickets
            JOIN Events ON Tickets.event_id = Events.event_id
            WHERE Tickets.ticket_id = ?
        """, (ticket_id,))
        ticket = cursor.fetchone()

        if ticket is None:
            raise ValueError("Ticket does not exist.")

        if ticket["status"] != "VALID":
            raise ValueError("Ticket cannot be cancelled.")

        try:
            event_start = datetime.strptime(ticket["start_at"], "%Y-%m-%d %H:%M:%S")
        except ValueError:
            raise ValueError("Invalid event date format. Use YYYY-MM-DD HH:MM:SS.")

        if datetime.now() >= event_start - timedelta(hours=24):
            raise ValueError(
                "Cancellation is closed. Tickets can only be cancelled "
                "at least 24 hours before the event."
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
    finally:
        connection.close()


# 7. Check in a ticket (case-insensitive & trimmed)
def check_in_ticket(ticket_code):
    ticket_code = (ticket_code or "").strip().upper()
    if not ticket_code:
        raise ValueError("Ticket code is required.")

    connection = get_connection()

    try:
        connection.execute("BEGIN IMMEDIATE")
        cursor = connection.cursor()

        cursor.execute("""
            SELECT Tickets.*, Events.start_at
            FROM Tickets
            JOIN Events ON Tickets.event_id = Events.event_id
            WHERE UPPER(Tickets.ticket_code) = ?
        """, (ticket_code,))
        ticket = cursor.fetchone()

        if ticket is None:
            raise ValueError("Ticket does not exist.")

        if ticket["status"] != "VALID":
            raise ValueError(f"Ticket cannot be used. Current status: {ticket['status']}")

        try:
            event_start = datetime.strptime(ticket["start_at"], "%Y-%m-%d %H:%M:%S")
        except ValueError:
            raise ValueError("Invalid event date format. Use YYYY-MM-DD HH:MM:SS.")

        check_in_opens = event_start - timedelta(hours=2)
        check_in_closes = event_start + timedelta(hours=6)

        if datetime.now() < check_in_opens:
            raise ValueError("Check-in is not open yet. It opens two hours before the event.")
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
    finally:
        connection.close()


# 7b. Lookup ticket details by ticket_code (for Check-in Gate preview)
def get_ticket_by_code(ticket_code):
    ticket_code = (ticket_code or "").strip().upper()
    if not ticket_code:
        raise ValueError("Ticket code is required.")

    connection = get_connection()

    try:
        cursor = connection.cursor()
        cursor.execute("""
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
        """, (ticket_code,))
        ticket = cursor.fetchone()
        if ticket is None:
            raise ValueError("Ticket not found.")
        return dict(ticket)
    finally:
        connection.close()


# 8. Report for every event
def get_event_report(event_id):
    connection = get_connection()

    try:
        event = connection.execute("""
            SELECT *
            FROM Events
            WHERE event_id = ?
        """, (event_id,)).fetchone()

        if event is None:
            raise ValueError("Event does not exist.")

        stats = connection.execute("""
            SELECT
                COUNT(*) AS total_issued,
                COALESCE(SUM(CASE WHEN status = 'VALID' THEN 1 ELSE 0 END), 0) AS valid_tickets,
                COALESCE(SUM(CASE WHEN status = 'USED' THEN 1 ELSE 0 END), 0) AS used_tickets,
                COALESCE(SUM(CASE WHEN status = 'CANCELLED' THEN 1 ELSE 0 END), 0) AS cancelled_tickets,
                COALESCE(SUM(CASE WHEN status != 'CANCELLED' THEN 1 ELSE 0 END), 0) AS active_tickets,
                COALESCE(SUM(CASE WHEN status != 'CANCELLED' THEN final_price_cents ELSE 0 END), 0) AS revenue_cents,
                COALESCE(SUM(CASE WHEN is_early_bird = 1 AND status != 'CANCELLED' THEN 1 ELSE 0 END), 0) AS early_bird_tickets
            FROM Tickets
            WHERE event_id = ?
        """, (event_id,)).fetchone()

        report = dict(event)
        report.update(dict(stats))
        report["remaining_tickets"] = event["capacity"] - report["active_tickets"]
        report["revenue_usd"] = report["revenue_cents"] / 100

        type_stats = connection.execute("""
            SELECT
                ticket_type,
                COUNT(*) AS total_issued,
                COALESCE(SUM(CASE WHEN status = 'VALID' THEN 1 ELSE 0 END), 0) AS valid_tickets,
                COALESCE(SUM(CASE WHEN status = 'USED' THEN 1 ELSE 0 END), 0) AS used_tickets,
                COALESCE(SUM(CASE WHEN status = 'CANCELLED' THEN 1 ELSE 0 END), 0) AS cancelled_tickets,
                COALESCE(SUM(CASE WHEN status != 'CANCELLED' THEN 1 ELSE 0 END), 0) AS active_tickets,
                COALESCE(SUM(CASE WHEN status != 'CANCELLED' THEN final_price_cents ELSE 0 END), 0) AS revenue_cents
            FROM Tickets
            WHERE event_id = ?
            GROUP BY ticket_type
        """, (event_id,)).fetchall()

        report["ticket_types"] = {}
        for item in type_stats:
            item = dict(item)
            item["revenue_usd"] = item["revenue_cents"] / 100
            report["ticket_types"][item["ticket_type"]] = item

        report["ticket_types"]["GENERAL_REMAINING"] = (
            event["capacity"] - event["vip_capacity"]
            - report["ticket_types"].get("GENERAL", {"active_tickets": 0})["active_tickets"]
        )

        report["ticket_types"]["VIP_REMAINING"] = (
            event["vip_capacity"]
            - report["ticket_types"].get("VIP", {"active_tickets": 0})["active_tickets"]
        )

        return report

    finally:
        connection.close()


# 9. Get Ticket Details
def get_ticket_details(ticket_id):
    connection = get_connection()

    try:
        cursor = connection.cursor()
        cursor.execute("""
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
        """, (ticket_id,))
        ticket = cursor.fetchone()

        if ticket is None:
            raise ValueError("Ticket does not exist.")

        return dict(ticket)
    finally:
        connection.close()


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
    connection = get_connection()

    try:
        connection.execute("BEGIN IMMEDIATE")
        cursor = connection.cursor()

        cursor.execute("""
            SELECT COUNT(*) FROM Tickets
            WHERE event_id = ? AND status != 'CANCELLED'
        """, (event_id,))
        active_total = cursor.fetchone()[0]

        if capacity < active_total:
            raise ValueError(
                f"Cannot reduce total capacity below active sold tickets ({active_total})."
            )

        cursor.execute("""
            SELECT COUNT(*) FROM Tickets
            WHERE event_id = ? AND ticket_type = 'VIP' AND status != 'CANCELLED'
        """, (event_id,))
        active_vip = cursor.fetchone()[0]

        if vip_capacity < active_vip:
            raise ValueError(
                f"Cannot reduce VIP capacity below active VIP tickets ({active_vip})."
            )

        cursor.execute("""
            SELECT COUNT(*) FROM Tickets
            WHERE event_id = ? AND ticket_type = 'GENERAL' AND status != 'CANCELLED'
        """, (event_id,))
        active_general = cursor.fetchone()[0]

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
    finally:
        connection.close()


# 11. Delete an event and its associated tickets
def delete_event(event_id):
    connection = get_connection()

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
    finally:
        connection.close()