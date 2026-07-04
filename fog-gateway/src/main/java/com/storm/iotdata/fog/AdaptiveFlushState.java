package com.storm.iotdata.fog;

/**
 * Shared knowledge base (the "K" in MAPE-K) for the adaptive flush control loop.
 *
 * The external fog-controller (Monitor + Analyze + Plan, chạy cạnh Prometheus)
 * publishes a control mode on the cloud MQTT topic {@code fog-control}; the
 * gateway's Spout_trigger (Execute) applies it by stretching the flush cadence:
 *
 *   NORMAL   → flush mỗi base×1  (mặc định 60s)  — độ tươi tối đa
 *   DEGRADED → flush mỗi base×2  (120s)          — giảm 50% nhịp ghi lên cloud
 *   CRITICAL → flush mỗi base×4  (240s)          — cloud đang ngộp, ưu tiên sống sót
 *
 * Vì gateway chạy Storm LocalCluster (một JVM mỗi container), một singleton
 * volatile là đủ để chia sẻ giữa spout, subscriber MQTT và metrics server.
 * Dữ liệu KHÔNG mất khi giãn nhịp: accumulator là (count,sum) tích luỹ — giãn
 * flush chỉ trải rộng chu kỳ ghi, mọi bản ghi thô vẫn được cộng dồn đầy đủ.
 */
public final class AdaptiveFlushState {

    public enum Mode {
        NORMAL(1), DEGRADED(2), CRITICAL(4);
        public final int multiplier;
        Mode(int m) { this.multiplier = m; }
    }

    private static volatile Mode mode = Mode.NORMAL;
    private static volatile int baseIntervalSec = 60;

    private AdaptiveFlushState() {}

    public static void setBaseIntervalSec(int sec) { baseIntervalSec = sec; }

    /** Parse control payload (JSON hoặc chuỗi thô) — chỉ nhận 3 mode hợp lệ. */
    public static void applyControlMessage(String payload) {
        if (payload == null) return;
        String p = payload.toUpperCase();
        Mode next = p.contains("CRITICAL") ? Mode.CRITICAL
                  : p.contains("DEGRADED") ? Mode.DEGRADED
                  : p.contains("NORMAL")   ? Mode.NORMAL
                  : null;
        if (next != null && next != mode) {
            System.out.printf("[AdaptiveFlush] mode %s → %s (flush %ds → %ds)%n",
                    mode, next, effectiveIntervalSec(), baseIntervalSec * next.multiplier);
            mode = next;
        }
    }

    public static Mode currentMode()          { return mode; }
    public static int  effectiveIntervalSec() { return baseIntervalSec * mode.multiplier; }
    /** 0=NORMAL 1=DEGRADED 2=CRITICAL — cho gauge Prometheus. */
    public static int  modeOrdinal()          { return mode.ordinal(); }
}
