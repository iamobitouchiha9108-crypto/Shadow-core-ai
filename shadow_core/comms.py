"""Unified authorized communication assistant for WhatsApp, Instagram, SMS, and Calls."""

from urllib.parse import quote
import json
import urllib.error
import urllib.request

from .brain import add_message, create_conversation, draft_reply_from_instruction, get_messages, list_conversations, summarize_text
from .calls import CallAdapter
from .database import audit, db_session, get_permission, get_secret, get_setting
from .language import detect_language

VALID_CHANNELS = ("whatsapp", "instagram", "sms", "call")
VALID_CATEGORIES = ("inquiry", "urgent", "follow_up", "support", "personal", "general")


def integration_status() -> dict:
    wa_token = bool(get_secret("whatsapp_access_token"))
    wa_phone_id = get_setting("whatsapp_phone_number_id", "")
    ig_token = bool(get_secret("instagram_access_token"))
    ig_user_id = get_setting("instagram_user_id", "")
    call_st = CallAdapter().status()

    return {
        "whatsapp": {
            "official_api_configured": bool(wa_token and wa_phone_id),
            "phone_number_id_set": bool(wa_phone_id),
            "access_token_set": wa_token,
            "send_permission": get_permission("comms.whatsapp_send"),
            "auto_reply_enabled": get_permission("comms.whatsapp_auto_reply"),
            "mode": "official_cloud_api" if (wa_token and wa_phone_id) else "draft_and_manual_handoff",
            "note": (
                "Official WhatsApp Business Cloud API configured."
                if (wa_token and wa_phone_id)
                else "Personal WhatsApp cannot be bypassed. Use authorized webhook/import + draft + manual wa.me handoff, or configure official Meta WhatsApp Business Cloud API."
            ),
        },
        "instagram": {
            "official_api_configured": bool(ig_token and ig_user_id),
            "instagram_user_id_set": bool(ig_user_id),
            "access_token_set": ig_token,
            "send_permission": get_permission("comms.instagram_send"),
            "calling_support": "unavailable (no universal public Instagram call-control API)",
            "mode": "official_graph_api" if (ig_token and ig_user_id) else "draft_and_manual_handoff",
            "note": (
                "Official Instagram Messaging API configured."
                if (ig_token and ig_user_id)
                else "Configure official Meta Instagram Graph API credentials for authorized Business/Creator DMs, or manage drafts manually here."
            ),
        },
        "calls_and_sms": call_st,
    }


def categorize_message(text: str) -> str:
    low = (text or "").lower()
    if any(k in low for k in ("urgent", "asap", "emergency", "immediately", "jaldi", "turant")):
        return "urgent"
    if any(k in low for k in ("price", "cost", "quote", "order", "buy", "hire", "project", "service", "rate", "kitna")):
        return "inquiry"
    if any(k in low for k in ("issue", "error", "problem", "broken", "help", "refund", "support", "not working", "dikkat")):
        return "support"
    if any(k in low for k in ("follow up", "update", "status", "reminder", "kab tak")):
        return "follow_up"
    return "general"


def ingest_incoming_message(channel: str, contact_name: str, contact_handle: str,
                            content: str, conversation_id: int | None = None,
                            source: str = "manual_import") -> dict:
    channel = (channel or "").lower()
    if channel not in VALID_CHANNELS:
        raise ValueError(f"Unsupported channel '{channel}'. Use: {', '.join(VALID_CHANNELS)}")
    content = (content or "").strip()
    if not content:
        raise ValueError("Message content cannot be empty.")

    lang_info = detect_language(content)
    category = categorize_message(content)

    if not conversation_id:
        existing = None
        if contact_handle:
            with db_session() as db:
                row = db.execute(
                    "SELECT id FROM conversations WHERE channel=? AND contact_handle=? ORDER BY id DESC LIMIT 1",
                    (channel, contact_handle),
                ).fetchone()
                if row:
                    existing = row["id"]
        if existing:
            conversation_id = existing
        else:
            conv = create_conversation(
                title=f"{channel.upper()}: {contact_name or contact_handle or 'Contact'}",
                channel=channel,
                language=lang_info["code"],
                contact_name=contact_name or contact_handle or "Unknown",
                contact_handle=contact_handle or "",
                category=category,
            )
            conversation_id = conv["id"]

    msg = add_message(
        conversation_id=conversation_id,
        role="incoming",
        sender=contact_name or contact_handle or "contact",
        content=content,
        language=lang_info["code"],
        status="received",
        metadata={"source": source, "category": category},
    )
    with db_session() as db:
        db.execute(
            "UPDATE conversations SET unread=unread+1, category=?, language=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
            (category, lang_info["code"], conversation_id),
        )
    audit("comm_message_ingested", f"channel={channel} conv={conversation_id} cat={category} lang={lang_info['code']}", actor=source)
    return {"conversation_id": conversation_id, "message": msg, "category": category, "language": lang_info}


def list_inbox(channel: str = "", unanswered_only: bool = False) -> list[dict]:
    items = []
    channels = [channel] if channel in VALID_CHANNELS else list(VALID_CHANNELS)
    for ch in channels:
        items.extend(list_conversations(channel=ch, limit=100))
    items.sort(key=lambda c: c.get("updated_at") or "", reverse=True)
    if unanswered_only:
        filtered = []
        for conv in items:
            msgs = get_messages(conv["id"], limit=50)
            if msgs and msgs[-1]["role"] == "incoming":
                filtered.append(conv)
        return filtered
    return items


def summarize_conversation(conversation_id: int) -> dict:
    msgs = get_messages(conversation_id, limit=100)
    if not msgs:
        return {"conversation_id": conversation_id, "summary": "No messages in conversation.", "method": "empty"}
    transcript = "\n".join(f"[{m['sender'] or m['role']}]: {m['content']}" for m in msgs)
    res = summarize_text(transcript, max_sentences=4)
    res["conversation_id"] = conversation_id
    res["message_count"] = len(msgs)
    return res


def queue_reply_draft(channel: str, recipient: str, draft_text: str,
                      recipient_handle: str = "", conversation_id: int | None = None,
                      language: str = "en", source_instruction: str = "") -> dict:
    channel = (channel or "").lower()
    if channel not in VALID_CHANNELS:
        raise ValueError("Invalid communication channel.")
    draft_text = (draft_text or "").strip()
    if not draft_text:
        raise ValueError("Draft text cannot be empty.")

    handoff_url = ""
    if channel == "whatsapp" and recipient_handle:
        digits = "".join(ch for ch in recipient_handle if ch.isdigit())
        if digits:
            handoff_url = f"https://wa.me/{digits}?text={quote(draft_text)}"

    with db_session() as db:
        cur = db.execute(
            "INSERT INTO comm_queue(channel, conversation_id, recipient, recipient_handle, draft_text, language, source_instruction, status) "
            "VALUES(?,?,?,?,?,?,?, 'pending_approval')",
            (channel, conversation_id, (recipient or "Contact")[:80], (recipient_handle or "")[:120],
             draft_text[:4000], language[:16], (source_instruction or "")[:1000]),
        )
        qid = cur.lastrowid
    audit("comm_draft_queued", f"#{qid} channel={channel} to={recipient}", actor="owner")
    return {
        "id": qid,
        "channel": channel,
        "recipient": recipient,
        "draft_text": draft_text,
        "status": "pending_approval",
        "handoff_url": handoff_url,
    }


def prepare_smart_reply(conversation_id: int, owner_instruction: str, target_language: str = "") -> dict:
    with db_session() as db:
        conv = db.execute("SELECT * FROM conversations WHERE id=?", (int(conversation_id),)).fetchone()
    if not conv:
        raise FileNotFoundError("Conversation not found.")
    msgs = get_messages(conversation_id, limit=20)
    last_incoming = next((m for m in reversed(msgs) if m["role"] == "incoming"), msgs[-1] if msgs else None)
    incoming_text = last_incoming["content"] if last_incoming else ""
    draft_res = draft_reply_from_instruction(incoming_text, owner_instruction, target_language=target_language)
    queued = queue_reply_draft(
        channel=conv["channel"] if conv["channel"] in VALID_CHANNELS else "whatsapp",
        recipient=conv["contact_name"] or conv["title"],
        recipient_handle=conv["contact_handle"] or "",
        draft_text=draft_res["draft"],
        conversation_id=conv["id"],
        language=draft_res["reply_language"],
        source_instruction=owner_instruction,
    )
    return {"draft_meta": draft_res, "queued": queued}


def list_comm_queue(status: str = "") -> list[dict]:
    with db_session() as db:
        if status:
            rows = db.execute("SELECT * FROM comm_queue WHERE status=? ORDER BY id DESC LIMIT 100", (status,)).fetchall()
        else:
            rows = db.execute("SELECT * FROM comm_queue ORDER BY id DESC LIMIT 100").fetchall()
    out = []
    for r in rows:
        d = dict(r)
        if d["channel"] == "whatsapp" and d["recipient_handle"]:
            digits = "".join(ch for ch in d["recipient_handle"] if ch.isdigit())
            d["handoff_url"] = f"https://wa.me/{digits}?text={quote(d['draft_text'])}" if digits else ""
        else:
            d["handoff_url"] = ""
        out.append(d)
    return out


def approve_and_send_queued(queue_id: int) -> dict:
    """Attempt authorized send via official API / Termux API. Never fakes success."""
    with db_session() as db:
        row = db.execute("SELECT * FROM comm_queue WHERE id=?", (int(queue_id),)).fetchone()
    if not row:
        raise FileNotFoundError("Queued draft not found.")
    item = dict(row)
    channel = item["channel"]

    result = None
    if channel == "whatsapp":
        result = _send_whatsapp_cloud(item["recipient_handle"], item["draft_text"])
    elif channel == "instagram":
        result = _send_instagram_dm(item["recipient_handle"], item["draft_text"])
    elif channel == "sms":
        res = CallAdapter().send_termux_sms(item["recipient_handle"], item["draft_text"])
        result = {"sent": bool(res.get("ok")), "external_id": "", "error": res.get("error", "")}
    else:
        result = {"sent": False, "external_id": "", "error": "Voice calls cannot be sent as text messages."}

    new_status = "sent" if result["sent"] else "manual_handoff_required"
    with db_session() as db:
        db.execute(
            "UPDATE comm_queue SET status=?, external_id=?, error=? WHERE id=?",
            (new_status, result.get("external_id", ""), result.get("error", ""), item["id"]),
        )
        if result["sent"] and item["conversation_id"]:
            db.execute("UPDATE conversations SET unread=0, updated_at=CURRENT_TIMESTAMP WHERE id=?", (item["conversation_id"],))

    if result["sent"] and item["conversation_id"]:
        add_message(
            conversation_id=item["conversation_id"],
            role="assistant",
            sender="SHADOW (approved)",
            content=item["draft_text"],
            language=item["language"],
            status="sent",
            metadata={"external_id": result.get("external_id", "")},
        )

    audit("comm_send_attempt", f"#{queue_id} ch={channel} sent={result['sent']} err={result.get('error','')[:120]}", actor="owner")
    return {"id": item["id"], "status": new_status, **result}


def reject_queued(queue_id: int) -> bool:
    with db_session() as db:
        cur = db.execute("UPDATE comm_queue SET status='rejected' WHERE id=?", (int(queue_id),))
    return cur.rowcount == 1


def _send_whatsapp_cloud(to_phone: str, text: str) -> dict:
    if not get_permission("comms.whatsapp_send"):
        return {"sent": False, "error": "Permission 'comms.whatsapp_send' is disabled. Enable it in Permissions or use the manual wa.me handoff link."}
    token = get_secret("whatsapp_access_token")
    phone_id = get_setting("whatsapp_phone_number_id", "")
    if not token or not phone_id:
        return {"sent": False, "error": "WhatsApp Business Cloud API is not configured. Use the wa.me manual handoff link."}
    digits = "".join(ch for ch in (to_phone or "") if ch.isdigit())
    if not digits:
        return {"sent": False, "error": "Recipient WhatsApp number (with country code) is required."}
    url = f"https://graph.facebook.com/v20.0/{phone_id}/messages"
    payload = {
        "messaging_product": "whatsapp",
        "to": digits,
        "type": "text",
        "text": {"body": text[:4096]},
    }
    try:
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        msg_id = data.get("messages", [{}])[0].get("id", "")
        return {"sent": True, "external_id": msg_id, "error": ""}
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="ignore")[:300]
        return {"sent": False, "error": f"WhatsApp API HTTP {exc.code}: {body}"}
    except Exception as exc:
        return {"sent": False, "error": f"WhatsApp API error: {exc}"}


def _send_instagram_dm(recipient_id: str, text: str) -> dict:
    if not get_permission("comms.instagram_send"):
        return {"sent": False, "error": "Permission 'comms.instagram_send' is disabled."}
    token = get_secret("instagram_access_token")
    ig_user_id = get_setting("instagram_user_id", "")
    if not token or not ig_user_id:
        return {"sent": False, "error": "Official Instagram Graph API is not configured. Copy the draft manually."}
    if not recipient_id:
        return {"sent": False, "error": "Instagram scoped recipient ID (IGSID) is required."}
    url = f"https://graph.facebook.com/v20.0/{ig_user_id}/messages"
    payload = {
        "recipient": {"id": recipient_id},
        "message": {"text": text[:1000]},
    }
    try:
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return {"sent": True, "external_id": data.get("message_id", ""), "error": ""}
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="ignore")[:300]
        return {"sent": False, "error": f"Instagram API HTTP {exc.code}: {body}"}
    except Exception as exc:
        return {"sent": False, "error": f"Instagram API error: {exc}"}


def list_automation_rules() -> list[dict]:
    with db_session() as db:
        rows = db.execute("SELECT * FROM automation_rules ORDER BY id DESC").fetchall()
    return [dict(r) for r in rows]


def create_automation_rule(name: str, trigger_type: str, action_type: str,
                           condition: dict | None = None, action: dict | None = None,
                           enabled: bool = False) -> dict:
    if not name.strip():
        raise ValueError("Rule name is required.")
    with db_session() as db:
        cur = db.execute(
            "INSERT INTO automation_rules(name, trigger_type, condition_json, action_type, action_json, enabled) "
            "VALUES(?,?,?,?,?,?)",
            (name.strip()[:100], trigger_type[:40], json.dumps(condition or {}),
             action_type[:40], json.dumps(action or {}), 1 if enabled else 0),
        )
        row = db.execute("SELECT * FROM automation_rules WHERE id=?", (cur.lastrowid,)).fetchone()
    audit("automation_rule_created", name.strip(), actor="owner")
    return dict(row)


def toggle_automation_rule(rule_id: int, enabled: bool) -> bool:
    with db_session() as db:
        cur = db.execute("UPDATE automation_rules SET enabled=? WHERE id=?", (1 if enabled else 0, int(rule_id)))
    return cur.rowcount == 1
