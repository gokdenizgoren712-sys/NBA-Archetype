package net.primaryarch.rankit;

import android.os.Bundle;
import android.webkit.WebSettings;
import com.getcapacitor.BridgeActivity;

public class MainActivity extends BridgeActivity {

    // scaling-plan.md karar 6b: sistem yazı boyutuna %130'a kadar uy, üstünü sınırla.
    // WebView metni sistem fontScale'iyle büyütür ama px kutular büyümez; tavan taşmayı önler.
    private static final int MAX_TEXT_ZOOM = 130;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        applyTextZoomCap();
    }

    private void applyTextZoomCap() {
        if (getBridge() == null || getBridge().getWebView() == null) return;
        float fontScale = getResources().getConfiguration().fontScale;
        int zoom = Math.round(fontScale * 100f);
        WebSettings settings = getBridge().getWebView().getSettings();
        settings.setTextZoom(Math.min(zoom, MAX_TEXT_ZOOM));
    }
}
