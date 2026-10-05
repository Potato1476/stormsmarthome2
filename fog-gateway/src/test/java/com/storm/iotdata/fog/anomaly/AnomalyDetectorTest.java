package com.storm.iotdata.fog.anomaly;

import org.junit.Test;

import static org.junit.Assert.*;

/**
 * Unit tests for the edge-side anomaly detector.
 *
 * The detector combines two signals:
 *   - a fixed absolute ceiling (immediate CRITICAL, works even before warm-up), and
 *   - an EWMA z-score that learns each device's baseline online (no training, no cloud).
 */
public class AnomalyDetectorTest {

    private static final String DEV = "3:1:2";

    /** alpha=0.3, z>=3.0, ceiling=2500W, warmup=10 samples. */
    private AnomalyDetector detector() {
        return new AnomalyDetector(0.3, 3.0, 2500.0, 10);
    }

    @Test
    public void hardCeilingFiresCriticalOnFirstSample() {
        AnomalyResult r = detector().update(DEV, 2850.0);
        assertTrue(r.isAnomaly());
        assertEquals(AnomalyResult.Severity.CRITICAL, r.getSeverity());
        assertEquals("HARD_CEILING", r.getType());
        assertEquals(2850.0, r.getValue(), 1e-9);
    }

    @Test
    public void stableValuesDuringWarmupAreNormal() {
        AnomalyDetector d = detector();
        for (int i = 0; i < 9; i++) {
            AnomalyResult r = d.update(DEV, 100.0 + (i % 2)); // ~100W, well under ceiling
            assertFalse("sample " + i + " should be normal during warm-up", r.isAnomaly());
            assertEquals(AnomalyResult.Severity.NONE, r.getSeverity());
        }
    }

    @Test
    public void stableValuesAfterWarmupStayNormal() {
        AnomalyDetector d = detector();
        for (int i = 0; i < 30; i++) {
            AnomalyResult r = d.update(DEV, 100.0 + (i % 3)); // tiny jitter around 100W
            assertFalse("no false positive on stable load (sample " + i + ")", r.isAnomaly());
        }
    }

    @Test
    public void spikeAfterWarmupFiresZScoreAnomaly() {
        AnomalyDetector d = detector();
        // Warm up on a tight ~100W baseline so the std is small.
        for (int i = 0; i < 20; i++) {
            d.update(DEV, 100.0 + (i % 2));
        }
        // A 900W reading is a huge departure from the ~100W baseline, but under the 2500W ceiling.
        AnomalyResult r = d.update(DEV, 900.0);
        assertTrue("a large departure from baseline must flag", r.isAnomaly());
        assertEquals("Z_SCORE", r.getType());
        assertTrue("z-score should exceed threshold, was " + r.getZScore(), r.getZScore() >= 3.0);
    }

    @Test
    public void devicesAreTrackedIndependently() {
        AnomalyDetector d = detector();
        for (int i = 0; i < 20; i++) {
            d.update("a", 100.0 + (i % 2));        // tight ~100W baseline
            d.update("b", 2000.0 + (i % 5) * 100); // naturally swings 2000..2400W
        }
        // 900W is anomalous for device "a" (~100 baseline) but well within "b"'s normal swing.
        assertTrue(d.update("a", 900.0).isAnomaly());
        assertFalse(d.update("b", 2100.0).isAnomaly());
    }

    @Test
    public void moderateZScoreIsWarning() {
        AnomalyDetector d = detector();
        for (int i = 0; i < 20; i++) d.update(DEV, 100.0 + (i % 2));
        // A departure just past the z threshold (but far below the hard ceiling) is a WARNING.
        AnomalyResult r = d.update(DEV, 300.0);
        assertTrue(r.isAnomaly());
        assertEquals("Z_SCORE", r.getType());
        assertEquals(AnomalyResult.Severity.WARNING, r.getSeverity());
    }

    @Test
    public void spikeFloorSuppressesSmallWobbleEvenAtHighZ() {
        // Tight baseline (std ~= MIN_STD) makes a +20W wobble a huge z-score;
        // the 150W floor must still classify it as normal.
        AnomalyDetector d = new AnomalyDetector(0.3, 3.0, 2500.0, 10, 150.0);
        for (int i = 0; i < 20; i++) d.update(DEV, 120.0);
        AnomalyResult wobble = d.update(DEV, 140.0); // |z| >> 3 but only +20W
        assertFalse("physically insignificant wobble must not alert", wobble.isAnomaly());
        AnomalyResult spike = d.update(DEV, 720.0);  // real spike: +600W
        assertTrue(spike.isAnomaly());
        assertEquals("Z_SCORE", spike.getType());
    }

    @Test
    public void spikeFloorZeroKeepsLegacyBehaviour() {
        AnomalyDetector d = new AnomalyDetector(0.3, 3.0, 2500.0, 10, 0.0);
        for (int i = 0; i < 20; i++) d.update(DEV, 120.0);
        assertTrue("floor disabled -> tiny-std wobble alerts like before",
                d.update(DEV, 140.0).isAnomaly());
    }

    // ── Kênh STUCK (v2.1): cảm biến kẹt giá trị trên thiết bị vốn biến thiên ──

    @Test
    public void stuckFiresOnceOnFrozenNonzeroValue() {
        AnomalyDetector d = new AnomalyDetector(0.3, 4.5, 2500.0, 10, 150.0);
        long t = 0;
        // baseline biến thiên rõ (std > 1W)
        for (int i = 0; i < 30; i++) d.update(DEV, 100.0 + (i % 7) * 5, t += 1000);
        // đóng băng ở 115W: chưa đủ 240s -> im; qua 240s -> đúng MỘT cảnh báo STUCK
        AnomalyResult fired = null;
        for (int i = 0; i < 300; i++) {
            AnomalyResult r = d.update(DEV, 115.0, t += 1000);
            if (r.isAnomaly()) {
                assertEquals("STUCK", r.getType());
                assertTrue("chỉ được báo một lần", fired == null);
                fired = r;
            }
        }
        assertTrue("đóng băng 300s phải sinh cảnh báo STUCK", fired != null);
        assertEquals(AnomalyResult.Severity.WARNING, fired.getSeverity());
    }

    @Test
    public void deviceFrozenAtZeroIsJustOff() {
        AnomalyDetector d = new AnomalyDetector(0.3, 4.5, 2500.0, 10, 150.0);
        long t = 0;
        for (int i = 0; i < 30; i++) d.update(DEV, 100.0 + (i % 7) * 5, t += 1000);
        for (int i = 0; i < 400; i++) {
            AnomalyResult r = d.update(DEV, 0.0, t += 1000);
            assertTrue("0W kéo dài = thiết bị tắt, không phải kẹt: " + r,
                    !r.isAnomaly() || !"STUCK".equals(r.getType()));
        }
    }

    @Test
    public void flatBaselineDeviceNeverStuck() {
        AnomalyDetector d = new AnomalyDetector(0.3, 4.5, 2500.0, 10, 150.0);
        long t = 0;
        // thiết bị vốn phẳng tuyệt đối (std ~ 0) — đóng băng là trạng thái tự nhiên
        for (int i = 0; i < 400; i++) {
            AnomalyResult r = d.update(DEV, 60.0, t += 1000);
            assertTrue(!r.isAnomaly() || !"STUCK".equals(r.getType()));
        }
    }
}
