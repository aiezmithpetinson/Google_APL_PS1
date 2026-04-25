"""
NAVengentic Agent Engine
========================
A rule-based agentic system that monitors venue state, detects issues,
proposes mitigation actions, and executes approved actions.

Architecture:
  Perception (read DB) → Reasoning (evaluate rules) → Proposal (store actions)
  → Human-in-the-Loop (approve/reject) → Execution (carry out action)
"""
import sqlite3
import json
from datetime import datetime

# ─── Rule Definitions ─────────────────────────────────────────────────────────
# Each rule evaluates the venue state and returns a list of proposed actions.

def rule_overcrowding(state):
    """Detect zones where density exceeds 80% and propose mitigations."""
    proposals = []
    for z in state['zones']:
        density = (z['current_occupancy'] / z['capacity'] * 100) if z['capacity'] > 0 else 0
        if density >= 80:
            # Find staff in low-density zones that could be redeployed
            low_zones = [lz for lz in state['zones']
                         if (lz['current_occupancy'] / max(lz['capacity'], 1) * 100) < 40
                         and lz['id'] != z['id']]
            available_staff = [s for s in state['staff']
                               if s['assigned_zone_id'] in [lz['id'] for lz in low_zones]
                               and s['status'] == 'active']

            proposals.append({
                'trigger_type': 'overcrowding',
                'trigger_detail': f"{z['name']} is at {density:.0f}% capacity ({z['current_occupancy']}/{z['capacity']})",
                'action_type': 'broadcast',
                'action_detail': f"Broadcast crowd warning to attendees in {z['name']} — suggest moving to less crowded areas",
                'action_data': json.dumps({
                    'message': f"⚠️ {z['name']} is getting crowded. Consider moving to a less busy zone for comfort.",
                    'target_type': 'zone', 'target_value': z['name']
                }),
                'priority': 'high' if density >= 90 else 'medium',
                'target': z['name']
            })

            if available_staff:
                s = available_staff[0]
                proposals.append({
                    'trigger_type': 'overcrowding',
                    'trigger_detail': f"{z['name']} at {density:.0f}% — needs more staff for crowd control",
                    'action_type': 'staff_deploy',
                    'action_detail': f"Redeploy {s['name']} ({s['role']}) from zone #{s['assigned_zone_id']} to {z['name']}",
                    'action_data': json.dumps({
                        'staff_id': s['id'], 'zone_id': z['id'], 'staff_name': s['name']
                    }),
                    'priority': 'high',
                    'target': z['name']
                })
    return proposals


def rule_long_queues(state):
    """Detect queues with wait > 12 min and suggest alternatives."""
    proposals = []
    for q in state['queues']:
        if q['current_wait_mins'] >= 12 and q['status'] == 'open':
            # Find shorter queues of the same type
            shorter = [sq for sq in state['queues']
                       if sq['queue_type'] == q['queue_type']
                       and sq['id'] != q['id']
                       and sq['current_wait_mins'] < q['current_wait_mins'] - 3
                       and sq['status'] == 'open']
            alt_text = ""
            if shorter:
                best = min(shorter, key=lambda x: x['current_wait_mins'])
                alt_text = f" Suggest: {best['name']} (only {best['current_wait_mins']} min wait)."

            proposals.append({
                'trigger_type': 'long_queue',
                'trigger_detail': f"{q['name']} has {q['current_wait_mins']} min wait with {q['current_length']} people in line",
                'action_type': 'broadcast',
                'action_detail': f"Notify attendees about shorter alternatives to {q['name']}.{alt_text}",
                'action_data': json.dumps({
                    'message': f"⏱️ {q['name']} has a {q['current_wait_mins']} min wait.{alt_text}",
                    'target_type': 'all', 'target_value': ''
                }),
                'priority': 'medium',
                'target': q['name']
            })
    return proposals


def rule_unresolved_sos(state):
    """Detect SOS requests that haven't been resolved and dispatch help."""
    proposals = []
    for sos in state['sos_requests']:
        if sos['status'] == 'pending':
            # Find nearest available staff
            zone_name = sos['location_zone']
            available = [s for s in state['staff'] if s['status'] == 'active']

            detail = f"Unresolved SOS at {zone_name}: \"{sos['message']}\""
            action = f"Create a high-severity alert and dispatch help to {zone_name}"
            data = {'alert_message': f"🆘 EMERGENCY at {zone_name}. Dispatching help immediately.",
                    'zone': zone_name, 'severity': 'high', 'sos_id': sos['id']}

            if available:
                s = available[0]
                action += f" — Deploy {s['name']} ({s['role']})"
                data['staff_id'] = s['id']
                data['staff_name'] = s['name']

            proposals.append({
                'trigger_type': 'unresolved_sos',
                'trigger_detail': detail,
                'action_type': 'emergency_dispatch',
                'action_detail': action,
                'action_data': json.dumps(data),
                'priority': 'critical',
                'target': zone_name
            })
    return proposals


def rule_gate_imbalance(state):
    """Detect when one gate is overloaded while another is underused."""
    proposals = []
    gates = [z for z in state['zones'] if z['zone_type'] == 'gate']
    if len(gates) < 2:
        return proposals

    for g in gates:
        g['_density'] = (g['current_occupancy'] / max(g['capacity'], 1)) * 100

    busiest = max(gates, key=lambda x: x['_density'])
    quietest = min(gates, key=lambda x: x['_density'])

    if busiest['_density'] > 75 and quietest['_density'] < 40:
        proposals.append({
            'trigger_type': 'gate_imbalance',
            'trigger_detail': f"{busiest['name']} at {busiest['_density']:.0f}% vs {quietest['name']} at {quietest['_density']:.0f}%",
            'action_type': 'broadcast',
            'action_detail': f"Redirect attendees from {busiest['name']} to {quietest['name']} for faster exit",
            'action_data': json.dumps({
                'message': f"🚪 {quietest['name']} has shorter lines! Head there for a faster exit.",
                'target_type': 'zone', 'target_value': busiest['name']
            }),
            'priority': 'medium',
            'target': busiest['name']
        })
    return proposals


def rule_staff_gap(state):
    """Detect high-density zones with no staff assigned."""
    proposals = []
    staffed_zones = {s['assigned_zone_id'] for s in state['staff'] if s['status'] == 'active'}
    for z in state['zones']:
        density = (z['current_occupancy'] / max(z['capacity'], 1)) * 100
        if density > 60 and z['id'] not in staffed_zones and z['zone_type'] in ('stand', 'amenity'):
            # Find staff in low-density zones
            low_staff = [s for s in state['staff']
                         if s['status'] == 'active'
                         and s['assigned_zone_id'] not in [hz['id'] for hz in state['zones']
                             if (hz['current_occupancy'] / max(hz['capacity'], 1) * 100) > 50]]
            if low_staff:
                s = low_staff[0]
                proposals.append({
                    'trigger_type': 'staff_gap',
                    'trigger_detail': f"{z['name']} at {density:.0f}% density has NO staff assigned",
                    'action_type': 'staff_deploy',
                    'action_detail': f"Deploy {s['name']} to {z['name']} for coverage",
                    'action_data': json.dumps({
                        'staff_id': s['id'], 'zone_id': z['id'], 'staff_name': s['name']
                    }),
                    'priority': 'medium',
                    'target': z['name']
                })
    return proposals


# ─── Agent Rules Registry ─────────────────────────────────────────────────────

AGENT_RULES = [
    {'name': 'Overcrowding Detector', 'fn': rule_overcrowding},
    {'name': 'Long Queue Detector', 'fn': rule_long_queues},
    {'name': 'Unresolved SOS Detector', 'fn': rule_unresolved_sos},
    {'name': 'Gate Imbalance Detector', 'fn': rule_gate_imbalance},
    {'name': 'Staff Gap Detector', 'fn': rule_staff_gap},
]


# ─── Agent Core ───────────────────────────────────────────────────────────────

class VenueAgent:
    """
    The NAVengentic Agent. Follows a Perception → Reasoning → Proposal pipeline.
    Actions require human approval before execution.
    """

    def __init__(self, db_path):
        self.db_path = db_path

    def _get_db(self):
        db = sqlite3.connect(self.db_path)
        db.row_factory = sqlite3.Row
        return db

    # ── Step 1: Perception ──
    def perceive(self, db):
        """Read the current venue state from the database."""
        return {
            'zones': [dict(r) for r in db.execute('SELECT * FROM zones').fetchall()],
            'queues': [dict(r) for r in db.execute('SELECT * FROM queues').fetchall()],
            'staff': [dict(r) for r in db.execute(
                'SELECT s.*, z.name as zone_name FROM staff s '
                'LEFT JOIN zones z ON s.assigned_zone_id=z.id'
            ).fetchall()],
            'sos_requests': [dict(r) for r in db.execute(
                'SELECT * FROM sos_requests WHERE status="pending"'
            ).fetchall()],
            'alerts': [dict(r) for r in db.execute(
                'SELECT * FROM alerts WHERE active=1'
            ).fetchall()],
        }

    # ── Step 2: Reasoning ──
    def reason(self, state):
        """Evaluate all rules against the current state. Returns proposals."""
        all_proposals = []
        triggers_fired = []
        for rule in AGENT_RULES:
            results = rule['fn'](state)
            if results:
                triggers_fired.append(rule['name'])
                all_proposals.extend(results)
        return all_proposals, triggers_fired

    # ── Step 3: Propose (store for human review) ──
    def propose(self, db, proposals):
        """Store proposed actions in DB for admin approval. Skip duplicates."""
        new_count = 0
        for p in proposals:
            existing = db.execute(
                'SELECT id FROM agent_actions '
                'WHERE trigger_type=? AND target=? AND status="pending"',
                (p['trigger_type'], p['target'])
            ).fetchone()
            if not existing:
                db.execute(
                    'INSERT INTO agent_actions '
                    '(trigger_type, trigger_detail, action_type, action_detail, '
                    'action_data, priority, target, status) '
                    'VALUES (?,?,?,?,?,?,?,?)',
                    (p['trigger_type'], p['trigger_detail'], p['action_type'],
                     p['action_detail'], p['action_data'], p['priority'],
                     p['target'], 'pending')
                )
                new_count += 1
        db.commit()
        return new_count

    # ── Full Analysis Cycle ──
    def analyze(self):
        """Run one full perception → reasoning → proposal cycle."""
        db = self._get_db()
        state = self.perceive(db)
        proposals, triggers = self.reason(state)
        new_count = self.propose(db, proposals)

        # Log the run
        db.execute(
            'INSERT INTO agent_log (triggers_fired, proposals_count, new_actions) VALUES (?,?,?)',
            (json.dumps(triggers), len(proposals), new_count)
        )
        db.commit()
        db.close()
        return {
            'triggers_fired': triggers,
            'total_proposals': len(proposals),
            'new_actions_created': new_count
        }

    # ── Step 4: Execute Approved Action ──
    def execute(self, action_id):
        """Execute a single approved action. Returns result description."""
        db = self._get_db()
        action = db.execute('SELECT * FROM agent_actions WHERE id=?', (action_id,)).fetchone()
        if not action:
            db.close()
            return {'status': 'error', 'message': 'Action not found'}
        if action['status'] != 'approved':
            db.close()
            return {'status': 'error', 'message': 'Action is not in approved state'}

        data = json.loads(action['action_data'])
        result = ""

        if action['action_type'] == 'broadcast':
            db.execute(
                'INSERT INTO broadcasts (message, target_type, target_value, sent_by) VALUES (?,?,?,?)',
                (data.get('message', ''), data.get('target_type', 'all'),
                 data.get('target_value', ''), 0)
            )
            db.execute(
                'INSERT INTO alerts (alert_type, message, target_zone, severity, active) VALUES (?,?,?,?,?)',
                ('agent', data.get('message', ''), data.get('target_value', 'all'), 'low', 1)
            )
            result = f"Broadcast sent: {data.get('message', '')}"

        elif action['action_type'] == 'staff_deploy':
            db.execute(
                'UPDATE staff SET assigned_zone_id=? WHERE id=?',
                (data.get('zone_id'), data.get('staff_id'))
            )
            result = f"Staff {data.get('staff_name', '')} redeployed to zone {data.get('zone_id')}"

        elif action['action_type'] == 'emergency_dispatch':
            db.execute(
                'INSERT INTO alerts (alert_type, message, target_zone, severity, active) VALUES (?,?,?,?,?)',
                ('emergency', data.get('alert_message', ''), data.get('zone', 'all'), 'high', 1)
            )
            if 'staff_id' in data:
                # Find the zone ID for the SOS location
                zone = db.execute(
                    'SELECT id FROM zones WHERE name=?', (data.get('zone', ''),)
                ).fetchone()
                if zone:
                    db.execute(
                        'UPDATE staff SET assigned_zone_id=? WHERE id=?',
                        (zone['id'], data['staff_id'])
                    )
            if 'sos_id' in data:
                db.execute(
                    'UPDATE sos_requests SET status="dispatched" WHERE id=?',
                    (data['sos_id'],)
                )
            result = f"Emergency dispatch to {data.get('zone', 'unknown')}. {data.get('staff_name', 'Staff')} deployed."

        # Mark action as executed
        db.execute(
            'UPDATE agent_actions SET status="executed", executed_at=? WHERE id=?',
            (datetime.now().isoformat(), action_id)
        )
        db.commit()
        db.close()
        return {'status': 'ok', 'message': result}
