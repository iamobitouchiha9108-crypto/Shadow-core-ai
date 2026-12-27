package ai.shadowcore.companion;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;

/**
 * Optional on-device Cloud AI connector (Google Gemini or OpenAI/ChatGPT-compatible).
 * Uses ONLY the owner's own API key saved privately in SharedPreferences on the phone.
 * Zero hardcoded keys, zero fake responses.
 */
public class CloudAiClient {
    private static final String SYSTEM_PROMPT =
        "You are SHADOW-CORE-AI, a loyal, truthful, concise, multilingual personal AI operating assistant. " +
        "Reply in the same language as the user (English, Hinglish, Hindi, or Urdu). " +
        "Never invent facts or claim an action succeeded unless it actually happened. " +
        "Never help with unauthorized hacking, malware, or illegal actions; offer defensive guidance instead.";

    public static JSONObject ask(String provider, String model, String baseUrl, String apiKey, String userMessage, JSONArray history) {
        JSONObject res = new JSONObject();
        try {
            if (apiKey == null || apiKey.trim().isEmpty()) {
                return res.put("ok", false).put("error", "API key not configured in Settings.");
            }
            if ("gemini".equals(provider)) {
                return askGemini(model, apiKey.trim(), userMessage, history);
            } else if ("openai".equals(provider)) {
                return askOpenAi(model, baseUrl, apiKey.trim(), userMessage, history);
            }
            return res.put("ok", false).put("error", "Unknown provider: " + provider);
        } catch (Exception e) {
            try { return res.put("ok", false).put("error", e.getMessage() == null ? e.toString() : e.getMessage()); }
            catch (Exception ignored) { return res; }
        }
    }

    private static JSONObject askGemini(String model, String apiKey, String userMessage, JSONArray history) throws Exception {
        String m = (model == null || model.trim().isEmpty()) ? "gemini-2.0-flash" : model.trim();
        String endpoint = "https://generativelanguage.googleapis.com/v1beta/models/" + m + ":generateContent?key=" + apiKey;

        JSONObject body = new JSONObject();
        body.put("system_instruction", new JSONObject().put("parts", new JSONArray().put(new JSONObject().put("text", SYSTEM_PROMPT))));

        JSONArray contents = new JSONArray();
        if (history != null) {
            int start = Math.max(0, history.length() - 10);
            for (int i = start; i < history.length(); i++) {
                JSONObject item = history.optJSONObject(i);
                if (item == null) continue;
                String role = "assistant".equals(item.optString("role")) ? "model" : "user";
                String txt = item.optString("text", "");
                if (!txt.isEmpty()) {
                    contents.put(new JSONObject().put("role", role).put("parts", new JSONArray().put(new JSONObject().put("text", txt))));
                }
            }
        }
        contents.put(new JSONObject().put("role", "user").put("parts", new JSONArray().put(new JSONObject().put("text", userMessage))));
        body.put("contents", contents);
        body.put("generationConfig", new JSONObject().put("temperature", 0.35));

        JSONObject raw = postJson(endpoint, body, null);
        if (!raw.optBoolean("ok")) return raw;
        JSONObject json = new JSONObject(raw.optString("body"));
        String reply = json.getJSONArray("candidates").getJSONObject(0)
            .getJSONObject("content").getJSONArray("parts").getJSONObject(0).getString("text").trim();
        return new JSONObject().put("ok", true).put("reply", reply).put("source", "gemini:" + m);
    }

    private static JSONObject askOpenAi(String model, String baseUrl, String apiKey, String userMessage, JSONArray history) throws Exception {
        String m = (model == null || model.trim().isEmpty()) ? "gpt-4o-mini" : model.trim();
        String base = (baseUrl == null || baseUrl.trim().isEmpty()) ? "https://api.openai.com/v1" : baseUrl.trim();
        if (base.endsWith("/")) base = base.substring(0, base.length() - 1);
        String endpoint = base + "/chat/completions";

        JSONArray msgs = new JSONArray();
        msgs.put(new JSONObject().put("role", "system").put("content", SYSTEM_PROMPT));
        if (history != null) {
            int start = Math.max(0, history.length() - 10);
            for (int i = start; i < history.length(); i++) {
                JSONObject item = history.optJSONObject(i);
                if (item == null) continue;
                String role = "assistant".equals(item.optString("role")) ? "assistant" : "user";
                String txt = item.optString("text", "");
                if (!txt.isEmpty()) msgs.put(new JSONObject().put("role", role).put("content", txt));
            }
        }
        msgs.put(new JSONObject().put("role", "user").put("content", userMessage));

        JSONObject body = new JSONObject().put("model", m).put("messages", msgs).put("temperature", 0.35);
        JSONObject raw = postJson(endpoint, body, "Bearer " + apiKey);
        if (!raw.optBoolean("ok")) return raw;
        JSONObject json = new JSONObject(raw.optString("body"));
        String reply = json.getJSONArray("choices").getJSONObject(0)
            .getJSONObject("message").getString("content").trim();
        return new JSONObject().put("ok", true).put("reply", reply).put("source", "openai:" + m);
    }

    private static JSONObject postJson(String endpoint, JSONObject body, String authHeader) throws Exception {
        HttpURLConnection conn = (HttpURLConnection) new URL(endpoint).openConnection();
        conn.setRequestMethod("POST");
        conn.setConnectTimeout(15000);
        conn.setReadTimeout(35000);
        conn.setDoOutput(true);
        conn.setRequestProperty("Content-Type", "application/json; charset=UTF-8");
        if (authHeader != null && !authHeader.isEmpty()) {
            conn.setRequestProperty("Authorization", authHeader);
        }
        byte[] bytes = body.toString().getBytes(StandardCharsets.UTF_8);
        try (OutputStream os = conn.getOutputStream()) {
            os.write(bytes);
        }
        int code = conn.getResponseCode();
        InputStream stream = (code >= 200 && code < 300) ? conn.getInputStream() : conn.getErrorStream();
        StringBuilder sb = new StringBuilder();
        if (stream != null) {
            try (BufferedReader br = new BufferedReader(new InputStreamReader(stream, StandardCharsets.UTF_8))) {
                String line;
                while ((line = br.readLine()) != null) sb.append(line);
            }
        }
        conn.disconnect();
        if (code >= 200 && code < 300) {
            return new JSONObject().put("ok", true).put("body", sb.toString());
        }
        String snippet = sb.length() > 260 ? sb.substring(0, 260) : sb.toString();
        return new JSONObject().put("ok", false).put("error", "HTTP " + code + ": " + snippet);
    }
}
