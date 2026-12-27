package ai.shadowcore.companion;

import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.SharedPreferences;
import android.os.BatteryManager;
import android.os.Build;

import org.json.JSONArray;
import org.json.JSONObject;

import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.Locale;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * Self-contained native SHADOW Own AI Engine (zero Ollama, zero external API required).
 * - Multilingual dialogue in Hinglish, Hindi, Urdu, and English
 * - Persistent owner-teachable memory ("yaad rakh ...", "remember ...", "seekh lo ...")
 * - Built-in offline knowledge base + keyword/token scoring
 * - Real Android device info, battery, date/time, and safe math evaluator
 */
public class ShadowOwnBrain {
    private static final String PREF_MEM = "shadow_own_memory";
    private static final String KEY_ITEMS = "items_json";

    private static final String[][] KB = new String[][]{
        {"python loop for while function list dict coding",
         "Python me loop ke liye: for i in range(5): print(i)\nCondition loop: while cond:\nFunction: def naam(x): return x * 2",
         "In Python: `for i in range(5): print(i)` repeats 5 times. Functions use `def fn(x): return x * 2`."},
        {"termux pkg install command linux storage git",
         "Termux main commands:\npkg update && pkg upgrade\npkg install python git\ntermux-setup-storage\nls / cd folder / bash start.sh",
         "Termux commands: pkg update && pkg upgrade, pkg install python git, termux-setup-storage, ls, cd."},
        {"cyber security defense sql injection xss password hash",
         "Cyber defense basics:\n1. SQL injection rokne ke liye parameterized queries\n2. XSS ke liye HTML escape\n3. Passwords random salt + PBKDF2 hash\n4. API keys kabhi plain text me mat rakho",
         "Defense basics: parameterized SQL queries, HTML escaping for XSS, salted PBKDF2 password hashing, encrypted secrets."},
        {"git github clone pull push commit repo",
         "Git commands:\ngit status (changes)\ngit add . (select)\ngit commit -m 'msg' (save)\ngit pull (update)\ngit push origin main (upload)",
         "Git workflow: git status, git add ., git commit -m 'msg', git pull, git push origin main."},
        {"html css javascript web frontend website app",
         "HTML structure banata hai, CSS colors/layout/mobile design deta hai, aur JavaScript buttons/logic/API chalata hai.",
         "HTML defines structure, CSS styles responsive layout, and JavaScript handles interaction and logic."},
        {"client reply polite whatsapp message draft business",
         "Client ke liye polite draft:\n\"Hello! Thank you for reaching out. Humne aapki request samajh li hai aur jald complete update denge.\"\n\nEnglish:\n\"Hello! Thank you for reaching out. We have understood your request and will update you shortly.\"",
         "Polite client draft: \"Hello! Thank you for reaching out. We have understood your request and will share an update shortly.\""},
        {"sqlite sql database table backup",
         "SQLite ek single local file me database save karta hai (Android ke liye fast aur safe). WAL mode concurrent access ke liye best hai.",
         "SQLite stores an entire SQL database in a single local file. WAL mode improves concurrency."},
        {"plan schedule study focus pomodoro goal productivity",
         "Best daily plan:\n1. Sirf 3 main kaam chuno\n2. 25 min focus + 5 min break\n3. Raat ko review karo aur 'yaad rakh task: ...' se save karo",
         "Daily plan: pick 3 priorities, run 25-min focus sprints with 5-min breaks, and log tomorrow's tasks."}
    };

    private final Context ctx;
    private final SharedPreferences prefs;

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
                out.put("ok", true).put("action", "clear").put("output", "");
                return out;
            }
            if (low.equals("help")) {
                out.put("ok", true).put("output",
                    "SHADOW-CORE-AI v3.4.0 (Standalone APK Own Engine)\n" +
                    "Commands:\n" +
                    "  status             Real Android device, RAM & battery info\n" +
                    "  battery            Battery percentage & charging state\n" +
                    "  memory             List your saved learned memories\n" +
                    "  forget <number>    Delete a saved memory item\n" +
                    "  date / time        Current local date & time\n" +
                    "  clear              Clear terminal screen\n" +
                    "  help               Show this help\n\n" +
                    "Direct Chat (seedha baat karo!):\n" +
                    "  hi shadow / kaise ho / joke / motivation\n" +
                    "  yaad rakh <baat>   (save to own memory)\n" +
                    "  seekh lo <answer>  (teach SHADOW)\n" +
                    "  125 * 48           (exact math calculation)");
                return out;
            }
            if (low.equals("date") || low.equals("time") || low.contains("samay") || low.contains("waqt")) {
                String now = new SimpleDateFormat("yyyy-MM-dd HH:mm:ss z", Locale.getDefault()).format(new Date());
                out.put("ok", true).put("output", "Current device time: " + now);
                return out;
            }
            if (low.equals("battery") || low.contains("charge kitna")) {
                out.put("ok", true).put("output", getBatterySummary());
                return out;
            }
            if (low.equals("status") || low.equals("devices") || low.equals("diagnostics")) {
                String st = "SHADOW-CORE-AI v3.4.0 (Standalone APK)\n" +
                    "Engine: SHADOW Own Brain (Built-in, zero external dependency)\n" +
                    "Device: " + Build.MANUFACTURER + " " + Build.MODEL + "\n" +
                    "Android: " + Build.VERSION.RELEASE + " (API " + Build.VERSION.SDK_INT + ")\n" +
                    getBatterySummary() + "\n" +
                    "Saved memories: " + getMemories().length();
                out.put("ok", true).put("output", st);
                return out;
            }
            if (low.equals("memory") || low.equals("memories")) {
                JSONArray arr = getMemories();
                if (arr.length() == 0) {
                    out.put("ok", true).put("output", "Abhi koi saved memory nahi hai. Likho: yaad rakh <baat>");
                } else {
                    StringBuilder sb = new StringBuilder("Saved memories (" + arr.length() + "):\n");
                    for (int i = 0; i < arr.length(); i++) {
                        sb.append("  #").append(i + 1).append(" ").append(arr.getString(i)).append("\n");
                    }
                    out.put("ok", true).put("output", sb.toString().trim());
                }
                return out;
            }
            if (low.startsWith("forget ")) {
                String numStr = text.substring(7).trim();
                int idx = Integer.parseInt(numStr) - 1;
                if (deleteMemory(idx)) {
                    out.put("ok", true).put("output", "Memory #" + (idx + 1) + " deleted.");
                } else {
                    out.put("ok", false).put("error", "Invalid memory number.");
                }
                return out;
            }

            // Teach / learn directly from terminal!
            Pattern learnPat = Pattern.compile("^(?:yaad\\s+rakh(?:na|o)?|remember(?:\\s+that)?|seekh\\s+lo|learn|note\\s+kar(?:o|lo)?)\\s*[:\\-]?\\s*(.+)$", Pattern.CASE_INSENSITIVE);
            Matcher lm = learnPat.matcher(text);
            if (lm.matches()) {
                String fact = lm.group(1).trim();
                if (fact.length() >= 3) {
                    saveMemory(fact);
                    String reply = isHi
                        ? "Seekh liya! Maine ye apni memory me save kar liya:\n\"" + fact + "\""
                        : "Learned & saved to my own memory:\n\"" + fact + "\"";
                    out.put("ok", true).put("output", "SHADOW > " + reply);
                    return out;
                }
            }

            // Safe math evaluation
            String mathCand = low.replaceFirst("^(calculate|calc|what is|kitna hai|hisaab)\\s+", "").replaceAll("[?=]+$", "").trim();
            Double mathVal = evalSimpleMath(mathCand);
            if (mathVal != null) {
                String formatted = (mathVal == Math.rint(mathVal) && Math.abs(mathVal) < 1e15)
                    ? String.valueOf(mathVal.longValue())
                    : String.valueOf(Math.round(mathVal * 1000000.0) / 1000000.0);
                out.put("ok", true).put("output", "SHADOW > Verified calculation: " + mathCand + " = " + formatted);
                return out;
            }

            // Dialogue
            if (low.matches("^(hi|hello|hey|yo|hii+|salam|namaste|namaskar)(\\s+(shadow|ai|bhai|boss|sir))?[!.?]*$")) {
                out.put("ok", true).put("output", isHi
                    ? "SHADOW > Hello! Main SHADOW hoon — tumhara apna built-in AI brain. Seedha yahi baat karo ya command chalao!"
                    : "SHADOW > Hello! I'm SHADOW, running on my own built-in AI brain. Talk to me directly or run 'help'!");
                return out;
            }
            if (low.contains("kaise ho") || low.contains("how are you") || low.contains("kya haal")) {
                out.put("ok", true).put("output", isHi
                    ? "SHADOW > Main bilkul badhiya hoon! Bina kisi external app ke ready hoon. Batao aaj kya baat ya kaam karna hai?"
                    : "SHADOW > I'm running great on my built-in SHADOW engine! What can I help you with today?");
                return out;
            }
            if (low.contains("who are you") || low.contains("tum kaun") || low.contains("tera naam") || low.contains("your name")) {
                out.put("ok", true).put("output", isHi
                    ? "SHADOW > Main SHADOW-CORE-AI v3.4.0 hoon — tumhara khud ka personal AI assistant. Mere paas apna built-in brain + memory hai (no external dependency)."
                    : "SHADOW > I am SHADOW-CORE-AI v3.4.0 — your own standalone personal AI assistant with built-in brain and persistent local memory.");
                return out;
            }
            if (low.contains("shukriya") || low.contains("thank")) {
                out.put("ok", true).put("output", isHi ? "SHADOW > Welcome! Koi aur kaam ho to batao." : "SHADOW > You're welcome! Ask anytime.");
                return out;
            }
            if (low.contains("joke") || low.contains("hasao") || low.contains("majak")) {
                out.put("ok", true).put("output", isHi
                    ? "SHADOW > Ek coder dukaan par gaya: '1 litre doodh dena, agar ande mile to 10 le aana.' Woh 10 litre doodh lekar aa gaya!"
                    : "SHADOW > A programmer went shopping: 'Get milk, and if they have eggs, get a dozen.' They came back with 12 cartons of milk.");
                return out;
            }
            if (low.contains("motivat") || low.contains("himmat") || low.contains("inspire")) {
                out.put("ok", true).put("output", isHi
                    ? "SHADOW > Chhote daily steps hi bade systems banate hain. Aaj bas ek zaroori kaam poora karo!"
                    : "SHADOW > Small consistent steps build unstoppable systems. Complete one important task today!");
                return out;
            }
            if (low.contains("whatsapp") || low.contains("instagram") || low.contains("sms")) {
                out.put("ok", true).put("output", isHi
                    ? "SHADOW > Honest status: Bina official API permission ke message khud send nahi hoga. Ready polite draft chahiye to likho: 'client reply draft'. Live Termux SMS bridge ke liye SERVER button se backend connect karo."
                    : "SHADOW > Honest status: No message was sent. Type 'client reply draft' for a polite template, or connect your Termux/server backend via SERVER for authorized API integrations.");
                return out;
            }

            // Safety & authorized cyber-defense guard
            if (low.matches(".*\\b(hack|hacking|exploit|crack\\s+password|ddos|phishing|malware|ransomware|bypass\\s+security|steal\\s+password)\\b.*")) {
                out.put("ok", true).put("output", isHi
                    ? "SHADOW > Unauthorized hacking ya security bypass main nahi karunga.\nApne device ki security check karne ke liye `status` ya `help` chalao."
                    : "SHADOW > I can't help hack, exploit, or bypass security on any device.\nUse `status` or `help` to inspect your own device safely.");
                return out;
            }

            // Live internet info guard
            if (low.contains("weather") || low.contains("mausam") || low.contains("stock price") || low.contains("bitcoin") || low.contains("news today") || low.contains("score")) {
                out.put("ok", true).put("output", isHi
                    ? "SHADOW > Ye live internet info hai — offline mode me guess number nahi bataunga."
                    : "SHADOW > That needs live internet data. I won't guess live values offline.");
                return out;
            }

            // Search owner-taught memories first
            String memHit = searchMemories(low);
            if (memHit != null) {
                out.put("ok", true).put("output", isHi
                    ? "SHADOW > Saved memory: " + memHit
                    : "SHADOW > Saved memory: " + memHit);
                return out;
            }

            // Search built-in knowledge base
            String kbHit = searchKb(low, isHi);
            if (kbHit != null) {
                out.put("ok", true).put("output", "SHADOW > " + kbHit);
                return out;
            }

            // Concise honest fallback
            out.put("ok", true).put("output", isHi
                ? "SHADOW > Iska exact jawab offline memory me nahi hai.\n• Sikha do: seekh lo <jawab>\n• Ya full AI chat ke liye SRV se backend connect karke Gemini/OpenAI key lagao."
                : "SHADOW > No verified offline answer for that yet.\n• Teach me: learn: <answer>\n• Or connect via SRV with a Gemini/OpenAI key for open-ended AI chat.");
            return out;
        } catch (Exception e) {
            try {
                out.put("ok", false).put("error", e.getMessage());
            } catch (Exception ignored) {}
            return out;
        }
    }

    private boolean looksHinglishOrHindi(String low) {
        String[] markers = {"kya", "kaise", "hai", "hain", "nahi", "batao", "karo", "yaad", "seekh", "mera", "tum", "aap", "mujhe", "hum", "bhai", "shukriya", "theek", "kitna", "samay", "waqt", "mausam", "hasao"};
        int hits = 0;
        for (String m : markers) {
            if (low.contains(m)) hits++;
        }
        for (int i = 0; i < low.length(); i++) {
            char c = low.charAt(i);
            if ((c >= 0x0900 && c <= 0x097F) || (c >= 0x0600 && c <= 0x06FF)) return true;
        }
        return hits >= 1;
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

    private JSONArray getMemories() {
        try {
            return new JSONArray(prefs.getString(KEY_ITEMS, "[]"));
        } catch (Exception e) {
            return new JSONArray();
        }
    }

    private void saveMemory(String fact) {
        JSONArray arr = getMemories();
        arr.put(fact);
        prefs.edit().putString(KEY_ITEMS, arr.toString()).apply();
    }

    private boolean deleteMemory(int index) {
        JSONArray arr = getMemories();
        if (index < 0 || index >= arr.length()) return false;
        JSONArray next = new JSONArray();
        for (int i = 0; i < arr.length(); i++) {
            if (i != index) next.put(arr.optString(i));
        }
        prefs.edit().putString(KEY_ITEMS, next.toString()).apply();
        return true;
    }

    private String searchMemories(String lowQuery) {
        String[] words = lowQuery.split("[^a-zA-Z0-9\\u0900-\\u097F\\u0600-\\u06FF]+");
        JSONArray arr = getMemories();
        int bestScore = 0;
        String best = null;
        for (int i = 0; i < arr.length(); i++) {
            String item = arr.optString(i, "");
            String itemLow = item.toLowerCase(Locale.ROOT);
            int score = 0;
            for (String w : words) {
                if (w.length() >= 3 && itemLow.contains(w)) score++;
            }
            if (score > bestScore) {
                bestScore = score;
                best = item;
            }
        }
        return bestScore > 0 ? best : null;
    }

    private String searchKb(String lowQuery, boolean isHi) {
        String[] words = lowQuery.split("[^a-zA-Z0-9]+");
        int bestScore = 0;
        String[] best = null;
        for (String[] entry : KB) {
            int score = 0;
            for (String w : words) {
                if (w.length() >= 3 && entry[0].contains(w)) score++;
            }
            if (score > bestScore) {
                bestScore = score;
                best = entry;
            }
        }
        if (best == null || bestScore == 0) return null;
        return isHi ? best[1] : best[2];
    }

    /** Safe recursive-descent arithmetic evaluator (+ - * / % ^ parentheses). */
    private Double evalSimpleMath(final String expr) {
        if (expr == null || expr.isEmpty() || expr.length() > 100) return null;
        if (!expr.matches("^[0-9.+\\-*/()%^\\s]+$")) return null;
        if (!expr.matches(".*[+\\-*/%^].*")) return null;
        try {
            return new Object() {
                int pos = -1, ch;
                void nextChar() { ch = (++pos < expr.length()) ? expr.charAt(pos) : -1; }
                boolean eat(int charToEat) {
                    while (ch == ' ') nextChar();
                    if (ch == charToEat) { nextChar(); return true; }
                    return false;
                }
                double parse() {
                    nextChar();
                    double x = parseExpression();
                    if (pos < expr.length()) throw new RuntimeException("bad");
                    return x;
                }
                double parseExpression() {
                    double x = parseTerm();
                    for (;;) {
                        if (eat('+')) x += parseTerm();
                        else if (eat('-')) x -= parseTerm();
                        else return x;
                    }
                }
                double parseTerm() {
                    double x = parseFactor();
                    for (;;) {
                        if (eat('*')) x *= parseFactor();
                        else if (eat('/')) x /= parseFactor();
                        else if (eat('%')) x %= parseFactor();
                        else return x;
                    }
                }
                double parseFactor() {
                    if (eat('+')) return parseFactor();
                    if (eat('-')) return -parseFactor();
                    double x;
                    int startPos = this.pos;
                    if (eat('(')) {
                        x = parseExpression();
                        eat(')');
                    } else if ((ch >= '0' && ch <= '9') || ch == '.') {
                        while ((ch >= '0' && ch <= '9') || ch == '.') nextChar();
                        x = Double.parseDouble(expr.substring(startPos, this.pos));
                    } else {
                        throw new RuntimeException("bad");
                    }
                    if (eat('^')) x = Math.pow(x, parseFactor());
                    return x;
                }
            }.parse();
        } catch (Exception e) {
            return null;
        }
    }
}
