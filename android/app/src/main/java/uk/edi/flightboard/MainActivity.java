package uk.edi.flightboard;

import android.annotation.SuppressLint;
import android.app.Activity;
import android.graphics.Color;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.view.View;
import android.view.WindowManager;
import android.webkit.JavascriptInterface;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;

import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.net.HttpURLConnection;
import java.net.URL;
import java.util.concurrent.LinkedBlockingQueue;
import java.util.concurrent.RejectedExecutionException;
import java.util.concurrent.ThreadPoolExecutor;
import java.util.concurrent.TimeUnit;
import android.content.Context;
import android.net.wifi.WifiManager;

/**
 * Full-screen WebView that hosts the flight board (assets/index.html).
 * Network calls go through NativeHttp so the page isn't subject to browser CORS rules.
 */
public class MainActivity extends Activity {

    private WebView web;
    // Bounded: if the network is slow, new requests are refused instead of piling up behind old ones
    private final ThreadPoolExecutor pool = new ThreadPoolExecutor(4, 4, 30, TimeUnit.SECONDS,
            new LinkedBlockingQueue<Runnable>(6));
    private WifiManager.WifiLock wifiLock;
    private final Handler main = new Handler(Looper.getMainLooper());

    @SuppressLint({"SetJavaScriptEnabled", "AddJavascriptInterface"})
    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON
                | WindowManager.LayoutParams.FLAG_FULLSCREEN);

        web = new WebView(this);
        web.setBackgroundColor(Color.parseColor("#07090c"));
        web.setFocusable(true);
        web.setFocusableInTouchMode(true);
        web.setInitialScale(0);
        web.setVerticalScrollBarEnabled(false);
        web.setHorizontalScrollBarEnabled(false);

        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);          // localStorage for settings
        s.setMediaPlaybackRequiresUserGesture(false);
        // Let the page see the screen's real size and scale itself (no WebView zoom tricks)
        s.setLoadWithOverviewMode(false);
        s.setUseWideViewPort(false);
        s.setSupportZoom(false);
        s.setBuiltInZoomControls(false);
        s.setTextZoom(100);                    // ignore system font-size setting

        web.setWebViewClient(new WebViewClient());
        web.setWebChromeClient(new WebChromeClient());
        web.addJavascriptInterface(new NativeHttp(), "NativeHttp");

        try {
            WifiManager wm = (WifiManager) getApplicationContext().getSystemService(Context.WIFI_SERVICE);
            if (wm != null) {
                wifiLock = wm.createWifiLock(WifiManager.WIFI_MODE_FULL_HIGH_PERF, "EDIFlightBoard");
                wifiLock.setReferenceCounted(false);
            }
        } catch (Exception ignored) { }

        setContentView(web);
        hideSystemUi();
        web.loadUrl("file:///android_asset/index.html");
        web.requestFocus();
    }

    private void hideSystemUi() {
        web.setSystemUiVisibility(View.SYSTEM_UI_FLAG_FULLSCREEN
                | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION
                | View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY);
    }

    @Override
    public void onWindowFocusChanged(boolean hasFocus) {
        super.onWindowFocusChanged(hasFocus);
        if (hasFocus) hideSystemUi();
    }

    /** Back closes the settings menu if open, otherwise exits. */
    @Override
    public void onBackPressed() {
        web.evaluateJavascript("window.handleBack ? window.handleBack() : false",
                new ValueCallback<String>() {
                    @Override
                    public void onReceiveValue(String value) {
                        if (!"true".equals(value)) finish();
                    }
                });
    }

    @Override
    protected void onPause() {
        super.onPause();
        web.onPause();
        if (wifiLock != null && wifiLock.isHeld()) wifiLock.release();
    }

    @Override
    protected void onResume() {
        super.onResume();
        web.onResume();
        hideSystemUi();
        try { if (wifiLock != null) wifiLock.acquire(); } catch (Exception ignored) { }
    }

    @Override
    protected void onDestroy() {
        pool.shutdownNow();
        web.destroy();
        super.onDestroy();
    }

    /** JS: NativeHttp.get(url, id) -> later calls window.__nativeResponse(id, status, body) */
    public class NativeHttp {
        @JavascriptInterface
        public void get(final String url, final int id) {
            if (url == null || !url.startsWith("https://")) {
                deliver(id, 0, "");
                return;
            }
            final long queuedAt = System.currentTimeMillis();
            try { pool.execute(new Runnable() { @Override public void run() {
                if (System.currentTimeMillis() - queuedAt > 6000) {   // page has already given up on it
                    deliver(id, 0, "stale");
                    return;
                }
                int status = 0;
                String body = "";
                HttpURLConnection c = null;
                try {
                    c = (HttpURLConnection) new URL(url).openConnection();
                    c.setConnectTimeout(4000);
                    c.setReadTimeout(5000);
                    c.setUseCaches(false);
                    c.setRequestProperty("User-Agent", "Mozilla/5.0 (Linux; Android; Fire TV) EDI-TV-Apps/1.0");
                    c.setRequestProperty("Accept", "application/json, application/rss+xml, text/xml, */*");
                    status = c.getResponseCode();
                    InputStream in = status >= 400 ? c.getErrorStream() : c.getInputStream();
                    if (in != null) {
                        StringBuilder sb = new StringBuilder();
                        BufferedReader r = new BufferedReader(new InputStreamReader(in, "UTF-8"));
                        char[] buf = new char[8192];
                        int n;
                        while ((n = r.read(buf)) > 0) sb.append(buf, 0, n);
                        r.close();
                        body = sb.toString();
                    }
                } catch (Exception e) {
                    status = 0;
                    body = e.getClass().getSimpleName();
                } finally {
                    if (c != null) c.disconnect();
                }
                deliver(id, status, body);
            }}); } catch (RejectedExecutionException busy) {
                deliver(id, 0, "busy");
            }
        }
    }

    private void deliver(final int id, final int status, final String body) {
        final String js = "window.__nativeResponse && window.__nativeResponse("
                + id + "," + status + "," + JSONObject.quote(body) + ")";
        main.post(new Runnable() {
            @Override
            public void run() {
                if (web != null) web.evaluateJavascript(js, null);
            }
        });
    }
}
