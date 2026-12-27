"""Voice Assistant backend: detects real OS/Termux audio capabilities and logs voice history."""

import platform
import shutil
import subprocess

from .database import audit, db_session, get_permission, get_setting, set_setting
from .language import supported_languages


class VoiceAdapter:
    """Real platform adapter reporting honest mic/STT/TTS availability.

    Browser Web Speech API runs client-side on mobile/desktop browsers.
    Server/Termux host TTS/STT works only when corresponding OS tools are installed.
    """

    def detect_tools(self) -> dict:
        return {
            "termux_tts": shutil.which("termux-tts-speak"),
            "termux_stt": shutil.which("termux-speech-to-text"),
            "termux_dialog": shutil.which("termux-dialog"),
            "espeak_ng": shutil.which("espeak-ng"),
            "espeak": shutil.which("espeak"),
            "spd_say": shutil.which("spd-say"),
            "macos_say": shutil.which("say") if platform.system() == "Darwin" else None,
            "powershell": shutil.which("powershell") if platform.system() == "Windows" else None,
        }

    def status(self) -> dict:
        tools = self.detect_tools()
        host_tts = next((name for name in ("termux_tts", "espeak_ng", "espeak", "spd_say", "macos_say") if tools.get(name)), None)
        host_stt = "termux_stt" if tools.get("termux_stt") else None
        return {
            "speech_recognition": f"host:{host_stt} + browser Web Speech API" if host_stt else "browser Web Speech API (client-side)",
            "text_to_speech": f"host:{host_tts} + browser speechSynthesis" if host_tts else "browser speechSynthesis (client-side)",
            "wake_word": "manual/button activation (always-on wake-word requires native Android/Porcupine)",
            "host_tools": {k: bool(v) for k, v in tools.items()},
            "host_tts_permission": get_permission("voice.host_tts"),
            "continuous_mode_permission": get_permission("voice.continuous_listen"),
            "settings": {
                "language": get_setting("voice_language", "en-IN"),
                "rate": float(get_setting("voice_rate", "1.0") or "1.0"),
                "voice_name": get_setting("voice_name", ""),
                "auto_speak": get_setting("voice_auto_speak", "0") == "1",
            },
            "supported_languages": supported_languages(),
            "note": "No microphone permissions are bypassed. Browser STT/TTS works directly in Chrome/Edge/Safari on supported devices; text fallback is always available.",
        }

    def speak_on_host(self, text: str, language: str = "en-IN") -> dict:
        if not get_permission("voice.host_tts"):
            return {"spoken": False, "error": "Permission 'voice.host_tts' is disabled."}
        cleaned = (text or "").strip()[:1000]
        if not cleaned:
            return {"spoken": False, "error": "Nothing to speak."}
        tools = self.detect_tools()
        try:
            if tools.get("termux_tts"):
                subprocess.run([tools["termux_tts"], "-l", language, cleaned], timeout=25, check=True)
                engine = "termux-tts-speak"
            elif tools.get("espeak_ng"):
                subprocess.run([tools["espeak_ng"], cleaned], timeout=25, check=True)
                engine = "espeak-ng"
            elif tools.get("espeak"):
                subprocess.run([tools["espeak"], cleaned], timeout=25, check=True)
                engine = "espeak"
            elif tools.get("spd_say"):
                subprocess.run([tools["spd_say"], cleaned], timeout=25, check=True)
                engine = "spd-say"
            elif tools.get("macos_say"):
                subprocess.run([tools["macos_say"], cleaned], timeout=25, check=True)
                engine = "macos-say"
            else:
                return {"spoken": False, "error": "No host TTS binary installed (install termux-api, espeak-ng, or use browser voice output)."}
            audit("voice_host_tts", f"engine={engine} chars={len(cleaned)}", actor="owner")
            return {"spoken": True, "engine": engine}
        except Exception as exc:
            return {"spoken": False, "error": str(exc)}

    def update_settings(self, language: str | None = None, rate: float | None = None,
                        voice_name: str | None = None, auto_speak: bool | None = None) -> dict:
        if language is not None:
            set_setting("voice_language", str(language)[:20])
        if rate is not None:
            clamped = max(0.5, min(float(rate), 2.0))
            set_setting("voice_rate", f"{clamped:.2f}")
        if voice_name is not None:
            set_setting("voice_name", str(voice_name)[:120])
        if auto_speak is not None:
            set_setting("voice_auto_speak", "1" if auto_speak else "0")
        audit("voice_settings_updated", "Updated voice configuration", actor="owner")
        return self.status()["settings"]


def log_voice_event(direction: str, language: str, transcript: str, response: str = "",
                    status: str = "ok", error: str = "") -> int:
    with db_session() as db:
        cur = db.execute(
            "INSERT INTO voice_history(direction, language, transcript, response, status, error) "
            "VALUES(?,?,?,?,?,?)",
            (direction[:20], language[:20], (transcript or "")[:4000], (response or "")[:4000], status[:20], (error or "")[:500]),
        )
        return cur.lastrowid


def list_voice_history(limit: int = 40) -> list[dict]:
    limit = max(1, min(int(limit), 200))
    with db_session() as db:
        rows = db.execute(
            "SELECT id, direction, language, transcript, response, status, error, created_at "
            "FROM voice_history ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [dict(r) for r in rows]
