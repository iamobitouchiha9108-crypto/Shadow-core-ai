# SHADOW-CORE-AI v3.0 starter

This is a safe, modular foundation. It does not overwrite an existing `shadow_core_ai.py`.

## Termux setup

```bash
pkg update && pkg upgrade
pkg install python
mkdir -p ~/SHADOW-CORE-AI-v3
```

Copy this project into that folder, then:

```bash
cd ~/SHADOW-CORE-AI-v3
export SHADOW_OWNER_PIN='choose-a-long-private-pin'
python main.py
```

Open `http://127.0.0.1:8000` in the Android browser.

## Pydroid 3

Open `main.py` from this folder and run it. The dashboard uses Python's standard library.

## Important implementation status

Working now:
- Local web dashboard.
- SQLite memory proposals and owner approval.
- Basic event audit.
- Real-time local defensive status and HTTP audit display.
- Loopback-only binding unless external binding is explicitly enabled.
- HTTP size limits and defensive browser security headers.
- Owner PIN verification when configured before first launch.
- Emergency security lock.
- Private/loopback IP scope validation (validation only, no scan).
- Voice/call adapter status reporting.

Not implemented yet:
- Real model training or transformer inference.
- Microphone/wake-word/TTS integration.
- Native Android Telecom/default-dialer integration.
- WhatsApp/Instagram/Snapchat call control.
- Cross-platform device agents.
- Full vulnerability scanner.

Those require additional model assets, native Android components, platform permissions and separate tests. Do not treat adapter status as working call or voice control.

## Security notes

- The server binds to 127.0.0.1 by default.
- Do not expose it to the public internet.
- Set `SHADOW_OWNER_PIN` before the first run. If no PIN hash exists, owner lock controls remain unavailable.
- This starter does not execute shell commands or scan external targets.
