from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse
import json, html
from .config import APP_NAME, VERSION, OWNER_NAME, HOST, PORT
from .database import initialize, connect, audit
from .memory import propose, approve, pending, search
from .owner import initialize_owner_pin, verify_owner, security_locked, set_security_lock
from .security import check_target, local_diagnostics
from .voice import VoiceAdapter
from .calls import CallAdapter
from .defense import RealtimeDefenseMonitor

STYLE = """
<style>
:root{color-scheme:dark}*{box-sizing:border-box}body{margin:0;background:#050b0a;color:#d9fff0;font:15px system-ui}
header{padding:24px;border-bottom:1px solid #174b37;background:#071512}
h1{margin:0;color:#55ffae;letter-spacing:2px}small,.muted{color:#80a99a}
main{max-width:1050px;margin:24px auto;padding:0 16px;display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:16px}
section{border:1px solid #17543b;border-radius:14px;padding:18px;background:#091713}
h2{color:#55ffae;font-size:17px;margin-top:0}input,button{padding:11px;border-radius:8px;border:1px solid #286c4b;background:#06100d;color:#eafff4;margin:4px 0;max-width:100%}
button{background:#0b5136;cursor:pointer}button:hover{background:#11754a}a{color:#6dffba}pre{white-space:pre-wrap;overflow-wrap:anywhere;color:#a9ffd0}
.wide{grid-column:1/-1}.warn{color:#ffd27d}
</style>
"""

defense_monitor = RealtimeDefenseMonitor()

def page(message=""):
    pending_rows = pending()
    memories = search("")
    pending_html = "".join(
        f"<li>#{r['id']} [{html.escape(r['category'])}] {html.escape(r['content'])} "
        f"<form method='post' action='/approve' style='display:inline'><input type='hidden' name='id' value='{r['id']}'><button>Approve</button></form></li>"
        for r in pending_rows
    ) or "<li>No pending memories.</li>"
    memory_html = "".join(f"<li>#{r['id']} [{html.escape(r['category'])}] {html.escape(r['content'])}</li>" for r in memories) or "<li>No approved memories yet.</li>"
    lock = "LOCKED" if security_locked() else "UNLOCKED"
    return f"""<!doctype html><html><head><meta name='viewport' content='width=device-width,initial-scale=1'>{STYLE}</head>
    <body><header><h1>SHADOW-CORE-AI</h1><small>VERSION {VERSION} · OWNER: {OWNER_NAME} · SYSTEM: ONLINE</small></header>
    <main>
    <section><h2>AI COMMAND CENTER</h2><p>Core engine online. Modular starter build.</p><p>Security lock: <b>{lock}</b></p><p class='muted'>This is a real local dashboard, not a simulated security scan.</p></section>
    <section><h2>LEARNING MEMORY</h2><form method='post' action='/remember'><input name='category' placeholder='Category' value='general'><br><input name='content' placeholder='What should AI remember?' required style='width:95%'><br><button>Propose memory</button></form><p class='muted'>New memories require approval before retrieval.</p></section>
    <section><h2>PENDING APPROVAL</h2><ul>{pending_html}</ul></section>
    <section><h2>APPROVED MEMORY</h2><ul>{memory_html}</ul></section>
    <section><h2>CYBER DEFENCE</h2><form method='post' action='/validate'><input name='target' placeholder='Private IP e.g. 192.168.1.1' required><br><button>Validate target scope</button></form><p class='warn'>Validation only. No scanning or exploitation is performed.</p><pre>{html.escape(str(local_diagnostics()))}</pre></section>
    <section><h2>VOICE & CALL ADAPTERS</h2><pre>{html.escape(str(VoiceAdapter().status()))}</pre><pre>{html.escape(str(CallAdapter().status()))}</pre></section>
    <section class='wide'><h2>REAL-TIME DEFENCE</h2><p>Local-only request and audit monitoring.</p><pre id='defence'>Loading defensive status...</pre><script>
async function refreshDefence(){{try{{const r=await fetch('/api/defence/status',{{cache:'no-store'}});document.getElementById('defence').textContent=JSON.stringify(await r.json(),null,2)}}catch(e){{document.getElementById('defence').textContent='Monitoring unavailable'}}}};refreshDefence();setInterval(refreshDefence,3000)</script></section>
    <section><h2>OWNER SECURITY</h2><form method='post' action='/lock'><input name='pin' type='password' placeholder='Owner PIN' required><br><button name='action' value='lock'>Emergency lock</button><button name='action' value='unlock'>Unlock</button></form><p class='muted'>Set SHADOW_OWNER_PIN before first startup. Never share it.</p></section>
    <section><h2>SYSTEM COMMANDS</h2><pre>help | status | memory | security | devices | diagnostics | voice | calls | dashboard | backup | owner | exit</pre></section>
    <section class='wide'><h2>EVENT</h2><p>{html.escape(message)}</p><small>Bound to 127.0.0.1 by default. Do not expose this dashboard directly to the public internet.</small></section>
    </main></body></html>"""

class Handler(BaseHTTPRequestHandler):
    def respond(self, body, status=200, content_type="text/html; charset=utf-8"):
        data = body.encode()
        self.send_response(status); self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'")
        self.end_headers()
        defense_monitor.record_request(self.command, urlparse(self.path).path, status)
        self.wfile.write(data)

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/api/status":
            self.respond(json.dumps({"app": APP_NAME, "version": VERSION, "owner": OWNER_NAME,
                                     "security_locked": security_locked()}), content_type="application/json")
        elif path == "/api/defence/status":
            self.respond(json.dumps(defense_monitor.snapshot()),
                         content_type="application/json")
        else:
            self.respond(page())

    def do_POST(self):
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self.respond("Invalid content length", 400)
            return
        if length > 65536:
            self.respond("Request body too large", 413)
            return
        data = parse_qs(self.rfile.read(length).decode())
        path = urlparse(self.path).path
        try:
            if path == "/remember":
                propose(data.get("content", [""])[0], data.get("category", ["general"])[0])
                msg = "Memory proposal saved. Approve it before retrieval."
            elif path == "/approve":
                approve(int(data.get("id", ["0"])[0])); msg = "Memory approval updated."
            elif path == "/validate":
                result = check_target(data.get("target", [""])[0]); msg = str(result)
            elif path == "/lock":
                if not verify_owner(data.get("pin", [""])[0]):
                    raise PermissionError("Owner authentication failed.")
                action = data.get("action", ["lock"])[0]
                set_security_lock(action != "unlock")
                msg = "Security lock updated."
            else:
                self.respond("Not found", 404); return
            self.respond(page(msg))
        except Exception as exc:
            self.respond(page(f"ERROR: {exc}"), 400)

    def log_message(self, *_):
        pass

def main():
    initialize()
    initialize_owner_pin()
    print(f"{APP_NAME} v{VERSION}")
    print(f"Dashboard: http://{HOST}:{PORT}")
    print("Press CTRL+C to stop.")
    HTTPServer((HOST, PORT), Handler).serve_forever()
