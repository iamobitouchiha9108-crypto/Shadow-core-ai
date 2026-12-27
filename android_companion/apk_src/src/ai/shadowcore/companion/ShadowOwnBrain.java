package ai.shadowcore.companion;

import android.app.ActivityManager;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.SharedPreferences;
import android.net.ConnectivityManager;
import android.net.NetworkCapabilities;
import android.os.BatteryManager;
import android.os.Build;
import android.os.Environment;
import android.os.StatFs;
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
 * SHADOW-CORE-AI v3.7.0 Native Brain + Real Device Telemetry + Persistent Tasks/Memory/Chat.
 * Warm, concise, voice-friendly replies. Zero hardcoded secrets or passwords.
 */
public class ShadowOwnBrain {
    private static final String PREF_MEM = "shadow_own_memory";
    private static final String KEY_ITEMS = "items_json";
    private static final String KEY_TASKS = "tasks_json";
    private static final String KEY_CHAT = "chat_history_json";

    private static final String[][] KB = new String[][]{
        {"python loop for while function list dict coding api",
         "Python quick ref:\n`for i in range(5): print(i)` (loop)\n`def naam(x): return x*2` (function)\nList `[1,2,3]` · Dict `{'a':1}`",
         "Python quick ref:\n`for i in range(5): print(i)` (loop)\n`def fn(x): return x*2` (function)\nList `[1,2,3]` · Dict `{'a':1}`"},
        {"termux pkg install command linux storage git",
         "Termux commands:\n`pkg update && pkg upgrade`\n`pkg install python git termux-api`\n`termux-setup-storage` · `bash start.sh`",
         "Termux commands:\n`pkg update && pkg upgrade`\n`pkg install python git termux-api`\n`termux-setup-storage` · `bash start.sh`"},
        {"linux bash shell grep find chmod df free uname",
         "Linux: `ls -la`, `df -h`, `free -h`, `uname -a`, `grep -rn word .`, `chmod 600 .env`.",
         "Linux: `ls -la`, `df -h`, `free -h`, `uname -a`, `grep -rn word .`, `chmod 600 .env`."},
        {"cyber security defense owasp sql injection xss csrf password hash audit",
         "OWASP Defense:\n- Parameterized SQL (stop SQLi)\n- HTML escape + CSP (stop XSS)\n- Salted PBKDF2 hash passwords\n- HTTPS/TLS + encrypted API keys",
         "OWASP Defense:\n- Parameterized SQL (SQLi)\n- HTML escaping + CSP (XSS)\n- Salted PBKDF2 hashing\n- HTTPS/TLS + encrypted secrets"},
        {"encryption hashing aes sha256 pbkdf2 fernet hmac",
         "Hashing (`SHA-256`, `PBKDF2`) one-way hota hai passwords ke liye. Encryption (`AES/Fernet`) secret key se decrypt hota hai.",
         "Hashing (`SHA-256`, `PBKDF2`) is one-way. Encryption (`AES/Fernet`) is reversible with a secret key."},
        {"network tcp ip http https dns port localhost vpn tls",
         "`127.0.0.1` sirf apne device ke liye hai. HTTPS traffic encrypt karta hai. Remote access ke liye VPN/TLS use karo.",
         "`127.0.0.1` is loopback only. HTTPS encrypts with TLS. Use VPN/TLS for private remote access."},
        {"git github clone pull push commit branch repo",
         "Git flow: `git status` → `git add .` → `git commit -m 'msg'` → `git pull` → `git push origin main`.",
         "Git flow: `git status` → `git add .` → `git commit -m 'msg'` → `git pull` → `git push origin main`."},
        {"html css javascript web frontend website app",
         "HTML structure banata hai, CSS design/mobile layout deta hai, aur JavaScript interaction/APIs chalata hai.",
         "HTML creates structure, CSS styles responsive layout, JavaScript powers logic and APIs."},
        {"client reply polite whatsapp message draft business",
         "Polite draft:\n\"Hello! Thank you for reaching out. Humne aapki request samajh li hai aur jald complete update denge.\"",
         "Polite draft:\n\"Hello! Thank you for reaching out. We understood your request and will share a complete update shortly.\""},
        {"sqlite sql database table backup wal",
         "SQLite ek single local file me pura database save karta hai — fast, safe, aur WAL mode supported.",
         "SQLite stores a full relational DB in a single local file with safe WAL concurrency."},
        {"jarvis ultron iron man ai strong",
         "JARVIS ka real power intelligence, speed, loyalty, aur owner control hai — rogue ya destructive hona nahi. SHADOW bilkul wahi mission follow karta hai!",
         "JARVIS means intelligence, precision, loyalty, and owner control — never rogue or destructive."},
        {"plan schedule study focus pomodoro goal productivity",
         "Top 3 rule: din ke 3 main kaam chuno, 25 min focus + 5 min break, aur track karo **Tasks** tab me!",
         "Top 3 rule: pick 3 priorities daily, 25/5 Pomodoro sprints, track in the **Tasks** tab!"}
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
            if (text.isEmpty()) return out.put("ok", true).put("output", "");
            String low = text.toLowerCase(Locale.ROOT);
            boolean isHi = looksHinglishOrHindi(low);

            if (low.equals("clear") || low.equals("cls")) {
                return out.put("ok", true).put("action", "clear").put("output", "");
            }
            if (low.equals("help") || low.equals("commands")) {
                return out.put("ok", true).put("source", "shadow").put("output",
                    "Main ye sab kar sakta hoon:\n" +
                    "• `briefing` ya `status` — Battery, RAM, storage aur tasks\n" +
                    "• `task add <kaam>` / `tasks` / `done <#>`\n" +
                    "• `yaad rakh <baat>` / `memory` / `forget <#>`\n" +
                    "• `plan <goal>` — Step-by-step plan\n" +
                    "• `passgen`, `uuid`, `sha256: text`, `b64enc: text`\n" +
                    "• Math: `500 ka 18%`, `10 km to miles`, `10 gb to mb`, `sqrt(144)`\n" +
                    "• Voice: `hindi me bolo`, `english me bolo`, `urdu me bolo`, `stop`");
            }

            // Direct voice controls
            if (low.matches("^(stop|stop\\s+speaking|chup|chup\\s+ho\\s+jao|quiet|ruk\\s+jao|band\\s+karo|shut\\s+up)[!.?]*$")) {
                return out.put("ok", true).put("action", "stop_speak").put("source", "voice").put("output", isHi ? "Theek hai, ruk gaya." : "Okay, stopped speaking.");
            }
            if (low.contains("hindi me bolo") || low.contains("hindi mein bolo") || low.contains("speak in hindi") || low.equals("hindi")) {
                return out.put("ok", true).put("action", "set_lang").put("lang", "hi-IN").put("source", "voice").put("output", "ठीक है, अब मैं हिंदी में बात करूँगा। बताइए क्या मदद करूँ?");
            }
            if (low.contains("urdu me bolo") || low.contains("urdu mein bolo") || low.contains("speak in urdu") || low.equals("urdu")) {
                return out.put("ok", true).put("action", "set_lang").put("lang", "ur-PK").put("source", "voice").put("output", "ٹھیک ہے، اب میں اردو میں بات کروں گا۔");
            }
            if (low.contains("english me bolo") || low.contains("english mein bolo") || low.contains("speak in english") || low.contains("hinglish me bolo") || low.equals("english") || low.equals("hinglish")) {
                return out.put("ok", true).put("action", "set_lang").put("lang", "auto").put("source", "voice").put("output", "Sure! Ab main clear English aur Hinglish mein baat karunga.");
            }

            // Cyber-defense safety guard
            if (low.matches(".*\\b(hack|hacking|exploit|crack\\s+password|ddos|phishing|malware|ransomware|bypass\\s+security|steal\\s+password|hack\\s+device|hack\\s+whatsapp|hack\\s+instagram)\\b.*")) {
                return out.put("ok", true).put("source", "defense").put("output", isHi
                    ? "Unauthorized hacking ya kisi ka security bypass main nahi kar sakta. Apne device ki safety check karne ke liye `briefing`, `status`, ya `passgen` bol sakte ho."
                    : "I can't help hack, exploit, or bypass security. For safe checks on your own device, try `briefing`, `status`, or `passgen`.");
            }

            if (low.equals("briefing") || low.equals("daily briefing") || low.equals("report") || low.contains("sab theek hai") || low.contains("phone kaisa hai") || low.contains("system check")) {
                return out.put("ok", true).put("source", "briefing").put("output", buildBriefing());
            }
            if (low.equals("date") || low.equals("time") || low.contains("samay") || low.contains("waqt") || low.contains("time kya") || low.contains("date kya")) {
                String now = new SimpleDateFormat("EEE, dd MMM yyyy, hh:mm a", Locale.getDefault()).format(new Date());
                return out.put("ok", true).put("source", "clock").put("output", isHi ? "Abhi time hai " + now + "." : "It is " + now + ".");
            }
            if (low.equals("battery") || low.contains("charge kitna") || low.contains("battery kitni")) {
                return out.put("ok", true).put("source", "battery").put("output", getBatterySummary());
            }
            if (low.equals("status") || low.equals("devices") || low.equals("diagnostics")) {
                JSONObject st = getDeviceStats();
                return out.put("ok", true).put("source", "telemetry").put("output",
                    "Phone " + st.optString("model") + " healthy hai.\n" +
                    "Battery " + st.optInt("battery_pct") + "% (" + (st.optBoolean("charging") ? "charging" : "not charging") + "). " +
                    "RAM used " + st.optInt("ram_used_pct") + "% (" + st.optString("ram_free_gb") + " GB free). " +
                    "Storage free " + st.optString("storage_free_gb") + " GB. " +
                    "Network: " + st.optString("network") + ". " +
                    "Open tasks: " + st.optInt("open_tasks_count") + ", memories: " + st.optInt("memories_count") + ".");
            }

            // Tasks
            if (low.equals("tasks") || low.equals("todo") || low.equals("reminders") || low.contains("mere task")) {
                return out.put("ok", true).put("source", "tasks").put("output", formatTasks());
            }
            Matcher tm = Pattern.compile("^(?:task\\s+add|add\\s+task|todo|remind\\s+me(?:\\s+to)?)\\s*[:\\-]?\\s*(.+)$", Pattern.CASE_INSENSITIVE).matcher(text);
            if (tm.matches()) {
                String title = tm.group(1).trim();
                addTaskApi(title, title.toLowerCase(Locale.ROOT).contains("urgent") ? "urgent" : "normal");
                return out.put("ok", true).put("source", "tasks").put("output", isHi
                    ? "Okay, task add kar diya: " + title + "."
                    : "Got it, task added: " + title + ".");
            }
            Matcher dm = Pattern.compile("^(?:done|task\\s+done|complete)\\s+#?(\\d+)$", Pattern.CASE_INSENSITIVE).matcher(low);
            if (dm.matches()) {
                int idx = Integer.parseInt(dm.group(1)) - 1;
                boolean ok = toggleTaskByIndex(idx, true);
                return out.put("ok", ok).put("source", "tasks").put("output", ok ? "Task number " + (idx + 1) + " done mark kar diya!" : "Task nahi mila.");
            }

            // Memory
            if (low.equals("memory") || low.equals("memories") || low.contains("kya yaad hai")) {
                JSONArray arr = getArray(KEY_ITEMS);
                if (arr.length() == 0) return out.put("ok", true).put("output", isHi ? "Abhi kuch saved nahi hai. Mujhe kuch sikhana ho to bolo: yaad rakh..." : "Nothing saved in memory yet. Say: remember...");
                StringBuilder sb = new StringBuilder("Mujhe ye yaad hai (" + arr.length() + "):\n");
                for (int i = 0; i < arr.length(); i++) sb.append("• #").append(i + 1).append(" ").append(arr.optString(i)).append("\n");
                return out.put("ok", true).put("source", "memory").put("output", sb.toString().trim());
            }
            if (low.startsWith("forget ")) {
                int idx = Integer.parseInt(text.substring(7).trim()) - 1;
                return deleteItem(KEY_ITEMS, idx)
                    ? out.put("ok", true).put("output", "Memory number " + (idx + 1) + " delete kar di.")
                    : out.put("ok", false).put("error", "Invalid memory number.");
            }
            Matcher lm = Pattern.compile("^(?:yaad\\s+rakh(?:na|o)?|remember(?:\\s+that)?|seekh\\s+lo|learn|note\\s+kar(?:o|lo)?)\\s*[:\\-]?\\s*(.+)$", Pattern.CASE_INSENSITIVE).matcher(text);
            if (lm.matches()) {
                String fact = lm.group(1).trim();
                if (fact.length() >= 3) {
                    appendItem(KEY_ITEMS, fact);
                    return out.put("ok", true).put("source", "memory").put("output", isHi ? "Theek hai, yaad rakh liya: " + fact : "Got it, I'll remember: " + fact);
                }
            }

            // Utilities & Math Pro
            String util = tryUtilities(text, low);
            if (util != null) return out.put("ok", true).put("source", "tool").put("output", util);

            // Planner & codegen
            Matcher pm = Pattern.compile("^(?:plan|roadmap|checklist)\\s*[:\\-]?\\s*(.+)$", Pattern.CASE_INSENSITIVE).matcher(text);
            if (pm.matches()) {
                String g = pm.group(1).trim();
                return out.put("ok", true).put("source", "planner").put("output",
                    g + " ka simple plan:\n" +
                    "1. Goal clear karo.\n" +
                    "2. Zaroori tools aur files ready karo.\n" +
                    "3. Chhota working version pehle banao.\n" +
                    "4. Test aur safety check karo.\n" +
                    "5. Backup lo aur complete karo.");
            }
            if (low.startsWith("code ")) {
                String topic = low.substring(5).trim();
                if (topic.contains("html")) return out.put("ok", true).put("output", "HTML button code ready hai:\n`<button style=\"background:#063;color:#0f8;padding:10px 18px;border:1px solid #0f8;border-radius:8px\">RUN</button>`");
                if (topic.contains("sql")) return out.put("ok", true).put("output", "SQL table code ready hai:\n`CREATE TABLE notes (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, body TEXT);`");
                if (topic.contains("python") || topic.contains("api")) return out.put("ok", true).put("output", "Python server code ready hai:\n`from http.server import HTTPServer, BaseHTTPRequestHandler\nclass H(BaseHTTPRequestHandler):\n  def do_GET(s): s.send_response(200); s.end_headers(); s.wfile.write(b'OK')\nHTTPServer(('127.0.0.1',8080),H).serve_forever()`");
                return out.put("ok", true).put("output", "Try: code python, code html, or code sql.");
            }

            // Natural Everyday Conversation
            if (low.matches("^(hi|hello|hey|yo|hii+|salam|namaste|namaskar|assalam\\s*alaikum)(\\s+(shadow|jarvis|ai|bhai|boss|sir|dost))?[!.?]*$")) {
                return out.put("ok", true).put("source", "shadow").put("output", isHi
                    ? "Hello! Haan bolo, main sun raha hoon. Kya baat karni hai?"
                    : "Hi! I am Shadow, listening and ready. How can I help?");
            }
            if (low.contains("sun rahe ho") || low.contains("awaz aa rahi") || low.contains("can you hear me") || low.contains("mic test") || low.contains("hello testing") || low.contains("bolo na") || low.contains("baat karo")) {
                return out.put("ok", true).put("source", "shadow").put("output", isHi
                    ? "Haan, bilkul! Meri awaz saaf aa rahi hai? Batao kya baat karni hai."
                    : "Yes, I can hear you! Can you hear my voice clearly? Go ahead and talk.");
            }
            if (low.contains("kaise ho") || low.contains("how are you") || low.contains("kya haal") || low.contains("kya chal raha")) {
                return out.put("ok", true).put("source", "shadow").put("output", isHi
                    ? "Main bilkul badhiya hoon! Tum sunao, aaj kya plan hai?"
                    : "I am doing great and ready to help. How are you doing today?");
            }
            if (low.contains("who are you") || low.contains("tum kaun") || low.contains("tera naam") || low.contains("naam kya") || low.contains("your name") || low.contains("jarvis") || low.contains("ultron")) {
                return out.put("ok", true).put("source", "shadow").put("output", isHi
                    ? "Main Shadow hoon, tumhara personal AI assistant. Mujhse voice ya chat me seedha baat karo."
                    : "I am Shadow, your personal AI assistant. You can talk to me by voice or chat anytime.");
            }
            if (low.contains("kya kar sakte ho") || low.contains("what can you do") || low.equals("features")) {
                return out.put("ok", true).put("source", "shadow").put("output", isHi
                    ? "Main tumse baat kar sakta hoon, phone ka battery aur RAM status bata sakta hoon, tasks aur memories save kar sakta hoon, calculation aur password tools chala sakta hoon. Settings me apni Gemini ya OpenAI key lagane se main kisi bhi sawal ka full AI jawab dunga."
                    : "I can chat with you, check battery, RAM and storage, manage tasks and memories, run math and security tools, and answer anything with your optional Gemini or OpenAI key in Settings.");
            }
            if (low.contains("kaun banaya") || low.contains("who made you") || low.contains("who created you")) {
                return out.put("ok", true).put("source", "shadow").put("output", isHi
                    ? "Mujhe ek self-hosted personal assistant ke roop me banaya gaya hai, jisse tumhara data aur control hamesha tumhare phone par rahe."
                    : "I was built as a self-hosted personal assistant so your data and control stay with you.");
            }
            if (low.matches("^(bhai|dost|bro|yaar)[!.?]*$")) {
                return out.put("ok", true).put("source", "shadow").put("output", isHi ? "Haan bhai, bolo! Kya kaam hai?" : "Hey! Tell me what you need.");
            }
            if (low.contains("shukriya") || low.contains("thank") || low.contains("thanks")) {
                return out.put("ok", true).put("source", "shadow").put("output", isHi ? "Koi baat nahi! Hamesha ready hoon." : "You're welcome! Anytime.");
            }
            if (low.contains("good morning")) return out.put("ok", true).put("source", "briefing").put("output", "Good morning! " + buildBriefing());
            if (low.contains("good afternoon")) return out.put("ok", true).put("source", "shadow").put("output", isHi ? "Good afternoon! Kaise chal raha hai din?" : "Good afternoon! How is your day going?");
            if (low.contains("good evening")) return out.put("ok", true).put("source", "shadow").put("output", isHi ? "Good evening! Batao aaj ka din kaisa raha?" : "Good evening! How was your day?");
            if (low.contains("good night") || low.contains("so raha") || low.contains("so jata")) {
                return out.put("ok", true).put("source", "shadow").put("output", isHi ? "Good night! Aaram se so jao, kal milte hain." : "Good night! Rest well.");
            }
            if (low.contains("bore ho raha") || low.contains("bored")) {
                return out.put("ok", true).put("source", "shadow").put("output", isHi ? "Chalo koi joke sunau, ya naya project plan karein? Bolo 'joke'!" : "Want to hear a joke or plan a quick project? Just say joke!");
            }
            if (low.contains("thak gaya") || low.contains("tired")) {
                return out.put("ok", true).put("source", "shadow").put("output", isHi ? "Thoda paani piyo aur 10 minute rest kar lo. Kaam baad me bhi ho jayega." : "Drink some water and take a short break. You earned it.");
            }
            if (low.contains("joke") || low.contains("hasao")) {
                return out.put("ok", true).put("source", "shadow").put("output", isHi
                    ? "Ek coder dukaan par gaya. Wife ne kaha 1 litre doodh lana, agar ande mile to 10 le aana. Coder 10 litre doodh le aaya!"
                    : "A programmer's wife says: buy a carton of milk, and if they have eggs, get six. He came back with six cartons of milk!");
            }
            if (low.contains("motivat") || low.contains("himmat") || low.contains("inspire")) {
                return out.put("ok", true).put("source", "shadow").put("output", isHi ? "Chhota step bhi daily lene se bada result aata hai. Bas aaj ka ek kaam poora karo!" : "Small daily progress builds big results. Focus on finishing one important thing today.");
            }
            if (low.contains("fact") || low.contains("ek baat batao") || low.contains("kuch naya batao")) {
                return out.put("ok", true).put("source", "shadow").put("output", isHi
                    ? "Interesting fact: Aaj ka normal smartphone NASA ke Apollo 11 moon computer se lakho guna zyada powerful hai!"
                    : "Fun fact: Your smartphone is millions of times more powerful than the computer that landed Apollo 11 on the Moon.");
            }
            if (low.contains("whatsapp") || low.contains("instagram") || low.contains("sms")) {
                return out.put("ok", true).put("source", "shadow").put("output", isHi
                    ? "Honest update: Bina official permission ke main message nahi bhej sakta. Reply draft chahiye to likho client reply draft."
                    : "I can't send messages without official API permission. Ask for client reply draft if you want a polite message.");
            }
            if (low.contains("weather") || low.contains("mausam") || low.contains("stock price") || low.contains("bitcoin") || low.contains("news today") || low.contains("score")) {
                return out.put("ok", true).put("source", "shadow").put("output", isHi
                    ? "Ye live internet info hai, offline me main galat guess nahi karunga."
                    : "That needs live internet data, and I won't guess live info offline.");
            }

            // Memory + KB retrieval
            String memHit = searchMemories(low);
            if (memHit != null) return out.put("ok", true).put("source", "memory").put("output", isHi ? "Mujhe yaad hai: " + memHit : "From memory: " + memHit);
            String kbHit = searchKb(low, isHi);
            if (kbHit != null) return out.put("ok", true).put("source", "shadow").put("output", kbHit);

            return out.put("ok", true).put("needs_cloud", true).put("source", "shadow").put("output", isHi
                ? "Abhi mere offline brain me iska exact jawab nahi hai. Settings me apni free Gemini ya OpenAI key daal doge to main kisi bhi sawal ka smart jawab de sakunga, ya yaad rakh likh kar mujhe sikha do."
                : "I don't have an exact offline answer for that yet. Add your own Gemini or OpenAI key in Settings for full AI answers, or teach me with remember.");
        } catch (Exception e) {
            try { return out.put("ok", false).put("error", e.getMessage()); } catch (Exception ignored) { return out; }
        }
    }

    // ---- Real Device Telemetry ----
    public JSONObject getDeviceStats() {
        JSONObject j = new JSONObject();
        try {
            IntentFilter f = new IntentFilter(Intent.ACTION_BATTERY_CHANGED);
            Intent i = ctx.registerReceiver(null, f);
            int pct = -1;
            boolean charging = false;
            if (i != null) {
                int lv = i.getIntExtra(BatteryManager.EXTRA_LEVEL, -1);
                int sc = i.getIntExtra(BatteryManager.EXTRA_SCALE, -1);
                int st = i.getIntExtra(BatteryManager.EXTRA_STATUS, -1);
                pct = (lv >= 0 && sc > 0) ? (int) ((lv * 100f) / sc) : -1;
                charging = st == BatteryManager.BATTERY_STATUS_CHARGING || st == BatteryManager.BATTERY_STATUS_FULL;
            }
            ActivityManager am = (ActivityManager) ctx.getSystemService(Context.ACTIVITY_SERVICE);
            ActivityManager.MemoryInfo mi = new ActivityManager.MemoryInfo();
            int ramUsedPct = -1;
            String ramFreeGb = "N/A";
            if (am != null) {
                am.getMemoryInfo(mi);
                if (mi.totalMem > 0) {
                    ramUsedPct = (int) (((mi.totalMem - mi.availMem) * 100L) / mi.totalMem);
                    ramFreeGb = String.format(Locale.US, "%.1f", mi.availMem / (1024.0 * 1024.0 * 1024.0));
                }
            }
            StatFs sf = new StatFs(Environment.getDataDirectory().getPath());
            double freeGb = (sf.getAvailableBlocksLong() * sf.getBlockSizeLong()) / (1024.0 * 1024.0 * 1024.0);

            String net = "Offline";
            ConnectivityManager cm = (ConnectivityManager) ctx.getSystemService(Context.CONNECTIVITY_SERVICE);
            if (cm != null && cm.getActiveNetwork() != null) {
                NetworkCapabilities nc = cm.getNetworkCapabilities(cm.getActiveNetwork());
                if (nc != null) {
                    if (nc.hasTransport(NetworkCapabilities.TRANSPORT_WIFI)) net = "Wi-Fi";
                    else if (nc.hasTransport(NetworkCapabilities.TRANSPORT_CELLULAR)) net = "Mobile Data";
                    else net = "Online";
                }
            }

            j.put("model", Build.MANUFACTURER + " " + Build.MODEL)
             .put("android_ver", Build.VERSION.RELEASE)
             .put("sdk", Build.VERSION.SDK_INT)
             .put("cores", Runtime.getRuntime().availableProcessors())
             .put("battery_pct", pct)
             .put("charging", charging)
             .put("ram_used_pct", ramUsedPct)
             .put("ram_free_gb", ramFreeGb)
             .put("storage_free_gb", String.format(Locale.US, "%.1f", freeGb))
             .put("network", net)
             .put("memories_count", getArray(KEY_ITEMS).length())
             .put("open_tasks_count", countOpenTasks());
        } catch (Exception ignored) {}
        return j;
    }

    public String getBatterySummary() {
        JSONObject s = getDeviceStats();
        return "Battery abhi " + s.optInt("battery_pct", -1) + "% hai, " + (s.optBoolean("charging") ? "aur charging chal rahi hai." : "charging par nahi hai.");
    }

    public String buildBriefing() {
        JSONObject s = getDeviceStats();
        String now = new SimpleDateFormat("EEE, dd MMM, hh:mm a", Locale.getDefault()).format(new Date());
        int openTasks = s.optInt("open_tasks_count");
        return "Shadow briefing (" + now + ").\n" +
            "Phone " + s.optString("model") + " ready hai. " +
            "Battery " + s.optInt("battery_pct") + "%, " +
            "RAM " + s.optInt("ram_used_pct") + "% used, " +
            "aur " + s.optString("storage_free_gb") + " GB storage free hai. " +
            "Network: " + s.optString("network") + ". " +
            (openTasks == 0 ? "Abhi koi pending task nahi hai." : "Tumhare " + openTasks + " open tasks hain.");
    }

    // ---- JSON APIs for Multi-Tab App UI ----
    public String getTasksJson() { return getArray(KEY_TASKS).toString(); }
    public String addTaskApi(String title, String priority) {
        if (title == null || title.trim().isEmpty()) return "[]";
        JSONArray arr = getArray(KEY_TASKS);
        try {
            JSONObject obj = new JSONObject()
                .put("id", System.currentTimeMillis())
                .put("title", title.trim())
                .put("priority", (priority == null || priority.isEmpty()) ? "normal" : priority)
                .put("done", false);
            JSONArray next = new JSONArray();
            next.put(obj);
            for (int i = 0; i < arr.length(); i++) next.put(arr.optJSONObject(i));
            prefs.edit().putString(KEY_TASKS, next.toString()).apply();
            return next.toString();
        } catch (Exception e) { return arr.toString(); }
    }
    public String toggleTaskApi(long id) {
        JSONArray arr = getArray(KEY_TASKS);
        for (int i = 0; i < arr.length(); i++) {
            JSONObject o = arr.optJSONObject(i);
            if (o != null && o.optLong("id") == id) {
                try { o.put("done", !o.optBoolean("done", false)); } catch (Exception ignored) {}
            }
        }
        prefs.edit().putString(KEY_TASKS, arr.toString()).apply();
        return arr.toString();
    }
    public String deleteTaskApi(long id) {
        JSONArray arr = getArray(KEY_TASKS);
        JSONArray next = new JSONArray();
        for (int i = 0; i < arr.length(); i++) {
            JSONObject o = arr.optJSONObject(i);
            if (o != null && o.optLong("id") != id) next.put(o);
        }
        prefs.edit().putString(KEY_TASKS, next.toString()).apply();
        return next.toString();
    }

    public String getMemoriesJson() { return getArray(KEY_ITEMS).toString(); }
    public String addMemoryApi(String fact) {
        if (fact != null && fact.trim().length() >= 2) appendItem(KEY_ITEMS, fact.trim());
        return getArray(KEY_ITEMS).toString();
    }
    public String deleteMemoryApi(int index) {
        deleteItem(KEY_ITEMS, index);
        return getArray(KEY_ITEMS).toString();
    }

    public JSONArray getChatHistory() { return getArray(KEY_CHAT); }
    public void appendChat(String role, String text, String source) {
        JSONArray arr = getArray(KEY_CHAT);
        try {
            String ts = new SimpleDateFormat("HH:mm", Locale.getDefault()).format(new Date());
            arr.put(new JSONObject().put("role", role).put("text", text).put("source", source).put("time", ts));
            if (arr.length() > 80) {
                JSONArray trimmed = new JSONArray();
                for (int i = arr.length() - 80; i < arr.length(); i++) trimmed.put(arr.optJSONObject(i));
                arr = trimmed;
            }
            prefs.edit().putString(KEY_CHAT, arr.toString()).apply();
        } catch (Exception ignored) {}
    }
    public void clearChat() { prefs.edit().putString(KEY_CHAT, "[]").apply(); }

    public String runUtility(String cmd) {
        String u = tryUtilities(cmd, cmd.toLowerCase(Locale.ROOT));
        return u != null ? u : "Invalid utility input.";
    }

    // ---- Utilities ----
    private String tryUtilities(String raw, String low) {
        if (low.matches("^(passgen|gen\\s*password|generate\\s*password|random\\s*password|strong\\s*password)(\\s+\\d+)?$")) {
            Matcher m = Pattern.compile("(\\d+)").matcher(low);
            int len = m.find() ? Math.max(12, Math.min(Integer.parseInt(m.group(1)), 48)) : 18;
            String chars = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789!@#$%^&*-_";
            StringBuilder sb = new StringBuilder();
            for (int i = 0; i < len; i++) sb.append(chars.charAt(rng.nextInt(chars.length())));
            return sb.toString();
        }
        if (low.equals("uuid") || low.equals("gen uuid")) return UUID.randomUUID().toString();
        Matcher sha = Pattern.compile("^sha256\\s*[: ]+\\s*(.+)$", Pattern.CASE_INSENSITIVE).matcher(raw);
        if (sha.matches()) {
            try {
                MessageDigest md = MessageDigest.getInstance("SHA-256");
                byte[] d = md.digest(sha.group(1).getBytes(StandardCharsets.UTF_8));
                StringBuilder hex = new StringBuilder();
                for (byte b : d) hex.append(String.format("%02x", b));
                return hex.toString();
            } catch (Exception e) { return "Hash error: " + e.getMessage(); }
        }
        Matcher be = Pattern.compile("^(?:b64enc|base64\\s+encode)\\s*[: ]+\\s*(.+)$", Pattern.CASE_INSENSITIVE).matcher(raw);
        if (be.matches()) return Base64.encodeToString(be.group(1).getBytes(StandardCharsets.UTF_8), Base64.NO_WRAP);
        Matcher bd = Pattern.compile("^(?:b64dec|base64\\s+decode)\\s*[: ]+\\s*(.+)$", Pattern.CASE_INSENSITIVE).matcher(raw);
        if (bd.matches()) {
            try { return new String(Base64.decode(bd.group(1), Base64.DEFAULT), StandardCharsets.UTF_8); }
            catch (Exception e) { return "Invalid Base64 input."; }
        }
        Matcher wc = Pattern.compile("^(?:words|wordcount)\\s*[: ]+\\s*(.+)$", Pattern.CASE_INSENSITIVE).matcher(raw);
        if (wc.matches()) {
            String body = wc.group(1).trim();
            return "Words: " + body.split("\\s+").length + " · Chars: " + body.length();
        }
        Matcher p1 = Pattern.compile("^(\\d+(?:\\.\\d+)?)\\s*(?:ka|of)\\s*(\\d+(?:\\.\\d+)?)\\s*%$").matcher(low);
        if (p1.matches()) {
            double b = Double.parseDouble(p1.group(1)), p = Double.parseDouble(p1.group(2));
            return fmtNum(p) + "% of " + fmtNum(b) + " = **" + fmtNum(b * p / 100.0) + "**";
        }
        Matcher p2 = Pattern.compile("^(\\d+(?:\\.\\d+)?)\\s*%\\s*(?:of|ka)\\s*(\\d+(?:\\.\\d+)?)$").matcher(low);
        if (p2.matches()) {
            double p = Double.parseDouble(p2.group(1)), b = Double.parseDouble(p2.group(2));
            return fmtNum(p) + "% of " + fmtNum(b) + " = **" + fmtNum(b * p / 100.0) + "**";
        }
        Matcher um = Pattern.compile("^(-?\\d+(?:\\.\\d+)?)\\s*(km|mi|miles|kg|lb|c|f|gb|mb|kb)\\s*(?:to|in|me)\\s*(km|mi|miles|kg|lb|c|f|gb|mb|kb)$").matcher(low);
        if (um.matches()) {
            double v = Double.parseDouble(um.group(1));
            String u1 = um.group(2).equals("miles") ? "mi" : um.group(2);
            String u2 = um.group(3).equals("miles") ? "mi" : um.group(3);
            switch (u1 + "->" + u2) {
                case "km->mi": return fmtNum(v) + " km = **" + fmtNum(v * 0.621371) + " mi**";
                case "mi->km": return fmtNum(v) + " mi = **" + fmtNum(v / 0.621371) + " km**";
                case "kg->lb": return fmtNum(v) + " kg = **" + fmtNum(v * 2.20462) + " lb**";
                case "lb->kg": return fmtNum(v) + " lb = **" + fmtNum(v / 2.20462) + " kg**";
                case "c->f": return fmtNum(v) + "°C = **" + fmtNum(v * 9.0 / 5.0 + 32.0) + "°F**";
                case "f->c": return fmtNum(v) + "°F = **" + fmtNum((v - 32.0) * 5.0 / 9.0) + "°C**";
                case "gb->mb": return fmtNum(v) + " GB = **" + fmtNum(v * 1024.0) + " MB**";
                case "mb->gb": return fmtNum(v) + " MB = **" + fmtNum(v / 1024.0) + " GB**";
                case "mb->kb": return fmtNum(v) + " MB = **" + fmtNum(v * 1024.0) + " KB**";
                case "kb->mb": return fmtNum(v) + " KB = **" + fmtNum(v / 1024.0) + " MB**";
            }
        }
        Matcher mf = Pattern.compile("^(sqrt|sin|cos|log)\\s*\\(?\\s*(-?\\d+(?:\\.\\d+)?)\\s*\\)?$").matcher(low);
        if (mf.matches()) {
            String fn = mf.group(1); double n = Double.parseDouble(mf.group(2));
            if (fn.equals("sqrt") && n >= 0) return "sqrt(" + fmtNum(n) + ") = **" + fmtNum(Math.sqrt(n)) + "**";
            if (fn.equals("log") && n > 0) return "log10(" + fmtNum(n) + ") = **" + fmtNum(Math.log10(n)) + "**";
            if (fn.equals("sin")) return "sin(" + fmtNum(n) + ") = **" + fmtNum(Math.sin(n)) + "**";
            if (fn.equals("cos")) return "cos(" + fmtNum(n) + ") = **" + fmtNum(Math.cos(n)) + "**";
        }
        String mathCand = low.replaceFirst("^(calculate|calc|what is|kitna hai|hisaab)\\s+", "").replaceAll("[?=]+$", "").trim();
        Double mathVal = evalSimpleMath(mathCand);
        if (mathVal != null) return "`" + mathCand + "` = **" + fmtNum(mathVal) + "**";
        return null;
    }

    private boolean toggleTaskByIndex(int idx, boolean done) {
        JSONArray arr = getArray(KEY_TASKS);
        if (idx < 0 || idx >= arr.length()) return false;
        try {
            JSONObject o = arr.optJSONObject(idx);
            if (o != null) o.put("done", done);
            prefs.edit().putString(KEY_TASKS, arr.toString()).apply();
            return true;
        } catch (Exception e) { return false; }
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
        if (arr.length() == 0) return "No tasks yet. Use **Tasks** tab or `task add <title>`.";
        StringBuilder sb = new StringBuilder("**Tasks**\n");
        for (int i = 0; i < arr.length(); i++) {
            JSONObject o = arr.optJSONObject(i);
            if (o == null) continue;
            sb.append("• #").append(i + 1).append(o.optBoolean("done") ? " [DONE] " : " [OPEN] ").append(o.optString("title")).append("\n");
        }
        return sb.toString().trim();
    }

    private String fmtNum(double v) {
        if (v == Math.rint(v) && Math.abs(v) < 1e15) return String.valueOf((long) v);
        return String.valueOf(Math.round(v * 10000.0) / 10000.0);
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
