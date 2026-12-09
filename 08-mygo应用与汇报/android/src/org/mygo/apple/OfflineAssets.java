package org.mygo.apple;

import android.content.res.AssetFileDescriptor;
import android.content.res.AssetManager;
import android.net.Uri;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebView;
import android.webkit.WebViewClient;

import java.io.ByteArrayInputStream;
import java.io.FileNotFoundException;
import java.io.FilterInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.URLConnection;
import java.util.HashMap;
import java.util.Map;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

final class OfflineAssets extends WebViewClient {
    static final String ORIGIN = "https://appassets.androidplatform.net";
    private static final Pattern RANGE = Pattern.compile("bytes=(\\d*)-(\\d*)");
    private final AssetManager assets;

    OfflineAssets(AssetManager assets) {
        this.assets = assets;
    }

    private boolean local(Uri uri) {
        return "https".equals(uri.getScheme()) && "appassets.androidplatform.net".equals(uri.getAuthority());
    }

    @Override
    public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
        return !local(request.getUrl());
    }

    @Override
    public WebResourceResponse shouldInterceptRequest(WebView view, WebResourceRequest request) {
        Uri uri = request.getUrl();
        String path = uri.getPath();
        Map<String, String> headers = new HashMap<>();
        if (!local(uri) || path == null || path.contains("..") || path.contains("\\") || !path.startsWith("/")) {
            return error(403, "Forbidden", headers);
        }
        if (!"GET".equals(request.getMethod()) && !"HEAD".equals(request.getMethod())) {
            return error(405, "Method Not Allowed", headers);
        }
        String asset = "web" + (path.equals("/") ? "/index.html" : path);
        try (AssetFileDescriptor file = assets.openFd(asset)) {
            long size = file.getLength(), start = 0, end = size - 1;
            headers.put("Accept-Ranges", "bytes");
            headers.put("Cache-Control", "no-store");
            String range = null;
            for (Map.Entry<String, String> item : request.getRequestHeaders().entrySet()) {
                if (item.getKey().equalsIgnoreCase("Range")) range = item.getValue();
            }
            int status = 200;
            if (range != null) {
                Matcher match = RANGE.matcher(range);
                if (!match.matches() || (match.group(1).isEmpty() && match.group(2).isEmpty())) {
                    return rangeError(size, headers);
                }
                try {
                    if (match.group(1).isEmpty()) {
                        start = Math.max(0, size - Long.parseLong(match.group(2)));
                    } else {
                        start = Long.parseLong(match.group(1));
                        if (!match.group(2).isEmpty()) end = Math.min(end, Long.parseLong(match.group(2)));
                    }
                } catch (NumberFormatException invalid) {
                    return rangeError(size, headers);
                }
                if (start > end || start >= size) return rangeError(size, headers);
                status = 206;
                headers.put("Content-Range", "bytes " + start + "-" + end + "/" + size);
            }
            long length = end - start + 1;
            headers.put("Content-Length", Long.toString(length));
            InputStream stream;
            if ("HEAD".equals(request.getMethod())) {
                stream = new ByteArrayInputStream(new byte[0]);
            } else {
                // Open a second descriptor because WebView consumes the stream after this method returns.
                InputStream input = assets.openFd(asset).createInputStream();
                try {
                    long offset = start;
                    while (offset > 0) {
                        long skipped = input.skip(offset);
                        if (skipped <= 0) throw new IOException("Cannot seek asset");
                        offset -= skipped;
                    }
                } catch (IOException problem) {
                    input.close();
                    throw problem;
                }
                stream = new LimitedStream(input, length);
            }
            String mime = mimeType(asset);
            return new WebResourceResponse(mime, mime.startsWith("text/") || mime.equals("application/javascript") ? "utf-8" : null,
                    status, status == 200 ? "OK" : "Partial Content", headers, stream);
        } catch (FileNotFoundException missing) {
            return error(404, "Not Found", headers);
        } catch (IOException failure) {
            return error(500, "Read Failed", headers);
        }
    }

    private static String mimeType(String asset) {
        if (asset.endsWith(".css")) return "text/css";
        if (asset.endsWith(".html")) return "text/html";
        if (asset.endsWith(".mp4")) return "video/mp4";
        if (asset.endsWith(".jpg") || asset.endsWith(".jpeg")) return "image/jpeg";
        if (asset.endsWith(".js") || asset.endsWith(".mjs")) return "application/javascript";
        if (asset.endsWith(".wasm")) return "application/wasm";
        if (asset.endsWith(".onnx") || asset.endsWith(".data")) return "application/octet-stream";
        if (asset.endsWith(".json")) return "application/json";
        if (asset.endsWith(".svg")) return "image/svg+xml";
        String guessed = URLConnection.guessContentTypeFromName(asset);
        return guessed != null ? guessed : "application/octet-stream";
    }

    private static WebResourceResponse rangeError(long size, Map<String, String> headers) {
        headers.put("Content-Range", "bytes */" + size);
        return error(416, "Range Not Satisfiable", headers);
    }

    private static WebResourceResponse error(int status, String reason, Map<String, String> headers) {
        return new WebResourceResponse("text/plain", "utf-8", status, reason, headers, new ByteArrayInputStream(new byte[0]));
    }

    private static final class LimitedStream extends FilterInputStream {
        private long remaining;

        LimitedStream(InputStream input, long length) {
            super(input);
            remaining = length;
        }

        @Override public int read() throws IOException {
            if (remaining == 0) return -1;
            int result = super.read();
            if (result >= 0) remaining--;
            return result;
        }

        @Override public int read(byte[] bytes, int start, int length) throws IOException {
            if (length == 0) return 0;
            if (remaining == 0) return -1;
            int count = super.read(bytes, start, (int) Math.min(length, remaining));
            if (count > 0) remaining -= count;
            return count;
        }
    }
}
