package ai.shadowcore.companion;

import android.Manifest;
import android.app.Activity;
import android.app.AlertDialog;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.graphics.Insets;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.speech.RecognizerIntent;
import android.speech.tts.TextToSpeech;
import android.text.InputType;
import android.util.Base64;
import android.view.ViewGroup;
import android.view.Window;
import android.view.WindowInsets;
import android.webkit.JavascriptInterface;
import android.webkit.PermissionRequest;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.Toast;

import org.json.JSONObject;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.SecureRandom;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * SHADOW-CORE-AI v3.6.0 Native Android App.
 * - Android 15 edge-to-edge WindowInsets (status bar, notch/cutout, nav bar, keyboard IME)
 * - Bundled multi-tab Matrix / Blue HUD single-terminal UI
 * - Real device telemetry (RAM, Storage, Battery, Network)
 * - Built-in ShadowOwnBrain + optional owner-configured Gemini/OpenAI Cloud AI
 * - Salted SHA-256 local App PIN lock (zero hardcoded passwords)
 * - Native SpeechRecognizer (with Android 11+ Manifest <queries>) & TextToSpeech
 */
public class MainActivity extends Activity {
    private static final String PREFS = "shadow_app_v36_prefs";
    private static final String KEY_MODE = "selected_mode";
    private static final String KEY_LANG = "voice_lang";
    private static final String KEY_SPEAK = "auto_speak";
    private static final String KEY_SERVER = "server_url";
    private static final String KEY_AI_PROVIDER = "ai_provider"; // own | gemini | openai
    private static final String KEY_AI_MODEL = "ai_model";
    private static final String KEY_AI_BASE = "ai_base_url";
    private static final String KEY_AI_KEY = "ai_api_key";
    private static final String KEY_PIN_HASH = "pin_hash";
    private static final String KEY_PIN_SALT = "pin_salt";

    private static final String LOCAL_ASSET_URL = "file:///android_asset/index.html";
    private static final String DEFAULT_SERVER = "http://127.0.0.1:8000";
    private static final int REQ_PERMS = 1001;
    private static final int REQ_VOICE = 1002;

    private WebView webView;
    private SharedPreferences prefs;
    private ShadowOwnBrain brain;
    private TextToSpeech tts;
    private boolean ttsReady = false;
    private final ExecutorService executor = Executors.newSingleThreadExecutor();
    private final SecureRandom rng = new SecureRandom();

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        prefs = getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        brain = new ShadowOwnBrain(this);
        initTts();
        requestNeededPermissions();

        Window w = getWindow();
        if (w != null) {
            w.setStatusBarColor(Color.parseColor("#04101A"));
            w.setNavigationBarColor(Color.parseColor("#04101A"));
        }

        FrameLayout root = new FrameLayout(this);
        root.setBackgroundColor(Color.parseColor("#020608"));

        // Crucial fix for Android 15 (targetSdk 35) edge-to-edge + keyboard overlap!
        root.setOnApplyWindowInsetsListener((v, insets) -> {
            if (Build.VERSION.SDK_INT >= 30) {
                Insets bars = insets.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout());
                Insets ime = insets.getInsets(WindowInsets.Type.ime());
                int bottom = Math.max(bars.bottom, ime.bottom);
                v.setPadding(bars.left, bars.top, bars.right, bottom);
            } else {
                v.setPadding(
                    insets.getSystemWindowInsetLeft(),
                    insets.getSystemWindowInsetTop(),
                    insets.getSystemWindowInsetRight(),
                    insets.getSystemWindowInsetBottom()
                );
            }
            return insets;
        });

        webView = new WebView(this);
        webView.setBackgroundColor(Color.parseColor("#020608"));
        WebSettings ws = webView.getSettings();
        ws.setJavaScriptEnabled(true);
        ws.setDomStorageEnabled(true);
        ws.setDatabaseEnabled(true);
        ws.setMediaPlaybackRequiresUserGesture(false);
        ws.setAllowFileAccess(true);
        ws.setAllowContentAccess(false);
        ws.setTextZoom(100);

        webView.addJavascriptInterface(new ShadowBridge(), "ShadowAndroid");
        webView.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                Uri uri = request.getUrl();
                String scheme = uri.getScheme() == null ? "" : uri.getScheme();
                if ("file".equalsIgnoreCase(scheme)) return false;
                String serverHost = Uri.parse(prefs.getString(KEY_SERVER, DEFAULT_SERVER)).getHost();
                if (serverHost != null && serverHost.equalsIgnoreCase(uri.getHost())) return false;
                try {
                    startActivity(new Intent(Intent.ACTION_VIEW, uri));
                } catch (Exception ignored) {}
                return true;
            }

            @Override
            public void onReceivedError(WebView view, WebResourceRequest request, WebResourceError error) {
                if (request.isForMainFrame() && !request.getUrl().toString().startsWith("file://")) {
                    Toast.makeText(MainActivity.this, "Server unreachable — using standalone SHADOW app.", Toast.LENGTH_LONG).show();
                    view.loadUrl(LOCAL_ASSET_URL);
                }
            }
        });

        webView.setWebChromeClient(new WebChromeClient() {
            @Override
            public void onPermissionRequest(final PermissionRequest request) {
                runOnUiThread(() -> {
                    for (String res : request.getResources()) {
                        if (PermissionRequest.RESOURCE_AUDIO_CAPTURE.equals(res)
                                && checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED) {
                            request.grant(new String[]{PermissionRequest.RESOURCE_AUDIO_CAPTURE});
                            return;
                        }
                    }
                    request.deny();
                });
            }
        });

        root.addView(webView, new FrameLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        setContentView(root);
        webView.loadUrl(LOCAL_ASSET_URL);
    }

    private void initTts() {
        try {
            tts = new TextToSpeech(this, status -> {
                if (status == TextToSpeech.SUCCESS && tts != null) {
                    applyTtsLang(prefs.getString(KEY_LANG, "hi-IN"));
                    ttsReady = true;
                }
            });
        } catch (Exception ignored) {
            ttsReady = false;
        }
    }

    private void applyTtsLang(String tag) {
        if (tts == null) return;
        try {
            Locale loc = Locale.forLanguageTag(tag == null || tag.isEmpty() ? "hi-IN" : tag);
            int r = tts.setLanguage(loc);
            if (r == TextToSpeech.LANG_MISSING_DATA || r == TextToSpeech.LANG_NOT_SUPPORTED) {
                tts.setLanguage(Locale.ENGLISH);
            }
        } catch (Exception ignored) {}
    }

    private String hashPin(String pin, byte[] salt) {
        try {
            MessageDigest md = MessageDigest.getInstance("SHA-256");
            md.update(salt);
            byte[] d = md.digest(pin.getBytes(StandardCharsets.UTF_8));
            for (int i = 0; i < 10000; i++) {
                md.reset();
                md.update(salt);
                d = md.digest(d);
            }
            return Base64.encodeToString(d, Base64.NO_WRAP);
        } catch (Exception e) {
            return "";
        }
    }

    private boolean constantTimeEq(String a, String b) {
        if (a == null || b == null || a.length() != b.length()) return false;
        int diff = 0;
        for (int i = 0; i < a.length(); i++) diff |= a.charAt(i) ^ b.charAt(i);
        return diff == 0;
    }

    private void startNativeVoice() {
        runOnUiThread(() -> {
            if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
                requestNeededPermissions();
                callJs("window.__onShadowVoiceError", "Microphone permission required");
                return;
            }
            try {
                String lang = prefs.getString(KEY_LANG, "hi-IN");
                Intent intent = new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH);
                intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM);
                intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE, lang);
                intent.putExtra(RecognizerIntent.EXTRA_PROMPT, "Speak to SHADOW...");
                startActivityForResult(intent, REQ_VOICE);
            } catch (Exception e) {
                callJs("window.__onShadowVoiceError", "Install/enable Google Voice Typing on your phone");
            }
        });
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode == REQ_VOICE) {
            if (resultCode == RESULT_OK && data != null) {
                ArrayList<String> matches = data.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS);
                if (matches != null && !matches.isEmpty()) {
                    callJs("window.__onShadowVoiceResult", matches.get(0));
                    return;
                }
            }
            callJs("window.__onShadowVoiceError", "No speech detected");
        }
    }

    private void callJs(String fnName, String payload) {
        String quoted = JSONObject.quote(payload == null ? "" : payload);
        runOnUiThread(() -> {
            if (webView != null) {
                webView.evaluateJavascript(fnName + " && " + fnName + "(" + quoted + ");", null);
            }
        });
    }

    private void requestNeededPermissions() {
        List<String> needed = new ArrayList<>();
        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            needed.add(Manifest.permission.RECORD_AUDIO);
        }
        if (Build.VERSION.SDK_INT >= 33 && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            needed.add(Manifest.permission.POST_NOTIFICATIONS);
        }
        if (!needed.isEmpty()) {
            requestPermissions(needed.toArray(new String[0]), REQ_PERMS);
        }
    }

    private void showServerDialog() {
        runOnUiThread(() -> {
            EditText input = new EditText(this);
            input.setInputType(InputType.TYPE_TEXT_VARIATION_URI);
            input.setText(prefs.getString(KEY_SERVER, DEFAULT_SERVER));
            input.setTextColor(Color.WHITE);
            new AlertDialog.Builder(this)
                .setTitle("Connect Python Server")
                .setMessage("Enter your Termux/laptop server URL (or tap Standalone to stay offline):")
                .setView(input)
                .setPositiveButton("Connect", (d, w) -> {
                    String val = input.getText().toString().trim();
                    if (!(val.startsWith("http://") || val.startsWith("https://"))) {
                        Toast.makeText(this, "Must start with http:// or https://", Toast.LENGTH_SHORT).show();
                        return;
                    }
                    prefs.edit().putString(KEY_SERVER, val).apply();
                    webView.loadUrl(val);
                })
                .setNeutralButton("Standalone App", (d, w) -> webView.loadUrl(LOCAL_ASSET_URL))
                .setNegativeButton("Cancel", null)
                .show();
        });
    }

    @Override
    public void onBackPressed() {
        if (webView != null && webView.getUrl() != null && !webView.getUrl().startsWith("file://")) {
            webView.loadUrl(LOCAL_ASSET_URL);
        } else if (webView != null && webView.canGoBack()) {
            webView.goBack();
        } else {
            super.onBackPressed();
        }
    }

    @Override
    protected void onDestroy() {
        executor.shutdownNow();
        if (tts != null) {
            tts.stop();
            tts.shutdown();
        }
        super.onDestroy();
    }

    private class ShadowBridge {
        @JavascriptInterface
        public String getInitStateJson() {
            try {
                boolean hasKey = !prefs.getString(KEY_AI_KEY, "").trim().isEmpty();
                boolean hasPin = !prefs.getString(KEY_PIN_HASH, "").isEmpty();
                return new JSONObject()
                    .put("version", "3.6.0")
                    .put("mode", prefs.getString(KEY_MODE, "matrix"))
                    .put("voice_lang", prefs.getString(KEY_LANG, "hi-IN"))
                    .put("auto_speak", prefs.getBoolean(KEY_SPEAK, false))
                    .put("ai_provider", prefs.getString(KEY_AI_PROVIDER, "own"))
                    .put("ai_model", prefs.getString(KEY_AI_MODEL, ""))
                    .put("ai_base_url", prefs.getString(KEY_AI_BASE, ""))
                    .put("has_api_key", hasKey)
                    .put("pin_enabled", hasPin)
                    .put("server_url", prefs.getString(KEY_SERVER, DEFAULT_SERVER))
                    .put("stats", brain.getDeviceStats())
                    .put("chat", brain.getChatHistory())
                    .put("tasks", brain.getTasksJson())
                    .put("memories", brain.getMemoriesJson())
                    .toString();
            } catch (Exception e) {
                return "{}";
            }
        }

        @JavascriptInterface
        public String getStatsJson() {
            return brain.getDeviceStats().toString();
        }

        @JavascriptInterface
        public void sendMessageAsync(String message) {
            final String text = message == null ? "" : message.trim();
            if (text.isEmpty()) return;

            final String low = text.toLowerCase(Locale.ROOT);
            if (low.equals("clear") || low.equals("cls")) {
                brain.clearChat();
                callJs("window.__onShadowClear", "");
                return;
            }
            brain.appendChat("user", text, "owner");

            final String provider = prefs.getString(KEY_AI_PROVIDER, "own");
            final String apiKey = prefs.getString(KEY_AI_KEY, "");
            final String model = prefs.getString(KEY_AI_MODEL, "");
            final String baseUrl = prefs.getString(KEY_AI_BASE, "");

            // Always try built-in local brain first for instant commands, math, tasks, briefing, safety & memory!
            JSONObject localRes = brain.process(text);
            boolean shouldUseCloud = ("gemini".equals(provider) || "openai".equals(provider))
                && !apiKey.trim().isEmpty()
                && localRes.optBoolean("needs_cloud", false);

            if (!shouldUseCloud) {
                String out = localRes.optString("output", localRes.optString("error", ""));
                String src = localRes.optString("source", "shadow_own");
                brain.appendChat("assistant", out, src);
                try {
                    callJs("window.__onShadowReply", new JSONObject().put("text", out).put("source", src).toString());
                } catch (Exception ignored) {}
                return;
            }

            // Route open-ended queries to owner's configured Cloud AI on background thread
            executor.execute(() -> {
                JSONObject cloudRes = CloudAiClient.ask(provider, model, baseUrl, apiKey, text, brain.getChatHistory());
                String reply;
                String src;
                if (cloudRes.optBoolean("ok")) {
                    reply = cloudRes.optString("reply");
                    src = cloudRes.optString("source", provider);
                } else {
                    reply = localRes.optString("output") + "\n\n_(Cloud AI error: " + cloudRes.optString("error") + ")_";
                    src = "fallback_own";
                }
                brain.appendChat("assistant", reply, src);
                try {
                    callJs("window.__onShadowReply", new JSONObject().put("text", reply).put("source", src).toString());
                } catch (Exception ignored) {}
            });
        }

        @JavascriptInterface
        public void clearChat() { brain.clearChat(); }

        @JavascriptInterface
        public String getTasksJson() { return brain.getTasksJson(); }
        @JavascriptInterface
        public String addTask(String title, String priority) { return brain.addTaskApi(title, priority); }
        @JavascriptInterface
        public String toggleTask(long id) { return brain.toggleTaskApi(id); }
        @JavascriptInterface
        public String deleteTask(long id) { return brain.deleteTaskApi(id); }

        @JavascriptInterface
        public String getMemoriesJson() { return brain.getMemoriesJson(); }
        @JavascriptInterface
        public String addMemory(String fact) { return brain.addMemoryApi(fact); }
        @JavascriptInterface
        public String deleteMemory(int index) { return brain.deleteMemoryApi(index); }

        @JavascriptInterface
        public String runUtility(String cmd) { return brain.runUtility(cmd); }

        @JavascriptInterface
        public void saveMode(String mode) {
            prefs.edit().putString(KEY_MODE, "hud".equals(mode) ? "hud" : "matrix").apply();
        }
        @JavascriptInterface
        public void saveVoiceSettings(String lang, boolean speak) {
            prefs.edit().putString(KEY_LANG, lang).putBoolean(KEY_SPEAK, speak).apply();
            applyTtsLang(lang);
        }
        @JavascriptInterface
        public void saveAiSettings(String provider, String model, String baseUrl, String apiKey) {
            SharedPreferences.Editor ed = prefs.edit()
                .putString(KEY_AI_PROVIDER, provider)
                .putString(KEY_AI_MODEL, model)
                .putString(KEY_AI_BASE, baseUrl);
            if (apiKey != null && !apiKey.trim().isEmpty()) {
                ed.putString(KEY_AI_KEY, apiKey.trim());
            }
            ed.apply();
        }
        @JavascriptInterface
        public void clearApiKey() {
            prefs.edit().remove(KEY_AI_KEY).putString(KEY_AI_PROVIDER, "own").apply();
        }

        @JavascriptInterface
        public boolean setAppPin(String pin) {
            if (pin == null || pin.trim().length() < 4) return false;
            byte[] salt = new byte[16];
            rng.nextBytes(salt);
            String saltB64 = Base64.encodeToString(salt, Base64.NO_WRAP);
            String hash = hashPin(pin.trim(), salt);
            prefs.edit().putString(KEY_PIN_SALT, saltB64).putString(KEY_PIN_HASH, hash).apply();
            return true;
        }
        @JavascriptInterface
        public boolean verifyAppPin(String pin) {
            String saltB64 = prefs.getString(KEY_PIN_SALT, "");
            String stored = prefs.getString(KEY_PIN_HASH, "");
            if (saltB64.isEmpty() || stored.isEmpty()) return true;
            byte[] salt = Base64.decode(saltB64, Base64.NO_WRAP);
            return constantTimeEq(hashPin(pin == null ? "" : pin.trim(), salt), stored);
        }
        @JavascriptInterface
        public void removeAppPin() {
            prefs.edit().remove(KEY_PIN_SALT).remove(KEY_PIN_HASH).apply();
        }

        @JavascriptInterface
        public void startVoiceInput() { startNativeVoice(); }
        @JavascriptInterface
        public void speak(String text) {
            if (ttsReady && tts != null && text != null && !text.trim().isEmpty()) {
                String clean = text.replaceAll("[`*#_]", "");
                if (clean.length() > 800) clean = clean.substring(0, 800);
                tts.speak(clean, TextToSpeech.QUEUE_FLUSH, null, "shadow_reply");
            }
        }
        @JavascriptInterface
        public void stopSpeaking() { if (tts != null) tts.stop(); }

        @JavascriptInterface
        public void copyText(String text) {
            runOnUiThread(() -> {
                ClipboardManager cm = (ClipboardManager) getSystemService(Context.CLIPBOARD_SERVICE);
                if (cm != null) {
                    cm.setPrimaryClip(ClipData.newPlainText("SHADOW", text == null ? "" : text));
                    Toast.makeText(MainActivity.this, "Copied!", Toast.LENGTH_SHORT).show();
                }
            });
        }

        @JavascriptInterface
        public void openServerDialog() { showServerDialog(); }
    }
}
