package com.storm.iotdata.fog.anomaly;

import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Deque;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

/**
 * SILENCE channel — phát hiện DROPOUT (mất tín hiệu), lớp lỗi mà mọi detector
 * chấm-theo-mẫu về cấu trúc không thể thấy: lỗi chính là KHÔNG có mẫu đến.
 *
 * Cách làm: học nhịp phát của từng thiết bị (median inter-arrival trên cửa sổ
 * trượt), rồi kiểm theo ĐỒNG HỒ (tick — ở gateway là trigger flush): thiết bị
 * im lặng quá max(minSilenceSec, factor × median nhịp) là bất thường so với
 * chính nó. Mỗi đợt im lặng chỉ báo một lần; nhận lại mẫu thì reset.
 *
 * Benchmark DEBS thật (aiops_ml_benchmark.py): kênh này bắt 7/7 dropout mà
 * EWMA/IForest/HS-Trees đều bỏ lọt gần hết. Chi phí O(devices) bộ nhớ,
 * O(devices · log window) mỗi tick.
 */
public class DeviceLivenessTracker {

    private static final int GAP_WINDOW = 64;   // số nhịp gần nhất để lấy median
    private static final int MIN_GAPS = 10;     // chưa đủ mẫu nhịp thì không kết luận

    private final long minSilenceMs;
    private final int silenceFactor;

    private static final class Liveness {
        final Deque<Long> gapsMs = new ArrayDeque<>();
        long lastSeenMs = 0;
        boolean fired = false;
    }

    private final Map<String, Liveness> devices = new HashMap<>();

    public DeviceLivenessTracker(long minSilenceSec, int silenceFactor) {
        this.minSilenceMs = minSilenceSec * 1000L;
        this.silenceFactor = silenceFactor;
    }

    /** Gọi cho MỖI mẫu đến (trong data path — phải rẻ: một phép trừ + deque). */
    public void onSample(String deviceKey, long nowMs) {
        Liveness lv = devices.computeIfAbsent(deviceKey, k -> new Liveness());
        if (lv.lastSeenMs > 0) {
            lv.gapsMs.addLast(nowMs - lv.lastSeenMs);
            if (lv.gapsMs.size() > GAP_WINDOW) lv.gapsMs.removeFirst();
        }
        lv.lastSeenMs = nowMs;
        lv.fired = false;
    }

    /** Gọi mỗi tick (trigger flush). Trả về danh sách deviceKey VỪA im lặng bất thường. */
    public List<String> checkSilent(long nowMs) {
        List<String> silent = new ArrayList<>();
        for (Map.Entry<String, Liveness> e : devices.entrySet()) {
            Liveness lv = e.getValue();
            if (lv.fired || lv.gapsMs.size() < MIN_GAPS) continue;
            List<Long> sorted = new ArrayList<>(lv.gapsMs);
            sorted.sort(null);
            long median = sorted.get(sorted.size() / 2);
            long threshold = Math.max(minSilenceMs, silenceFactor * median);
            if (nowMs - lv.lastSeenMs > threshold) {
                lv.fired = true;
                silent.add(e.getKey());
            }
        }
        return silent;
    }

    /** Giây im lặng hiện tại của một thiết bị (cho nội dung cảnh báo). */
    public long silentSec(String deviceKey, long nowMs) {
        Liveness lv = devices.get(deviceKey);
        return lv == null ? 0 : (nowMs - lv.lastSeenMs) / 1000;
    }
}
