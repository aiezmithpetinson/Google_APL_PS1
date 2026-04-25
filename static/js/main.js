// ── Nav Toggle ──
document.addEventListener('DOMContentLoaded', () => {
    const toggle = document.getElementById('navToggle');
    if (toggle) {
        toggle.addEventListener('click', () => {
            document.querySelector('.nav-links').classList.toggle('show');
        });
    }
    // Auto-dismiss flash messages
    document.querySelectorAll('.flash').forEach(el => {
        setTimeout(() => el.remove(), 4000);
    });
});

// ── API Helpers ──
async function apiPost(url, data = {}) {
    const res = await fetch(url, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(data)
    });
    return res.json();
}
async function apiGet(url) {
    const res = await fetch(url);
    return res.json();
}

// ── Toast Notification ──
function showToast(msg, type = 'success') {
    const container = document.querySelector('.flash-container') || (() => {
        const c = document.createElement('div');
        c.className = 'flash-container';
        document.body.appendChild(c);
        return c;
    })();
    const el = document.createElement('div');
    el.className = `flash flash-${type}`;
    el.textContent = msg;
    container.appendChild(el);
    setTimeout(() => el.remove(), 4000);
}

// ── Queue Actions ──
async function joinQueue(queueId) {
    const data = await apiPost(`/api/queues/${queueId}/join`);
    if (data.status === 'ok') {
        showToast(`Joined queue! Position: #${data.position}`);
        setTimeout(() => location.reload(), 1000);
    } else {
        showToast(data.message || 'Error joining queue', 'error');
    }
}
async function leaveQueue(queueId) {
    const data = await apiPost(`/api/queues/${queueId}/leave`);
    if (data.status === 'ok') {
        showToast('Left queue successfully');
        setTimeout(() => location.reload(), 1000);
    }
}

// ── SOS ──
async function sendSOS() {
    const zone = document.getElementById('sosZone')?.value || 'Unknown';
    const message = document.getElementById('sosMessage')?.value || 'Emergency';
    const data = await apiPost('/api/sos', { zone, message });
    if (data.status === 'ok') {
        showToast(data.message);
        if (document.getElementById('sosMessage')) document.getElementById('sosMessage').value = '';
    }
}

// ── Admin: Resolve SOS ──
async function resolveSOS(sosId) {
    const data = await apiPost(`/api/sos/${sosId}/resolve`);
    if (data.status === 'ok') {
        showToast('SOS resolved');
        setTimeout(() => location.reload(), 800);
    }
}

// ── Admin: Assign Staff ──
async function assignStaff(staffId) {
    const zoneId = document.getElementById(`staffZone_${staffId}`)?.value;
    if (!zoneId) return;
    const data = await apiPost(`/api/staff/${staffId}/assign`, { zone_id: parseInt(zoneId) });
    if (data.status === 'ok') {
        showToast('Staff reassigned');
        setTimeout(() => location.reload(), 800);
    }
}

// ── Admin: Broadcast ──
async function sendBroadcast() {
    const message = document.getElementById('broadcastMsg')?.value;
    const targetType = document.getElementById('broadcastTarget')?.value || 'all';
    const targetValue = document.getElementById('broadcastZone')?.value || '';
    if (!message) return showToast('Enter a message', 'error');
    const data = await apiPost('/api/broadcast', { message, target_type: targetType, target_value: targetValue });
    if (data.status === 'ok') {
        showToast('Broadcast sent!');
        document.getElementById('broadcastMsg').value = '';
        setTimeout(() => location.reload(), 800);
    }
}

// ── Admin: Simulate Data ──
async function simulateData() {
    const data = await apiPost('/api/simulate');
    if (data.status === 'ok') {
        showToast('Data simulated — refreshing...');
        setTimeout(() => location.reload(), 600);
    }
}

// ── Venue Map: Heatmap ──
function getDensityColor(pct) {
    if (pct < 30) return '#2ecc71';
    if (pct < 60) return '#f39c12';
    if (pct < 80) return '#e67e22';
    return '#e74c3c';
}

let mapTooltip = null;
async function loadMapData() {
    const zones = await apiGet('/api/zones');
    zones.forEach(z => {
        const el = document.getElementById(`zone-${z.id}`);
        if (el) {
            el.style.fill = getDensityColor(z.density_pct);
            el.setAttribute('data-density', z.density_pct);
            el.setAttribute('data-name', z.name);
            el.setAttribute('data-occ', z.current_occupancy);
            el.setAttribute('data-cap', z.capacity);
        }
    });
}

function initMapTooltip() {
    mapTooltip = document.getElementById('mapTooltip');
    if (!mapTooltip) return;
    document.querySelectorAll('.zone-shape').forEach(el => {
        el.addEventListener('mouseenter', e => {
            const name = el.getAttribute('data-name') || '';
            const density = el.getAttribute('data-density') || '0';
            const occ = el.getAttribute('data-occ') || '0';
            const cap = el.getAttribute('data-cap') || '0';
            mapTooltip.innerHTML = `<strong>${name}</strong><br>Density: ${density}%<br>Occupancy: ${occ} / ${cap}`;
            mapTooltip.classList.add('show');
        });
        el.addEventListener('mousemove', e => {
            const container = document.querySelector('.map-container');
            const rect = container.getBoundingClientRect();
            mapTooltip.style.left = (e.clientX - rect.left + 15) + 'px';
            mapTooltip.style.top = (e.clientY - rect.top - 10) + 'px';
        });
        el.addEventListener('mouseleave', () => {
            mapTooltip.classList.remove('show');
        });
    });
}

// ── Analytics Charts ──
function initAnalyticsCharts() {
    apiGet('/api/analytics').then(data => {
        // Zone Occupancy Chart
        const zoneCtx = document.getElementById('zoneChart')?.getContext('2d');
        if (zoneCtx) {
            new Chart(zoneCtx, {
                type: 'bar',
                data: {
                    labels: data.zones.map(z => z.name),
                    datasets: [{
                        label: 'Occupancy',
                        data: data.zones.map(z => z.occupancy),
                        backgroundColor: data.zones.map(z => getDensityColor(z.capacity > 0 ? z.occupancy / z.capacity * 100 : 0)),
                        borderRadius: 6
                    }, {
                        label: 'Capacity',
                        data: data.zones.map(z => z.capacity),
                        backgroundColor: 'rgba(255,255,255,0.1)',
                        borderRadius: 6
                    }]
                },
                options: {
                    responsive: true, maintainAspectRatio: false,
                    plugins: { legend: { labels: { color: '#a0a0a0' } } },
                    scales: {
                        x: { ticks: { color: '#a0a0a0', maxRotation: 45 }, grid: { color: '#333' } },
                        y: { ticks: { color: '#a0a0a0' }, grid: { color: '#333' } }
                    }
                }
            });
        }
        // Queue Wait Chart
        const qCtx = document.getElementById('queueChart')?.getContext('2d');
        if (qCtx) {
            new Chart(qCtx, {
                type: 'doughnut',
                data: {
                    labels: data.queues.map(q => q.name),
                    datasets: [{
                        data: data.queues.map(q => q.wait),
                        backgroundColor: ['#800020','#a3324d','#e63946','#d4a843','#2ecc71','#3498db','#9b59b6','#1abc9c','#e67e22','#95a5a6','#c0392b','#2980b9']
                    }]
                },
                options: {
                    responsive: true, maintainAspectRatio: false,
                    plugins: { legend: { position: 'right', labels: { color: '#a0a0a0', boxWidth: 12, font: { size: 11 } } } }
                }
            });
        }
    });
}

// ── Poll for Virtual Queue Status ──
function startQueuePolling() {
    setInterval(async () => {
        const container = document.getElementById('myQueueStatus');
        if (!container) return;
        const entries = await apiGet('/api/queues/my');
        if (entries.length === 0) {
            container.innerHTML = '<p style="color:var(--text-muted);font-size:0.85rem;">You are not in any virtual queue.</p>';
            return;
        }
        container.innerHTML = entries.map(e => `
            <div class="queue-item">
                <div class="queue-info">
                    <h4>${e.queue_name}</h4>
                    <p>${e.people_ahead} people ahead</p>
                </div>
                <div class="queue-wait">
                    <div class="time">~${e.est_wait}</div>
                    <div class="unit">min</div>
                </div>
                <button class="btn btn-sm btn-outline" onclick="leaveQueue(${e.queue_id})">Leave</button>
            </div>
        `).join('');
    }, 5000);
}
