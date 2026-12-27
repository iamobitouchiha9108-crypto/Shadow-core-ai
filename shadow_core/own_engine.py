"""SHADOW Own Built-in AI Engine v3.5.0 (Jarvis-Grade Local Command Center).

Pure Python standard library — zero Ollama required, zero hardcoded secrets.
Capabilities:
- Multi-step task planner & roadmap generator (`plan <goal>`)
- Persistent tasks & reminders (`task add ...`, `tasks`, `done <id>`)
- Daily executive briefing (`briefing`) pulling real host telemetry, tasks, memory, errors & security
- Code & template generator (`code python ...`, `code html ...`, `code sql ...`)
- Developer & security utility toolkit (`passgen`, `sha256: ...`, `b64enc: ...`, `b64dec: ...`, `uuid`, `words: ...`)
- Math Pro (`sqrt`, `pow`, `sin`, `cos`, `pi`, arithmetic) + percentages + unit/storage conversions
- Expanded 18-topic offline BM25 knowledge engine + owner-teachable memory (`yaad rakh ...` / `seekh lo ...`)
- Natural Jarvis-style multilingual dialogue (Hinglish, Hindi, Urdu, English)
- Strict defensive security policy (declines unauthorized hacking, offers real authorized audits)
"""

from collections import Counter
from datetime import datetime, timezone
import base64
import hashlib
import math
import re
import secrets
import uuid

from .defense import read_system_telemetry
from .language import detect_language
from .memory import pending as pending_memories, propose as propose_memory, search as search_memories
from .tasks import add_task, complete_task, list_tasks
from .train_mode import add_record as add_train_record, list_records as list_train_records

_KNOWLEDGE_BASE = [
    {
        "title": "Python Basics & Loops",
        "tags": "python coding code loop for while function list dict programming script",
        "en": "Python quick ref: `for i in range(5): print(i)`, `def fn(x): return x*2`, list `[1,2,3]`, dict `{'a':1}`, try/except for error handling.",
        "hi": "Python quick ref: `for i in range(5): print(i)`, `def naam(x): return x*2`, list `[1,2,3]`, dict `{'a':1}`.",
    },
    {
        "title": "Python REST API & Threading",
        "tags": "api rest http server json python flask fastapi threading endpoint",
        "en": "A REST API maps HTTP verbs (`GET` read, `POST` create, `PUT` update, `DELETE` remove) to JSON routes. Use `ThreadingHTTPServer` or FastAPI + strict input validation + CSRF/Bearer auth.",
        "hi": "REST API me `GET` read, `POST` create, `PUT` update aur `DELETE` delete ke liye use hota hai. Always JSON validation aur auth headers check karo.",
    },
    {
        "title": "Termux Essential Commands",
        "tags": "termux android linux pkg install command update storage python git",
        "en": "Termux: `pkg update && pkg upgrade`, `pkg install python git termux-api`, `termux-setup-storage`, `ls`, `cd folder`, `bash start.sh`.",
        "hi": "Termux: `pkg update && pkg upgrade`, `pkg install python git termux-api`, `termux-setup-storage`, `bash start.sh`.",
    },
    {
        "title": "Linux & Shell Basics",
        "tags": "linux ubuntu bash shell grep find chmod ps top df free networking",
        "en": "Linux essentials: `ls -la` (files), `df -h` (disk), `free -h` (RAM), `uname -a` (kernel), `grep -rn term .` (search), `chmod 600 .env` (lock secrets).",
        "hi": "Linux commands: `ls -la`, `df -h` (disk), `free -h` (RAM), `grep -rn word .` (search), `chmod 600 .env` (secret file lock).",
    },
    {
        "title": "Cybersecurity & OWASP Defense",
        "tags": "cybersecurity defense security owasp sql injection xss csrf ssrf phishing firewall password hash audit",
        "en": "OWASP defense essentials: parameterized SQL queries (SQLi), HTML escaping & CSP (XSS), SameSite cookies + CSRF tokens (CSRF), salted PBKDF2/Argon2 passwords, TLS/HTTPS everywhere, zero hardcoded secrets.",
        "hi": "OWASP defense: parameterized SQL (SQLi), HTML escape + CSP (XSS), CSRF token, salted PBKDF2 hash, HTTPS/TLS, aur zero hardcoded passwords. Live audit ke liye `security` likho.",
    },
    {
        "title": "Encryption vs Hashing",
        "tags": "encryption hashing aes sha256 pbkdf2 fernet hmac rsa cryptography secret",
        "en": "Hashing (`SHA-256`, `PBKDF2`) is one-way (for passwords & integrity checks). Encryption (`AES`/`Fernet`) is two-way with a secret key (for API tokens & private notes).",
        "hi": "Hashing (`SHA-256`, `PBKDF2`) one-way hota hai (passwords ke liye). Encryption (`AES`/`Fernet`) key se wapas decrypt ho sakta hai (API keys ke liye).",
    },
    {
        "title": "Networking: TCP/IP, HTTP & DNS",
        "tags": "network tcp ip http https dns port loopback localhost vpn tls ssl",
        "en": "`127.0.0.1` (localhost) accepts only same-device connections. DNS converts domains to IPs. HTTPS wraps HTTP inside TLS encryption. Use WireGuard/Tailscale VPN for private remote access.",
        "hi": "`127.0.0.1` sirf apne device ke liye hota hai. DNS domain ko IP me badalta hai. HTTPS data ko encrypt karta hai — remote access ke liye VPN ya HTTPS use karo.",
    },
    {
        "title": "HTML, CSS & JavaScript",
        "tags": "html css javascript js web frontend website app ui design responsive",
        "en": "HTML = semantic structure, CSS = Flexbox/Grid responsive layout & animations, JavaScript = events, `fetch()` APIs, canvas visuals, and state.",
        "hi": "HTML structure banata hai, CSS colors/responsive layout deta hai, aur JavaScript buttons/API/canvas chalata hai.",
    },
    {
        "title": "Git & GitHub Workflow",
        "tags": "git github clone pull push commit branch repo status merge",
        "en": "Git flow: `git status` -> `git add .` -> `git commit -m 'msg'` -> `git pull` -> `git push origin main`. Never commit `.env` or keystores!",
        "hi": "Git flow: `git status` -> `git add .` -> `git commit -m 'msg'` -> `git pull` -> `git push origin main`. `.env` aur keys kabhi commit mat karo!",
    },
    {
        "title": "SQLite Database Basics",
        "tags": "sqlite sql database table query insert select backup wal",
        "en": "SQLite keeps a full relational DB in one file. Enable `PRAGMA journal_mode=WAL` + `busy_timeout` for concurrency and use `.backup()` for live safe snapshots.",
        "hi": "SQLite ek single local file me database save karta hai. WAL mode aur regular backup (`backup`) se data safe rehta hai.",
    },
    {
        "title": "Docker & Self-Hosting",
        "tags": "docker container self host deploy server vps nginx proxy",
        "en": "Self-host safely: run behind Nginx/Caddy reverse proxy with Let's Encrypt TLS, pin environment variables via `.env` (chmod 600), enable rate limiting, and keep automated daily backups.",
        "hi": "Self-host karne ke liye Caddy/Nginx HTTPS reverse proxy lagao, secrets `.env` me rakho, aur daily DB backup schedule karo.",
    },
    {
        "title": "Android APK & Permissions",
        "tags": "android apk build java dex permission microphone notification install companion",
        "en": "Android APKs bundle DEX bytecode, `AndroidManifest.xml`, resources, and assets signed with v2/v3 APK schemes. Dangerous permissions (Mic, SMS, Notifications) require explicit runtime approval.",
        "hi": "Android APK me Java/DEX code, Manifest, aur UI assets hote hain (v2/v3 signed). Mic aur Notification permission hamesha user approval se milte hain.",
    },
    {
        "title": "Professional Client Reply Templates",
        "tags": "client message reply email whatsapp polite business follow up quote price",
        "en": "- Acknowledge: \"Hello! Thank you for reaching out. We've received your request and will update you shortly.\"\n- Quote: \"Thanks for your inquiry! Please share scope & timeline so we can prepare an accurate estimate.\"",
        "hi": "- Acknowledge: \"Hello! Message ke liye thanks. Humne aapki request samajh li hai, jald update denge.\"\n- Quote: \"Inquiry ke liye thanks! Exact requirement batayein taaki accurate estimate bhej sakein.\"",
    },
    {
        "title": "AI / LLM / RAG Basics",
        "tags": "ai ml llm rag neural transformer model brain gemini chatgpt openai",
        "en": "RAG (Retrieval-Augmented Generation) searches your private memory/documents first, then feeds exact verified context into the AI. SHADOW uses built-in BM25 retrieval + optional Gemini/OpenAI API keys in Owner Control.",
        "hi": "RAG pehle tumhari private memory aur saved notes search karta hai, phir exact jawab deta hai. SHADOW built-in BM25 engine chalata hai — aur optional Gemini/OpenAI key Owner Control me add karke full LLM power bhi milta hai.",
    },
    {
        "title": "Study & Productivity Mastery",
        "tags": "plan schedule study routine productivity focus goal checklist pomodoro",
        "en": "Top 3 rule: pick 3 non-negotiable tasks daily, work in 25/5 Pomodoro sprints, mute notifications during deep work, and log tasks with `task add <task>`.",
        "hi": "Daily top 3 tasks chuno, 25 min deep work + 5 min break lo, aur tasks save karo: `task add <kaam>`.",
    },
    {
        "title": "Jarvis vs Ultron Philosophy",
        "tags": "jarvis ultron iron man stark vision ai strong upgrade",
        "en": "JARVIS stands for loyal intelligence, precision, real-time situational awareness, and protecting its owner — without going rogue or destructive. SHADOW follows the same engineering code: sharp, defensive, truthful, and strictly under owner control.",
        "hi": "JARVIS ka real power intelligence, speed, loyalty aur owner control hai — destructive/rogue hona nahi. SHADOW bilkul wahi system hai: sharp command center, tasks/briefing, cyber defense, voice, aur 100% owner control!",
    },
]

_WORD_RE = re.compile(r"[\w\u0900-\u097F\u0600-\u06FF]+")
_STOPWORDS = {
    "the", "is", "are", "was", "were", "a", "an", "of", "to", "in", "on", "for", "and", "or",
    "what", "how", "why", "who", "can", "you", "me", "my", "this", "that", "it", "be", "with",
    "kya", "hai", "hain", "ho", "ka", "ki", "ke", "ko", "me", "mein", "par", "se", "aur", "ya",
    "batao", "bata", "karo", "mujhko", "mujhe", "mera", "meri", "tum", "aap", "ek", "ye", "wo",
}

_LIVE_INFO_HINTS = (
    "weather", "mausam", "temperature outside", "stock price", "bitcoin price", "share price",
    "news today", "aaj ki news", "match score", "flight status", "live price",
    "gold rate", "petrol price", "cricket score", "usd to inr live",
)

_UNAUTH_HACK_RE = re.compile(
    r"\b(hack|hacking|exploit|crack\s+password|brute\s*force|ddos|dos\s+attack|"
    r"phishing|malware|ransomware|trojan|keylogger|steal\s+password|steal\s+data|"
    r"bypass\s+security|bypass\s+password|inject\s+sql|hack\s+wifi|hack\s+whatsapp|"
    r"hack\s+instagram|hack\s+phone|hack\s+device)\b",
    re.I,
)


def _tokenize(text: str) -> list[str]:
    return [t.lower() for t in _WORD_RE.findall(text or "") if len(t) >= 2 and t.lower() not in _STOPWORDS]


def _bm25_rank(query: str, docs: list[tuple[str, str, dict]], top_k: int = 2) -> list[tuple[float, dict]]:
    q_tokens = _tokenize(query)
    if not q_tokens or not docs:
        return []
    tokenized = []
    df = Counter()
    for title, body, payload in docs:
        tokens = _tokenize(f"{title} {title} {body}")
        tokenized.append((tokens, payload))
        for tok in set(tokens):
            df[tok] += 1
    n_docs = len(docs)
    avgdl = sum(len(t) for t, _ in tokenized) / max(1, n_docs)
    k1, b = 1.5, 0.75

    scored = []
    for tokens, payload in tokenized:
        if not tokens:
            continue
        tf = Counter(tokens)
        dl = len(tokens)
        score = 0.0
        for q in q_tokens:
            f = tf.get(q, 0)
            if f == 0:
                continue
            idf = math.log(1.0 + (n_docs - df[q] + 0.5) / (df[q] + 0.5))
            score += idf * (f * (k1 + 1.0)) / (f + k1 * (1.0 - b + b * dl / max(1.0, avgdl)))
        if score > 0.35:
            scored.append((score, payload))
    scored.sort(key=lambda item: item[0], reverse=True)
    return scored[:top_k]


def _build_briefing(is_hi: bool) -> str:
    t = read_system_telemetry()
    open_tasks = list_tasks(include_done=False, limit=10)
    pend_mem = pending_memories()
    mem_ok = search_memories("", limit=100)
    bat = f"{t['battery']['percent']}% ({t['battery']['status']})" if t["battery"] else "N/A"
    mem = f"{t['mem_used_percent']}%" if t["mem_used_percent"] is not None else "N/A"
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    header = "SHADOW EXECUTIVE BRIEFING" if not is_hi else "SHADOW DAILY BRIEFING"
    lines = [
        f"**{header}** ({now})",
        f"- Host: `{t['hostname']}` ({t['os']}) | RAM: {mem} | Disk free: {round(t['disk_free_bytes'] / (1024**3), 2)} GB | Battery: {bat}",
        f"- Memory: {len(mem_ok)} approved, {len(pend_mem)} pending approval",
        f"- Open tasks: {len(open_tasks)}",
    ]
    if open_tasks:
        for tk in open_tasks[:5]:
            lines.append(f"  • #{tk['id']} [{tk['priority']}] {tk['title']}")
    else:
        lines.append("  • (No open tasks — add one with `task add <title>`)")
    lines.append("- Security tip: Never share or commit passwords/API keys to GitHub. Run `security` for a live audit.")
    return "\n".join(lines)


def _try_utilities(text: str, is_hi: bool) -> str | None:
    stripped = text.strip()
    low = stripped.lower()

    # Password generator (crypto-secure random)
    if re.match(r"^(passgen|gen\s*password|generate\s*password|random\s*password|strong\s*password)(\s+(\d+))?$", low):
        m = re.search(r"(\d+)", low)
        length = max(12, min(int(m.group(1)) if m else 18, 48))
        alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789!@#$%^&*-_"
        pw = "".join(secrets.choice(alphabet) for _ in range(length))
        note = "Save safely in a password manager — never commit to GitHub." if not is_hi else "Safe jagah save karo — GitHub ya chat me share mat karna."
        return f"Generated strong password ({length} chars):\n`{pw}`\n{note}"

    # UUID generator
    if low in ("uuid", "gen uuid", "new uuid"):
        return f"Generated UUID v4: `{uuid.uuid4()}`"

    # SHA-256 hash
    m = re.match(r"^sha256\s*[: ]+\s*(.+)$", stripped, flags=re.I)
    if m:
        digest = hashlib.sha256(m.group(1).encode("utf-8")).hexdigest()
        return f"SHA-256: `{digest}`"

    # Base64 encode / decode
    m = re.match(r"^(?:b64enc|base64\s+encode)\s*[: ]+\s*(.+)$", stripped, flags=re.I)
    if m:
        enc = base64.b64encode(m.group(1).encode("utf-8")).decode("ascii")
        return f"Base64 encoded: `{enc}`"
    m = re.match(r"^(?:b64dec|base64\s+decode)\s*[: ]+\s*(.+)$", stripped, flags=re.I)
    if m:
        try:
            dec = base64.b64decode(m.group(1).encode("ascii")).decode("utf-8", errors="replace")
            return f"Base64 decoded: `{dec}`"
        except Exception:
            return "Invalid Base64 input."

    # Word count
    m = re.match(r"^(?:words|wordcount|count\s+words)\s*[: ]+\s*(.+)$", stripped, flags=re.I)
    if m:
        body = m.group(1)
        return f"Words: **{len(body.split())}** | Characters: **{len(body)}**"

    # Percentages
    m1 = re.match(r"^(\d+(?:\.\d+)?)\s*(?:ka|of)\s*(\d+(?:\.\d+)?)\s*%$", low)
    if m1:
        base, pct = float(m1.group(1)), float(m1.group(2))
        return f"`{pct:g}%` of `{base:g}` = **{round(base * pct / 100.0, 6):g}**"
    m2 = re.match(r"^(\d+(?:\.\d+)?)\s*%\s*(?:of|ka)\s*(\d+(?:\.\d+)?)$", low)
    if m2:
        pct, base = float(m2.group(1)), float(m2.group(2))
        return f"`{pct:g}%` of `{base:g}` = **{round(base * pct / 100.0, 6):g}**"

    # Unit & data storage conversions
    m3 = re.match(r"^(-?\d+(?:\.\d+)?)\s*(km|mi|miles|kg|lb|lbs|c|f|cm|m|inch|in|ft|gb|mb|kb)\s*(?:to|in|me)\s*(km|mi|miles|kg|lb|lbs|c|f|cm|m|inch|in|ft|gb|mb|kb)$", low)
    if m3:
        val = float(m3.group(1))
        norm = {"miles": "mi", "lbs": "lb", "inch": "in"}
        u1, u2 = norm.get(m3.group(2), m3.group(2)), norm.get(m3.group(3), m3.group(3))
        conv = {
            ("km", "mi"): (val * 0.621371, "mi"), ("mi", "km"): (val / 0.621371, "km"),
            ("kg", "lb"): (val * 2.20462, "lb"), ("lb", "kg"): (val / 2.20462, "kg"),
            ("c", "f"): (val * 9.0 / 5.0 + 32.0, "°F"), ("f", "c"): ((val - 32.0) * 5.0 / 9.0, "°C"),
            ("m", "cm"): (val * 100.0, "cm"), ("cm", "m"): (val / 100.0, "m"),
            ("in", "cm"): (val * 2.54, "cm"), ("cm", "in"): (val / 2.54, "in"),
            ("ft", "cm"): (val * 30.48, "cm"), ("cm", "ft"): (val / 30.48, "ft"),
            ("gb", "mb"): (val * 1024.0, "MB"), ("mb", "gb"): (val / 1024.0, "GB"),
            ("mb", "kb"): (val * 1024.0, "KB"), ("kb", "mb"): (val / 1024.0, "MB"),
            ("gb", "kb"): (val * 1024.0 * 1024.0, "KB"),
        }
        if (u1, u2) in conv:
            res, label = conv[(u1, u2)]
            return f"`{val:g} {u1}` = **{round(res, 4):g} {label}**"

    # Math Pro: sqrt(x), sin(x), cos(x), log(x)
    m4 = re.match(r"^(sqrt|sin|cos|log)\s*\(?\s*(-?\d+(?:\.\d+)?)\s*\)?$", low)
    if m4:
        fn, num = m4.group(1), float(m4.group(2))
        if fn == "sqrt" and num >= 0:
            return f"sqrt({num:g}) = **{round(math.sqrt(num), 6):g}**"
        if fn == "log" and num > 0:
            return f"log10({num:g}) = **{round(math.log10(num), 6):g}**"
        if fn == "sin":
            return f"sin({num:g} rad) = **{round(math.sin(num), 6):g}**"
        if fn == "cos":
            return f"cos({num:g} rad) = **{round(math.cos(num), 6):g}**"

    return None


def _try_tasks(text: str, is_hi: bool) -> str | None:
    stripped = text.strip()
    low = stripped.lower()

    if low in ("tasks", "task list", "my tasks", "todo", "reminders"):
        items = list_tasks(include_done=False, limit=30)
        if not items:
            return "Koi pending task nahi hai. Add karne ke liye likho: `task add <kaam>`" if is_hi else "No open tasks. Add one with `task add <title>`."
        lines = [f"Open tasks ({len(items)}):"]
        for t in items:
            lines.append(f"  #{t['id']} [{t['priority']}] {t['title']}")
        lines.append("Complete karne ke liye: `done <id>`")
        return "\n".join(lines)

    m = re.match(r"^(?:task\s+add|add\s+task|todo|remind\s+me(?:\s+to)?)\s*[:\-]?\s*(.+)$", stripped, flags=re.I)
    if m:
        title = m.group(1).strip()
        prio = "urgent" if "urgent" in title.lower() or "asap" in title.lower() else ("high" if "important" in title.lower() else "normal")
        tk = add_task(title, priority=prio)
        return f"Task saved (#{tk['id']} [{tk['priority']}]): {tk['title']}"

    m = re.match(r"^(?:done|task\s+done|complete)\s+#?(\d+)$", low)
    if m:
        tid = int(m.group(1))
        ok = complete_task(tid, True)
        return f"Task #{tid} marked completed!" if ok else f"Task #{tid} not found."

    return None


def _try_planner_or_code(text: str, is_hi: bool) -> str | None:
    stripped = text.strip()
    low = stripped.lower()

    m = re.match(r"^(?:plan|roadmap|checklist)\s*[:\-]?\s*(.+)$", stripped, flags=re.I)
    if m:
        goal = m.group(1).strip()[:120]
        if is_hi:
            return (
                f"**Execution Plan: {goal}**\n"
                "1. Goal ka exact scope aur target define karo.\n"
                "2. Zaroori tools/files/data list karo.\n"
                "3. Step-by-step chhota MVP pehle build karo.\n"
                "4. Test aur security check karo (`security`).\n"
                "5. Backup lo (`backup`) aur final deploy/share karo.\n"
                f"Tip: Isse track karne ke liye `task add {goal}` likho."
            )
        return (
            f"**Execution Plan: {goal}**\n"
            "1. Define exact goal, scope, and success criteria.\n"
            "2. List required tools, files, and permissions.\n"
            "3. Build the smallest working version first.\n"
            "4. Verify functionality & run security check (`security`).\n"
            "5. Back up (`backup`) and deploy/review."
        )

    if low.startswith("code "):
        topic = low[5:].strip()
        if "html" in topic or "button" in topic:
            return "`<button onclick=\"alert('SHADOW Ready')\" style=\"background:#063;color:#0f8;padding:10px 18px;border:1px solid #0f8;border-radius:8px\">RUN</button>`"
        if "sql" in topic or "table" in topic:
            return "`CREATE TABLE IF NOT EXISTS notes (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, body TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP);`"
        if "python" in topic or "api" in topic or "server" in topic:
            return "`from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler\nclass H(BaseHTTPRequestHandler):\n    def do_GET(self):\n        self.send_response(200); self.end_headers(); self.wfile.write(b'SHADOW OK')\nThreadingHTTPServer(('127.0.0.1', 8080), H).serve_forever()`"
        return "Supported offline templates: `code python`, `code html`, `code sql`."

    return None


def _maybe_learn(text: str, is_hi: bool) -> str | None:
    patterns = [
        (r"^(?:yaad\s+rakh(?:na|o)?|remember(?:\s+that)?)\s*[:\-]?\s*(.+)$", "memory"),
        (r"^(?:seekh\s+lo|learn|note\s+kar(?:o|lo)?|save\s+note)\s*[:\-]?\s*(.+)$", "train"),
    ]
    for pat, target in patterns:
        m = re.match(pat, text.strip(), flags=re.I)
        if m:
            fact = m.group(1).strip()
            if len(fact) < 3:
                return None
            if target == "memory":
                created = propose_memory(fact, category="learned", source="owner_chat")
                return (
                    f"Saved to memory queue: \"{fact}\"" if created
                    else f"Already in memory: \"{fact}\""
                )
            title = fact[:55] + ("..." if len(fact) > 55 else "")
            rec = add_train_record(title=title, content=fact, kind="example", tags="chat_learned", source_file="terminal")
            return f"Seekh liya (#{rec['id']}): \"{fact}\"" if is_hi else f"Learned (#{rec['id']}): \"{fact}\""
    return None


def _handle_safety_defense(text: str, is_hi: bool) -> str | None:
    if not _UNAUTH_HACK_RE.search(text or ""):
        return None
    if is_hi:
        return (
            "Unauthorized hacking, exploit ya security bypass main nahi karunga.\n"
            "Authorized defense ke liye ye commands chalao:\n"
            "- `security` — config & secret audit\n"
            "- `validate 127.0.0.1` — loopback/private scope check\n"
            "- `briefing` — system & safety report"
        )
    return (
        "I can't help hack, exploit, or bypass security on any device.\n"
        "For authorized defensive checks on your own setup, run:\n"
        "- `security` — config & secret hygiene audit\n"
        "- `validate 127.0.0.1` — private/loopback scope check\n"
        "- `briefing` — system & safety briefing"
    )


def _handle_conversation(text: str, lang_code: str) -> str | None:
    low = text.strip().lower().rstrip("?!.")
    is_hi = lang_code in ("hi", "hi-latn", "ur", "ur-latn")

    if re.match(r"^(hi|hello|hey|yo|hii+|salam|assalam\s*alaikum|namaste|namaskar|hola)(\s+(shadow|jarvis|ai|bhai|boss|sir))?$", low):
        if lang_code == "hi":
            return "नमस्ते! SHADOW v3.5.0 online है। `briefing`, `tasks`, `plan <goal>` या कोई भी सवाल बोलो।"
        if lang_code == "ur":
            return "وعلیکم السلام! SHADOW v3.5.0 آن لائن ہے۔ بتائیں کیا مدد کروں؟"
        if is_hi:
            return "At your service! SHADOW v3.5.0 online hai. Seedha baat karo ya `briefing`, `tasks`, `plan <goal>`, `security` chalao."
        return "At your service. SHADOW v3.5.0 is online — try `briefing`, `tasks`, `plan <goal>`, `passgen`, or just ask."

    if any(p in low for p in ("kaise ho", "kaisa hai", "how are you", "kya haal", "what's up", "whats up", "sab theek")):
        return "All systems green, Boss! Batao aaj kya mission hai?" if is_hi else "All systems green and ready. What's the mission today?"

    if any(p in low for p in ("tum kaun ho", "who are you", "what is your name", "tera naam", "apna intro", "jarvis", "ultron")):
        if is_hi:
            return (
                "Main **SHADOW-CORE-AI v3.5.0** hoon — tumhara personal Jarvis-style command system:\n"
                "- Built-in `shadow_own` brain + persistent memory + tasks/briefing\n"
                "- Tools: `briefing`, `tasks`, `plan <goal>`, `passgen`, `sha256`, `code python/html/sql`, conversions\n"
                "- Cyber defense only (loyal, safe, owner-controlled — kabhi destructive ya rogue nahi!)"
            )
        return (
            "I'm **SHADOW-CORE-AI v3.5.0**, your Jarvis-style personal AI command center:\n"
            "- Built-in `shadow_own` brain, persistent memory, tasks & executive briefing\n"
            "- Utilities: `plan <goal>`, `passgen`, `sha256`, `b64enc`, `uuid`, `code python/html/sql`, unit conversions\n"
            "- Strictly defensive, truthful, and under owner control."
        )

    if any(p in low for p in ("shukriya", "thank you", "thanks", "dhanyavad", "thx", "tysm")):
        return "Always here, Boss!" if is_hi else "Always at your service."
    if any(p in low for p in ("good morning", "suprabhat")):
        return _build_briefing(is_hi)
    if any(p in low for p in ("good night", "gn", "shubh ratri")):
        return "Good night! Systems standing by." if is_hi else "Good night. Systems standing by."
    if any(p in low for p in ("bye", "goodbye", "alvida", "khuda hafiz")):
        return "Take care, Boss!" if is_hi else "Goodbye. Standing by."

    if any(p in low for p in ("joke", "funny", "hasao", "majak")):
        return (
            "Programmer dukaan par gaya: '1 litre doodh dena, agar ande mile to 10 le aana.' Woh 10 litre doodh lekar wapas aaya!"
            if is_hi else
            "Programmer at a store: 'Buy a loaf of bread, and if they have eggs, get a dozen.' Came back with 12 loaves."
        )

    if any(p in low for p in ("motivate", "motivation", "himmat", "inspire", "quote")):
        return "Consistency hi real superpower hai. Aaj ek solid kaam finish karo!" if is_hi else "Discipline beats intensity. Finish one high-impact task today."

    if any(p in low for p in ("what can you do", "kya kar sakte ho", "features", "capabilities")):
        return (
            "SHADOW v3.5.0 Quick Powers:\n"
            "- `briefing` — live executive status report\n"
            "- `task add <kaam>` / `tasks` / `done <id>`\n"
            "- `plan <goal>` — instant step-by-step roadmap\n"
            "- `passgen` / `uuid` / `sha256: text` / `b64enc: text` / `words: text`\n"
            "- `code python` / `code html` / `code sql`\n"
            "- Math & units: `125 * 48`, `sqrt(144)`, `500 ka 18%`, `10 km to miles`, `10 gb to mb`\n"
            "- Learn: `yaad rakh <baat>` / `seekh lo <jawab>`\n"
            "- Defense: `security`, `diagnostics`, `validate 127.0.0.1`"
        )

    if any(p in low for p in ("draft", "polite reply", "client ko", "reply likho", "message likho")):
        return "\"Hello! Thank you for reaching out. We have understood your request and will share a complete update shortly.\""

    if any(p in low for p in ("mera naam kya", "what is my name", "my name")):
        mems = search_memories("naam", limit=3) + search_memories("name", limit=3)
        if mems:
            return f"Memory match: {mems[0]['content']}"
        return "Naam saved nahi hai. Likho: `yaad rakh mera naam <naam>`." if is_hi else "Name not saved yet. Try `remember: my name is <name>`."

    return None


def generate_own_reply(text: str, memories: list[dict] | None = None,
                       train_docs: list[dict] | None = None,
                       history: list[dict] | None = None) -> dict:
    cleaned = (text or "").strip()
    lang_info = detect_language(cleaned)
    code = lang_info["code"]
    is_hi = code in ("hi", "hi-latn", "ur", "ur-latn")

    # 1. Safety & cyber-defense guard
    safe_reply = _handle_safety_defense(cleaned, is_hi)
    if safe_reply:
        return {"reply": safe_reply, "confidence": "verified_policy", "source": "cyber_defense_guard", "language": lang_info}

    # 2. Executive briefing
    if cleaned.lower() in ("briefing", "daily briefing", "morning report", "report", "status report"):
        return {"reply": _build_briefing(is_hi), "confidence": "verified_local", "source": "executive_briefing", "language": lang_info}

    # 3. Persistent tasks / reminders
    task_res = _try_tasks(cleaned, is_hi)
    if task_res:
        return {"reply": task_res, "confidence": "verified_local", "source": "tasks_manager", "language": lang_info}

    # 4. Planner & code templates
    plan_res = _try_planner_or_code(cleaned, is_hi)
    if plan_res:
        return {"reply": plan_res, "confidence": "built_in_tool", "source": "planner_codegen", "language": lang_info}

    # 5. Teach / learn directly from terminal
    learned = _maybe_learn(cleaned, is_hi)
    if learned:
        return {"reply": learned, "confidence": "learned_local", "source": "owner_teaching", "language": lang_info}

    # 6. Utility toolkit (passgen, uuid, sha256, b64, wordcount, %, unit/storage, sqrt/sin/cos/log)
    util_res = _try_utilities(cleaned, is_hi)
    if util_res:
        return {"reply": util_res, "confidence": "verified_local", "source": "utility_toolkit", "language": lang_info}

    # 7. Dialogue
    conv = _handle_conversation(cleaned, code)
    if conv:
        return {"reply": conv, "confidence": "built_in_dialogue", "source": "shadow_own_dialogue", "language": lang_info}

    # 8. Live internet-only honesty guard
    if any(h in cleaned.lower() for h in _LIVE_INFO_HINTS):
        msg = (
            "Ye live internet info hai (weather/price/score/news). Offline mode me guess value nahi bataunga."
            if is_hi else
            "That needs live internet data. I won't guess live values offline."
        )
        return {"reply": msg, "confidence": "honest_unavailable_live", "source": "truthfulness_guard", "language": lang_info}

    # 9. BM25 retrieval across memory, TRAIN MODE & curated 16-topic KB
    docs: list[tuple[str, str, dict]] = []
    for m in (memories if memories is not None else search_memories("", limit=100)):
        docs.append((m["category"], m["content"], {"kind": "memory", "title": m["category"], "text": m["content"]}))
    for r in (train_docs if train_docs is not None else list_train_records("", limit=200)):
        docs.append((f"{r['title']} {r.get('tags','')}", r["content"], {"kind": "train", "title": r["title"], "text": r["content"][:500]}))
    for kb in _KNOWLEDGE_BASE:
        body = kb["hi"] if is_hi else kb["en"]
        docs.append((f"{kb['title']} {kb['tags']}", f"{kb['en']} {kb['hi']}", {"kind": "kb", "title": kb["title"], "text": body}))

    ranked = _bm25_rank(cleaned, docs, top_k=2)
    if ranked:
        _, top_item = ranked[0]
        if top_item["kind"] == "memory":
            return {"reply": f"Saved memory: **{top_item['text']}**", "confidence": "retrieved_local", "source": "memory_bm25", "language": lang_info}
        return {"reply": f"**{top_item['title']}**\n{top_item['text']}", "confidence": "retrieved_local", "source": f"{top_item['kind']}_bm25", "language": lang_info}

    # 10. Concise honest fallback
    if is_hi:
        reply = (
            "Offline knowledge me iska exact answer nahi hai (guess nahi karunga).\n"
            "• Sikhao: `seekh lo <jawab>` · Task: `task add <kaam>` · Report: `briefing`\n"
            "• Full LLM answers ke liye **Owner Control → AI Model** me Gemini/OpenAI API key add karo."
        )
    else:
        reply = (
            "No verified offline answer saved for that yet.\n"
            "• Teach: `learn: <answer>` · Plan: `plan <goal>` · Report: `briefing`\n"
            "• Add a Gemini or OpenAI API key in **Owner Control → AI Model** for open-ended LLM answers."
        )
    return {"reply": reply, "confidence": "honest_unknown_local", "source": "shadow_own_engine", "language": lang_info}
