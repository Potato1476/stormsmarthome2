package com.storm.iotdata.fog;

/**
 * Shared knowledge base (the "K" in MAPE-K) for the adaptive placement control
 * loop.
 *
 * v1 carried a single actuator: the flush-interval multiplier. v2 turns the
 * control message into a PLACEMENT decision across four independent knobs, so
 * the controller can shift work between fog and cloud instead of only pacing
 * uploads:
 *
 *   flushMult    ×1/×2/×4      — upload cadence (v1 behaviour, unchanged)
 *   gzipLevel    1..9          — CPU-at-edge vs WAN-bytes trade
 *   windowScope  ALL|COARSE    — which aggregation windows ship LIVE to the
 *                                cloud. COARSE defers fine-grained windows to
 *                                the store-and-forward queue: fine analytics
 *                                are served at the edge during the incident and
 *                                sync to the cloud after recovery (zero loss,
 *                                freshness traded for WAN relief)
 *   drainOnlyWhenNormal        — hold the deferred queue until the incident
 *                                clears, instead of re-pushing into a sick WAN
 *
 * The cloud MQTT topic {@code fog-control} carries either the v1 payload
 * ({"mode":"DEGRADED"} — knobs fall back to the per-mode defaults below) or an
 * explicit v2 payload:
 *   {"mode":"DEGRADED","actions":{"flush_mult":2,"gzip_level":9,
 *                                 "windows":"coarse","drain":"normal_only"}}
 *
 * Vì gateway chạy Storm LocalCluster (một JVM mỗi container), một singleton
 * volatile là đủ để chia sẻ giữa spout, subscriber MQTT và metrics server.
 * Dữ liệu KHÔNG mất khi giãn nhịp/hoãn cửa sổ: accumulator là (count,sum)
 * tích luỹ và cửa sổ hoãn đi qua store-and-forward queue (KB2: 0% mất).
 */
public final class AdaptiveFlushState {

    public enum Mode {
        NORMAL(1), DEGRADED(2), CRITICAL(4);
        public final int multiplier;
        Mode(int m) { this.multiplier = m; }
    }

    public enum WindowScope { ALL, COARSE }

    private static volatile Mode mode = Mode.NORMAL;
    private static volatile int baseIntervalSec = 60;

    // Placement knobs (defaults = NORMAL row of the policy table)
    private static volatile int flushMult = 1;
    private static volatile int gzipLevel = 6;              // java.util.zip default
    private static volatile WindowScope windowScope = WindowScope.ALL;
    private static volatile boolean drainOnlyWhenNormal = false;

    private AdaptiveFlushState() {}

    public static void setBaseIntervalSec(int sec) { baseIntervalSec = sec; }

    /**
     * Per-mode defaults — the knowledge table the controller falls back to when
     * the payload carries no explicit actions (v1 payloads, retained messages
     * from an old controller). Kept here so gateway behaviour is fully defined
     * even if the controller never learns the v2 contract.
     */
    private static void applyModeDefaults(Mode m) {
        switch (m) {
            case NORMAL:
                flushMult = 1; gzipLevel = 6;
                windowScope = WindowScope.ALL; drainOnlyWhenNormal = false;
                break;
            case DEGRADED:
                flushMult = 2; gzipLevel = 9;
                windowScope = WindowScope.COARSE; drainOnlyWhenNormal = true;
                break;
            case CRITICAL:
                flushMult = 4; gzipLevel = 9;
                windowScope = WindowScope.COARSE; drainOnlyWhenNormal = true;
                break;
        }
    }

    /**
     * Parse control payload — v1 ({"mode":...} / chuỗi thô) hoặc v2 (kèm
     * "actions"). Chỉ nhận 3 mode hợp lệ; actions sai/thiếu rơi về mặc định
     * theo mode. Không dùng thư viện JSON: parser khoá-giá trị tối giản, đủ
     * cho hợp đồng phẳng này và không kéo dependency vào lớp singleton.
     */
    public static void applyControlMessage(String payload) {
        if (payload == null) return;
        String p = payload.toUpperCase();
        Mode next = p.contains("CRITICAL") ? Mode.CRITICAL
                  : p.contains("DEGRADED") ? Mode.DEGRADED
                  : p.contains("NORMAL")   ? Mode.NORMAL
                  : null;
        if (next == null) return;

        boolean changed = next != mode;
        if (changed) {
            System.out.printf("[AdaptiveFlush] mode %s → %s (flush %ds → %ds)%n",
                    mode, next, effectiveIntervalSec(), baseIntervalSec * next.multiplier);
        }
        mode = next;
        applyModeDefaults(next);

        // Explicit v2 actions override the defaults knob-by-knob.
        Integer fm = intField(payload, "flush_mult");
        if (fm != null && (fm == 1 || fm == 2 || fm == 4)) flushMult = fm;
        Integer gz = intField(payload, "gzip_level");
        if (gz != null && gz >= 1 && gz <= 9) gzipLevel = gz;
        String win = stringField(payload, "windows");
        if (win != null) {
            if (win.equalsIgnoreCase("coarse")) windowScope = WindowScope.COARSE;
            else if (win.equalsIgnoreCase("all")) windowScope = WindowScope.ALL;
        }
        String drain = stringField(payload, "drain");
        if (drain != null) {
            if (drain.equalsIgnoreCase("normal_only")) drainOnlyWhenNormal = true;
            else if (drain.equalsIgnoreCase("always")) drainOnlyWhenNormal = false;
        }
        if (changed) {
            System.out.printf("[AdaptiveFlush] actions: flush×%d gzip=%d windows=%s drain=%s%n",
                    flushMult, gzipLevel, windowScope,
                    drainOnlyWhenNormal ? "normal_only" : "always");
        }
    }

    /** "key":<int> — null nếu vắng mặt/không phải số. */
    static Integer intField(String json, String key) {
        String raw = rawField(json, key);
        if (raw == null) return null;
        try {
            return Integer.parseInt(raw.replace("\"", "").trim());
        } catch (NumberFormatException e) {
            return null;
        }
    }

    /** "key":"value" — null nếu vắng mặt. */
    static String stringField(String json, String key) {
        String raw = rawField(json, key);
        return raw == null ? null : raw.replace("\"", "").trim();
    }

    private static String rawField(String json, String key) {
        int k = json.indexOf("\"" + key + "\"");
        if (k < 0) return null;
        int colon = json.indexOf(':', k);
        if (colon < 0) return null;
        int end = colon + 1;
        while (end < json.length() && ",}]".indexOf(json.charAt(end)) < 0) end++;
        return json.substring(colon + 1, end);
    }

    public static Mode currentMode()          { return mode; }
    public static int  effectiveIntervalSec() { return baseIntervalSec * flushMult; }
    /** 0=NORMAL 1=DEGRADED 2=CRITICAL — cho gauge Prometheus. */
    public static int  modeOrdinal()          { return mode.ordinal(); }

    public static int currentGzipLevel()      { return gzipLevel; }
    public static int currentFlushMult()      { return flushMult; }
    public static boolean drainOnlyWhenNormal() { return drainOnlyWhenNormal; }
    public static WindowScope currentWindowScope() { return windowScope; }

    /**
     * Quyết định phân bố cho MỘT cửa sổ tại thời điểm flush: cửa sổ tinh
     * (nhỏ hơn coarseMinWindow phút) bị HOÃN — đi vào store-and-forward queue
     * thay vì publish live — khi scope là COARSE.
     */
    public static boolean shouldDeferWindow(int windowMin, int coarseMinWindow) {
        return windowScope == WindowScope.COARSE && windowMin < coarseMinWindow;
    }

    /** Store-and-forward queue có được xả ở flush này không. */
    public static boolean shouldDrainQueue() {
        return !drainOnlyWhenNormal || mode == Mode.NORMAL;
    }

    /** Reset về NORMAL defaults — dùng cho unit test (singleton static). */
    static void resetForTest() {
        mode = Mode.NORMAL;
        baseIntervalSec = 60;
        applyModeDefaults(Mode.NORMAL);
    }
}
