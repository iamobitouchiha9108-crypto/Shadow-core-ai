# Android Companion & Termux Integration Layer

SHADOW-CORE-AI v3 respects Android's permission model and **never** bypasses OS restrictions or secretly records calls.

## Option 1 — Termux + Termux:API (Works Today)
1. Install **Termux** and **Termux:API** from F-Droid.
2. In Termux:
   ```bash
   pkg update && pkg upgrade
   pkg install python termux-api
   ```
3. Grant Termux:API only the Android permissions you approve (SMS, Phone, Notifications, Microphone).
4. In the SHADOW dashboard (**Devices → Register Device**), register your Android phone, approve it, and copy the pairing token (`sct-...`).
5. Run the bridge:
   ```bash
   export SHADOW_SERVER_URL='http://127.0.0.1:8000'
   export SHADOW_DEVICE_TOKEN='sct-...'
   python android_companion/termux_bridge.py --battery --sms --limit 10
   ```

## Option 2 — Native Android Companion (Kotlin / Future Build)
Capabilities requiring a signed native Android APK (default dialer / NotificationListener / CallScreeningService / AccessibilityService):
- Real-time incoming call screening & caller voice announcements (`android.telecom.CallScreeningService`)
- Notification access for WhatsApp/Instagram message alerts (`NotificationListenerService` with user opt-in)
- Always-on background foreground service & wake-word engine

These native Android roles are **not** available from a standalone Python web server or browser tab.
