import os
import sqlite3
import hashlib
import secrets
import random
import json
from datetime import datetime, timedelta
from functools import wraps
from flask import (Flask, render_template, request, redirect,
                   url_for, session, jsonify, flash)
from agent_engine import VenueAgent

app = Flask(__name__)
app.secret_key = secrets.token_hex(32)
DATABASE = os.path.join(os.path.dirname(__file__), 'gs_venue.db')

# ─── Database Helpers ────────────────────────────────────────────────────────

def get_db():
    db = sqlite3.connect(DATABASE)
    db.row_factory = sqlite3.Row
    return db

def init_db():
    db = get_db()
    db.executescript('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            role TEXT DEFAULT 'attendee',
            food_pref TEXT DEFAULT '',
            mobility_needs INTEGER DEFAULT 0,
            wallet_balance REAL DEFAULT 500.0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS zones (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            level INTEGER DEFAULT 0,
            zone_type TEXT DEFAULT 'stand',
            capacity INTEGER DEFAULT 5000,
            current_occupancy INTEGER DEFAULT 0,
            color_code TEXT DEFAULT '#800020'
        );
        CREATE TABLE IF NOT EXISTS queues (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            zone_id INTEGER,
            queue_type TEXT DEFAULT 'concession',
            current_wait_mins INTEGER DEFAULT 0,
            current_length INTEGER DEFAULT 0,
            max_capacity INTEGER DEFAULT 50,
            status TEXT DEFAULT 'open',
            FOREIGN KEY (zone_id) REFERENCES zones(id)
        );
        CREATE TABLE IF NOT EXISTS virtual_queue_entries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            queue_id INTEGER,
            user_id INTEGER,
            position INTEGER,
            status TEXT DEFAULT 'waiting',
            joined_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            notified_at TIMESTAMP,
            FOREIGN KEY (queue_id) REFERENCES queues(id),
            FOREIGN KEY (user_id) REFERENCES users(id)
        );
        CREATE TABLE IF NOT EXISTS staff (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            role TEXT DEFAULT 'security',
            assigned_zone_id INTEGER,
            status TEXT DEFAULT 'active',
            contact TEXT DEFAULT '',
            FOREIGN KEY (assigned_zone_id) REFERENCES zones(id)
        );
        CREATE TABLE IF NOT EXISTS events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            team1 TEXT,
            team2 TEXT,
            match_date TEXT,
            match_time TEXT,
            venue TEXT DEFAULT 'GS Arena',
            status TEXT DEFAULT 'upcoming',
            description TEXT DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS alerts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            alert_type TEXT DEFAULT 'info',
            message TEXT NOT NULL,
            target_zone TEXT DEFAULT 'all',
            severity TEXT DEFAULT 'low',
            active INTEGER DEFAULT 1,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS sos_requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            location_zone TEXT,
            message TEXT,
            status TEXT DEFAULT 'pending',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id)
        );
        CREATE TABLE IF NOT EXISTS broadcasts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            message TEXT NOT NULL,
            target_type TEXT DEFAULT 'all',
            target_value TEXT DEFAULT '',
            sent_by INTEGER,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (sent_by) REFERENCES users(id)
        );
        CREATE TABLE IF NOT EXISTS agent_actions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            trigger_type TEXT NOT NULL,
            trigger_detail TEXT NOT NULL,
            action_type TEXT NOT NULL,
            action_detail TEXT NOT NULL,
            action_data TEXT DEFAULT '{}',
            priority TEXT DEFAULT 'medium',
            target TEXT DEFAULT '',
            status TEXT DEFAULT 'pending',
            reviewed_by TEXT DEFAULT '',
            executed_at TIMESTAMP,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS agent_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            triggers_fired TEXT DEFAULT '[]',
            proposals_count INTEGER DEFAULT 0,
            new_actions INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
    ''')
    db.commit()
    db.close()

# ─── Auth Helpers ─────────────────────────────────────────────────────────────

def hash_pw(pw):
    return hashlib.sha256(pw.encode()).hexdigest()

def login_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return wrapper

def admin_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if 'user_id' not in session or session.get('role') not in ('admin', 'staff'):
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return wrapper

# ─── Page Routes ──────────────────────────────────────────────────────────────

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username', '')
        password = request.form.get('password', '')
        db = get_db()
        user = db.execute(
            'SELECT * FROM users WHERE username=? AND password_hash=?',
            (username, hash_pw(password))
        ).fetchone()
        db.close()
        if user:
            session['user_id'] = user['id']
            session['username'] = user['username']
            session['role'] = user['role']
            if user['role'] in ('admin', 'staff'):
                return redirect(url_for('admin_dashboard'))
            return redirect(url_for('attendee_home'))
        flash('Invalid credentials', 'error')
    return render_template('login.html', register=False)

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form.get('username', '')
        email = request.form.get('email', '')
        password = request.form.get('password', '')
        db = get_db()
        try:
            db.execute(
                'INSERT INTO users (username, email, password_hash) VALUES (?,?,?)',
                (username, email, hash_pw(password))
            )
            db.commit()
            flash('Registration successful! Please login.', 'success')
            return redirect(url_for('login'))
        except sqlite3.IntegrityError:
            flash('Username or email already exists', 'error')
        finally:
            db.close()
    return render_template('login.html', register=True)

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('index'))

# ── Attendee Pages ──

@app.route('/attendee')
@login_required
def attendee_home():
    db = get_db()
    events = db.execute('SELECT * FROM events ORDER BY match_date LIMIT 5').fetchall()
    alerts = db.execute('SELECT * FROM alerts WHERE active=1 ORDER BY created_at DESC LIMIT 5').fetchall()
    queues = db.execute('SELECT * FROM queues WHERE status="open" ORDER BY current_wait_mins LIMIT 3').fetchall()
    db.close()
    return render_template('attendee_home.html', events=events, alerts=alerts, queues=queues)

@app.route('/attendee/map')
@login_required
def attendee_map():
    return render_template('venue_map.html')

@app.route('/attendee/queues')
@login_required
def attendee_queues():
    db = get_db()
    queues = db.execute(
        'SELECT q.*, z.name as zone_name FROM queues q '
        'LEFT JOIN zones z ON q.zone_id=z.id ORDER BY q.current_wait_mins'
    ).fetchall()
    my_entries = db.execute(
        'SELECT vqe.*, q.name as queue_name FROM virtual_queue_entries vqe '
        'JOIN queues q ON vqe.queue_id=q.id '
        'WHERE vqe.user_id=? AND vqe.status="waiting"',
        (session['user_id'],)
    ).fetchall()
    db.close()
    return render_template('queues.html', queues=queues, my_entries=my_entries)

@app.route('/attendee/schedule')
@login_required
def attendee_schedule():
    db = get_db()
    events = db.execute('SELECT * FROM events ORDER BY match_date, match_time').fetchall()
    db.close()
    return render_template('schedule.html', events=events)

@app.route('/attendee/emergency')
@login_required
def attendee_emergency():
    return render_template('emergency.html')

@app.route('/attendee/profile')
@login_required
def attendee_profile():
    db = get_db()
    user = db.execute('SELECT * FROM users WHERE id=?', (session['user_id'],)).fetchone()
    db.close()
    return render_template('profile.html', user=user)

# ── Admin Pages ──

@app.route('/admin')
@admin_required
def admin_dashboard():
    db = get_db()
    zones = db.execute('SELECT * FROM zones').fetchall()
    queues = db.execute('SELECT * FROM queues').fetchall()
    staff = db.execute(
        'SELECT s.*, z.name as zone_name FROM staff s '
        'LEFT JOIN zones z ON s.assigned_zone_id=z.id'
    ).fetchall()
    sos = db.execute(
        'SELECT * FROM sos_requests WHERE status="pending" ORDER BY created_at DESC'
    ).fetchall()
    db.close()
    return render_template('admin_dashboard.html', zones=zones, queues=queues, staff=staff, sos_requests=sos)

@app.route('/admin/staff')
@admin_required
def admin_staff():
    db = get_db()
    staff = db.execute(
        'SELECT s.*, z.name as zone_name FROM staff s '
        'LEFT JOIN zones z ON s.assigned_zone_id=z.id'
    ).fetchall()
    zones = db.execute('SELECT * FROM zones').fetchall()
    db.close()
    return render_template('admin_staff.html', staff=staff, zones=zones)

@app.route('/admin/queues')
@admin_required
def admin_queues():
    db = get_db()
    queues = db.execute(
        'SELECT q.*, z.name as zone_name, '
        '(SELECT COUNT(*) FROM virtual_queue_entries WHERE queue_id=q.id AND status="waiting") as virtual_count '
        'FROM queues q LEFT JOIN zones z ON q.zone_id=z.id'
    ).fetchall()
    db.close()
    return render_template('admin_queues.html', queues=queues)

@app.route('/admin/broadcast')
@admin_required
def admin_broadcast():
    db = get_db()
    zones = db.execute('SELECT * FROM zones').fetchall()
    broadcasts = db.execute('SELECT * FROM broadcasts ORDER BY created_at DESC LIMIT 20').fetchall()
    db.close()
    return render_template('admin_broadcast.html', zones=zones, broadcasts=broadcasts)

@app.route('/admin/analytics')
@admin_required
def admin_analytics():
    return render_template('admin_analytics.html')

@app.route('/admin/agent')
@admin_required
def admin_agent():
    db = get_db()
    pending = db.execute(
        'SELECT * FROM agent_actions WHERE status="pending" ORDER BY '
        'CASE priority WHEN "critical" THEN 0 WHEN "high" THEN 1 '
        'WHEN "medium" THEN 2 ELSE 3 END, created_at DESC'
    ).fetchall()
    history = db.execute(
        'SELECT * FROM agent_actions WHERE status IN ("approved","rejected","executed") '
        'ORDER BY created_at DESC LIMIT 30'
    ).fetchall()
    logs = db.execute('SELECT * FROM agent_log ORDER BY created_at DESC LIMIT 10').fetchall()
    db.close()
    return render_template('admin_agent.html', pending=pending, history=history, logs=logs)

# ─── API Endpoints ────────────────────────────────────────────────────────────

@app.route('/api/zones')
def api_zones():
    db = get_db()
    zones = db.execute('SELECT * FROM zones').fetchall()
    result = []
    for z in zones:
        cap = z['capacity'] if z['capacity'] > 0 else 1
        density = z['current_occupancy'] / cap * 100
        result.append({
            'id': z['id'], 'name': z['name'], 'level': z['level'],
            'zone_type': z['zone_type'], 'capacity': z['capacity'],
            'current_occupancy': z['current_occupancy'],
            'density_pct': round(density, 1)
        })
    db.close()
    return jsonify(result)

@app.route('/api/queues')
def api_queues():
    db = get_db()
    queues = db.execute(
        'SELECT q.*, z.name as zone_name FROM queues q '
        'LEFT JOIN zones z ON q.zone_id=z.id'
    ).fetchall()
    result = [dict(q) for q in queues]
    db.close()
    return jsonify(result)

@app.route('/api/queues/<int:qid>/join', methods=['POST'])
@login_required
def api_join_queue(qid):
    uid = session['user_id']
    db = get_db()
    exists = db.execute(
        'SELECT id FROM virtual_queue_entries WHERE queue_id=? AND user_id=? AND status="waiting"',
        (qid, uid)
    ).fetchone()
    if exists:
        db.close()
        return jsonify({'status': 'error', 'message': 'Already in this queue'}), 400
    mx = db.execute(
        'SELECT COALESCE(MAX(position),0) as mx FROM virtual_queue_entries '
        'WHERE queue_id=? AND status="waiting"', (qid,)
    ).fetchone()['mx']
    db.execute(
        'INSERT INTO virtual_queue_entries (queue_id, user_id, position) VALUES (?,?,?)',
        (qid, uid, mx + 1)
    )
    db.commit()
    db.close()
    return jsonify({'status': 'ok', 'position': mx + 1})

@app.route('/api/queues/<int:qid>/leave', methods=['POST'])
@login_required
def api_leave_queue(qid):
    db = get_db()
    db.execute(
        'UPDATE virtual_queue_entries SET status="left" WHERE queue_id=? AND user_id=? AND status="waiting"',
        (qid, session['user_id'])
    )
    db.commit()
    db.close()
    return jsonify({'status': 'ok'})

@app.route('/api/queues/my')
@login_required
def api_my_queues():
    uid = session['user_id']
    db = get_db()
    entries = db.execute(
        'SELECT vqe.*, q.name as queue_name FROM virtual_queue_entries vqe '
        'JOIN queues q ON vqe.queue_id=q.id '
        'WHERE vqe.user_id=? AND vqe.status="waiting" ORDER BY vqe.joined_at',
        (uid,)
    ).fetchall()
    result = []
    for e in entries:
        ahead = db.execute(
            'SELECT COUNT(*) as cnt FROM virtual_queue_entries '
            'WHERE queue_id=? AND status="waiting" AND position<?',
            (e['queue_id'], e['position'])
        ).fetchone()['cnt']
        result.append({
            'id': e['id'], 'queue_id': e['queue_id'],
            'queue_name': e['queue_name'], 'position': e['position'],
            'people_ahead': ahead, 'est_wait': ahead * 2
        })
    db.close()
    return jsonify(result)

@app.route('/api/events')
def api_events():
    db = get_db()
    events = db.execute('SELECT * FROM events ORDER BY match_date, match_time').fetchall()
    db.close()
    return jsonify([dict(e) for e in events])

@app.route('/api/sos', methods=['POST'])
@login_required
def api_sos():
    data = request.get_json()
    db = get_db()
    db.execute(
        'INSERT INTO sos_requests (user_id, location_zone, message) VALUES (?,?,?)',
        (session['user_id'], data.get('zone', 'Unknown'), data.get('message', 'Emergency'))
    )
    db.commit()
    db.close()
    return jsonify({'status': 'ok', 'message': 'SOS received. Help is on the way!'})

@app.route('/api/sos/<int:sid>/resolve', methods=['POST'])
@admin_required
def api_resolve_sos(sid):
    db = get_db()
    db.execute('UPDATE sos_requests SET status="resolved" WHERE id=?', (sid,))
    db.commit()
    db.close()
    return jsonify({'status': 'ok'})

@app.route('/api/staff/<int:sid>/assign', methods=['POST'])
@admin_required
def api_assign_staff(sid):
    data = request.get_json()
    db = get_db()
    db.execute('UPDATE staff SET assigned_zone_id=? WHERE id=?', (data.get('zone_id'), sid))
    db.commit()
    db.close()
    return jsonify({'status': 'ok'})

@app.route('/api/broadcast', methods=['POST'])
@admin_required
def api_broadcast():
    data = request.get_json()
    db = get_db()
    db.execute(
        'INSERT INTO broadcasts (message, target_type, target_value, sent_by) VALUES (?,?,?,?)',
        (data.get('message', ''), data.get('target_type', 'all'),
         data.get('target_value', ''), session['user_id'])
    )
    db.commit()
    db.close()
    return jsonify({'status': 'ok'})

@app.route('/api/analytics')
@admin_required
def api_analytics():
    db = get_db()
    zones = db.execute('SELECT * FROM zones').fetchall()
    queues = db.execute('SELECT * FROM queues').fetchall()
    sos_count = db.execute('SELECT COUNT(*) as c FROM sos_requests').fetchone()['c']
    user_count = db.execute("SELECT COUNT(*) as c FROM users WHERE role='attendee'").fetchone()['c']
    zone_data = [{'name': z['name'], 'occupancy': z['current_occupancy'], 'capacity': z['capacity']} for z in zones]
    queue_data = [{'name': q['name'], 'wait': q['current_wait_mins'], 'length': q['current_length']} for q in queues]
    db.close()
    return jsonify({
        'total_attendees': user_count, 'total_sos': sos_count,
        'zones': zone_data, 'queues': queue_data
    })

@app.route('/api/simulate', methods=['POST'])
@admin_required
def api_simulate():
    """Simulate live data changes for demo purposes."""
    db = get_db()
    zones = db.execute('SELECT * FROM zones').fetchall()
    for z in zones:
        delta = random.randint(-200, 200)
        new_occ = max(0, min(z['capacity'], z['current_occupancy'] + delta))
        db.execute('UPDATE zones SET current_occupancy=? WHERE id=?', (new_occ, z['id']))
    queues = db.execute('SELECT * FROM queues').fetchall()
    for q in queues:
        new_wait = max(0, q['current_wait_mins'] + random.randint(-3, 3))
        new_len = max(0, q['current_length'] + random.randint(-5, 5))
        db.execute('UPDATE queues SET current_wait_mins=?, current_length=? WHERE id=?',
                   (new_wait, new_len, q['id']))
    db.commit()
    db.close()
    return jsonify({'status': 'ok'})

# ─── Agent API Endpoints ──────────────────────────────────────────────────────

@app.route('/api/agent/analyze', methods=['POST'])
@admin_required
def api_agent_analyze():
    """Run the agent analysis cycle."""
    agent = VenueAgent(DATABASE)
    result = agent.analyze()
    return jsonify(result)

@app.route('/api/agent/actions/<int:aid>/approve', methods=['POST'])
@admin_required
def api_agent_approve(aid):
    """Approve a pending agent action (human-in-the-loop)."""
    db = get_db()
    db.execute(
        'UPDATE agent_actions SET status="approved", reviewed_by=? WHERE id=? AND status="pending"',
        (session.get('username', 'admin'), aid)
    )
    db.commit()
    db.close()
    # Auto-execute upon approval
    agent = VenueAgent(DATABASE)
    result = agent.execute(aid)
    return jsonify(result)

@app.route('/api/agent/actions/<int:aid>/reject', methods=['POST'])
@admin_required
def api_agent_reject(aid):
    """Reject a pending agent action (human-in-the-loop)."""
    db = get_db()
    db.execute(
        'UPDATE agent_actions SET status="rejected", reviewed_by=? WHERE id=? AND status="pending"',
        (session.get('username', 'admin'), aid)
    )
    db.commit()
    db.close()
    return jsonify({'status': 'ok', 'message': 'Action rejected'})

@app.route('/api/agent/actions')
@admin_required
def api_agent_actions():
    """Get all pending agent actions."""
    db = get_db()
    actions = db.execute(
        'SELECT * FROM agent_actions WHERE status="pending" ORDER BY '
        'CASE priority WHEN "critical" THEN 0 WHEN "high" THEN 1 '
        'WHEN "medium" THEN 2 ELSE 3 END, created_at DESC'
    ).fetchall()
    db.close()
    return jsonify([dict(a) for a in actions])

# ─── App Startup ──────────────────────────────────────────────────────────────

if __name__ == '__main__':
    init_db()
    # Seed if empty
    db = get_db()
    if db.execute('SELECT COUNT(*) as c FROM users').fetchone()['c'] == 0:
        db.close()
        import seed_data
        seed_data.seed()
    else:
        db.close()
    app.run(debug=True, port=5000)
