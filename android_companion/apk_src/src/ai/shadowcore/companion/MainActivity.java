package ai.shadowcore.companion;

import android.Manifest;
import android.app.Activity;
import android.app.AlertDialog;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.speech.RecognizerIntent;
import android.speech.tts.TextToSpeech;
import android.text.InputType;
import android.view.ViewGroup;
import android.webkit.JavascriptInterface;
import android.webkit.PermissionRequest;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.Toast;

import org.json.JSONObject;

import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

/**
 * SHADOW-CORE-AI v3.4.0 Standalone Android APK.
 * Boots directly into the bundled single-terminal UI powered by ShadowOwnBrain
 * (zero Ollama, zero Termux required!). Also includes optional SERVER switcher
 * to connect to a self-hosted Python backend URL anytime.
 */
public class MainActivity extends Activity {
    private static final String PREFS = "shadow_companion_prefs";
    private static final String KEY_MODE = "selected_terminal_mode";
    private static final String KEY_SERVER_URL = "server_url";
    private static final String LOCAL_ASSET_URL = "file:///android_asset/index.html";
    private static final String DEFAULT_SERVER_URL = "http://127.0.0.1:8000";
    private static final int REQ_PERMS = 1001;
    private static final int REQ_VOICE = 1002;

    private WebView webView;
    private SharedPreferences prefs;
    private ShadowOwnBrain ownBrain;
    private TextToSpeech tts;
    private boolean ttsReady = false;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        prefs = getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        ownBrain = new ShadowOwnBrain(this);
        initTts();
        requestNeededPermissions();

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(Color.parseColor("#020604"));

        webView = new WebView(this);
        webView.setBackgroundColor(Color.parseColor("#020604"));
        WebSettings ws = webView.getSettings();
        ws.setJavaScriptEnabled(true);
        ws.setDomStorageEnabled(true);
        ws.setMediaPlaybackRequiresUserGesture(false);
        ws.setAllowFileAccess(true);
        ws.setAllowContentAccess(false);

        webView.addJavascriptInterface(new ShadowBridge(), "ShadowAndroid");
        webView.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                Uri uri = request.getUrl();
                String scheme = uri.getScheme() == null ? "" : uri.getScheme();
                if ("file".equalsIgnoreCase(scheme)) return false;
                String serverHost = Uri.parse(prefs.getString(KEY_SERVER_URL, DEFAULT_SERVER_URL)).getHost();
                if (serverHost != null && serverHost.equalsIgnoreCase(uri.getHost())) return false;
                startActivity(new Intent(Intent.ACTION_VIEW, uri));
                return true;
            }

            @Override
            public void onReceivedError(WebView view, WebResourceRequest request, WebResourceError error) {
                if (request.isForMainFrame() && !request.getUrl().toString().startsWith("file://")) {
                    Toast.makeText(MainActivity.this, "Server unreachable — returning to standalone SHADOW Own Engine.", Toast.LENGTH_LONG).show();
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

        root.addView(webView, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        setContentView(root);
        webView.loadUrl(LOCAL_ASSET_URL);
    }

    private void initTts() {
        try {
            tts = new TextToSpeech(this, status -> {
                if (status == TextToSpeech.SUCCESS && tts != null) {
                    int r = tts.setLanguage(new Locale("hi", "IN"));
                    if (r == TextToSpeech.LANG_MISSING_DATA || r == TextToSpeech.LANG_NOT_SUPPORTED) {
                        tts.setLanguage(Locale.ENGLISH);
                    }
                    ttsReady = true;
                }
            });
        } catch (Exception ignored) {
            ttsReady = false;
        }
    }

    private void showServerDialog() {
        runOnUiThread(() -> {
            EditText input = new EditText(this);
            input.setInputType(InputType.TYPE_TEXT_VARIATION_URI);
            input.setText(prefs.getString(KEY_SERVER_URL, DEFAULT_SERVER_URL));
            input.setTextColor(Color.WHITE);
            new AlertDialog.Builder(this)
                .setTitle("Connect Optional Server")
                .setMessage("Standalone Own Engine runs offline automatically. Optionally connect to your Termux/laptop server URL:")
                .setView(input)
                .setPositiveButton("Connect Server", (d, w) -> {
                    String val = input.getText().toString().trim();
                    if (!(val.startsWith("http://") || val.startsWith("https://"))) {
                        Toast.makeText(this, "Use http:// or https://", Toast.LENGTH_SHORT).show();
                        return;
                    }
                    prefs.edit().putString(KEY_SERVER_URL, val).apply();
                    webView.loadUrl(val);
                })
                .setNeutralButton("Use Standalone APK", (d, w) -> webView.loadUrl(LOCAL_ASSET_URL))
                .setNegativeButton("Cancel", null)
                .show();
        });
    }

    private void startNativeVoice() {
        runOnUiThread(() -> {
            try {
                Intent intent = new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH);
                intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM);
                intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE, "hi-IN");
                intent.putExtra(RecognizerIntent.EXTRA_PROMPT, "Speak to SHADOW...");
                startActivityForResult(intent, REQ_VOICE);
            } catch (Exception e) {
                callJsError("Speech recognizer unavailable on this device");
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
                    String spoken = JSONObject.quote(matches.get(0));
                    webView.evaluateJavascript("window.__onShadowVoiceResult && window.__onShadowVoiceResult(" + spoken + ");", null);
                    return;
                }
            }
            callJsError("No speech captured");
        }
    }

    private void callJsError(String msg) {
        String q = JSONObject.quote(msg);
        webView.evaluateJavascript("window.__onShadowVoiceError && window.__onShadowVoiceError(" + q + ");", null);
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
        if (tts != null) {
            tts.stop();
            tts.shutdown();
        }
        super.onDestroy();
    }

    private class ShadowBridge {
        @JavascriptInterface
        public String chatOrCommand(String input) {
            return ownBrain.process(input).toString();
        }

        @JavascriptInterface
        public String getBatteryJson() {
            String summary = ownBrain.getBatterySummary();
            try {
                int pct = -1;
                boolean charging = summary.contains("(charging)");
                String digits = summary.replaceAll("[^0-9]", "");
                if (!digits.isEmpty()) pct = Integer.parseInt(digits);
                return new JSONObject().put("available", pct >= 0).put("percent", pct).put("charging", charging).toString();
            } catch (Exception e) {
                return "{\"available\":false}";
            }
        }

        @JavascriptInterface
        public String getSavedMode() {
            String m = prefs.getString(KEY_MODE, "matrix");
            return ("hud".equals(m)) ? "hud" : "matrix";
        }

        @JavascriptInterface
        public void saveMode(String mode) {
            String clean = "hud".equals(mode) ? "hud" : "matrix";
            prefs.edit().putString(KEY_MODE, clean).apply();
        }

        @JavascriptInterface
        public void startVoiceInput() {
            startNativeVoice();
        }

        @JavascriptInterface
        public void speak(String text) {
            if (ttsReady && tts != null && text != null && !text.trim().isEmpty()) {
                String clean = text.length() > 600 ? text.substring(0, 600) : text;
                tts.speak(clean, TextToSpeech.QUEUE_FLUSH, null, "shadow_reply");
            }
        }

        @JavascriptInterface
        public void stopSpeaking() {
            if (tts != null) tts.stop();
        }

        @JavascriptInterface
        public void openServerDialog() {
            showServerDialog();
        }

        @JavascriptInterface
        public String getVersion() {
            return "3.5.0";
        }
    }
}
