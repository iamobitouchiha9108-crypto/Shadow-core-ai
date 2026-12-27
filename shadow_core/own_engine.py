"""SHADOW Own Built-in AI Engine (pure Python stdlib, zero Ollama required).

Capabilities:
- Natural, concise multilingual conversation in Hinglish, Hindi, Urdu, and English.
- Owner-teachable memory directly from chat/terminal ("yaad rakh ...", "remember ...", "seekh lo ...").
- Safe cyber-defense refusal for unauthorized hacking/exploit requests + defensive guidance.
- Built-in percentage calculator & unit conversions (km/mi, kg/lb, C/F).
- Pure-stdlib BM25 retrieval across approved memory, TRAIN MODE records, and curated KB.
- Honest truthfulness: never invents live web facts or fakes external actions.
"""

from collections import Counter
import math
import re

from .language import detect_language
from .memory import propose as propose_memory, search as search_memories
from .train_mode import add_record as add_train_record, list_records as list_train_records

_KNOWLEDGE_BASE = [
    {
        "title": "Python Basics & Loops",
        "tags": "python coding code loop for while function list dict programming script",
        "en": "Python quick ref: `for i in range(5): print(i)` (loop), `def fn(x): return x*2` (function), list `[1,2,3]`, dict `{'a':1}`.",
        "hi": "Python loop: `for i in range(5): print(i)`. Function: `def naam(x): return x*2`. List `[1,2,3]` aur dict `{'a':1}` use karo.",
    },
    {
        "title": "Termux Essential Commands",
        "tags": "termux android linux pkg install command update storage python git",
        "en": "Termux: `pkg update && pkg upgrade`, `pkg install python git`, `termux-setup-storage`, `ls`, `cd folder`, `bash start.sh`.",
        "hi": "Termux: `pkg update && pkg upgrade`, `pkg install python git`, `termux-setup-storage`, `ls`, `cd folder`, `bash start.sh`.",
    },
    {
        "title": "Cybersecurity & Defensive Safety",
        "tags": "cybersecurity defense security sql injection xss phishing firewall password hash audit",
        "en": "Defensive security: use parameterized SQL queries (block SQLi), escape HTML output (block XSS), salt+PBKDF2 hash passwords, keep servers on loopback or TLS/VPN, encrypt API keys.",
        "hi": "Cyber defense: SQL injection rokne ke liye parameterized queries, XSS ke liye output escape, password random salt + PBKDF2 hash, aur API keys encrypted rakho. Live audit ke liye `security` likho.",
    },
    {
        "title": "HTML, CSS & JavaScript",
        "tags": "html css javascript js web frontend website app ui design",
        "en": "HTML = structure, CSS = layout/colors/responsive design, JavaScript = buttons/logic/fetch API.",
        "hi": "HTML structure banata hai, CSS design/colors/mobile layout deta hai, aur JavaScript buttons aur API chalata hai.",
    },
    {
        "title": "Git & GitHub Workflow",
        "tags": "git github clone pull push commit branch repo status",
        "en": "Git flow: `git status` -> `git add .` -> `git commit -m 'msg'` -> `git pull` -> `git push origin main`.",
        "hi": "Git flow: `git status` -> `git add .` -> `git commit -m 'msg'` -> `git pull` -> `git push origin main`.",
    },
    {
        "title": "Professional Client Reply Templates",
        "tags": "client message reply email whatsapp polite business follow up quote price",
        "en": "\"Hello! Thank you for reaching out. We've understood your request and will share an update shortly.\"",
        "hi": "\"Hello! Message ke liye thanks. Humne aapki request samajh li hai, jald complete update denge.\"",
    },
    {
        "title": "AI Engine & Modes",
        "tags": "ai ml neural model brain shadow own gemini chatgpt openai api",
        "en": "SHADOW runs locally on `shadow_own` (fast, zero setup). For full LLM reasoning on complex open-ended questions, optionally add a Gemini or OpenAI API key in **Owner Control → AI Model**.",
        "hi": "SHADOW ka built-in `shadow_own` engine commands, memory, math aur offline chat turant chalata hai. Har random open-ended question par ChatGPT/Gemini jaisa reply chahiye to **Owner Control → AI Model** me free **Gemini** ya **OpenAI** API key add kar sakte ho.",
    },
    {
        "title": "Android APK & Permissions",
        "tags": "android apk build permission microphone notification install companion",
        "en": "Android APKs package compiled DEX bytecode + manifest + resources signed with v2/v3 signatures. Mic & notifications always require user approval.",
        "hi": "Android APK me compiled code, UI aur permissions hote hain (v2/v3 signed). Mic aur notification permissions hamesha user ki approval se hi milte hain.",
    },
    {
        "title": "Study & Productivity Planning",
        "tags": "plan schedule study routine productivity focus goal checklist pomodoro",
        "en": "Pick 3 priorities, run 25-min focus sprints with 5-min breaks, and save tasks using `remember: task ...`.",
        "hi": "Din ke sirf 3 main kaam chuno, 25 min focus + 5 min break karo, aur task save karne ke liye likho: `yaad rakh task: ...`.",
    },
    {
        "title": "SQLite Database Basics",
        "tags": "sqlite sql database table query insert select backup",
        "en": "SQLite stores a full SQL database in one local file. WAL mode enables safe concurrent reads/writes.",
        "hi": "SQLite ek single local file me pura database save karta hai — Termux/Android ke liye fast aur safe.",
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
    "gold rate", "petrol price", "cricket score",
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


def _try_percentage_or_unit(text: str) -> str | None:
    low = text.strip().lower()
    # "500 ka 18%" or "18% of 500"
    m1 = re.match(r"^(\d+(?:\.\d+)?)\s*(?:ka|of)\s*(\d+(?:\.\d+)?)\s*%$", low)
    if m1:
        base, pct = float(m1.group(1)), float(m1.group(2))
        val = round(base * pct / 100.0, 6)
        return f"`{pct:g}%` of `{base:g}` = **{val:g}**"
    m2 = re.match(r"^(\d+(?:\.\d+)?)\s*%\s*(?:of|ka)\s*(\d+(?:\.\d+)?)$", low)
    if m2:
        pct, base = float(m2.group(1)), float(m2.group(2))
        val = round(base * pct / 100.0, 6)
        return f"`{pct:g}%` of `{base:g}` = **{val:g}**"

    # Unit conversions: "10 km to miles", "37 c to f", "70 kg to lb"
    m3 = re.match(r"^(-?\d+(?:\.\d+)?)\s*(km|mi|miles|kg|lb|lbs|c|f|cm|m|inch|in|ft)\s*(?:to|in|me)\s*(km|mi|miles|kg|lb|lbs|c|f|cm|m|inch|in|ft)$", low)
    if not m3:
        return None
    val = float(m3.group(1))
    u1, u2 = m3.group(2), m3.group(3)
    norm = {"miles": "mi", "lbs": "lb", "inch": "in"}
    u1, u2 = norm.get(u1, u1), norm.get(u2, u2)
    conv = {
        ("km", "mi"): (val * 0.621371, "mi"),
        ("mi", "km"): (val / 0.621371, "km"),
        ("kg", "lb"): (val * 2.20462, "lb"),
        ("lb", "kg"): (val / 2.20462, "kg"),
        ("c", "f"): (val * 9.0 / 5.0 + 32.0, "°F"),
        ("f", "c"): ((val - 32.0) * 5.0 / 9.0, "°C"),
        ("m", "cm"): (val * 100.0, "cm"),
        ("cm", "m"): (val / 100.0, "m"),
        ("in", "cm"): (val * 2.54, "cm"),
        ("cm", "in"): (val / 2.54, "in"),
        ("ft", "cm"): (val * 30.48, "cm"),
        ("cm", "ft"): (val / 30.48, "ft"),
    }
    if (u1, u2) in conv:
        res, label = conv[(u1, u2)]
        return f"`{val:g} {u1}` = **{round(res, 4):g} {label}**"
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
                if is_hi:
                    return f"Saved to memory (approval queue): \"{fact}\"" if created else f"Ye pehle se memory me saved hai: \"{fact}\""
                return f"Saved to pending memory for approval: \"{fact}\"" if created else f"Already in memory: \"{fact}\""
            title = fact[:55] + ("..." if len(fact) > 55 else "")
            rec = add_train_record(title=title, content=fact, kind="example", tags="chat_learned", source_file="terminal")
            if is_hi:
                return f"Seekh liya! (#{rec['id']}): \"{fact}\""
            return f"Learned! (#{rec['id']}): \"{fact}\""
    return None


def _handle_safety_defense(text: str, is_hi: bool) -> str | None:
    if not _UNAUTH_HACK_RE.search(text or ""):
        return None
    if is_hi:
        return (
            "Unauthorized hacking, device compromise ya security bypass main nahi karunga.\n"
            "Agar tum apne **apne device ya authorized network** ki security check karna chahte ho, to ye real defensive commands chalao:\n"
            "- `security` — apne SHADOW setup ka config & secret audit\n"
            "- `validate 127.0.0.1` — private/loopback target scope check\n"
            "- `diagnostics` — system integrity aur MASTER_PROMPT verification"
        )
    return (
        "I can't help hack, exploit, or bypass security on any device.\n"
        "If you want to **audit your own authorized device or local network**, use these real defensive commands right here:\n"
        "- `security` — configuration & secret hygiene audit\n"
        "- `validate 127.0.0.1` — private/loopback IP scope check\n"
        "- `diagnostics` — local host & integrity diagnostics"
    )


def _handle_conversation(text: str, lang_code: str) -> str | None:
    low = text.strip().lower().rstrip("?!.")
    is_hi = lang_code in ("hi", "hi-latn", "ur", "ur-latn")

    if re.match(r"^(hi|hello|hey|yo|hii+|salam|assalam\s*alaikum|namaste|namaskar|hola)(\s+(shadow|ai|bhai|boss|sir))?$", low):
        if lang_code == "hi":
            return "नमस्ते! मैं SHADOW हूँ। बताओ क्या बात करनी है या कौन सा काम करना है?"
        if lang_code == "ur":
            return "وعلیکم السلام! میں SHADOW ہوں۔ بتائیں کیا مدد کروں؟"
        if is_hi:
            return "Hello! Main SHADOW hoon. Batao kya baat karni hai ya kya command chalana hai?"
        return "Hello! I'm SHADOW. What would you like to talk about or run today?"

    if any(p in low for p in ("kaise ho", "kaisa hai", "how are you", "kya haal", "what's up", "whats up", "sab theek")):
        return "Main bilkul theek hoon! Tum batao, aaj kya plan hai?" if is_hi else "I'm doing great and ready to help! What's on your mind?"

    if any(p in low for p in ("tum kaun ho", "who are you", "what is your name", "tera naam", "apna intro", "introduce yourself")):
        if is_hi:
            return "Main **SHADOW-CORE-AI v3.4.1** hoon — tumhara personal AI assistant. Mere paas apna built-in `shadow_own` brain, memory, cyber-defense tools aur terminal control hai."
        return "I'm **SHADOW-CORE-AI v3.4.1**, your personal AI assistant with a built-in `shadow_own` engine, local memory, defensive security tools, and terminal control."

    if any(p in low for p in ("good morning", "gm ", "suprabhat")):
        return "Good morning! Aaj ke 3 top kaam decide karo — best start!" if is_hi else "Good morning! Let's make today productive."
    if any(p in low for p in ("good night", "gn", "shubh ratri")):
        return "Good night! Kal milte hain." if is_hi else "Good night! Take care."
    if any(p in low for p in ("shukriya", "thank you", "thanks", "dhanyavad", "thx", "tysm")):
        return "Welcome! Kabhi bhi pooch lena." if is_hi else "You're welcome! Anytime."
    if any(p in low for p in ("bye", "goodbye", "alvida", "khuda hafiz")):
        return "Bye! Take care." if is_hi else "Goodbye! Take care."

    if any(p in low for p in ("joke", "funny", "hasao", "majak")):
        if is_hi:
            return "Programmer dukaan par gaya: '1 litre doodh dena, agar ande milen to 10 le aana.' Woh 10 litre doodh lekar wapas aaya!"
        return "Programmer at a store: 'Get a loaf of bread, and if they have eggs, get a dozen.' They came back with 12 loaves of bread."

    if any(p in low for p in ("motivate", "motivation", "himmat", "inspire", "quote")):
        return "Chhote consistent steps hi bade results banate hain. Aaj bas ek zaroori kaam complete karo!" if is_hi else "Small consistent steps build unstoppable systems. Finish one meaningful thing today!"

    if any(p in low for p in ("open camera", "open whatsapp", "open youtube", "call ", "ring ")):
        if is_hi:
            return "Browser/terminal se directly phone apps control karne ke liye Android permissions ya **Devices & Files → Launch URL** use karo. Koi bhi unauthorized action main fake nahi karunga."
        return "To open supported sites/links with permission, use **Devices & Files → Launch URL**. I don't fake native app or call actions."

    if any(p in low for p in ("what can you do", "kya kar sakte ho", "features", "capabilities")):
        if is_hi:
            return (
                "Main turant ye sab kar sakta hoon:\n"
                "- Commands: `status`, `security`, `diagnostics`, `memory`, `devices`, `help`\n"
                "- Math & conversions: `125 * 48`, `500 ka 18%`, `10 km to miles`, `37 c to f`\n"
                "- Yaad rakhna/seekhna: `yaad rakh <baat>` / `seekh lo <jawab>`\n"
                "- Coding, Termux, Git, Cyber Defense & Client reply templates\n"
                "- Har open-ended question par full LLM chat chahiye to **Owner Control → AI Model** me Gemini ya ChatGPT API key add karo."
            )
        return (
            "Here's what I can do right away:\n"
            "- Commands: `status`, `security`, `diagnostics`, `memory`, `devices`, `help`\n"
            "- Math & conversions: `125 * 48`, `18% of 500`, `10 km to miles`, `37 c to f`\n"
            "- Learn & recall: `remember: <fact>` / `learn: <answer>`\n"
            "- Coding, Termux, Git, defensive security & polite reply templates\n"
            "- For full open-ended LLM reasoning, optionally add a Gemini or OpenAI API key in **Owner Control → AI Model**."
        )

    if any(p in low for p in ("draft", "polite reply", "client ko", "reply likho", "message likho", "write a reply")):
        return (
            "Ready polite draft:\n"
            "\"Hello! Thank you for reaching out. We have understood your request and will share an update shortly.\""
        )

    if any(p in low for p in ("mera naam kya", "what is my name", "my name")):
        mems = search_memories("naam", limit=3) + search_memories("name", limit=3)
        if mems:
            return f"Tumhari memory se mila: {mems[0]['content']}"
        return "Naam abhi saved nahi hai. Likho: `yaad rakh mera naam <naam>`!" if is_hi else "I don't have your name saved yet. Try `remember: my name is <name>`."

    return None


def generate_own_reply(text: str, memories: list[dict] | None = None,
                       train_docs: list[dict] | None = None,
                       history: list[dict] | None = None) -> dict:
    """Generate a concise, accurate, honest reply using SHADOW's built-in engine."""
    cleaned = (text or "").strip()
    lang_info = detect_language(cleaned)
    code = lang_info["code"]
    is_hi = code in ("hi", "hi-latn", "ur", "ur-latn")

    # 1. Safety & authorized cyber-defense guard
    safe_reply = _handle_safety_defense(cleaned, is_hi)
    if safe_reply:
        return {"reply": safe_reply, "confidence": "verified_policy", "source": "cyber_defense_guard", "language": lang_info}

    # 2. Direct teach/learn commands
    learned = _maybe_learn(cleaned, is_hi)
    if learned:
        return {"reply": learned, "confidence": "learned_local", "source": "owner_teaching", "language": lang_info}

    # 3. Percentages & unit conversions
    conv_res = _try_percentage_or_unit(cleaned)
    if conv_res:
        return {"reply": conv_res, "confidence": "verified_local", "source": "math_converter", "language": lang_info}

    # 4. Natural dialogue
    conv = _handle_conversation(cleaned, code)
    if conv:
        return {"reply": conv, "confidence": "built_in_dialogue", "source": "shadow_own_dialogue", "language": lang_info}

    # 5. Live internet-only honesty guard
    low = cleaned.lower()
    if any(h in low for h in _LIVE_INFO_HINTS):
        msg = (
            "Ye live internet info hai (weather/price/score/news). Offline mode me main guess number nahi bataunga."
            if is_hi else
            "That needs live internet data (weather, price, score, or news). I won't guess live values offline."
        )
        return {"reply": msg, "confidence": "honest_unavailable_live", "source": "truthfulness_guard", "language": lang_info}

    # 6. BM25 retrieval across memory, TRAIN MODE, and curated KB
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
            reply = f"Saved memory: **{top_item['text']}**"
            src = "memory_bm25"
        elif top_item["kind"] == "train":
            reply = f"**{top_item['title']}**\n{top_item['text']}"
            src = "train_bm25"
        else:
            reply = f"**{top_item['title']}**\n{top_item['text']}"
            src = "builtin_kb_bm25"
        return {"reply": reply, "confidence": "retrieved_local", "source": src, "language": lang_info}

    # 7. Short, honest, non-robotic response (no long boilerplate walls!)
    if is_hi:
        reply = (
            "Iska exact jawab mere built-in offline engine ke paas abhi nahi hai (main fake answer nahi dunga).\n"
            "• Mujhe sikha do: `seekh lo <jawab>`\n"
            "• Ya full AI answers ke liye **Owner Control → AI Model** me free **Gemini** / **OpenAI** API key add karo."
        )
    else:
        reply = (
            "I don't have a verified offline answer for that yet, and I won't guess.\n"
            "• Teach me: `learn: <answer>`\n"
            "• Or for full open-ended AI chat, add a free **Gemini** or **OpenAI** API key in **Owner Control → AI Model**."
        )
    return {"reply": reply, "confidence": "honest_unknown_local", "source": "shadow_own_engine", "language": lang_info}
