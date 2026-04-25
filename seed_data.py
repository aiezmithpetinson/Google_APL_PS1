"""Seed the database with sample IPL data for demonstration."""
import sqlite3
import os
import hashlib

DATABASE = os.path.join(os.path.dirname(__file__), 'gs_venue.db')

def hash_pw(pw):
    return hashlib.sha256(pw.encode()).hexdigest()

def seed():
    db = sqlite3.connect(DATABASE)
    c = db.cursor()

    # ── Users ──
    users = [
        ('admin', 'admin@gsarena.com', hash_pw('admin123'), 'admin'),
        ('staff1', 'staff1@gsarena.com', hash_pw('staff123'), 'staff'),
        ('staff2', 'staff2@gsarena.com', hash_pw('staff123'), 'staff'),
        ('fan_rahul', 'rahul@email.com', hash_pw('pass123'), 'attendee'),
        ('fan_priya', 'priya@email.com', hash_pw('pass123'), 'attendee'),
        ('fan_arjun', 'arjun@email.com', hash_pw('pass123'), 'attendee'),
    ]
    c.executemany(
        'INSERT INTO users (username, email, password_hash, role) VALUES (?,?,?,?)', users
    )

    # ── Zones (Cricket Stadium Sections) ──
    zones = [
        ('North Stand', 0, 'stand', 8000, 4200),
        ('South Stand', 0, 'stand', 8000, 5600),
        ('East Pavilion', 0, 'stand', 6000, 3100),
        ('West Pavilion', 0, 'stand', 6000, 4800),
        ('VIP Lounge North', 1, 'vip', 500, 320),
        ('VIP Lounge South', 1, 'vip', 500, 180),
        ('Food Court A', 0, 'amenity', 2000, 1400),
        ('Food Court B', 0, 'amenity', 2000, 900),
        ('Gate 1 Entry', 0, 'gate', 3000, 1200),
        ('Gate 2 Entry', 0, 'gate', 3000, 2600),
        ('Gate 3 Entry', 0, 'gate', 3000, 800),
        ('Gate 4 Entry', 0, 'gate', 3000, 1900),
        ('Restroom Block A', 0, 'restroom', 200, 120),
        ('Restroom Block B', 0, 'restroom', 200, 80),
        ('Merchandise Zone', 0, 'amenity', 1000, 450),
        ('First Aid Center', 0, 'medical', 50, 8),
    ]
    c.executemany(
        'INSERT INTO zones (name, level, zone_type, capacity, current_occupancy) VALUES (?,?,?,?,?)', zones
    )

    # ── Queues ──
    queues = [
        ('Biryani Stand', 7, 'concession', 12, 18, 40, 'open'),
        ('Chaat Counter', 8, 'concession', 8, 12, 30, 'open'),
        ('Drinks Bar North', 1, 'concession', 5, 8, 25, 'open'),
        ('Drinks Bar South', 2, 'concession', 15, 22, 25, 'open'),
        ('Pizza Corner', 7, 'concession', 6, 10, 35, 'open'),
        ('Restroom A', 13, 'restroom', 10, 15, 20, 'open'),
        ('Restroom B', 14, 'restroom', 4, 6, 20, 'open'),
        ('Merchandise Shop', 15, 'merchandise', 7, 9, 20, 'open'),
        ('Gate 1 Exit', 9, 'exit', 3, 40, 200, 'open'),
        ('Gate 2 Exit', 10, 'exit', 8, 80, 200, 'open'),
        ('Gate 3 Exit', 11, 'exit', 2, 20, 200, 'open'),
        ('Gate 4 Exit', 12, 'exit', 5, 55, 200, 'open'),
    ]
    c.executemany(
        'INSERT INTO queues (name, zone_id, queue_type, current_wait_mins, current_length, max_capacity, status) '
        'VALUES (?,?,?,?,?,?,?)', queues
    )

    # ── Staff ──
    staff = [
        ('Ravi Kumar', 'security', 1, 'active', '9876543210'),
        ('Deepa Nair', 'security', 2, 'active', '9876543211'),
        ('Suresh Menon', 'medical', 16, 'active', '9876543212'),
        ('Anita Sharma', 'concession', 7, 'active', '9876543213'),
        ('Vikram Singh', 'security', 9, 'active', '9876543214'),
        ('Pooja Reddy', 'usher', 3, 'active', '9876543215'),
        ('Manoj Tiwari', 'security', 10, 'active', '9876543216'),
        ('Shalini Das', 'concession', 8, 'active', '9876543217'),
        ('Amit Patel', 'usher', 4, 'active', '9876543218'),
        ('Neha Gupta', 'medical', 16, 'on_break', '9876543219'),
    ]
    c.executemany(
        'INSERT INTO staff (name, role, assigned_zone_id, status, contact) VALUES (?,?,?,?,?)', staff
    )

    # ── IPL Events ──
    events = [
        ('IPL 2026 Match 1', 'CSK', 'MI', '2026-04-26', '19:30', 'GS Arena', 'upcoming', 'Chennai Super Kings vs Mumbai Indians - Opening Match'),
        ('IPL 2026 Match 5', 'RCB', 'KKR', '2026-04-28', '15:30', 'GS Arena', 'upcoming', 'Royal Challengers Bengaluru vs Kolkata Knight Riders'),
        ('IPL 2026 Match 9', 'DC', 'SRH', '2026-04-30', '19:30', 'GS Arena', 'upcoming', 'Delhi Capitals vs Sunrisers Hyderabad'),
        ('IPL 2026 Match 14', 'RR', 'PBKS', '2026-05-02', '19:30', 'GS Arena', 'upcoming', 'Rajasthan Royals vs Punjab Kings'),
        ('IPL 2026 Match 18', 'GT', 'LSG', '2026-05-04', '15:30', 'GS Arena', 'upcoming', 'Gujarat Titans vs Lucknow Super Giants'),
        ('IPL 2026 Match 22', 'CSK', 'RCB', '2026-05-06', '19:30', 'GS Arena', 'live', 'Chennai Super Kings vs Royal Challengers Bengaluru'),
        ('IPL 2026 Match 30', 'MI', 'DC', '2026-05-10', '19:30', 'GS Arena', 'upcoming', 'Mumbai Indians vs Delhi Capitals'),
    ]
    c.executemany(
        'INSERT INTO events (title, team1, team2, match_date, match_time, venue, status, description) '
        'VALUES (?,?,?,?,?,?,?,?)', events
    )

    # ── Alerts ──
    alerts = [
        ('info', 'Welcome to GS Arena! CSK vs RCB is LIVE now!', 'all', 'low', 1),
        ('promo', 'Short queue at Drinks Bar North — only 5 min wait!', 'North Stand', 'low', 1),
        ('warning', 'South Stand nearing capacity. Consider alternate seating.', 'South Stand', 'medium', 1),
    ]
    c.executemany(
        'INSERT INTO alerts (alert_type, message, target_zone, severity, active) VALUES (?,?,?,?,?)', alerts
    )

    db.commit()
    db.close()
    print("Database seeded successfully with sample IPL data!")

if __name__ == '__main__':
    seed()
