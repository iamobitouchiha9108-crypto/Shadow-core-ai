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
import android.media.AudioAttributes;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.speech.RecognizerIntent;
import android.speech.tts.TextToSpeech;
import android.speech.tts.UtteranceProgressListener;
import android.speech.tts.Voice;
import android.text.InputType;
import android.util.Base64;
import android.util.Log;
import android.view.ViewGroup;
import android.view.Window;
import android.view.WindowInsets;
import android.webkit.ConsoleMessage;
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

import org.json.JSONArray;
import org.json.JSONObject;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.SecureRandom;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.List;
import java.util.Locale;
import java.util.Set;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * SHADOW-CORE-AI v3.7.0 Native Android App.
 * - Natural TTS engine: auto script/language routing (en-IN for Latin/Hinglish, hi-IN for Devanagari, ur-PK for Urdu),
 *   best offline voice auto-picker, user-selectable voice/rate/pitch, speech text cleaner, pending queue,
 *   UtteranceProgressListener for live speaking animation, and startup greeting.
 * - Android 15 edge-to-edge WindowInsets (status bar, notch/cutout, nav bar, keyboard IME)
 * - Bundled multi-tab Matrix / Blue HUD single-terminal UI
 * - Real device telemetry (RAM, Storage, Battery, Network)
 * - Built-in ShadowOwnBrain + optional owner-configured Gemini/OpenAI Cloud AI
 * - Salted SHA-256 local App PIN lock (zero hardcoded passwords)
 */
public class MainActivity extends Activity {
    private static final String TAG = "ShadowCoreAI";
    private static final String PREFS = "shadow_app_v36_prefs";
    private static final String KEY_V37_TTS_MIGRATED = "v37_tts_migrated";
    private static final String KEY_MODE = "selected_mode";
    private static final String KEY_LANG = "voice_lang"; // auto | en-IN | hi-IN | en-US | ur-PK
    private static final String KEY_SPEAK = "auto_speak";
    private static final String KEY_VOICE_NAME = "tts_voice_name";
    private static final String KEY_SPEECH_RATE = "tts_speech_rate";
    private static final String KEY_SPEECH_PITCH = "tts_speech_pitch";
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
    private volatile boolean ttsReady = false;
    private volatile boolean pageReady = false;
    private volatile boolean greeted = false;
    private volatile String ttsError = "";
    private String pendingSpeech = null;
    private final ExecutorService executor = Executors.newSingleThreadExecutor();
    private final SecureRandom rng = new SecureRandom();

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        prefs = getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        migrateV37TtsDefaults();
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

        // Android 15 (targetSdk 35) edge-to-edge + keyboard overlap handling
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
            public void onPageFinished(WebView view, String url) {
                super.onPageFinished(view, url);
                pageReady = true;
                pushTtsStatus();
                maybeGreet();
            }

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
            public boolean onConsoleMessage(ConsoleMessage cm) {
                if (cm != null && cm.messageLevel() == ConsoleMessage.MessageLevel.ERROR) {
                    Log.e(TAG, "JS error: " + cm.message() + " @" + cm.lineNumber());
                }
                return super.onConsoleMessage(cm);
            }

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

    /**
     * One-time upgrade from v3.6.0 (which defaulted auto_speak=false and forced hi-IN voice).
     */
    private void migrateV37TtsDefaults() {
        if (!prefs.getBoolean(KEY_V37_TTS_MIGRATED, false)) {
            prefs.edit()
                .putBoolean(KEY_SPEAK, true)
                .putString(KEY_LANG, "auto")
                .putFloat(KEY_SPEECH_RATE, 0.95f)
                .putFloat(KEY_SPEECH_PITCH, 1.0f)
                .putBoolean(KEY_V37_TTS_MIGRATED, true)
                .apply();
        }
    }

    private void initTts() {
        try {
            tts = new TextToSpeech(this, status -> runOnUiThread(() -> {
                if (status == TextToSpeech.SUCCESS && tts != null) {
                    try {
                        AudioAttributes attrs = new AudioAttributes.Builder()
                            .setUsage(AudioAttributes.USAGE_ASSISTANT)
                            .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH)
                            .build();
                        tts.setAudioAttributes(attrs);
                    } catch (Exception ignored) {}

                    tts.setOnUtteranceProgressListener(new UtteranceProgressListener() {
                        @Override
                        public void onStart(String utteranceId) {
                            callJs("window.__onShadowSpeaking", "true");
                        }

                        @Override
                        public void onDone(String utteranceId) {
                            callJs("window.__onShadowSpeaking", "false");
                        }

                        @Override
                        public void onError(String utteranceId) {
                            callJs("window.__onShadowSpeaking", "false");
                        }

                        @Override
                        public void onStop(String utteranceId, boolean interrupted) {
                            callJs("window.__onShadowSpeaking", "false");
                        }
                    });

                    ttsReady = true;
                    ttsError = "";
                    applyVoiceForText("Hello", prefs.getString(KEY_LANG, "auto"));
                    pushTtsStatus();

                    if (pendingSpeech != null && !pendingSpeech.trim().isEmpty()) {
                        String q = pendingSpeech;
                        pendingSpeech = null;
                        speakInternal(q);
                    } else {
                        maybeGreet();
                    }
                } else {
                    ttsReady = false;
                    ttsError = "Android TTS engine failed to start. Check Settings -> Text-to-speech output.";
                    pushTtsStatus();
                }
            }));
        } catch (Exception e) {
            ttsReady = false;
            ttsError = "TTS unavailable: " + e.getMessage();
            pushTtsStatus();
        }
    }

    private void maybeGreet() {
        if (greeted || !ttsReady || !pageReady) return;
        if (!prefs.getBoolean(KEY_SPEAK, true)) return;
        boolean hasPin = !prefs.getString(KEY_PIN_HASH, "").isEmpty();
        if (hasPin) return; // stay quiet until owner unlocks
        greeted = true;
        String lang = prefs.getString(KEY_LANG, "auto");
        String greeting;
        if ("hi-IN".equals(lang)) {
            greeting = "नमस्ते! मैं शैडो हूँ। बताइए, क्या मदद करूँ?";
        } else if ("ur-PK".equals(lang)) {
            greeting = "السلام علیکم! میں شیڈو ہوں۔ بتائیے کیا مدد کروں؟";
        } else {
            greeting = "Hi! I am Shadow. Ready to talk. Tap the mic or type below.";
        }
        speakInternal(greeting);
    }

    private void pushTtsStatus() {
        try {
            String engine = "";
            int voiceCount = 0;
            if (ttsReady && tts != null) {
                try {
                    engine = tts.getDefaultEngine() == null ? "" : tts.getDefaultEngine();
                    Set<Voice> vs = tts.getVoices();
                    voiceCount = vs == null ? 0 : vs.size();
                } catch (Exception ignored) {}
            }
            JSONObject st = new JSONObject()
                .put("ready", ttsReady)
                .put("engine", engine)
                .put("voice_count", voiceCount)
                .put("error", ttsError == null ? "" : ttsError);
            callJs("window.__onShadowTtsStatus", st.toString());
        } catch (Exception ignored) {}
    }

    private Locale detectSpeechLocale(String text, String prefLang) {
        boolean hasDevanagari = false;
        boolean hasArabic = false;
        if (text != null) {
            for (int i = 0; i < text.length(); i++) {
                char c = text.charAt(i);
                if (c >= 0x0900 && c <= 0x097F) hasDevanagari = true;
                else if (c >= 0x0600 && c <= 0x06FF) hasArabic = true;
            }
        }
        // Always match non-Latin scripts to the right TTS engine so it never reads silence/gibberish
        if (hasDevanagari) return Locale.forLanguageTag("hi-IN");
        if (hasArabic) return Locale.forLanguageTag("ur-PK");

        // For Latin (English / Hinglish), NEVER force a Devanagari Hindi voice in auto mode
        if (prefLang == null || prefLang.isEmpty() || "auto".equals(prefLang)) {
            return Locale.forLanguageTag("en-IN");
        }
        if ("hi-IN".equals(prefLang)) {
            // If user picked hi-IN explicitly but text is pure Latin, prefer en-IN so Hinglish/English sounds clear
            return Locale.forLanguageTag("en-IN");
        }
        return Locale.forLanguageTag(prefLang);
    }

    private Voice findVoiceByName(String name) {
        if (tts == null || name == null || name.trim().isEmpty()) return null;
        try {
            Set<Voice> voices = tts.getVoices();
            if (voices == null) return null;
            for (Voice v : voices) {
                if (v != null && name.equals(v.getName())) return v;
            }
        } catch (Exception ignored) {}
        return null;
    }

    private Voice pickBestVoice(Locale target) {
        if (tts == null || target == null) return null;
        try {
            Set<Voice> voices = tts.getVoices();
            if (voices == null || voices.isEmpty()) return null;
            String wantLang = target.getLanguage();
            String wantCountry = target.getCountry();

            Voice best = null;
            int bestScore = -1;
            for (Voice v : voices) {
                if (v == null || v.getLocale() == null) continue;
                Locale vl = v.getLocale();
                int score = 0;
                if (vl.getLanguage().equalsIgnoreCase(wantLang)) {
                    score += 100;
                    if (!wantCountry.isEmpty() && vl.getCountry().equalsIgnoreCase(wantCountry)) {
                        score += 50;
                    } else if ("en".equalsIgnoreCase(wantLang) && "US".equalsIgnoreCase(vl.getCountry())) {
                        score += 30;
                    } else if ("en".equalsIgnoreCase(wantLang) && "GB".equalsIgnoreCase(vl.getCountry())) {
                        score += 25;
                    }
                } else {
                    continue;
                }
                if (!v.isNetworkConnectionRequired()) score += 40;
                score += Math.min(v.getQuality() / 20, 25);
                if (v.getLatency() <= Voice.LATENCY_NORMAL) score += 5;

                // Slight preference for clear standard Google TTS voices if present
                String nm = v.getName() == null ? "" : v.getName().toLowerCase(Locale.ROOT);
                if (nm.contains("local")) score += 8;
                if (nm.contains("en-in") && "IN".equalsIgnoreCase(wantCountry)) score += 12;

                if (score > bestScore) {
                    bestScore = score;
                    best = v;
                }
            }
            return best;
        } catch (Exception ignored) {
            return null;
        }
    }

    private void applyVoiceForText(String text, String prefLang) {
        if (tts == null) return;
        try {
            float rate = clamp(prefs.getFloat(KEY_SPEECH_RATE, 0.95f), 0.7f, 1.4f);
            float pitch = clamp(prefs.getFloat(KEY_SPEECH_PITCH, 1.0f), 0.8f, 1.2f);
            tts.setSpeechRate(rate);
            tts.setPitch(pitch);

            String savedVoice = prefs.getString(KEY_VOICE_NAME, "");
            if (!savedVoice.isEmpty()) {
                Voice chosen = findVoiceByName(savedVoice);
                if (chosen != null) {
                    // Only override saved voice when text is non-Latin script incompatible with it
                    Locale target = detectSpeechLocale(text, prefLang);
                    String chosenLang = chosen.getLocale() == null ? "" : chosen.getLocale().getLanguage();
                    if (chosenLang.equalsIgnoreCase(target.getLanguage())) {
                        tts.setVoice(chosen);
                        return;
                    }
                }
            }

            Locale loc = detectSpeechLocale(text, prefLang);
            Voice best = pickBestVoice(loc);
            if (best != null) {
                tts.setVoice(best);
                return;
            }
            int r = tts.setLanguage(loc);
            if (r == TextToSpeech.LANG_MISSING_DATA || r == TextToSpeech.LANG_NOT_SUPPORTED) {
                r = tts.setLanguage(Locale.forLanguageTag("en-US"));
            }
            if (r == TextToSpeech.LANG_MISSING_DATA || r == TextToSpeech.LANG_NOT_SUPPORTED) {
                tts.setLanguage(Locale.ENGLISH);
            }
        } catch (Exception ignored) {}
    }

    private String cleanForSpeech(String raw) {
        if (raw == null) return "";
        String s = raw;
        // Replace fenced code blocks with a brief spoken note
        s = s.replaceAll("(?s)```.*?```", " Code screen par ready hai. ");
        // Strip URLs
        s = s.replaceAll("https?://\\S+", "");
        // Make brand name sound natural
        s = s.replaceAll("(?i)SHADOW-CORE-AI", "Shadow");
        s = s.replaceAll("(?i)SHADOW-CORE\\s+AI", "Shadow");
        // Strip version labels like v3.7.0
        s = s.replaceAll("(?i)\\bv\\d+\\.\\d+(?:\\.\\d+)?\\b", "");
        // Strip markdown syntax & noisy symbols
        s = s.replaceAll("[`*_#~>|\\[\\]]", " ");
        s = s.replace("•", ". ");
        s = s.replace("·", ", ");
        s = s.replace("—", ", ");
        s = s.replace("–", ", ");
        s = s.replace("→", " to ");
        s = s.replace("❯", " ");
        s = s.replace("⚡", " charging ");
        // Convert line breaks into natural pauses
        s = s.replaceAll("\\r?\\n+", ". ");
        // Remove emojis / non-speech pictographs (preserve Latin, digits, punctuation, Devanagari, Arabic/Urdu)
        s = s.replaceAll("[^\\p{L}\\p{N}\\p{M}\\s.,!?%':;+\\-]", " ");
        // Tidy repeated punctuation & whitespace
        s = s.replaceAll("\\.{2,}", ".");
        s = s.replaceAll("\\s*([.,!?])\\s*", "$1 ");
        s = s.replaceAll(",\\s*\\.", ".");
        s = s.replaceAll("\\s+", " ").trim();
        // Clean leading dot/comma
        s = s.replaceAll("^[.,\\s]+", "");
        if (s.length() > 700) {
            int cut = s.lastIndexOf('.', 700);
            s = (cut > 200) ? s.substring(0, cut + 1) : s.substring(0, 700);
        }
        return s;
    }

    private void speakInternal(String rawText) {
        final String clean = cleanForSpeech(rawText);
        if (clean.isEmpty()) return;
        runOnUiThread(() -> {
            if (!ttsReady || tts == null) {
                pendingSpeech = clean;
                if (!ttsError.isEmpty()) {
                    callJs("window.__onShadowVoiceError", ttsError);
                }
                return;
            }
            try {
                applyVoiceForText(clean, prefs.getString(KEY_LANG, "auto"));
                int res = tts.speak(clean, TextToSpeech.QUEUE_FLUSH, null, "shadow_" + System.currentTimeMillis());
                if (res != TextToSpeech.SUCCESS) {
                    callJs("window.__onShadowSpeaking", "false");
                    callJs("window.__onShadowVoiceError", "Could not play speech — check media volume and TTS engine.");
                }
            } catch (Exception e) {
                callJs("window.__onShadowSpeaking", "false");
                callJs("window.__onShadowVoiceError", "Speech error: " + e.getMessage());
            }
        });
    }

    private void stopSpeakingInternal() {
        pendingSpeech = null;
        runOnUiThread(() -> {
            if (tts != null) {
                try { tts.stop(); } catch (Exception ignored) {}
            }
            callJs("window.__onShadowSpeaking", "false");
        });
    }

    private float clamp(float v, float lo, float hi) {
        return Math.max(lo, Math.min(hi, v));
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
        stopSpeakingInternal();
        runOnUiThread(() -> {
            if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
                requestNeededPermissions();
                callJs("window.__onShadowVoiceError", "Microphone permission required");
                return;
            }
            try {
                String prefLang = prefs.getString(KEY_LANG, "auto");
                String sttLang = ("auto".equals(prefLang) || prefLang.isEmpty()) ? "en-IN" : prefLang;
                Intent intent = new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH);
                intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM);
                intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE, sttLang);
                intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE_PREFERENCE, sttLang);
                intent.putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 1);
                intent.putExtra(RecognizerIntent.EXTRA_PROMPT, "Speak to Shadow...");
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
            try {
                tts.stop();
                tts.shutdown();
            } catch (Exception ignored) {}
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
                    .put("version", "3.7.0")
                    .put("mode", prefs.getString(KEY_MODE, "matrix"))
                    .put("voice_lang", prefs.getString(KEY_LANG, "auto"))
                    .put("auto_speak", prefs.getBoolean(KEY_SPEAK, true))
                    .put("voice_name", prefs.getString(KEY_VOICE_NAME, ""))
                    .put("speech_rate", prefs.getFloat(KEY_SPEECH_RATE, 0.95f))
                    .put("speech_pitch", prefs.getFloat(KEY_SPEECH_PITCH, 1.0f))
                    .put("tts_ready", ttsReady)
                    .put("tts_error", ttsError == null ? "" : ttsError)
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
        public String getInstalledVoicesJson() {
            JSONArray arr = new JSONArray();
            if (!ttsReady || tts == null) return arr.toString();
            try {
                Set<Voice> voices = tts.getVoices();
                if (voices == null) return arr.toString();
                List<Voice> sorted = new ArrayList<>();
                for (Voice v : voices) {
                    if (v == null || v.getLocale() == null) continue;
                    String lg = v.getLocale().getLanguage().toLowerCase(Locale.ROOT);
                    if (lg.equals("en") || lg.equals("hi") || lg.equals("ur")) {
                        sorted.add(v);
                    }
                }
                if (sorted.isEmpty()) {
                    sorted.addAll(voices);
                }
                Collections.sort(sorted, new Comparator<Voice>() {
                    @Override
                    public int compare(Voice a, Voice b) {
                        int netA = a.isNetworkConnectionRequired() ? 1 : 0;
                        int netB = b.isNetworkConnectionRequired() ? 1 : 0;
                        if (netA != netB) return netA - netB;
                        int q = Integer.compare(b.getQuality(), a.getQuality());
                        if (q != 0) return q;
                        return a.getLocale().toLanguageTag().compareTo(b.getLocale().toLanguageTag());
                    }
                });
                int limit = Math.min(sorted.size(), 40);
                for (int i = 0; i < limit; i++) {
                    Voice v = sorted.get(i);
                    String tag = v.getLocale().toLanguageTag();
                    String langLabel = v.getLocale().getDisplayName();
                    boolean offline = !v.isNetworkConnectionRequired();
                    String shortName = v.getName();
                    if (shortName.length() > 26) shortName = shortName.substring(0, 26);
                    String label = langLabel + " · " + (offline ? "Offline" : "Online") + " · " + shortName;
                    arr.put(new JSONObject()
                        .put("name", v.getName())
                        .put("lang", tag)
                        .put("offline", offline)
                        .put("quality", v.getQuality())
                        .put("label", label));
                }
            } catch (Exception ignored) {}
            return arr.toString();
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

            JSONObject localRes;
            try {
                localRes = brain.process(text);
            } catch (Exception e) {
                try {
                    callJs("window.__onShadowReply", new JSONObject().put("text", "Error processing command: " + e.getMessage()).put("source", "error").toString());
                } catch (Exception ignored) {}
                return;
            }

            String action = localRes.optString("action", "");
            if ("stop_speak".equals(action)) {
                stopSpeakingInternal();
            } else if ("set_lang".equals(action)) {
                String newLang = localRes.optString("lang", "auto");
                prefs.edit().putString(KEY_LANG, newLang).putString(KEY_VOICE_NAME, "").apply();
                callJs("window.__onShadowLangChanged", newLang);
            }

            boolean shouldUseCloud = ("gemini".equals(provider) || "openai".equals(provider))
                && !apiKey.trim().isEmpty()
                && localRes.optBoolean("needs_cloud", false);

            if (!shouldUseCloud) {
                String out = localRes.optString("output", localRes.optString("error", ""));
                String src = localRes.optString("source", "shadow");
                brain.appendChat("assistant", out, src);
                try {
                    callJs("window.__onShadowReply", new JSONObject().put("text", out).put("source", src).put("action", action).toString());
                } catch (Exception ignored) {}
                return;
            }

            executor.execute(() -> {
                JSONObject cloudRes = CloudAiClient.ask(provider, model, baseUrl, apiKey, text, brain.getChatHistory());
                String reply;
                String src;
                if (cloudRes.optBoolean("ok")) {
                    reply = cloudRes.optString("reply");
                    src = cloudRes.optString("source", provider);
                } else {
                    reply = localRes.optString("output") + "\n\nCloud AI error: " + cloudRes.optString("error");
                    src = "fallback";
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
            prefs.edit().putString(KEY_LANG, lang == null ? "auto" : lang).putBoolean(KEY_SPEAK, speak).apply();
            if (!speak) stopSpeakingInternal();
        }
        @JavascriptInterface
        public void saveVoiceSettingsFull(String lang, boolean speak, String voiceName, float rate, float pitch) {
            prefs.edit()
                .putString(KEY_LANG, lang == null ? "auto" : lang)
                .putBoolean(KEY_SPEAK, speak)
                .putString(KEY_VOICE_NAME, voiceName == null ? "" : voiceName)
                .putFloat(KEY_SPEECH_RATE, clamp(rate, 0.7f, 1.4f))
                .putFloat(KEY_SPEECH_PITCH, clamp(pitch, 0.8f, 1.2f))
                .apply();
            if (!speak) stopSpeakingInternal();
        }
        @JavascriptInterface
        public void openTtsSettings() {
            runOnUiThread(() -> {
                try {
                    Intent i = new Intent("com.android.settings.TTS_SETTINGS");
                    i.setFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                    startActivity(i);
                } catch (Exception e) {
                    Toast.makeText(MainActivity.this, "Open Android Settings -> Text-to-speech output", Toast.LENGTH_LONG).show();
                }
            });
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
        public void speak(String text) { speakInternal(text); }
        @JavascriptInterface
        public void stopSpeaking() { stopSpeakingInternal(); }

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
