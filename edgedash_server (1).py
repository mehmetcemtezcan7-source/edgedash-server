"""
EdgeDash Merkezi Sunucu — FastAPI
Oyuncular buraya bağlanır, admin buradan izler ve komut gönderir.
"""
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
import uvicorn, time, json, os
from collections import deque

app = FastAPI()
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

# ── Veri deposu ──────────────────────────────────────────
players   = {}     # {player_id: {...stats, last_seen}}
events    = deque(maxlen=200)  # Son 200 olay logu
pending_rewards = {}  # {player_id: {"coins":0, "sc":0, "msg":""}}

ADMIN_KEY = os.environ.get("ADMIN_KEY", "NEBULA_ADMIN_2024")  # Railway'de env variable olarak set et

def log_event(player_id, username, event_type, detail=""):
    events.appendleft({
        "time": time.strftime("%H:%M:%S"),
        "player_id": player_id,
        "username": username,
        "type": event_type,
        "detail": detail
    })

# ── Oyuncu endpointleri ──────────────────────────────────

@app.post("/player/report")
async def player_report(request: Request):
    """Oyuncu her frame stats gönderir."""
    try:
        data = await request.json()
    except:
        raise HTTPException(400, "Bad JSON")
    
    pid = data.get("player_id", "unknown")
    prev = players.get(pid, {})
    
    # İlk bağlanma logu
    if pid not in players:
        log_event(pid, data.get("username","?"), "CONNECT", f"IP: {request.client.host}")
    
    # Önemli olayları logla
    if data.get("state") == "gameover" and prev.get("state") != "gameover":
        log_event(pid, data.get("username","?"), "GAMEOVER", f"Skor: {data.get('score',0)}")
    if data.get("state") == "play" and prev.get("state") not in ("play",):
        log_event(pid, data.get("username","?"), "PLAY_START", "")
    if data.get("score",0) > 0 and data.get("score",0) % 1000 == 0 and data.get("score",0) != prev.get("score",0):
        log_event(pid, data.get("username","?"), "MILESTONE", f"Skor: {data.get('score',0)}")
    
    players[pid] = {**data, "last_seen": time.time(), "ip": request.client.host}
    
    # Bekleyen ödül varsa döndür
    reward = pending_rewards.pop(pid, None)
    if reward:
        log_event(pid, data.get("username","?"), "REWARD_SENT", 
                  f"Coins:{reward.get('coins',0)} SC:{reward.get('sc',0)}")
        return {"ok": True, "reward": reward}
    
    return {"ok": True, "reward": None}

@app.get("/player/ping/{player_id}")
async def player_ping(player_id: str):
    """Oyuncu sunucunun ayakta olup olmadığını kontrol eder."""
    return {"ok": True, "server_time": time.time()}

# ── Admin endpointleri ───────────────────────────────────

def check_admin(request: Request):
    key = request.headers.get("X-Admin-Key", "")
    if key != ADMIN_KEY:
        raise HTTPException(403, "Geçersiz admin anahtarı")

@app.get("/admin/players")
async def admin_players(request: Request):
    check_admin(request)
    now = time.time()
    result = {}
    for pid, p in players.items():
        p2 = dict(p)
        p2["online"] = (now - p.get("last_seen", 0)) < 15
        p2["idle_sec"] = int(now - p.get("last_seen", 0))
        result[pid] = p2
    return result

@app.get("/admin/events")
async def admin_events(request: Request):
    check_admin(request)
    return list(events)

@app.post("/admin/reward/{player_id}")
async def admin_reward(player_id: str, request: Request):
    """Oyuncuya ödül gönder."""
    check_admin(request)
    data = await request.json()
    pending_rewards[player_id] = {
        "coins": int(data.get("coins", 0)),
        "sc":    int(data.get("sc", 0)),
        "msg":   str(data.get("msg", "Admin'den ödül! 🎁"))
    }
    log_event(player_id, players.get(player_id, {}).get("username","?"),
              "REWARD_QUEUED", f"Coins:{data.get('coins',0)} SC:{data.get('sc',0)}")
    return {"ok": True, "queued_for": player_id}

@app.post("/admin/broadcast")
async def admin_broadcast(request: Request):
    """Tüm oyunculara mesaj gönder."""
    check_admin(request)
    data = await request.json()
    msg = str(data.get("msg", ""))
    coins = int(data.get("coins", 0))
    sc    = int(data.get("sc", 0))
    for pid in players:
        pending_rewards[pid] = {"coins": coins, "sc": sc, "msg": msg}
    log_event("SYSTEM","ADMIN","BROADCAST", f"Mesaj: {msg}")
    return {"ok": True, "sent_to": len(players)}

# ── Admin Web Paneli ─────────────────────────────────────

@app.get("/admin", response_class=HTMLResponse)
async def admin_panel(request: Request, key: str = ""):
    if key != ADMIN_KEY:
        return HTMLResponse("""
        <html><body style='background:#0a0a12;color:white;font-family:monospace;display:flex;align-items:center;justify-content:center;height:100vh;flex-direction:column'>
        <h2>🔒 EdgeDash Admin</h2>
        <form method='get'>
        <input name='key' type='password' placeholder='Admin anahtarı' style='padding:10px;background:#1a1a2e;color:white;border:1px solid #333;border-radius:6px;font-size:16px'>
        <button type='submit' style='padding:10px 20px;background:#4a0a8a;color:white;border:none;border-radius:6px;margin-left:8px;cursor:pointer'>Gir</button>
        </form></body></html>
        """)
    
    return HTMLResponse(f"""<!DOCTYPE html>
<html lang='tr'>
<head>
<meta charset='UTF-8'>
<title>EdgeDash Admin Panel</title>
<style>
* {{ margin:0;padding:0;box-sizing:border-box }}
body {{ background:#080810;color:#e0e0f0;font-family:'Segoe UI',monospace;font-size:13px }}
header {{ background:#110818;border-bottom:1px solid #2a1040;padding:12px 20px;display:flex;align-items:center;gap:16px }}
header h1 {{ font-size:20px;color:#c060ff }}
.badge {{ background:#1a0a28;border:1px solid #4a1a6a;padding:3px 10px;border-radius:20px;font-size:11px;color:#9060cc }}
.main {{ display:grid;grid-template-columns:1fr 340px;gap:0;height:calc(100vh - 50px) }}
.players-panel {{ padding:16px;overflow-y:auto;border-right:1px solid #1a1a2e }}
.sidebar {{ display:flex;flex-direction:column }}
.events-panel {{ padding:12px;overflow-y:auto;border-bottom:1px solid #1a1a2e;flex:1 }}
.reward-panel {{ padding:12px;background:#0c0c18;border-top:1px solid #1a1a2e }}
h2 {{ font-size:13px;color:#8060aa;text-transform:uppercase;letter-spacing:1px;margin-bottom:10px }}
.player-card {{ background:#0e0e1c;border:1px solid #1e1e32;border-radius:8px;padding:12px;margin-bottom:8px;cursor:pointer;transition:border-color 0.2s }}
.player-card:hover {{ border-color:#6030aa }}
.player-card.selected {{ border-color:#9050ff;background:#120e20 }}
.online-dot {{ display:inline-block;width:8px;height:8px;border-radius:50%;margin-right:6px }}
.online {{ background:#40ff80 }}
.offline {{ background:#ff4040 }}
.player-name {{ font-size:15px;font-weight:bold;color:#e0e0ff }}
.player-state {{ font-size:11px;padding:2px 8px;border-radius:10px;display:inline-block;margin:4px 0 }}
.state-play {{ background:#0a2a0a;color:#40ff80;border:1px solid #1a4a1a }}
.state-menu {{ background:#0a0a2a;color:#4080ff;border:1px solid #1a1a4a }}
.state-gameover {{ background:#2a0a0a;color:#ff4040;border:1px solid #4a1a1a }}
.state-other {{ background:#1a1a1a;color:#808080;border:1px solid #2a2a2a }}
.stat-row {{ display:flex;justify-content:space-between;margin:2px 0;color:#9090b0;font-size:12px }}
.stat-val {{ color:#e0e0ff;font-weight:bold }}
.event-item {{ padding:5px 0;border-bottom:1px solid #111118;font-size:12px;display:flex;gap:8px }}
.ev-time {{ color:#505070;min-width:52px }}
.ev-user {{ color:#9060cc;min-width:70px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap }}
.ev-type {{ min-width:80px }}
.ev-CONNECT {{ color:#40c0ff }}
.ev-GAMEOVER {{ color:#ff6060 }}
.ev-PLAY_START {{ color:#40ff80 }}
.ev-MILESTONE {{ color:#ffd040 }}
.ev-REWARD_SENT {{ color:#ff80ff }}
.ev-BROADCAST {{ color:#ff80ff }}
.ev-REWARD_QUEUED {{ color:#c080ff }}
input[type=number], input[type=text] {{ background:#0e0e1c;border:1px solid #2a2a3e;color:#e0e0ff;padding:6px 8px;border-radius:5px;width:100%;margin:3px 0;font-size:13px }}
.btn {{ padding:7px 14px;border:none;border-radius:6px;cursor:pointer;font-size:12px;font-weight:bold;transition:opacity 0.2s }}
.btn:hover {{ opacity:0.8 }}
.btn-reward {{ background:#5020a0;color:white;width:100%;margin-top:6px }}
.btn-broadcast {{ background:#a02040;color:white;width:100%;margin-top:4px }}
.selected-name {{ color:#c080ff;font-size:14px;font-weight:bold;margin-bottom:8px }}
.empty {{ color:#303050;text-align:center;padding:20px }}
#refresh-bar {{ height:2px;background:#4a1a8a;width:100%;position:fixed;top:50px;left:0 }}
</style>
</head>
<body>
<header>
  <h1>⚡ EdgeDash Admin</h1>
  <span class='badge' id='player-count'>0 oyuncu</span>
  <span class='badge' id='online-count'>0 çevrimiçi</span>
  <span class='badge' id='last-refresh'>—</span>
</header>
<div id='refresh-bar'></div>
<div class='main'>
  <div class='players-panel'>
    <h2>Oyuncular</h2>
    <div id='players-list'><div class='empty'>Henüz oyuncu yok</div></div>
  </div>
  <div class='sidebar'>
    <div class='events-panel'>
      <h2>Olaylar</h2>
      <div id='events-list'></div>
    </div>
    <div class='reward-panel'>
      <div class='selected-name' id='selected-label'>Seçili: —</div>
      <h2>Ödül Gönder</h2>
      <input type='number' id='r-coins' placeholder='Coins (örn: 100)' min='0'>
      <input type='number' id='r-sc' placeholder='StarCoins (örn: 5)' min='0'>
      <input type='text'   id='r-msg' placeholder='Mesaj (örn: Harika oyun!)' value='Admin selamı! 🎁'>
      <button class='btn btn-reward' onclick='sendReward()'>🎁 Seçili Oyuncuya Gönder</button>
      <button class='btn btn-broadcast' onclick='sendBroadcast()'>📢 HERKESe Gönder</button>
    </div>
  </div>
</div>

<script>
const ADMIN_KEY = "{ADMIN_KEY}";
let selectedPid = null;
let players = {{}};

function stateClass(s) {{
  if (s === 'play') return 'state-play';
  if (s === 'gameover') return 'state-gameover';
  if (s === 'menu') return 'state-menu';
  return 'state-other';
}}

async function refresh() {{
  try {{
    const [pr, er] = await Promise.all([
      fetch('/admin/players', {{headers: {{'X-Admin-Key': ADMIN_KEY}}}}),
      fetch('/admin/events',  {{headers: {{'X-Admin-Key': ADMIN_KEY}}}})
    ]);
    players = await pr.json();
    const evs = await er.json();

    const pids = Object.keys(players);
    const online = pids.filter(p => players[p].online);
    document.getElementById('player-count').textContent = pids.length + ' oyuncu';
    document.getElementById('online-count').textContent = online.length + ' çevrimiçi';
    document.getElementById('last-refresh').textContent = new Date().toLocaleTimeString('tr');

    // Oyuncular
    const pl = document.getElementById('players-list');
    if (pids.length === 0) {{
      pl.innerHTML = "<div class='empty'>Henüz oyuncu yok</div>";
    }} else {{
      pl.innerHTML = pids.sort((a,b) => (players[b].online?1:0)-(players[a].online?1:0)).map(pid => {{
        const p = players[pid];
        const sc = stateClass(p.state);
        const sel = pid === selectedPid ? 'selected' : '';
        return `<div class='player-card ${{sel}}' onclick='selectPlayer("${{pid}}")'>
          <div style='display:flex;align-items:center;justify-content:space-between'>
            <span><span class='online-dot ${{p.online?"online":"offline"}}'></span>
            <span class='player-name'>${{p.username||pid}}</span></span>
            <span class='player-state ${{sc}}'>${{(p.state||'?').toUpperCase()}}</span>
          </div>
          <div class='stat-row'><span>Skor</span><span class='stat-val'>${{p.score||0}}</span></div>
          <div class='stat-row'><span>Highscore</span><span class='stat-val'>${{p.highscore||0}}</span></div>
          <div class='stat-row'><span>Coins / SC</span><span class='stat-val'>${{p.total_coins||0}} / ${{p.total_sc||0}}</span></div>
          <div class='stat-row'><span>Hız</span><span class='stat-val'>${{p.speed||0}}</span></div>
          <div class='stat-row'><span>IP</span><span class='stat-val' style='font-size:11px'>${{p.ip||'?'}}</span></div>
          ${{!p.online ? `<div style='color:#505050;font-size:11px;margin-top:4px'>${{p.idle_sec}}s önce</div>` : ''}}
        </div>`;
      }}).join('');
    }}

    // Olaylar
    document.getElementById('events-list').innerHTML = evs.slice(0,50).map(e =>
      `<div class='event-item'>
        <span class='ev-time'>${{e.time}}</span>
        <span class='ev-user'>${{e.username}}</span>
        <span class='ev-type ev-${{e.type}}'>${{e.type}}</span>
        <span style='color:#606080'>${{e.detail}}</span>
      </div>`
    ).join('');
  }} catch(e) {{ console.error(e); }}
}}

function selectPlayer(pid) {{
  selectedPid = pid;
  const name = players[pid]?.username || pid;
  document.getElementById('selected-label').textContent = 'Seçili: ' + name;
  document.querySelectorAll('.player-card').forEach(c => c.classList.remove('selected'));
  event.currentTarget.classList.add('selected');
}}

async function sendReward() {{
  if (!selectedPid) {{ alert('Önce bir oyuncu seç!'); return; }}
  const coins = parseInt(document.getElementById('r-coins').value)||0;
  const sc    = parseInt(document.getElementById('r-sc').value)||0;
  const msg   = document.getElementById('r-msg').value||'Ödül!';
  const r = await fetch('/admin/reward/'+selectedPid, {{
    method:'POST',
    headers:{{'Content-Type':'application/json','X-Admin-Key':ADMIN_KEY}},
    body: JSON.stringify({{coins,sc,msg}})
  }});
  const d = await r.json();
  alert(d.ok ? '✅ Ödül gönderildi: ' + players[selectedPid]?.username : '❌ Hata');
}}

async function sendBroadcast() {{
  const coins = parseInt(document.getElementById('r-coins').value)||0;
  const sc    = parseInt(document.getElementById('r-sc').value)||0;
  const msg   = document.getElementById('r-msg').value||'Duyuru!';
  if (!confirm('Tüm oyunculara gönderilsin mi?')) return;
  const r = await fetch('/admin/broadcast', {{
    method:'POST',
    headers:{{'Content-Type':'application/json','X-Admin-Key':ADMIN_KEY}},
    body: JSON.stringify({{coins,sc,msg}})
  }});
  const d = await r.json();
  alert(d.ok ? '✅ ' + d.sent_to + ' oyuncuya gönderildi' : '❌ Hata');
}}

refresh();
setInterval(refresh, 3000);  // Her 3 saniyede yenile
</script>
</body></html>""")

@app.get("/")
async def root():
    return {"status": "EdgeDash Server çalışıyor", "time": time.strftime("%H:%M:%S")}

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8000))
    uvicorn.run(app, host="0.0.0.0", port=port)
