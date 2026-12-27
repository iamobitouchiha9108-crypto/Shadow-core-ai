"""Truthful, multilingual AI brain with short/long-term memory, document parsing, and real LLM connectors."""

from datetime import datetime, timezone
from pathlib import Path
import ast
import base64
import json
import operator
import re
import struct
import urllib.error
import urllib.request

from . import config
from .database import audit, db_session, get_permission, get_secret, get_setting, set_setting
from .defense import read_system_telemetry
from .language import detect_language, language_name
from .master_prompt import read_master_prompt
from .memory import relevant_memories, search as search_memories
from .train_mode import relevant_records as relevant_training

_SAFE_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}


def safe_eval_math(expr: str):
    """Safely evaluate basic arithmetic expressions without eval()."""
    cleaned = expr.strip()
    if len(cleaned) > 120 or not re.match(r"^[0-9\.\+\-\*/%\(\)\s\^]+$", cleaned):
        return None
    cleaned = cleaned.replace("^", "**")
    try:
        tree = ast.parse(cleaned, mode="eval")
    except SyntaxError:
        return None

    def _eval(node):
        if isinstance(node, ast.Expression):
            return _eval(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return node.value
        if isinstance(node, ast.BinOp) and type(node.op) in _SAFE_OPS:
            left, right = _eval(node.left), _eval(node.right)
            if isinstance(node.op, ast.Pow) and abs(right) > 1000:
                raise ValueError("Exponent too large.")
            return _SAFE_OPS[type(node.op)](left, right)
        if isinstance(node, ast.UnaryOp) and type(node.op) in _SAFE_OPS:
            return _SAFE_OPS[type(node.op)](_eval(node.operand))
        raise ValueError("Unsupported expression")

    try:
        result = _eval(tree)
        if isinstance(result, float) and result.is_integer():
            return int(result)
        return round(result, 8) if isinstance(result, float) else result
    except Exception:
        return None


def inspect_uploaded_file(filename: str, raw_bytes: bytes) -> dict:
    """Extract safe real text or metadata from uploaded documents/images."""
    safe_name = Path(filename or "upload.bin").name[:120]
    ext = Path(safe_name).suffix.lower()
    size = len(raw_bytes)
    text_exts = {".txt", ".md", ".csv", ".json", ".jsonl", ".py", ".log", ".xml", ".html", ".htm", ".yaml", ".yml", ".ini", ".cfg"}
    img_exts = {".png", ".jpg", ".jpeg", ".gif", ".webp"}

    if ext in text_exts:
        text = raw_bytes.decode("utf-8", errors="replace")
        return {
            "filename": safe_name,
            "kind": "text",
            "size_bytes": size,
            "chars": len(text),
            "preview": text[:4000],
            "note": f"Loaded {len(text)} characters of text from {safe_name}.",
        }
    if ext in img_exts:
        dims = _read_image_dimensions(raw_bytes)
        return {
            "filename": safe_name,
            "kind": "image",
            "size_bytes": size,
            "dimensions": dims,
            "base64_prefix": base64.b64encode(raw_bytes).decode("ascii") if size <= 2_000_000 else "",
            "note": "Image metadata extracted. Full visual understanding requires a vision-capable configured AI provider.",
        }
    if ext == ".pdf":
        # Honest stdlib notice: no PDF parser dependency installed
        ascii_strings = re.findall(rb"[A-Za-z0-9 ,.:;\-_/\(\)]{8,}", raw_bytes[:50000])
        sample = " ".join(s.decode("latin-1", errors="ignore") for s in ascii_strings[:40])
        return {
            "filename": safe_name,
            "kind": "pdf",
            "size_bytes": size,
            "preview": sample[:1500],
            "note": "Basic PDF header/text fragments read with stdlib only. Compressed PDF streams require 'pypdf' or 'pdfplumber' for complete extraction.",
        }
    return {
        "filename": safe_name,
        "kind": "binary",
        "size_bytes": size,
        "preview": "",
        "note": f"Unsupported binary format ({ext or 'unknown'}). Only metadata was recorded.",
    }


def _read_image_dimensions(data: bytes) -> str:
    try:
        if data[:8] == b"\x89PNG\r\n\x1a\n" and len(data) >= 24:
            w, h = struct.unpack(">II", data[16:24])
            return f"{w}x{h}"
        if data[:6] in (b"GIF87a", b"GIF89a") and len(data) >= 10:
            w, h = struct.unpack("<HH", data[6:10])
            return f"{w}x{h}"
        if data[:2] == b"\xff\xd8":
            i = 2
            while i + 9 < len(data):
                if data[i] != 0xFF:
                    break
                marker = data[i + 1]
                if marker in (0xC0, 0xC1, 0xC2):
                    h, w = struct.unpack(">HH", data[i + 5:i + 9])
                    return f"{w}x{h}"
                seg_len = struct.unpack(">H", data[i + 2:i + 4])[0]
                i += 2 + seg_len
    except Exception:
        pass
    return "unknown"


def get_ai_config() -> dict:
    provider = get_setting("ai_provider", "local_assistant")
    return {
        "provider": provider,
        "model": get_setting("ai_model", "shadow-local-v3"),
        "base_url": get_setting("ai_base_url", ""),
        "temperature": float(get_setting("ai_temperature", "0.3") or "0.3"),
        "truthfulness_strict": get_setting("ai_truthfulness_strict", "1") == "1",
        "external_permission_enabled": get_permission("ai.external_provider"),
        "has_openai_key": bool(get_secret("ai_api_key")),
        "has_gemini_key": bool(get_secret("gemini_api_key")),
        "available_providers": [
            {"id": "local_assistant", "name": "Local Offline Assistant (Built-in)", "requires_internet": False},
            {"id": "ollama", "name": "Ollama (Local LLM Server)", "requires_internet": False},
            {"id": "openai_compatible", "name": "OpenAI-Compatible API (OpenAI/Groq/OpenRouter/LM Studio)", "requires_internet": True},
            {"id": "gemini", "name": "Google Gemini API", "requires_internet": True},
        ],
    }


def update_ai_config(provider: str | None = None, model: str | None = None,
                     base_url: str | None = None, temperature: float | None = None,
                     truthfulness_strict: bool | None = None) -> dict:
    valid_providers = {"local_assistant", "ollama", "openai_compatible", "gemini"}
    if provider is not None:
        if provider not in valid_providers:
            raise ValueError(f"Unsupported provider. Choose from: {', '.join(sorted(valid_providers))}")
        set_setting("ai_provider", provider)
    if model is not None:
        set_setting("ai_model", str(model).strip()[:100])
    if base_url is not None:
        url = str(base_url).strip()
        if url and not (url.startswith("http://") or url.startswith("https://")):
            raise ValueError("Base URL must start with http:// or https://")
        set_setting("ai_base_url", url[:240])
    if temperature is not None:
        t = max(0.0, min(float(temperature), 1.5))
        set_setting("ai_temperature", f"{t:.2f}")
    if truthfulness_strict is not None:
        set_setting("ai_truthfulness_strict", "1" if truthfulness_strict else "0")
    audit("ai_config_updated", f"provider={get_setting('ai_provider')} model={get_setting('ai_model')}", actor="owner")
    return get_ai_config()


def create_conversation(title: str = "New Conversation", channel: str = "chat",
                        language: str = "en", contact_name: str = "",
                        contact_handle: str = "", category: str = "general") -> dict:
    with db_session() as db:
        cur = db.execute(
            "INSERT INTO conversations(title, channel, language, contact_name, contact_handle, category) "
            "VALUES(?,?,?,?,?,?)",
            ((title or "New Conversation")[:120], channel[:30], language[:16],
             contact_name[:80], contact_handle[:120], category[:40]),
        )
        cid = cur.lastrowid
        row = db.execute("SELECT * FROM conversations WHERE id=?", (cid,)).fetchone()
    return dict(row)


def list_conversations(channel: str = "", query: str = "", limit: int = 50) -> list[dict]:
    limit = max(1, min(int(limit), 200))
    clauses = []
    params = []
    if channel:
        clauses.append("c.channel=?")
        params.append(channel)
    if query:
        clauses.append("(c.title LIKE ? OR c.contact_name LIKE ? OR EXISTS (SELECT 1 FROM messages m WHERE m.conversation_id=c.id AND m.content LIKE ?))")
        like = f"%{query}%"
        params.extend([like, like, like])
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    params.append(limit)
    with db_session() as db:
        rows = db.execute(
            f"SELECT c.*, (SELECT content FROM messages m WHERE m.conversation_id=c.id ORDER BY m.id DESC LIMIT 1) AS last_message, "
            f"(SELECT COUNT(*) FROM messages m WHERE m.conversation_id=c.id) AS message_count "
            f"FROM conversations c {where} ORDER BY c.updated_at DESC, c.id DESC LIMIT ?",
            params,
        ).fetchall()
    return [dict(r) for r in rows]


def get_messages(conversation_id: int, limit: int = 100) -> list[dict]:
    with db_session() as db:
        rows = db.execute(
            "SELECT * FROM messages WHERE conversation_id=? ORDER BY id ASC LIMIT ?",
            (int(conversation_id), max(1, min(int(limit), 500))),
        ).fetchall()
    return [dict(r) for r in rows]


def add_message(conversation_id: int, role: str, content: str, sender: str = "",
                language: str = "en", translated_content: str = "", media_info: str = "",
                status: str = "delivered", metadata: dict | None = None) -> dict:
    with db_session() as db:
        cur = db.execute(
            "INSERT INTO messages(conversation_id, role, sender, content, language, translated_content, media_info, status, metadata_json) "
            "VALUES(?,?,?,?,?,?,?,?,?)",
            (int(conversation_id), role[:20], sender[:80], content, language[:16],
             translated_content, media_info[:400], status[:30], json.dumps(metadata or {})),
        )
        mid = cur.lastrowid
        db.execute(
            "UPDATE conversations SET updated_at=CURRENT_TIMESTAMP, language=? WHERE id=?",
            (language[:16], int(conversation_id)),
        )
        row = db.execute("SELECT * FROM messages WHERE id=?", (mid,)).fetchone()
    return dict(row)


def _detect_intent(text: str) -> dict:
    low = (text or "").lower()
    if any(k in low for k in ("whatsapp", "wa ")) and any(k in low for k in ("padh", "read", "jawab", "reply", "bhej", "send", "message", "msg", "client")):
        return {"intent": "whatsapp_reply", "summary": "Owner requested WhatsApp message review/reply draft."}
    if "instagram" in low or "insta" in low or " ig " in f" {low} ":
        if any(k in low for k in ("dm", "message", "reply", "jawab", "padh", "read")):
            return {"intent": "instagram_reply", "summary": "Owner requested Instagram DM review/reply draft."}
    if "sms" in low and any(k in low for k in ("read", "padh", "reply", "send", "bhej", "jawab")):
        return {"intent": "sms_action", "summary": "Owner requested SMS review or reply draft."}
    if any(k in low for k in ("battery", "charge", "ram", "memory usage", "disk", "uptime", "system health", "status", "health")):
        return {"intent": "system_status", "summary": "System telemetry/status query."}
    if any(k in low for k in ("diagnostic", "security check", "audit", "defence", "defense")):
        return {"intent": "diagnostics", "summary": "Security diagnostics query."}
    if any(k in low for k in ("remember", "yaad rakh", "memory search")):
        return {"intent": "memory_query", "summary": "Memory recall or proposal."}
    if any(k in low for k in ("translate", "anuvad", "tarjuma")):
        return {"intent": "translate", "summary": "Translation request."}
    if any(k in low for k in ("call", "phone")) and any(k in low for k in ("history", "log", "screen", "incoming")):
        return {"intent": "call_info", "summary": "Call status/history request."}
    return {"intent": "general", "summary": "General conversation."}


def _build_system_prompt(memories: list[dict], train_docs: list[dict], lang_info: dict) -> str:
    mp = read_master_prompt()
    constitution = mp.get("content", "")[:2200]
    mem_block = "\n".join(f"- [{m['category']}] {m['content']}" for m in memories) or "- (none)"
    train_block = "\n".join(f"- [{t['kind']}] {t['title']}: {t['content'][:400]}" for t in train_docs) or "- (none)"
    return (
        f"{constitution}\n\n"
        "Strict Response Rules:\n"
        "- Reply truthfully. Never invent facts, tool executions, messages sent, or external data.\n"
        "- If unsure or lacking access to live data/tools, say so clearly.\n"
        f"- Default reply language: {lang_info['name']} ({lang_info['code']}).\n"
        "- Keep responses concise, structured, and helpful.\n\n"
        f"Approved Owner Memory:\n{mem_block}\n\n"
        f"Relevant TRAIN MODE Context:\n{train_block}\n"
    )


def _call_json_http(url: str, payload: dict, headers: dict, timeout: int = 35) -> dict:
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _generate_with_provider(prompt: str, history: list[dict], system_prompt: str,
                            attachment: dict | None = None) -> tuple[str | None, dict]:
    cfg = get_ai_config()
    provider = cfg["provider"]
    model = cfg["model"]
    temp = cfg["temperature"]

    if provider == "ollama":
        base = (cfg["base_url"] or "http://127.0.0.1:11434").rstrip("/")
        url = f"{base}/api/chat"
        msgs = [{"role": "system", "content": system_prompt}]
        for h in history[-10:]:
            if h["role"] in ("user", "assistant"):
                msgs.append({"role": h["role"], "content": h["content"]})
        msgs.append({"role": "user", "content": prompt})
        try:
            data = _call_json_http(
                url,
                {"model": model or "llama3.2", "messages": msgs, "stream": False, "options": {"temperature": temp}},
                {"Content-Type": "application/json"},
                timeout=45,
            )
            reply = data.get("message", {}).get("content", "").strip()
            if reply:
                return reply, {"provider": "ollama", "model": model, "mode": "offline", "verified": True}
        except Exception as exc:
            return None, {"provider": "ollama", "error": f"Ollama unreachable at {base}: {exc}", "mode": "offline"}

    elif provider == "openai_compatible":
        if not get_permission("ai.external_provider"):
            # Allow loopback LM Studio / vLLM even without external permission
            base = (cfg["base_url"] or "").lower()
            is_local = base.startswith("http://127.0.0.1") or base.startswith("http://localhost")
            if not is_local:
                return None, {"provider": provider, "error": "Permission 'ai.external_provider' is disabled in Owner Control Panel."}
        api_key = get_secret("ai_api_key")
        base = (cfg["base_url"] or "https://api.openai.com/v1").rstrip("/")
        if not api_key and not (base.startswith("http://127.0.0.1") or base.startswith("http://localhost")):
            return None, {"provider": provider, "error": "No encrypted API key saved under secret 'ai_api_key'."}
        url = f"{base}/chat/completions"
        headers = {"Content-Type": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        msgs = [{"role": "system", "content": system_prompt}]
        for h in history[-10:]:
            if h["role"] in ("user", "assistant"):
                msgs.append({"role": h["role"], "content": h["content"]})
        msgs.append({"role": "user", "content": prompt})
        try:
            data = _call_json_http(
                url,
                {"model": model or "gpt-4o-mini", "messages": msgs, "temperature": temp},
                headers,
                timeout=45,
            )
            reply = data["choices"][0]["message"]["content"].strip()
            return reply, {"provider": provider, "model": model, "mode": "online", "verified": True}
        except Exception as exc:
            return None, {"provider": provider, "error": f"OpenAI-compatible request failed: {exc}", "mode": "online"}

    elif provider == "gemini":
        if not get_permission("ai.external_provider"):
            return None, {"provider": "gemini", "error": "Permission 'ai.external_provider' is disabled in Owner Control Panel."}
        api_key = get_secret("gemini_api_key")
        if not api_key:
            return None, {"provider": "gemini", "error": "No encrypted API key saved under secret 'gemini_api_key'."}
        gem_model = model if model and "shadow-local" not in model else "gemini-2.0-flash"
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{gem_model}:generateContent?key={api_key}"
        contents = []
        for h in history[-10:]:
            if h["role"] in ("user", "assistant"):
                contents.append({
                    "role": "user" if h["role"] == "user" else "model",
                    "parts": [{"text": h["content"]}],
                })
        user_parts = [{"text": prompt}]
        if attachment and attachment.get("kind") == "image" and attachment.get("base64_prefix"):
            ext = Path(attachment["filename"]).suffix.lower().lstrip(".")
            mime = "image/jpeg" if ext == "jpg" else f"image/{ext}"
            user_parts.append({"inline_data": {"mime_type": mime, "data": attachment["base64_prefix"]}})
        contents.append({"role": "user", "parts": user_parts})
        try:
            data = _call_json_http(
                url,
                {
                    "system_instruction": {"parts": [{"text": system_prompt}]},
                    "contents": contents,
                    "generationConfig": {"temperature": temp},
                },
                {"Content-Type": "application/json"},
                timeout=45,
            )
            reply = data["candidates"][0]["content"]["parts"][0]["text"].strip()
            return reply, {"provider": "gemini", "model": gem_model, "mode": "online", "verified": True}
        except Exception as exc:
            return None, {"provider": "gemini", "error": f"Gemini API request failed: {exc}", "mode": "online"}

    return None, {"provider": "local_assistant", "model": "shadow-local-v3", "mode": "offline"}


def _local_truthful_reply(text: str, lang_info: dict, intent_info: dict,
                          memories: list[dict], train_docs: list[dict],
                          attachment: dict | None, provider_error: str = "") -> str:
    code = lang_info["code"]
    is_hi = code in ("hi", "hi-latn", "ur", "ur-latn")
    intent = intent_info["intent"]
    notes = []

    if provider_error:
        notes.append(f"[Provider notice: {provider_error} — fell back to honest local offline assistant.]")

    # 1. Safe arithmetic check
    math_candidate = re.sub(r"^(calculate|calc|what is|kitna hai|hisaab)\s+", "", text.strip(), flags=re.I).rstrip("?=")
    math_val = safe_eval_math(math_candidate)
    if math_val is not None:
        return f"Verified calculation: `{math_candidate}` = **{math_val}**" + ("\n\n" + "\n".join(notes) if notes else "")

    # 2. Time/date queries
    low = text.lower()
    if any(k in low for k in ("what time", "current time", "date today", "samay", "waqt", "aaj ki date", "aaj kya tarikh")):
        now = datetime.now(timezone.utc)
        return f"Current server UTC time (verified): **{now.strftime('%Y-%m-%d %H:%M:%S UTC')}**" + ("\n\n" + "\n".join(notes) if notes else "")

    # 3. System status & telemetry
    if intent == "system_status":
        t = read_system_telemetry()
        bat = f"{t['battery']['percent']}% ({t['battery']['status']})" if t["battery"] else "unavailable on this host"
        mem = f"{t['mem_used_percent']}% used" if t["mem_used_percent"] is not None else "unavailable"
        load = str(t["load_avg"]) if t["load_avg"] is not None else "unavailable"
        return (
            "Verified local host telemetry:\n"
            f"- Hostname: `{t['hostname']}` ({t['os']} {t['release']})\n"
            f"- Python: `{t['python']}` | CPUs: {t['cpu_count']} | Load: `{load}`\n"
            f"- Memory: {mem}\n"
            f"- Disk used: {t['disk_used_percent']}% ({round(t['disk_free_bytes'] / (1024**3), 2)} GB free)\n"
            f"- Battery: {bat}\n"
            f"- Uptime: {t['uptime_seconds']}s"
        )

    # 4. Attachment summary
    if attachment:
        preview = (attachment.get("preview") or "")[:600]
        return (
            f"I received attachment `{attachment['filename']}` ({attachment['kind']}, {attachment['size_bytes']} bytes).\n"
            f"Note: {attachment['note']}\n"
            + (f"\nPreview:\n```\n{preview}\n```" if preview else "")
            + "\n\nFor deeper analysis or image vision, configure Ollama or an external AI provider in Owner Settings."
        )

    # 5. Communication intent guidance (never fakes sending!)
    if intent == "whatsapp_reply":
        if is_hi:
            msg = (
                "Samajh gaya — aap WhatsApp message check/reply karna chahte hain.\n"
                "Honest status: Main bina authorization aur configured official API ke WhatsApp message khud send nahi karunga.\n"
                "Aap **Communications → WhatsApp** section me jaakar conversation import/review karein aur draft prepare karein; "
                "ya agar WhatsApp Business Cloud API configured hai toh owner approval ke baad reply send hoga."
            )
        else:
            msg = (
                "Understood — you asked to read/reply to a WhatsApp message.\n"
                "Honest status: No message was sent yet. Open **Communications → WhatsApp** to inspect accessible messages, "
                "generate a reply draft, and approve sending (via official WhatsApp Business API or manual `wa.me` handoff)."
            )
        return msg + ("\n\n" + "\n".join(notes) if notes else "")

    if intent == "instagram_reply":
        return (
            "Honest status: No Instagram message was read or sent from this chat command.\n"
            "Open **Communications → Instagram** to manage authorized DM drafts or configure the official Meta Instagram Messaging API."
            + ("\n\n" + "\n".join(notes) if notes else "")
        )

    if intent == "sms_action":
        return (
            "Honest status: No SMS was sent.\n"
            "SMS reading/sending requires **Termux API (`termux-sms-list` / `termux-sms-send`)** or a paired Android companion with granted SMS permissions. Open **Communications → SMS & Calls**."
        )

    # 6. Memory / Train context hits
    if memories or train_docs:
        lines = []
        if is_hi:
            lines.append("Local offline mode me main sirf verified local data aur approved memory/training records se jawab de sakta hoon:")
        else:
            lines.append("Running in **local offline mode** — here is verified matching context from your approved memory and TRAIN MODE records:")
        for m in memories[:3]:
            lines.append(f"- **Memory [{m['category']}]:** {m['content']}")
        for d in train_docs[:3]:
            lines.append(f"- **Train [{d['kind']}] {d['title']}:** {d['content'][:240]}")
        lines.append("\nNote: For open-ended reasoning or natural multilingual generation, configure **Ollama** (offline) or an API provider in **Owner Settings → AI Model**.")
        if notes:
            lines.extend(["", *notes])
        return "\n".join(lines)

    # 7. Honest default response
    if code == "hi":
        base = (
            "मैं अभी **Local Offline Assistant** मोड में हूँ और मेरे पास अभी कोई बाहरी AI मॉडल (Ollama/OpenAI/Gemini) कनेक्ट नहीं है।\n"
            "इसलिए मैं गलत या काल्पनिक जानकारी नहीं दूँगा। आप मुझसे ये वास्तविक काम कर सकते हैं:\n"
            "- सिस्टम स्टेटस, बैटरी, डिस्क, मेमोरी और डायग्नोस्टिक्स चेक करना\n"
            "- सुरक्षित गणितीय गणना (जैसे `125 * 48`)\n"
            "- सेव की गई मेमोरी और TRAIN MODE दस्तावेज़ खोजना\n"
            "- फ़ाइल अपलोड करके टेक्स्ट/मेटाडेटा पढ़ना\n"
            "- WhatsApp / Instagram / SMS के लिए ड्राफ्ट तैयार करना\n\n"
            "पूर्ण AI बातचीत और अनुवाद के लिए **Owner Control Panel → AI Model** में Ollama (लोकल) या API प्रदाता सेट करें।"
        )
    elif code in ("hi-latn", "ur-latn"):
        base = (
            "Main abhi **Local Offline Mode** mein hoon (koi local Ollama ya external LLM API configured nahi hai).\n"
            "Truthfulness rule ke mutabik main bina jaankari ke koi fake answer nahi banaunga.\n"
            "Abhi main ye real kaam kar sakta hoon:\n"
            "- System status, RAM, disk, battery check karna (`system status`)\n"
            "- Accurate math calculations (e.g., `250 * 18`)\n"
            "- Approved memory aur TRAIN MODE records search karna\n"
            "- Uploaded files ka text/metadata padhna\n"
            "- WhatsApp / Instagram / SMS reply drafts prepare karna\n\n"
            "Advanced multilingual AI responses ke liye **Owner Control Panel → AI Model** me Ollama ya API provider configure karein."
        )
    elif code == "ur":
        base = (
            "میں اس وقت **لوکل آف لائن اسسٹنٹ** موڈ میں ہوں اور کوئی بیرونی یا لوکل AI ماڈل (Ollama/OpenAI/Gemini) منسلک نہیں ہے۔\n"
            "دیانتداری کے اصول کے تحت میں فرضی جواب نہیں دوں گا۔ آپ سسٹم اسٹیٹس، حساب، محفوظ میموری، فائلیں اور پیغام کے ڈرافٹس استعمال کر سکتے ہیں۔"
        )
    else:
        base = (
            "I am currently running in **Local Offline Assistant** mode without an attached LLM (Ollama, OpenAI-compatible API, or Gemini).\n"
            "Under SHADOW's truthfulness policy, I won't guess or invent an answer I cannot verify.\n"
            "Right now I can perform real verified tasks:\n"
            "- System telemetry & security diagnostics (`system status`)\n"
            "- Safe exact calculations (e.g., `125 * 48`)\n"
            "- Search approved long-term memory & TRAIN MODE records\n"
            "- Read uploaded text/code/image metadata\n"
            "- Draft authorized WhatsApp, Instagram, and SMS replies\n\n"
            "To enable full reasoning & natural multilingual replies, configure **Ollama** (local offline) or an API provider in **Owner Control Panel → AI Model**."
        )
    return base + ("\n\n" + "\n".join(notes) if notes else "")


def chat(message: str, conversation_id: int | None = None,
         attachment_name: str = "", attachment_b64: str = "",
         source: str = "chat") -> dict:
    text = (message or "").strip()
    if not text and not attachment_b64:
        raise ValueError("Message cannot be empty.")

    attachment = None
    if attachment_b64:
        try:
            raw = base64.b64decode(attachment_b64)
            if len(raw) > 3 * 1024 * 1024:
                raise ValueError("Attachment exceeds 3 MB limit.")
            attachment = inspect_uploaded_file(attachment_name or "file.txt", raw)
        except Exception as exc:
            raise ValueError(f"Invalid attachment: {exc}")

    lang_info = detect_language(text or attachment_name)
    intent_info = _detect_intent(text)

    if not conversation_id:
        title = (text[:48] + ("..." if len(text) > 48 else "")) if text else f"File: {attachment_name}"
        conv = create_conversation(title=title, channel=source if source in ("chat", "voice") else "chat", language=lang_info["code"])
        conversation_id = conv["id"]

    history = get_messages(conversation_id, limit=20)
    user_msg = add_message(
        conversation_id=conversation_id,
        role="user",
        sender="owner",
        content=text or f"[Uploaded file: {attachment_name}]",
        language=lang_info["code"],
        media_info=json.dumps({k: v for k, v in (attachment or {}).items() if k != "base64_prefix"}) if attachment else "",
    )

    memories = relevant_memories(text, limit=5)
    train_docs = relevant_training(text, limit=4)
    system_prompt = _build_system_prompt(memories, train_docs, lang_info)

    prompt_for_llm = text
    if attachment and attachment.get("preview"):
        prompt_for_llm = f"{text}\n\n[Attached {attachment['filename']}]:\n{attachment['preview'][:3000]}"

    reply_text, meta = _generate_with_provider(prompt_for_llm, history, system_prompt, attachment=attachment)
    if reply_text is None:
        provider_error = meta.get("error", "")
        reply_text = _local_truthful_reply(text, lang_info, intent_info, memories, train_docs, attachment, provider_error=provider_error)
        meta["fallback_used"] = True
        meta["confidence"] = "verified_local" if intent_info["intent"] in ("system_status",) else "limited_offline"
    else:
        meta["fallback_used"] = False
        meta["confidence"] = "llm_generated_verify_critical_facts"

    meta["detected_language"] = lang_info
    meta["intent"] = intent_info
    meta["memory_hits"] = len(memories)
    meta["training_hits"] = len(train_docs)
    meta["truthfulness_policy"] = "strict" if get_setting("ai_truthfulness_strict", "1") == "1" else "standard"

    assistant_msg = add_message(
        conversation_id=conversation_id,
        role="assistant",
        sender="SHADOW",
        content=reply_text,
        language=lang_info["code"],
        metadata=meta,
    )
    audit("ai_chat", f"conv={conversation_id} lang={lang_info['code']} provider={meta.get('provider')}", actor=source)
    return {
        "conversation_id": conversation_id,
        "user_message": user_msg,
        "assistant_message": assistant_msg,
        "metadata": meta,
        "detected_language": lang_info,
        "intent": intent_info,
    }


def translate_text(text: str, target_language: str) -> dict:
    """Translate using configured LLM provider, or honestly report provider requirement."""
    source_lang = detect_language(text)
    target_name = language_name(target_language)
    prompt = (
        f"Translate the following text accurately into {target_name} ({target_language}). "
        f"Preserve tone and politeness. Return ONLY the translated text.\n\nText:\n{text}"
    )
    reply, meta = _generate_with_provider(prompt, [], "You are an accurate translator. Do not add commentary.")
    if reply:
        return {
            "translated": True,
            "source_language": source_lang,
            "target_language": target_language,
            "target_language_name": target_name,
            "result": reply,
            "provider": meta.get("provider"),
        }
    return {
        "translated": False,
        "source_language": source_lang,
        "target_language": target_language,
        "target_language_name": target_name,
        "result": "",
        "error": meta.get("error") or "Translation requires configuring Ollama (local) or an external AI provider in Owner Settings.",
        "provider": meta.get("provider"),
    }


def draft_reply_from_instruction(incoming_message: str, owner_instruction: str,
                                 target_language: str = "") -> dict:
    """Draft a polite, contextual reply in the recipient's language from owner instructions."""
    incoming_lang = detect_language(incoming_message)
    instr_lang = detect_language(owner_instruction)
    reply_lang = target_language or incoming_lang["code"]
    reply_lang_name = language_name(reply_lang)

    prompt = (
        f"You are drafting a polite, professional customer reply in {reply_lang_name} ({reply_lang}).\n"
        f"Incoming customer message ({incoming_lang['name']}): {incoming_message}\n"
        f"Owner instruction ({instr_lang['name']}): {owner_instruction}\n\n"
        f"Write ONLY the ready-to-send reply in {reply_lang_name}. Keep it warm, honest, and concise."
    )
    reply, meta = _generate_with_provider(prompt, [], "You draft truthful, polite customer responses without inventing promises.")
    if reply:
        return {
            "draft": reply,
            "reply_language": reply_lang,
            "incoming_language": incoming_lang,
            "instruction_language": instr_lang,
            "generated_by": meta.get("provider"),
            "requires_review": True,
        }

    # Honest template fallback clearly labeled as template draft
    if reply_lang.startswith("hi"):
        draft = f"नमस्ते, आपका संदेश मिल गया है। आपकी बात समझ ली गई है। ({owner_instruction})"
    elif reply_lang.startswith("ur"):
        draft = f"السلام علیکم، آپ کا پیغام موصول ہو گیا ہے۔ ہم آپ کی درخواست سمجھ گئے ہیں۔ ({owner_instruction})"
    else:
        draft = (
            "Hello, thank you for reaching out. We have understood your request and will get back to you shortly. "
            f"[Owner note to refine: {owner_instruction}]"
        )
    return {
        "draft": draft,
        "reply_language": reply_lang,
        "incoming_language": incoming_lang,
        "instruction_language": instr_lang,
        "generated_by": "offline_template_draft",
        "warning": meta.get("error") or "No LLM configured; produced an honest template draft for owner review before sending.",
        "requires_review": True,
    }


def summarize_text(text: str, max_sentences: int = 3) -> dict:
    """Summarize text using configured LLM, or honest extractive summary offline."""
    cleaned = (text or "").strip()
    if not cleaned:
        return {"summary": "", "method": "empty"}
    reply, meta = _generate_with_provider(
        f"Summarize this conversation/text factually in 2-4 bullet points:\n\n{cleaned[:6000]}",
        [],
        "Summarize strictly from the provided text. Do not invent details.",
    )
    if reply:
        return {"summary": reply, "method": f"llm:{meta.get('provider')}"}
    lines = [ln.strip() for ln in re.split(r"[\n\.!?]+", cleaned) if len(ln.strip()) > 12]
    picked = lines[:max_sentences] if lines else [cleaned[:220]]
    return {
        "summary": " • ".join(picked),
        "method": "extractive_offline",
        "note": "Offline extractive summary (configure Ollama or API provider for abstractive AI summaries).",
    }
