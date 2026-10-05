package com.storm.iotdata.fog.anomaly;

import org.junit.Test;

import java.util.List;

import static org.junit.Assert.*;

/** Kênh SILENCE (v2.1) — phát hiện dropout theo nhịp phát học được của từng thiết bị. */
public class DeviceLivenessTrackerTest {

    private static final String DEV = "3:1:2";

    @Test
    public void silentDeviceFiresOnceThenResetsOnReturn() {
        DeviceLivenessTracker tr = new DeviceLivenessTracker(120, 8);
        long t = 0;
        for (int i = 0; i < 20; i++) tr.onSample(DEV, t += 1000); // nhịp 1s
        // im lặng 130s > max(120s, 8×1s) -> báo đúng một lần
        assertTrue(tr.checkSilent(t + 130_000).contains(DEV));
        assertTrue("không báo lại khi vẫn im lặng", tr.checkSilent(t + 200_000).isEmpty());
        // mẫu quay lại -> reset -> đợt im lặng sau lại báo được
        tr.onSample(DEV, t + 210_000);
        tr.onSample(DEV, t + 211_000);
        assertTrue(tr.checkSilent(t + 400_000).contains(DEV));
    }

    @Test
    public void slowCadenceDeviceGetsProportionalThreshold() {
        DeviceLivenessTracker tr = new DeviceLivenessTracker(120, 8);
        long t = 0;
        for (int i = 0; i < 20; i++) tr.onSample(DEV, t += 60_000); // nhịp 60s
        // 300s im lặng < 8×60s -> chưa bất thường với thiết bị nhịp chậm
        assertTrue(tr.checkSilent(t + 300_000).isEmpty());
        // 500s > 480s -> báo
        List<String> fired = tr.checkSilent(t + 500_000);
        assertEquals(1, fired.size());
    }

    @Test
    public void tooFewSamplesNoConclusion() {
        DeviceLivenessTracker tr = new DeviceLivenessTracker(120, 8);
        tr.onSample(DEV, 1000);
        tr.onSample(DEV, 2000);
        assertTrue("chưa học được nhịp thì không kết luận",
                tr.checkSilent(999_000).isEmpty());
    }
}
