"""SHADOW Own Built-in AI Engine (pure Python stdlib, zero Ollama/external API required).

Capabilities:
- Natural multilingual conversation in Hinglish, Hindi, Urdu, and English.
- Owner-teachable memory directly from chat/terminal ("yaad rakh ...", "remember ...", "seekh lo ...").
- Pure-stdlib BM25-style retrieval across approved memory, TRAIN MODE records,
  and a built-in curated offline knowledge base.
- Honest truthfulness: never invents live web facts (weather/prices/news) or fakes external actions.
"""

from collections import Counter
from datetime import datetime, timezone
import math
import re

from .language import detect_language
from .memory import propose as propose_memory, search as search_memories
from .train_mode import add_record as add_train_record, list_records as list_train_records

# Curated offline knowledge base covering common assistant, coding, Termux, Android & cyber-defense topics
_KNOWLEDGE_BASE = [
    {
        "title": "Python Basics & Loops",
        "tags": "python coding loop for while function list dict programming",
        "en": "In Python, `for x in range(5): print(x)` repeats 5 times. Use `while cond:` for conditional loops, `def fn(a): return a * 2` for functions, lists `[1, 2, 3]` for ordered items, and dicts `{'k': 'v'}` for key-value data.",
        "hi": "Python me loop ke liye `for i in range(5): print(i)` use karte hain (0 se 4 tak print karega). Condition wale loop ke liye `while condition:` aur function ke liye `def naam(x): return x * 2` use karo.",
    },
    {
        "title": "Termux Essential Commands",
        "tags": "termux android linux pkg install command update storage python git",
        "en": "Essential Termux commands: `pkg update && pkg upgrade` (update packages), `pkg install python git` (install tools), `termux-setup-storage` (access phone storage), `ls` (list files), `cd folder` (open folder), `python main.py` (run script).",
        "hi": "Termux ke main commands: `pkg update && pkg upgrade` (update), `pkg install python git` (install), `termux-setup-storage` (storage permission), `ls` (files dekho), `cd folder` (folder kholo), `bash start.sh` (SHADOW chalu karo).",
    },
    {
        "title": "Cybersecurity & Defensive Safety",
        "tags": "cybersecurity defense security sql injection xss phishing firewall password hash",
        "en": "Core defensive practices: use parameterized SQL queries to stop SQL injection, HTML-escape untrusted output to block XSS, hash passwords with PBKDF2/Argon2 + random salt, keep servers bound to loopback or TLS/VPN, and never store API keys in plain text.",
        "hi": "Cyber defense ke basic rules: SQL injection rokne ke liye parameterized queries use karo, XSS ke liye output escape karo, passwords ko random salt + PBKDF2 se hash karo, aur API keys kabhi plain text me mat rakho.",
    },
    {
        "title": "HTML, CSS & JavaScript",
        "tags": "html css javascript web frontend website app ui",
        "en": "HTML builds structure (`<div>`, `<button>`), CSS styles layout (`display: flex/grid`, colors, responsive `@media`), and JavaScript adds logic (`addEventListener`, `fetch('/api/...')`).",
        "hi": "Website banane me HTML structure deta hai, CSS design/colors/mobile layout banata hai, aur JavaScript buttons/API/logic chalata hai.",
    },
    {
        "title": "Git & GitHub Workflow",
        "tags": "git github clone pull push commit branch repo status",
        "en": "Basic Git flow: `git status` (check changes), `git add .` (stage files), `git commit -m 'msg'` (save snapshot), `git pull` (get updates), `git push origin main` (upload commits).",
        "hi": "Git commands: `git status` (changes dekho), `git add .` (select karo), `git commit -m 'message'` (save karo), `git pull` (update lo), `git push origin main` (GitHub par bhejo).",
    },
    {
        "title": "Professional Client Reply Templates",
        "tags": "client message reply email whatsapp polite business follow up quote price",
        "en": "Polite client templates:\n- Acknowledge: \"Hello! Thank you for reaching out. We've received your request and will review it shortly.\"\n- Follow-up: \"Hi, just checking in regarding our previous discussion. Let me know if you need anything else.\"\n- Quote: \"Thanks for your inquiry! Could you share the scope and timeline so I can send an accurate quote?\"",
        "hi": "Client ke liye polite templates:\n- Acknowledge: \"Hello! Thank you for messaging. Humne aapki request samajh li hai, jald update denge.\"\n- Follow-up: \"Hi, pichli baat par follow-up kar raha hoon. Koi aur help chahiye to batayein.\"\n- Price/Quote: \"Inquiry ke liye thanks! Apni exact requirement batayein taaki accurate estimate bhej sakein.\"",
    },
    {
        "title": "AI / Machine Learning Basics",
        "tags": "ai ml artificial intelligence neural network model training dataset prompt",
        "en": "SHADOW's built-in engine uses local retrieval (BM25 token scoring), owner-teachable memory, rule-based intent routing, and curated knowledge — zero external dependencies. Cloud LLMs (optional) use large pretrained transformers over the internet.",
        "hi": "SHADOW ka apna built-in AI engine local BM25 memory search, tumhare sikhaye hue data (`yaad rakh ...` / `seekh lo ...`), smart intent understanding, aur offline knowledge base se chalta hai — bina kisi external app ke!",
    },
    {
        "title": "Android APK & Permissions",
        "tags": "android apk build permission microphone notification install companion",
        "en": "An Android APK bundles compiled DEX bytecode, resources, and a manifest signed with v2/v3 APK signatures. Sensitive permissions (microphone, notifications, SMS) always require explicit user consent.",
        "hi": "Android APK me Java/DEX code, icons/UI, aur Manifest hota hai jo v2/v3 signature se verify hota hai. Microphone aur Notifications jaise permissions hamesha user ki permission se hi milte hain.",
    },
    {
        "title": "Study & Productivity Planning",
        "tags": "plan schedule study routine productivity focus goal checklist pomodoro",
        "en": "Effective daily plan:\n1. Pick 3 top priorities.\n2. Work in 25-min focus sprints (5-min break).\n3. Review progress at night & log next-day tasks with `yaad rakh task: ...`.",
        "hi": "Best daily plan:\n1. Sirf 3 main kaam chuno.\n2. 25 minute focus + 5 minute break (Pomodoro).\n3. Raat ko review karo aur agle din ke kaam `yaad rakh task: ...` karke save kar lo.",
    },
    {
        "title": "SQLite Database Basics",
        "tags": "sqlite sql database table query insert select backup",
        "en": "SQLite stores an entire SQL database in a single local file (no server needed). Use `SELECT`, `INSERT`, `UPDATE`, `DELETE`, and enable WAL mode for safe concurrent reads/writes.",
        "hi": "SQLite ek single local file me pura database save karta hai (Termux/Android ke liye perfect). SHADOW apni memory, chats, aur training data SQLite me safe rakhta hai.",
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
    "news today", "aaj ki news", "score", "match score", "flight status", "live price",
    "gold rate", "petrol price", "cricket score",
)


def _tokenize(text: str) -> list[str]:
    return [t.lower() for t in _WORD_RE.findall(text or "") if len(t) >= 2 and t.lower() not in _STOPWORDS]


def _bm25_rank(query: str, docs: list[tuple[str, str, dict]], top_k: int = 3) -> list[tuple[float, dict]]:
    """Pure-stdlib BM25 ranking over (title, body, payload) tuples."""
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
        if score > 0.25:
            scored.append((score, payload))
    scored.sort(key=lambda item: item[0], reverse=True)
    return scored[:top_k]


def _maybe_learn(text: str, is_hi: bool) -> str | None:
    """Allow owner to teach SHADOW directly from chat or terminal."""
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
                if is_hi:
                    return (
                        f"Seekh liya! Maine ye memory me save kar diya hai (Owner approval queue me):\n\"{fact}\"\n"
                        "Approve karne ke liye **Train & Memory** kholo ya terminal me `memory` likho."
                        if created else f"Ye baat pehle se meri memory me hai: \"{fact}\""
                    )
                return (
                    f"Saved to pending memory for your approval:\n\"{fact}\"\n"
                    "Approve it in **Train & Memory** so I can recall it automatically."
                    if created else f"I already have this stored in memory: \"{fact}\""
                )
            else:
                title = fact[:55] + ("..." if len(fact) > 55 else "")
                rec = add_train_record(title=title, content=fact, kind="example", tags="chat_learned", source_file="terminal")
                if is_hi:
                    return f"Done! Maine apna OWN brain update kar liya (Train record #{rec['id']}): \"{fact}\""
                return f"Learned! Saved to SHADOW's local knowledge (Train record #{rec['id']}): \"{fact}\""
    return None


def _handle_conversation(text: str, lang_code: str) -> str | None:
    low = text.strip().lower().rstrip("?!.")
    is_hi = lang_code in ("hi", "hi-latn", "ur", "ur-latn")

    if re.match(r"^(hi|hello|hey|yo|hii+|salam|assalam\s*alaikum|namaste|namaskar|hola)(\s+(shadow|ai|bhai|boss|sir))?$", low):
        if lang_code == "hi":
            return "नमस्ते! मैं SHADOW हूँ — तुम्हारा अपना built-in AI असिस्टेंट। बताओ क्या बात करनी है या क्या काम करना है?"
        if lang_code == "ur":
            return "وعلیکم السلام! میں SHADOW ہوں — آپ کا اپنا بلٹ ان AI اسسٹنٹ۔ بتائیں کیسے مدد کروں؟"
        if is_hi:
            return "Hello! Main SHADOW hoon — tumhara apna built-in AI engine. Seedha yahi terminal par baat karo ya koi command chalao (jaise `status`, `help`, `yaad rakh ...`)."
        return "Hello! I'm SHADOW, running on my own built-in AI engine. Ask me anything, teach me with `remember: ...`, or run a command like `status`."

    if any(p in low for p in ("kaise ho", "kaisa hai", "how are you", "kya haal", "what's up", "whats up", "sab theek")):
        if is_hi:
            return "Main bilkul badhiya hoon aur 100% online ready hoon — bina kisi external dependency ke! Tum batao, aaj kya banana ya check karna hai?"
        return "I'm running smoothly on my built-in SHADOW engine and ready to help! What would you like to talk about or check today?"

    if any(p in low for p in ("tum kaun ho", "who are you", "what is your name", "tera naam", "apna intro", "introduce yourself", "about yourself")):
        if is_hi:
            return (
                "Main **SHADOW-CORE-AI v3.4.0** hoon — tumhara khud ka personal AI operating assistant.\n"
                "- Mere paas apna **built-in SHADOW Own Brain** hai (kisi third-party app ki zaroorat nahi).\n"
                "- Main Hinglish, Hindi, Urdu aur English samajhta hoon.\n"
                "- Mujhe seedha terminal se kuch bhi sikha sakte ho: `yaad rakh <baat>` ya `seekh lo <knowledge>`.\n"
                "- System status, math, client reply drafts, security checks aur files sab yahi se chalta hai."
            )
        return (
            "I am **SHADOW-CORE-AI v3.4.0**, your self-hosted personal AI operating assistant.\n"
            "- Powered by the built-in **SHADOW Own Engine** (pure local Python/Java, no external setup required).\n"
            "- Multilingual: English, Hinglish, Hindi, Urdu, and more.\n"
            "- Teach me anytime with `remember: <fact>` or `learn: <note>`.\n"
            "- Also supports terminal commands (`status`, `security`, `devices`, `help`)."
        )

    if any(p in low for p in ("shukriya", "thank you", "thanks", "dhanyavad", "thx", "tysm")):
        return "Welcome! Koi aur kaam ho to seedha yahi batao." if is_hi else "You're welcome! Let me know anytime you need anything else."

    if any(p in low for p in ("bye", "goodbye", "alvida", "khuda hafiz", "good night", "gn")):
        return "Take care! Main hamesha yahin hoon jab wapas aao." if is_hi else "Take care! I'll be right here whenever you return."

    if any(p in low for p in ("joke", "funny", "hasao", "majak")):
        if is_hi:
            return "Ek programmer dukaan par gaya: 'Ek litre doodh dena, aur agar ande milen to 10 le aana.' Woh 10 litre doodh lekar wapas aaya!"
        return "A programmer walked into a store: 'Buy a loaf of bread, and if they have eggs, get a dozen.' They came back with 12 loaves of bread."

    if any(p in low for p in ("motivate", "motivation", "himmat", "inspire", "quote")):
        if is_hi:
            return "Chhote daily steps hi bade systems banate hain. Aaj bas ek kaam poora karo — momentum khud ban jayega!"
        return "Small consistent steps build unstoppable systems. Finish one meaningful thing today and let momentum carry the rest."

    if any(p in low for p in ("what can you do", "kya kar sakte ho", "help me", "features", "capabilities")):
        if is_hi:
            return (
                "Main bina kisi external tool ke ye sab kar sakta hoon:\n"
                "1. Seedha terminal par Hinglish/Hindi/Urdu/English baat karna\n"
                "2. Nayi cheezein seekhna: `yaad rakh <baat>` ya `seekh lo <knowledge>`\n"
                "3. Exact math calculations (`125 * 48`, `(500+18%...)`)\n"
                "4. System status, battery, RAM, disk, security audit (`status`, `security`)\n"
                "5. Coding, Termux, Git, Cybersecurity, Client reply templates batana\n"
                "6. WhatsApp/Instagram/SMS ke liye polite reply drafts banana"
            )
        return (
            "Here is what my built-in SHADOW Own Engine does out of the box:\n"
            "1. Direct multilingual conversation right inside the terminal (English/Hinglish/Hindi/Urdu)\n"
            "2. Learn & recall your own facts: `remember: ...` or `learn: ...`\n"
            "3. Exact safe math calculations (`125 * 48`)\n"
            "4. Real host telemetry & defensive security audits (`status`, `security`)\n"
            "5. Offline knowledge on Python, Termux, Git, Web dev, Cybersecurity, Client replies\n"
            "6. Draft polite WhatsApp/Instagram/SMS responses"
        )

    if any(p in low for p in ("draft", "polite reply", "client ko", "reply likho", "message likho", "write a reply")):
        if is_hi:
            return (
                "Client ke liye ready polite draft:\n"
                "\"Hello! Thank you for reaching out. Humne aapki request samajh li hai aur jald hi aapko complete update denge. Koi aur detail ho to zaroor share karein.\"\n\n"
                "English version:\n"
                "\"Hello! Thank you for reaching out. We have understood your request and will share a complete update shortly. Please feel free to share any additional details.\""
            )
        return (
            "Ready polite reply draft:\n"
            "\"Hello! Thank you for reaching out. We have understood your request and will share a complete update shortly. Please let us know if you have any additional details.\""
        )

    if any(p in low for p in ("whoami", "mera naam kya", "what is my name", "my name")):
        mems = search_memories("naam", limit=3) + search_memories("name", limit=3)
        if mems:
            return f"Tumhari approved memory se mila:\n- {mems[0]['content']}"
        return "Tumhara naam abhi Owner Control ya memory me set nahi hai. Mujhe sikha do: `yaad rakh mera naam <naam>`!" if is_hi else "I don't have your name stored yet. Teach me with `remember: my name is <name>` or set it in Owner Control."

    return None


def generate_own_reply(text: str, memories: list[dict] | None = None,
                       train_docs: list[dict] | None = None,
                       history: list[dict] | None = None) -> dict:
    """Generate a real, truthful response using SHADOW's own built-in engine."""
    cleaned = (text or "").strip()
    lang_info = detect_language(cleaned)
    code = lang_info["code"]
    is_hi = code in ("hi", "hi-latn", "ur", "ur-latn")

    # 1. Check direct teach/learn command first
    learned = _maybe_learn(cleaned, is_hi)
    if learned:
        return {"reply": learned, "confidence": "learned_local", "source": "owner_teaching", "language": lang_info}

    # 2. Conversational responses
    conv = _handle_conversation(cleaned, code)
    if conv:
        return {"reply": conv, "confidence": "built_in_dialogue", "source": "shadow_own_dialogue", "language": lang_info}

    # 3. Live internet-only fact honesty check
    low = cleaned.lower()
    if any(h in low for h in _LIVE_INFO_HINTS):
        msg = (
            "Ye live internet information hai (jaise aaj ka mausam, live price ya score). "
            "Main apne built-in offline engine se bina verified source ke jhoota number nahi bataunga."
            if is_hi else
            "That requires live real-time internet data (weather, prices, news, scores). "
            "Under my truthfulness policy, I won't guess a live value offline."
        )
        return {"reply": msg, "confidence": "honest_unavailable_live", "source": "truthfulness_guard", "language": lang_info}

    # 4. BM25 retrieval across approved owner memory + TRAIN MODE records + built-in knowledge base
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
        top_score, top_item = ranked[0]
        if top_item["kind"] == "memory":
            reply = f"Tumhari saved memory ke mutabik:\n**{top_item['text']}**" if is_hi else f"From your approved memory:\n**{top_item['text']}**"
            src = "memory_bm25"
        elif top_item["kind"] == "train":
            reply = f"**{top_item['title']}**\n{top_item['text']}"
            src = "train_bm25"
        else:
            reply = f"**{top_item['title']}**\n{top_item['text']}"
            src = "builtin_kb_bm25"
        if len(ranked) > 1 and ranked[1][0] >= top_score * 0.65:
            second = ranked[1][1]
            reply += f"\n\nRelated ({second['title']}): {second['text'][:240]}"
        return {"reply": reply, "confidence": "retrieved_local", "source": src, "language": lang_info}

    # 5. Context-aware honest fallback (ZERO Ollama nagging!)
    last_user = ""
    if history:
        for h in reversed(history):
            if h.get("role") == "user" and h.get("content", "").strip() != cleaned:
                last_user = h["content"].strip()[:80]
                break

    if is_hi:
        extra = f"\n(Pichli baat context: \"{last_user}\")" if last_user else ""
        reply = (
            f"Maine samjha: \"{cleaned[:120]}\".{extra}\n"
            "Mere built-in offline knowledge me iska exact answer abhi nahi hai — main jhoota ya guess answer nahi dunga.\n"
            "Tum mujhe iska answer sikha sakte ho: `seekh lo <sahi jawab>` — agli baar se main khud yaad karke jawab dunga!\n"
            "Ya system command chalao: `status`, `help`, `memory`, `security`."
        )
    else:
        extra = f"\n(Previous context: \"{last_user}\")" if last_user else ""
        reply = (
            f"I read your message: \"{cleaned[:120]}\".{extra}\n"
            "I don't have an exact verified answer for that in my built-in local knowledge yet, so I won't make one up.\n"
            "Teach me once with `learn: <answer>` (or `remember: <fact>`) and I'll recall it next time!\n"
            "You can also run commands directly here: `status`, `help`, `memory`, `security`."
        )
    return {"reply": reply, "confidence": "honest_unknown_local", "source": "shadow_own_engine", "language": lang_info}
