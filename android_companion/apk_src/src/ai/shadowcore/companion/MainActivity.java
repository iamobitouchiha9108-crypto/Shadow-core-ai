package ai.shadowcore.companion;

import android.Manifest;
import android.app.Activity;
import android.app.AlertDialog;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.net.Uri;
import android.os.BatteryManager;
import android.os.Build;
import android.os.Bundle;
import android.text.InputType;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.webkit.JavascriptInterface;
import android.webkit.PermissionRequest;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.widget.Toast;

import java.util.ArrayList;
import java.util.List;

/**
 * SHADOW-CORE-AI v3.3.0 Android Companion App.
 * Connects cleanly to the owner's Termux/local/server SHADOW backend URL
 * with explicit runtime permissions (RECORD_AUDIO, POST_NOTIFICATIONS)
 * and a read-only battery status bridge. Never bypasses Android permissions.
 */
public class MainActivity extends Activity {
    private static final String PREFS = "shadow_companion_prefs";
    private static final String KEY_URL = "server_url";
    private static final String DEFAULT_URL = "http://127.0.0.1:8000";
    private static final int REQ_PERMS = 1001;

    private WebView webView;
    private TextView urlLabel;
    private SharedPreferences prefs;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        prefs = getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        requestNeededPermissions();

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(Color.parseColor("#020810"));

        // Slim futuristic control bar
        LinearLayout bar = new LinearLayout(this);
        bar.setOrientation(LinearLayout.HORIZONTAL);
        bar.setGravity(Gravity.CENTER_VERTICAL);
        bar.setBackgroundColor(Color.parseColor("#04101C"));
        bar.setPadding(20, 14, 16, 14);

        TextView brand = new TextView(this);
        brand.setText("SHADOW");
        brand.setTextColor(Color.parseColor("#00FF88"));
        brand.setTextSize(14);
        brand.setPadding(0, 0, 16, 0);
        bar.addView(brand);

        urlLabel = new TextView(this);
        urlLabel.setTextColor(Color.parseColor("#7FB6D5"));
        urlLabel.setTextSize(11);
        urlLabel.setSingleLine(true);
        LinearLayout.LayoutParams lblParams = new LinearLayout.LayoutParams(
                0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
        bar.addView(urlLabel, lblParams);

        Button btnUrl = makeBarButton("URL");
        btnUrl.setOnClickListener(v -> showServerUrlDialog());
        bar.addView(btnUrl);

        Button btnReload = makeBarButton("↻");
        btnReload.setOnClickListener(v -> loadBackend());
        bar.addView(btnReload);

        root.addView(bar, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        // WebView
        webView = new WebView(this);
        webView.setBackgroundColor(Color.parseColor("#020608"));
        WebSettings ws = webView.getSettings();
        ws.setJavaScriptEnabled(true);
        ws.setDomStorageEnabled(true);
        ws.setMediaPlaybackRequiresUserGesture(false);
        ws.setAllowFileAccess(false);
        ws.setAllowContentAccess(false);

        webView.addJavascriptInterface(new ShadowBridge(), "ShadowAndroid");
        webView.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                Uri uri = request.getUrl();
                String host = uri.getHost() == null ? "" : uri.getHost();
                String serverHost = Uri.parse(getServerUrl()).getHost();
                if (serverHost != null && serverHost.equalsIgnoreCase(host)) {
                    return false;
                }
                startActivity(new Intent(Intent.ACTION_VIEW, uri));
                return true;
            }

            @Override
            public void onReceivedError(WebView view, WebResourceRequest request, WebResourceError error) {
                if (request.isForMainFrame()) {
                    showOfflineHelp(error.getDescription().toString());
                }
            }
        });

        webView.setWebChromeClient(new WebChromeClient() {
            @Override
            public void onPermissionRequest(final PermissionRequest request) {
                runOnUiThread(() -> {
                    for (String res : request.getResources()) {
                        if (PermissionRequest.RESOURCE_AUDIO_CAPTURE.equals(res)) {
                            if (checkSelfPermission(Manifest.permission.RECORD_AUDIO)
                                    == PackageManager.PERMISSION_GRANTED) {
                                request.grant(new String[]{PermissionRequest.RESOURCE_AUDIO_CAPTURE});
                                return;
                            } else {
                                requestNeededPermissions();
                                request.deny();
                                return;
                            }
                        }
                    }
                    request.deny();
                });
            }
        });

        root.addView(webView, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));

        setContentView(root);
        loadBackend();
    }

    private Button makeBarButton(String label) {
        Button b = new Button(this);
        b.setText(label);
        b.setTextSize(11);
        b.setTextColor(Color.parseColor("#00E5FF"));
        b.setBackgroundColor(Color.parseColor("#08243A"));
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        lp.leftMargin = 10;
        b.setLayoutParams(lp);
        b.setPadding(22, 10, 22, 10);
        return b;
    }

    private String getServerUrl() {
        String u = prefs.getString(KEY_URL, DEFAULT_URL);
        if (u == null || u.trim().isEmpty()) return DEFAULT_URL;
        return u.trim();
    }

    private void loadBackend() {
        String url = getServerUrl();
        urlLabel.setText(url);
        webView.loadUrl(url);
    }

    private void showOfflineHelp(String reason) {
        String url = getServerUrl();
        String html = "<!doctype html><html><body style='background:#020810;color:#d6f4ff;font-family:sans-serif;padding:24px'>"
                + "<h2 style='color:#00ff88'>SHADOW-CORE-AI Backend Unreachable</h2>"
                + "<p>Could not connect to: <code style='color:#00e5ff'>" + escapeHtml(url) + "</code></p>"
                + "<p style='color:#ffcc66'>Error: " + escapeHtml(reason) + "</p>"
                + "<h3>Quick Start in Termux</h3>"
                + "<pre style='background:#041522;padding:12px;border-radius:8px;color:#8affcc;overflow:auto'>"
                + "cd ~/Shadow-core-ai\nbash start.sh</pre>"
                + "<p>Then tap <b>↻</b> above, or tap <b>URL</b> to point to your laptop/server address (use HTTPS/VPN outside loopback).</p>"
                + "</body></html>";
        webView.loadDataWithBaseURL(null, html, "text/html", "utf-8", null);
    }

    private void showServerUrlDialog() {
        EditText input = new EditText(this);
        input.setInputType(InputType.TYPE_TEXT_VARIATION_URI);
        input.setText(getServerUrl());
        input.setTextColor(Color.WHITE);
        new AlertDialog.Builder(this)
                .setTitle("SHADOW Backend URL")
                .setMessage("Enter your Termux loopback URL or HTTPS/VPN server URL:")
                .setView(input)
                .setPositiveButton("Connect", (d, w) -> {
                    String val = input.getText().toString().trim();
                    if (!(val.startsWith("http://") || val.startsWith("https://"))) {
                        Toast.makeText(this, "URL must start with http:// or https://", Toast.LENGTH_LONG).show();
                        return;
                    }
                    prefs.edit().putString(KEY_URL, val).apply();
                    loadBackend();
                })
                .setNegativeButton("Cancel", null)
                .show();
    }

    private void requestNeededPermissions() {
        List<String> needed = new ArrayList<>();
        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            needed.add(Manifest.permission.RECORD_AUDIO);
        }
        if (Build.VERSION.SDK_INT >= 33
                && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            needed.add(Manifest.permission.POST_NOTIFICATIONS);
        }
        if (!needed.isEmpty()) {
            requestPermissions(needed.toArray(new String[0]), REQ_PERMS);
        }
    }

    private static String escapeHtml(String s) {
        if (s == null) return "";
        return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;");
    }

    @Override
    public void onBackPressed() {
        if (webView != null && webView.canGoBack()) {
            webView.goBack();
        } else {
            super.onBackPressed();
        }
    }

    private class ShadowBridge {
        @JavascriptInterface
        public String getBatteryJson() {
            IntentFilter f = new IntentFilter(Intent.ACTION_BATTERY_CHANGED);
            Intent i = registerReceiver(null, f);
            if (i == null) return "{\"available\":false}";
            int level = i.getIntExtra(BatteryManager.EXTRA_LEVEL, -1);
            int scale = i.getIntExtra(BatteryManager.EXTRA_SCALE, -1);
            int status = i.getIntExtra(BatteryManager.EXTRA_STATUS, -1);
            int pct = (level >= 0 && scale > 0) ? (int) ((level * 100f) / scale) : -1;
            boolean charging = status == BatteryManager.BATTERY_STATUS_CHARGING
                    || status == BatteryManager.BATTERY_STATUS_FULL;
            return "{\"available\":true,\"percent\":" + pct + ",\"charging\":" + charging + "}";
        }

        @JavascriptInterface
        public String getVersion() {
            return "3.3.0";
        }
    }
}
