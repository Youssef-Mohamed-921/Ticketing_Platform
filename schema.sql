PRAGMA foreign_keys = ON;

-- 1. Events Table
CREATE TABLE IF NOT EXISTS Events (
    event_id INTEGER PRIMARY KEY AUTOINCREMENT,

    title TEXT NOT NULL
        CHECK (length(trim(title)) > 0),

    venue TEXT NOT NULL
        CHECK (length(trim(venue)) > 0),

    start_at TEXT NOT NULL
        CHECK (length(trim(start_at)) > 0),

    capacity INTEGER NOT NULL
        CHECK (capacity > 0),

    vip_capacity INTEGER NOT NULL DEFAULT 0
        CHECK (
            vip_capacity >= 0
            AND vip_capacity * 10 <= capacity   -- vip_capacity <= 10% of capacity
        ),

    general_price_cents INTEGER NOT NULL
        CHECK (general_price_cents >= 0),

    vip_price_cents INTEGER NOT NULL
        CHECK (vip_price_cents >= 0)
);

-- 2. Attendees Table
CREATE TABLE IF NOT EXISTS Attendees (
    attendee_id INTEGER PRIMARY KEY AUTOINCREMENT,

    full_name TEXT NOT NULL
        CHECK (length(trim(full_name)) > 0),

    email TEXT NOT NULL UNIQUE COLLATE NOCASE
        CHECK (instr(email, '@') > 1),

    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 3. Tickets Table
CREATE TABLE IF NOT EXISTS Tickets (
    ticket_id INTEGER PRIMARY KEY AUTOINCREMENT,

    event_id INTEGER NOT NULL,

    attendee_id INTEGER NOT NULL,

    ticket_code TEXT NOT NULL UNIQUE
        CHECK (length(trim(ticket_code)) > 0),

    ticket_type TEXT NOT NULL
        CHECK (ticket_type IN ('GENERAL', 'VIP')),

    status TEXT NOT NULL DEFAULT 'VALID'
        CHECK (status IN ('VALID', 'USED', 'CANCELLED')),

    base_price_cents INTEGER NOT NULL
        CHECK (base_price_cents >= 0),

    discount_percent INTEGER NOT NULL DEFAULT 0
        CHECK (discount_percent BETWEEN 0 AND 20),

    is_early_bird INTEGER NOT NULL DEFAULT 0
        CHECK (is_early_bird IN (0, 1)),

    final_price_cents INTEGER NOT NULL
        CHECK (
            final_price_cents =
            base_price_cents -
            (base_price_cents * discount_percent / 100)
        ),

    purchased_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,

    checked_in_at TEXT,

    cancelled_at TEXT,

    -- ضمان تطابق حالة الخصم مع العلم is_early_bird
    CHECK (
        (is_early_bird = 1 AND discount_percent = 20)
        OR (is_early_bird = 0 AND discount_percent = 0)
    ),

    -- ضمان منطقية التوقيتات مع حالة التذكرة
    CHECK (
        (status = 'VALID' AND checked_in_at IS NULL AND cancelled_at IS NULL)
        OR (status = 'USED' AND checked_in_at IS NOT NULL AND cancelled_at IS NULL)
        OR (status = 'CANCELLED' AND cancelled_at IS NOT NULL)
    ),

    FOREIGN KEY (event_id)
        REFERENCES Events(event_id)
        ON DELETE RESTRICT,

    FOREIGN KEY (attendee_id)
        REFERENCES Attendees(attendee_id)
        ON DELETE RESTRICT
);

-- Performance indexes
CREATE INDEX IF NOT EXISTS idx_tickets_event
ON Tickets(event_id);

CREATE INDEX IF NOT EXISTS idx_tickets_attendee
ON Tickets(attendee_id);

CREATE INDEX IF NOT EXISTS idx_tickets_status
ON Tickets(status);

-- فهرس مركب لتسريع حساب التذاكر النشطة لكل فئة في الفعالية (مفيد جداً لمنع Overbooking)
CREATE INDEX IF NOT EXISTS idx_tickets_event_type_status
ON Tickets(event_id, ticket_type, status);