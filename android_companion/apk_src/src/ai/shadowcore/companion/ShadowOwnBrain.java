package ai.shadowcore.companion;

import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.SharedPreferences;
import android.os.BatteryManager;
import android.os.Build;
import android.util.Base64;

import org.json.JSONArray;
import org.json.JSONObject;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.SecureRandom;
import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.Locale;
import java.util.UUID;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * SHADOW-CORE-AI v3.5.0 Standalone Native Brain (Jarvis-Grade Local Engine).
 * Zero Ollama required, zero hardcoded passwords or API keys.
 */
public class ShadowOwnBrain {
    private static final String PREF_MEM = "shadow_own_memory";
    private static final String KEY_ITEMS = "items_json";
    private static final String KEY_TASKS = "tasks_json";

    private static final String[][] KB = new String[][]{
        {"python loop for while function list dict coding api",
         "Python: `for i in range(5): print(i)`, function `def naam(x): return x*2`, list `[1,2,3]`, dict `{'a':1}`.",
         "Python: `for i in range(5): print(i)`, function `def fn(x): return x*2`, list `[1,2,3]`, dict `{'a':1}`."},
        {"termux pkg install command linux storage git",
         "Termux: pkg update && pkg upgrade | pkg install python git termux-api | termux-setup-storage | bash start.sh",
         "Termux: pkg update && pkg upgrade | pkg install python git termux-api | termux-setup-storage | bash start.sh"},
        {"linux bash shell grep find chmod df free uname",
         "Linux: ls -la | df -h | free -h | uname -a | grep -rn word . | chmod 600 .env",
         "Linux: ls -la | df -h | free -h | uname -a | grep -rn word . | chmod 600 .env"},
        {"cyber security defense owasp sql injection xss csrf password hash audit",
         "Cyber defense: parameterized SQL (SQLi), HTML escape (XSS), CSRF token, salted PBKDF2 hash, HTTPS/TLS, zero hardcoded secrets.",
         "OWASP defense: parameterized SQL, HTML escaping/CSP, CSRF tokens, salted PBKDF2 passwords, HTTPS, encrypted secrets."},
        {"encryption hashing aes sha256 pbkdf2 fernet hmac",
         "Hashing (SHA-256, PBKDF2) one-way hai passwords ke liye. Encryption (AES/Fernet) key se wapas decrypt hota hai secrets ke liye.",
         "Hashing (SHA-256/PBKDF2) is one-way. Encryption (AES/Fernet) is reversible with a secret key."},
        {"network tcp ip http https dns port localhost vpn tls",
         "127.0.0.1 sirf apne phone/device ke liye hai. HTTPS data encrypt karta hai. Remote access ke liye VPN ya TLS use karo.",
         "127.0.0.1 is loopback only. HTTPS encrypts traffic with TLS. Use VPN/TLS for remote access."},
        {"git github clone pull push commit branch repo",
         "Git: git status -> git add . -> git commit -m 'msg' -> git pull -> git push origin main. .env kabhi push mat karo!",
         "Git: git status -> git add . -> git commit -m 'msg' -> git pull -> git push origin main."},
        {"html css javascript web frontend website app",
         "HTML structure, CSS responsive design, aur JavaScript logic/API/canvas chalata hai.",
         "HTML builds structure, CSS styles layout, JavaScript powers interactivity and APIs."},
        {"client reply polite whatsapp message draft business",
         "Polite draft: \"Hello! Thank you for reaching out. Humne aapki request samajh li hai, jald update denge.\"",
         "Polite draft: \"Hello! Thank you for reaching out. We understood your request and will update you shortly.\""},
        {"sqlite sql database table backup wal",
         "SQLite ek single file me pura database save karta hai — Android/Termux ke liye fast aur safe.",
         "SQLite stores a full relational DB in one local file with WAL concurrency support."},
        {"jarvis ultron iron man ai strong",
         "JARVIS ki asli power intelligence, speed, loyalty aur owner control hai — rogue ya destructive hona nahi. SHADOW bilkul wahi mission follow karta hai!",
         "JARVIS means precision, loyalty, defensive strength, and owner control — never rogue or destructive."},
        {"plan schedule study focus pomodoro goal productivity",
         "Top 3 rule: din ke 3 main kaam chuno, 25 min focus + 5 min break, aur track karo: task add <kaam>",
         "Top 3 rule: pick 3 priorities daily, 25/5 Pomodoro sprints, track with `task add <title>`."}
    };

    private final Context ctx;
    private final SharedPreferences prefs;
    private final SecureRandom rng = new SecureRandom();

    public ShadowOwnBrain(Context ctx) {
        this.ctx = ctx.getApplicationContext();
        this.prefs = this.ctx.getSharedPreferences(PREF_MEM, Context.MODE_PRIVATE);
    }

    public JSONObject process(String raw) {
        JSONObject out = new JSONObject();
        try {
            String text = raw == null ? "" : raw.trim();
            if (text.isEmpty()) {
                out.put("ok", true).put("output", "");
                return out;
            }
            String low = text.toLowerCase(Locale.ROOT);
            boolean isHi = looksHinglishOrHindi(low);

            if (low.equals("clear") || low.equals("cls")) {
                return out.put("ok", true).put("action", "clear").put("output", "");
            }
            if (low.equals("help")) {
                return out.put("ok", true).put("output",
                    "SHADOW-CORE-AI v3.5.0 (JARVIS-Grade Standalone)\n" +
                    "  briefing              Executive report (device, battery, tasks, memory)\n" +
                    "  task add <title>      Add persistent task/reminder\n" +
                    "  tasks / done <#>      List or complete tasks\n" +
                    "  plan <goal>           Step-by-step execution plan\n" +
                    "  passgen [len]         Generate strong random password\n" +
                    "  sha256: <text>        Compute SHA-256 hash\n" +
                    "  b64enc/b64dec: <text> Base64 encode or decode\n" +
                    "  uuid / words: <text>  UUID v4 or word counter\n" +
                    "  code python|html|sql  Offline code templates\n" +
                    "  125*48 | sqrt(144) | 500 ka 18% | 10 km to miles | 10 gb to mb\n" +
                    "  yaad rakh <fact> / memory / forget <#>\n" +
                    "  status / battery / date / clear");
            }

            // Cyber-defense safety guard
            if (low.matches(".*\\b(hack|hacking|exploit|crack\\s+password|ddos|phishing|malware|ransomware|bypass\\s+security|steal\\s+password|hack\\s+device|hack\\s+whatsapp|hack\\s+instagram)\\b.*")) {
                return out.put("ok", true).put("output", isHi
                    ? "SHADOW > Unauthorized hacking ya security bypass main nahi karunga.\nApne device check karne ke liye `briefing`, `status`, ya `passgen` chalao."
                    : "SHADOW > I can't help hack, exploit, or bypass security.\nFor safe defensive utilities on your own device, use `briefing`, `status`, or `passgen`.");
            }

            if (low.equals("briefing") || low.equals("daily briefing") || low.equals("report")) {
                return out.put("ok", true).put("output", buildBriefing());
            }
            if (low.equals("date") || low.equals("time") || low.contains("samay") || low.contains("waqt")) {
                String now = new SimpleDateFormat("yyyy-MM-dd HH:mm:ss z", Locale.getDefault()).format(new Date());
                return out.put("ok", true).put("output", "Current device time: " + now);
            }
            if (low.equals("battery") || low.contains("charge kitna")) {
                return out.put("ok", true).put("output", getBatterySummary());
            }
            if (low.equals("status") || low.equals("devices") || low.equals("diagnostics")) {
                return out.put("ok", true).put("output",
                    "SHADOW-CORE-AI v3.5.0 (Standalone APK)\n" +
                    "Engine: SHADOW Own Brain v3.5 (Zero external dependency)\n" +
                    "Device: " + Build.MANUFACTURER + " " + Build.MODEL + "\n" +
                    "Android: " + Build.VERSION.RELEASE + " (API " + Build.VERSION.SDK_INT + ")\n" +
                    getBatterySummary() + "\n" +
                    "Saved memories: " + getArray(KEY_ITEMS).length() + " | Open tasks: " + countOpenTasks());
            }

            // Tasks
            if (low.equals("tasks") || low.equals("todo") || low.equals("reminders")) {
                return out.put("ok", true).put("output", formatTasks());
            }
            Matcher tm = Pattern.compile("^(?:task\\s+add|add\\s+task|todo|remind\\s+me(?:\\s+to)?)\\s*[:\\-]?\\s*(.+)$", Pattern.CASE_INSENSITIVE).matcher(text);
            if (tm.matches()) {
                String title = tm.group(1).trim();
                addTask(title);
                return out.put("ok", true).put("output", "SHADOW > Task saved: " + title);
            }
            Matcher dm = Pattern.compile("^(?:done|task\\s+done|complete)\\s+#?(\\d+)$", Pattern.CASE_INSENSITIVE).matcher(low);
            if (dm.matches()) {
                int idx = Integer.parseInt(dm.group(1)) - 1;
                boolean ok = markTaskDone(idx);
                return out.put("ok", ok).put("output", ok ? "Task #" + (idx + 1) + " marked DONE." : "Task not found.");
            }

            // Memory
            if (low.equals("memory") || low.equals("memories")) {
                JSONArray arr = getArray(KEY_ITEMS);
                if (arr.length() == 0) {
                    return out.put("ok", true).put("output", "Koi saved memory nahi hai. Likho: yaad rakh <baat>");
                }
                StringBuilder sb = new StringBuilder("Saved memories (" + arr.length() + "):\n");
                for (int i = 0; i < arr.length(); i++) sb.append("  #").append(i + 1).append(" ").append(arr.optString(i)).append("\n");
                return out.put("ok", true).put("output", sb.toString().trim());
            }
            if (low.startsWith("forget ")) {
                int idx = Integer.parseInt(text.substring(7).trim()) - 1;
                return deleteItem(KEY_ITEMS, idx)
                    ? out.put("ok", true).put("output", "Memory #" + (idx + 1) + " deleted.")
                    : out.put("ok", false).put("error", "Invalid memory number.");
            }
            Matcher lm = Pattern.compile("^(?:yaad\\s+rakh(?:na|o)?|remember(?:\\s+that)?|seekh\\s+lo|learn|note\\s+kar(?:o|lo)?)\\s*[:\\-]?\\s*(.+)$", Pattern.CASE_INSENSITIVE).matcher(text);
            if (lm.matches()) {
                String fact = lm.group(1).trim();
                if (fact.length() >= 3) {
                    appendItem(KEY_ITEMS, fact);
                    return out.put("ok", true).put("output", "SHADOW > Saved: \"" + fact + "\"");
                }
            }

            // Utilities
            String util = tryUtilities(text, low);
            if (util != null) return out.put("ok", true).put("output", "SHADOW > " + util);

            // Planner & codegen
            Matcher pm = Pattern.compile("^(?:plan|roadmap|checklist)\\s*[:\\-]?\\s*(.+)$", Pattern.CASE_INSENSITIVE).matcher(text);
            if (pm.matches()) {
                String g = pm.group(1).trim();
                return out.put("ok", true).put("output",
                    "EXECUTION PLAN: " + g + "\n" +
                    "1. Exact scope aur goal define karo\n" +
                    "2. Required files/tools list karo\n" +
                    "3. Smallest working version pehle banao\n" +
                    "4. Test aur security check karo\n" +
                    "5. Backup lo & share karo (track: task add " + g + ")");
            }
            if (low.startsWith("code ")) {
                String topic = low.substring(5).trim();
                if (topic.contains("html")) {
                    return out.put("ok", true).put("output", "<button style=\"background:#063;color:#0f8;padding:10px 18px;border:1px solid #0f8;border-radius:8px\">RUN</button>");
                }
                if (topic.contains("sql")) {
                    return out.put("ok", true).put("output", "CREATE TABLE notes (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, body TEXT);");
                }
                if (topic.contains("python") || topic.contains("api")) {
                    return out.put("ok", true).put("output", "from http.server import HTTPServer, BaseHTTPRequestHandler\nclass H(BaseHTTPRequestHandler):\n  def do_GET(s): s.send_response(200); s.end_headers(); s.wfile.write(b'SHADOW OK')\nHTTPServer(('127.0.0.1',8080),H).serve_forever()");
                }
                return out.put("ok", true).put("output", "Templates: code python | code html | code sql");
            }

            // Dialogue
            if (low.matches("^(hi|hello|hey|yo|hii+|salam|namaste|namaskar)(\\s+(shadow|jarvis|ai|bhai|boss|sir))?[!.?]*$")) {
                return out.put("ok", true).put("output", isHi
                    ? "SHADOW > At your service! SHADOW v3.5.0 online hai. Try: briefing, tasks, plan <goal>, passgen, ya seedha baat karo."
                    : "SHADOW > At your service. SHADOW v3.5.0 is online — try briefing, tasks, plan <goal>, passgen, or ask anything.");
            }
            if (low.contains("kaise ho") || low.contains("how are you") || low.contains("kya haal")) {
                return out.put("ok", true).put("output", isHi ? "SHADOW > All systems green, Boss! Batao aaj kya mission hai?" : "SHADOW > All systems green and standing by. What's the mission?");
            }
            if (low.contains("who are you") || low.contains("tum kaun") || low.contains("tera naam") || low.contains("jarvis") || low.contains("ultron")) {
                return out.put("ok", true).put("output", isHi
                    ? "SHADOW > Main SHADOW-CORE-AI v3.5.0 hoon — Jarvis-style personal command center with built-in brain, tasks, memory, crypto tools, voice & defensive security."
                    : "SHADOW > I'm SHADOW-CORE-AI v3.5.0 — a Jarvis-style personal AI command center with built-in brain, tasks, memory, utility tools, voice & defensive security.");
            }
            if (low.contains("shukriya") || low.contains("thank")) {
                return out.put("ok", true).put("output", isHi ? "SHADOW > Always here, Boss!" : "SHADOW > Always at your service.");
            }
            if (low.contains("good morning")) {
                return out.put("ok", true).put("output", buildBriefing());
            }
            if (low.contains("joke") || low.contains("hasao")) {
                return out.put("ok", true).put("output", isHi
                    ? "SHADOW > Coder dukaan par gaya: '1 litre doodh dena, agar ande mile to 10 le aana.' Woh 10 litre doodh le aaya!"
                    : "SHADOW > Programmer at store: 'Get milk, and if they have eggs, get a dozen.' Came back with 12 cartons of milk.");
            }
            if (low.contains("motivat") || low.contains("himmat") || low.contains("inspire")) {
                return out.put("ok", true).put("output", isHi ? "SHADOW > Discipline hi real superpower hai. Aaj ek solid kaam poora karo!" : "SHADOW > Discipline beats intensity. Finish one high-impact task today.");
            }
            if (low.contains("whatsapp") || low.contains("instagram") || low.contains("sms")) {
                return out.put("ok", true).put("output", isHi
                    ? "SHADOW > Honest status: Bina official API ke message send nahi hoga. Polite template ke liye likho: client reply draft."
                    : "SHADOW > Honest status: No message sent without official API. Type 'client reply draft' for a polite template.");
            }

            // Live internet guard
            if (low.contains("weather") || low.contains("mausam") || low.contains("stock price") || low.contains("bitcoin") || low.contains("news today") || low.contains("score")) {
                return out.put("ok", true).put("output", isHi
                    ? "SHADOW > Ye live internet data hai — offline mode me guess nahi karunga."
                    : "SHADOW > That requires live internet data. I won't guess live values offline.");
            }

            // Memory + KB search
            String memHit = searchMemories(low);
            if (memHit != null) return out.put("ok", true).put("output", "SHADOW > Saved memory: " + memHit);

            String kbHit = searchKb(low, isHi);
            if (kbHit != null) return out.put("ok", true).put("output", "SHADOW > " + kbHit);

            return out.put("ok", true).put("output", isHi
                ? "SHADOW > Offline memory me exact answer nahi hai.\n• Sikhao: seekh lo <jawab> · Task: task add <kaam> · Report: briefing\n• Full open-ended AI chat ke liye SRV se backend connect karke Gemini/OpenAI key add karo."
                : "SHADOW > No verified offline answer yet.\n• Teach: learn: <answer> · Plan: plan <goal> · Report: briefing\n• Connect via SRV with a Gemini/OpenAI key for open-ended LLM chat.");
        } catch (Exception e) {
            try { return out.put("ok", false).put("error", e.getMessage()); } catch (Exception ignored) { return out; }
        }
    }

    private String tryUtilities(String raw, String low) {
        if (low.matches("^(passgen|gen\\s*password|generate\\s*password|random\\s*password|strong\\s*password)(\\s+\\d+)?$")) {
            Matcher m = Pattern.compile("(\\d+)").matcher(low);
            int len = m.find() ? Math.max(12, Math.min(Integer.parseInt(m.group(1)), 48)) : 18;
            String chars = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789!@#$%^&*-_";
            StringBuilder sb = new StringBuilder();
            for (int i = 0; i < len; i++) sb.append(chars.charAt(rng.nextInt(chars.length())));
            return "Strong password (" + len + " chars):\n" + sb + "\n(Never share or commit passwords to GitHub!)";
        }
        if (low.equals("uuid") || low.equals("gen uuid")) {
            return "UUID v4: " + UUID.randomUUID();
        }
        Matcher sha = Pattern.compile("^sha256\\s*[: ]+\\s*(.+)$", Pattern.CASE_INSENSITIVE).matcher(raw);
        if (sha.matches()) {
            try {
                MessageDigest md = MessageDigest.getInstance("SHA-256");
                byte[] d = md.digest(sha.group(1).getBytes(StandardCharsets.UTF_8));
                StringBuilder hex = new StringBuilder();
                for (byte b : d) hex.append(String.format("%02x", b));
                return "SHA-256: " + hex;
            } catch (Exception e) {
                return "Hash error: " + e.getMessage();
            }
        }
        Matcher be = Pattern.compile("^(?:b64enc|base64\\s+encode)\\s*[: ]+\\s*(.+)$", Pattern.CASE_INSENSITIVE).matcher(raw);
        if (be.matches()) {
            return "Base64: " + Base64.encodeToString(be.group(1).getBytes(StandardCharsets.UTF_8), Base64.NO_WRAP);
        }
        Matcher bd = Pattern.compile("^(?:b64dec|base64\\s+decode)\\s*[: ]+\\s*(.+)$", Pattern.CASE_INSENSITIVE).matcher(raw);
        if (bd.matches()) {
            try {
                return "Decoded: " + new String(Base64.decode(bd.group(1), Base64.DEFAULT), StandardCharsets.UTF_8);
            } catch (Exception e) {
                return "Invalid Base64 input.";
            }
        }
        Matcher wc = Pattern.compile("^(?:words|wordcount)\\s*[: ]+\\s*(.+)$", Pattern.CASE_INSENSITIVE).matcher(raw);
        if (wc.matches()) {
            String body = wc.group(1).trim();
            return "Words: " + body.split("\\s+").length + " | Characters: " + body.length();
        }
        Matcher p1 = Pattern.compile("^(\\d+(?:\\.\\d+)?)\\s*(?:ka|of)\\s*(\\d+(?:\\.\\d+)?)\\s*%$").matcher(low);
        if (p1.matches()) {
            double b = Double.parseDouble(p1.group(1)), p = Double.parseDouble(p1.group(2));
            return p + "% of " + b + " = " + fmtNum(b * p / 100.0);
        }
        Matcher p2 = Pattern.compile("^(\\d+(?:\\.\\d+)?)\\s*%\\s*(?:of|ka)\\s*(\\d+(?:\\.\\d+)?)$").matcher(low);
        if (p2.matches()) {
            double p = Double.parseDouble(p2.group(1)), b = Double.parseDouble(p2.group(2));
            return p + "% of " + b + " = " + fmtNum(b * p / 100.0);
        }
        Matcher um = Pattern.compile("^(-?\\d+(?:\\.\\d+)?)\\s*(km|mi|miles|kg|lb|c|f|gb|mb|kb)\\s*(?:to|in|me)\\s*(km|mi|miles|kg|lb|c|f|gb|mb|kb)$").matcher(low);
        if (um.matches()) {
            double v = Double.parseDouble(um.group(1));
            String u1 = um.group(2).equals("miles") ? "mi" : um.group(2);
            String u2 = um.group(3).equals("miles") ? "mi" : um.group(3);
            String k = u1 + "->" + u2;
            switch (k) {
                case "km->mi": return fmtNum(v) + " km = " + fmtNum(v * 0.621371) + " mi";
                case "mi->km": return fmtNum(v) + " mi = " + fmtNum(v / 0.621371) + " km";
                case "kg->lb": return fmtNum(v) + " kg = " + fmtNum(v * 2.20462) + " lb";
                case "lb->kg": return fmtNum(v) + " lb = " + fmtNum(v / 2.20462) + " kg";
                case "c->f": return fmtNum(v) + " C = " + fmtNum(v * 9.0 / 5.0 + 32.0) + " F";
                case "f->c": return fmtNum(v) + " F = " + fmtNum((v - 32.0) * 5.0 / 9.0) + " C";
                case "gb->mb": return fmtNum(v) + " GB = " + fmtNum(v * 1024.0) + " MB";
                case "mb->gb": return fmtNum(v) + " MB = " + fmtNum(v / 1024.0) + " GB";
                case "mb->kb": return fmtNum(v) + " MB = " + fmtNum(v * 1024.0) + " KB";
                case "kb->mb": return fmtNum(v) + " KB = " + fmtNum(v / 1024.0) + " MB";
            }
        }
        Matcher mf = Pattern.compile("^(sqrt|sin|cos|log)\\s*\\(?\\s*(-?\\d+(?:\\.\\d+)?)\\s*\\)?$").matcher(low);
        if (mf.matches()) {
            String fn = mf.group(1); double n = Double.parseDouble(mf.group(2));
            if (fn.equals("sqrt") && n >= 0) return "sqrt(" + fmtNum(n) + ") = " + fmtNum(Math.sqrt(n));
            if (fn.equals("log") && n > 0) return "log10(" + fmtNum(n) + ") = " + fmtNum(Math.log10(n));
            if (fn.equals("sin")) return "sin(" + fmtNum(n) + " rad) = " + fmtNum(Math.sin(n));
            if (fn.equals("cos")) return "cos(" + fmtNum(n) + " rad) = " + fmtNum(Math.cos(n));
        }
        String mathCand = low.replaceFirst("^(calculate|calc|what is|kitna hai|hisaab)\\s+", "").replaceAll("[?=]+$", "").trim();
        Double mathVal = evalSimpleMath(mathCand);
        if (mathVal != null) return mathCand + " = " + fmtNum(mathVal);
        return null;
    }

    private String fmtNum(double v) {
        if (v == Math.rint(v) && Math.abs(v) < 1e15) return String.valueOf((long) v);
        return String.valueOf(Math.round(v * 10000.0) / 10000.0);
    }

    private String buildBriefing() {
        String now = new SimpleDateFormat("yyyy-MM-dd HH:mm", Locale.getDefault()).format(new Date());
        return "SHADOW EXECUTIVE BRIEFING (" + now + ")\n" +
            "- Device: " + Build.MANUFACTURER + " " + Build.MODEL + " (Android " + Build.VERSION.RELEASE + ")\n" +
            "- " + getBatterySummary() + "\n" +
            "- Memories: " + getArray(KEY_ITEMS).length() + " | Open tasks: " + countOpenTasks() + "\n" +
            "- Tip: Never share/commit passwords. Use `passgen` or `LOCK` button for local PIN lock.";
    }

    private void addTask(String title) {
        JSONArray arr = getArray(KEY_TASKS);
        try {
            arr.put(new JSONObject().put("title", title).put("done", false));
            prefs.edit().putString(KEY_TASKS, arr.toString()).apply();
        } catch (Exception ignored) {}
    }

    private int countOpenTasks() {
        JSONArray arr = getArray(KEY_TASKS);
        int c = 0;
        for (int i = 0; i < arr.length(); i++) {
            JSONObject o = arr.optJSONObject(i);
            if (o != null && !o.optBoolean("done", false)) c++;
        }
        return c;
    }

    private String formatTasks() {
        JSONArray arr = getArray(KEY_TASKS);
        if (arr.length() == 0) return "No tasks saved. Use: task add <title>";
        StringBuilder sb = new StringBuilder("Tasks:\n");
        for (int i = 0; i < arr.length(); i++) {
            JSONObject o = arr.optJSONObject(i);
            if (o == null) continue;
            sb.append("  #").append(i + 1).append(o.optBoolean("done") ? " [DONE] " : " [OPEN] ").append(o.optString("title")).append("\n");
        }
        return sb.toString().trim();
    }

    private boolean markTaskDone(int idx) {
        JSONArray arr = getArray(KEY_TASKS);
        if (idx < 0 || idx >= arr.length()) return false;
        try {
            JSONObject o = arr.optJSONObject(idx);
            if (o != null) o.put("done", true);
            prefs.edit().putString(KEY_TASKS, arr.toString()).apply();
            return true;
        } catch (Exception e) { return false; }
    }

    private String markTaskOkMsg(int idx) {
        return markTaskDone(idx) ? "Task #" + (idx + 1) + " marked DONE." : "Task not found.";
    }

    private boolean looksHinglishOrHindi(String low) {
        String[] markers = {"kya", "kaise", "hai", "hain", "nahi", "batao", "karo", "yaad", "seekh", "mera", "tum", "aap", "mujhe", "hum", "bhai", "shukriya", "theek", "kitna", "samay", "waqt", "mausam", "hasao"};
        for (String m : markers) if (low.contains(m)) return true;
        for (int i = 0; i < low.length(); i++) {
            char c = low.charAt(i);
            if ((c >= 0x0900 && c <= 0x097F) || (c >= 0x0600 && c <= 0x06FF)) return true;
        }
        return false;
    }

    public String getBatterySummary() {
        IntentFilter f = new IntentFilter(Intent.ACTION_BATTERY_CHANGED);
        Intent i = ctx.registerReceiver(null, f);
        if (i == null) return "Battery: unavailable";
        int level = i.getIntExtra(BatteryManager.EXTRA_LEVEL, -1);
        int scale = i.getIntExtra(BatteryManager.EXTRA_SCALE, -1);
        int status = i.getIntExtra(BatteryManager.EXTRA_STATUS, -1);
        int pct = (level >= 0 && scale > 0) ? (int) ((level * 100f) / scale) : -1;
        boolean charging = status == BatteryManager.BATTERY_STATUS_CHARGING || status == BatteryManager.BATTERY_STATUS_FULL;
        return "Battery: " + pct + "% (" + (charging ? "charging" : "discharging") + ")";
    }

    private JSONArray getArray(String key) {
        try { return new JSONArray(prefs.getString(key, "[]")); } catch (Exception e) { return new JSONArray(); }
    }

    private void appendItem(String key, String val) {
        JSONArray arr = getArray(key);
        arr.put(val);
        prefs.edit().putString(key, arr.toString()).apply();
    }

    private boolean deleteItem(String key, int idx) {
        JSONArray arr = getArray(key);
        if (idx < 0 || idx >= arr.length()) return false;
        JSONArray next = new JSONArray();
        for (int i = 0; i < arr.length(); i++) if (i != idx) next.put(arr.optString(i));
        prefs.edit().putString(key, next.toString()).apply();
        return true;
    }

    private String searchMemories(String lowQuery) {
        String[] words = lowQuery.split("[^a-zA-Z0-9\\u0900-\\u097F\\u0600-\\u06FF]+");
        JSONArray arr = getArray(KEY_ITEMS);
        int bestScore = 0; String best = null;
        for (int i = 0; i < arr.length(); i++) {
            String item = arr.optString(i, ""), il = item.toLowerCase(Locale.ROOT);
            int score = 0;
            for (String w : words) if (w.length() >= 3 && il.contains(w)) score++;
            if (score > bestScore) { bestScore = score; best = item; }
        }
        return bestScore > 0 ? best : null;
    }

    private String searchKb(String lowQuery, boolean isHi) {
        String[] words = lowQuery.split("[^a-zA-Z0-9]+");
        int bestScore = 0; String[] best = null;
        for (String[] entry : KB) {
            int score = 0;
            for (String w : words) if (w.length() >= 3 && entry[0].contains(w)) score++;
            if (score > bestScore) { bestScore = score; best = entry; }
        }
        return (best == null || bestScore == 0) ? null : (isHi ? best[1] : best[2]);
    }

    private Double evalSimpleMath(final String expr) {
        if (expr == null || expr.isEmpty() || expr.length() > 100) return null;
        if (!expr.matches("^[0-9.+\\-*/()%^\\s]+$") || !expr.matches(".*[+\\-*/%^].*")) return null;
        try {
            return new Object() {
                int pos = -1, ch;
                void nextChar() { ch = (++pos < expr.length()) ? expr.charAt(pos) : -1; }
                boolean eat(int c) { while (ch == ' ') nextChar(); if (ch == c) { nextChar(); return true; } return false; }
                double parse() { nextChar(); double x = parseExpr(); if (pos < expr.length()) throw new RuntimeException(); return x; }
                double parseExpr() { double x = parseTerm(); for (;;) { if (eat('+')) x += parseTerm(); else if (eat('-')) x -= parseTerm(); else return x; } }
                double parseTerm() { double x = parseFactor(); for (;;) { if (eat('*')) x *= parseFactor(); else if (eat('/')) x /= parseFactor(); else if (eat('%')) x %= parseFactor(); else return x; } }
                double parseFactor() {
                    if (eat('+')) return parseFactor();
                    if (eat('-')) return -parseFactor();
                    double x; int sp = pos;
                    if (eat('(')) { x = parseExpr(); eat(')'); }
                    else if ((ch >= '0' && ch <= '9') || ch == '.') { while ((ch >= '0' && ch <= '9') || ch == '.') nextChar(); x = Double.parseDouble(expr.substring(sp, pos)); }
                    else throw new RuntimeException();
                    if (eat('^')) x = Math.pow(x, parseFactor());
                    return x;
                }
            }.parse();
        } catch (Exception e) { return null; }
    }
}
