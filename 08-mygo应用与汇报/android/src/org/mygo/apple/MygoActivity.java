package org.mygo.apple;

import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.ClipData;
import android.content.Intent;
import android.graphics.Color;
import android.net.Uri;
import android.os.Bundle;
import android.util.TypedValue;
import android.provider.MediaStore;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.widget.Toast;
import android.widget.FrameLayout;
import android.view.View;
import android.view.WindowInsets;
import java.io.File;
import java.io.IOException;

public final class MygoActivity extends Activity {
    private static final int PICK_MEDIA = 11;
    private ValueCallback<Uri[]> pending;
    private Uri captured;
    private WebView web;

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        File captureDir = new File(getCacheDir(), "captures");
        File[] stale = captureDir.listFiles();
        if (stale != null) for (File file : stale) {
            if (file.lastModified() < System.currentTimeMillis() - 86400000L) file.delete();
        }
        web = new WebView(this);
        web.setBackgroundColor(Color.WHITE);
        web.getSettings().setJavaScriptEnabled(true);
        web.getSettings().setDomStorageEnabled(true);
        web.getSettings().setAllowFileAccess(false);
        web.getSettings().setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        web.setWebViewClient(new OfflineAssets(getAssets()));
        web.setWebChromeClient(new WebChromeClient() {
            @Override public boolean onShowFileChooser(WebView view, ValueCallback<Uri[]> callback, FileChooserParams params) {
                if (pending != null) pending.onReceiveValue(null);
                clearCapture();
                pending = callback;
                String[] types = String.join(",", params.getAcceptTypes()).split(",");
                String category = types.length == 1 && !types[0].isEmpty() ? types[0] : "*/*";
                Intent pick = new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType(category);
                if (types.length > 1) pick.putExtra(Intent.EXTRA_MIME_TYPES, types);
                Intent chooser = Intent.createChooser(pick, "选择苹果照片或视频");
                boolean acceptsPhoto = types.length == 0;
                for (String type : types) acceptsPhoto |= type.isEmpty() || type.startsWith("image/") || type.equals("*/*");
                Intent launch = chooser;
                if (acceptsPhoto) {
                    try {
                        captured = CaptureProvider.newCapture(MygoActivity.this);
                        Intent camera = new Intent(MediaStore.ACTION_IMAGE_CAPTURE).putExtra(MediaStore.EXTRA_OUTPUT, captured)
                                .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_GRANT_WRITE_URI_PERMISSION);
                        camera.setClipData(ClipData.newRawUri("mygo", captured));
                        if (params.isCaptureEnabled()) launch = camera;
                        else chooser.putExtra(Intent.EXTRA_INITIAL_INTENTS, new Intent[]{camera});
                    } catch (IOException unavailable) {
                        captured = null;
                    }
                }
                try {
                    startActivityForResult(launch, PICK_MEDIA);
                } catch (ActivityNotFoundException unavailable) {
                    if (launch != chooser) {
                        try {
                            startActivityForResult(chooser, PICK_MEDIA);
                            return true;
                        } catch (ActivityNotFoundException noPicker) {
                            // Both the camera and the file picker are unavailable.
                        }
                    }
                    callback.onReceiveValue(null);
                    pending = null;
                    clearCapture();
                    Toast.makeText(MygoActivity.this, "系统无法打开文件选择器", Toast.LENGTH_SHORT).show();
                }
                return true;
            }
        });
        FrameLayout container = new FrameLayout(this);
        TypedValue systemBarColor = new TypedValue();
        getTheme().resolveAttribute(android.R.attr.colorPrimaryDark, systemBarColor, true);
        container.setBackgroundColor(systemBarColor.data);
        container.addView(web);
        container.setOnApplyWindowInsetsListener(new View.OnApplyWindowInsetsListener() {
            @Override public WindowInsets onApplyWindowInsets(View view, WindowInsets insets) {
                view.setPadding(insets.getSystemWindowInsetLeft(), insets.getSystemWindowInsetTop(),
                        insets.getSystemWindowInsetRight(), insets.getSystemWindowInsetBottom());
                return insets.consumeSystemWindowInsets();
            }
        });
        setContentView(container);
        web.loadUrl(OfflineAssets.ORIGIN + "/index.html");
    }

    @Override protected void onActivityResult(int request, int result, Intent data) {
        super.onActivityResult(request, result, data);
        if (request != PICK_MEDIA || pending == null) return;
        Uri uri = result == RESULT_OK && data != null ? data.getData() : null;
        if (result == RESULT_OK && captured != null && (uri == null || captured.equals(uri))
                && CaptureProvider.fileFor(this, captured).length() > 0) {
            uri = captured;
            revokeUriPermission(captured, Intent.FLAG_GRANT_WRITE_URI_PERMISSION | Intent.FLAG_GRANT_READ_URI_PERMISSION);
            captured = null;
        } else {
            clearCapture();
            if (uri != null && (!"content".equals(uri.getScheme()) || "org.mygo.apple.capture".equals(uri.getAuthority()))) uri = null;
        }
        pending.onReceiveValue(uri != null ? new Uri[]{uri} : null);
        pending = null;
    }

    private void clearCapture() {
        if (captured == null) return;
        revokeUriPermission(captured, Intent.FLAG_GRANT_WRITE_URI_PERMISSION | Intent.FLAG_GRANT_READ_URI_PERMISSION);
        CaptureProvider.fileFor(this, captured).delete();
        captured = null;
    }

    @Override protected void onDestroy() {
        if (pending != null) pending.onReceiveValue(null);
        clearCapture();
        web.destroy();
        super.onDestroy();
    }
}
