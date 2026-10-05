package com.storm.iotdata.fog;

import org.junit.Test;
import static org.junit.Assert.*;

/** Kiểm chứng phần Knowledge + Execute của vòng MAPE-K (Cải tiến 11). */
public class AdaptiveFlushStateTest {

    private void reset() {
        AdaptiveFlushState.setBaseIntervalSec(60);
        AdaptiveFlushState.applyControlMessage("{\"mode\":\"NORMAL\"}");
    }

    @Test
    public void normalModeKeepsBaseInterval() {
        reset();
        assertEquals(AdaptiveFlushState.Mode.NORMAL, AdaptiveFlushState.currentMode());
        assertEquals(60, AdaptiveFlushState.effectiveIntervalSec());
        assertEquals(0, AdaptiveFlushState.modeOrdinal());
    }

    @Test
    public void degradedDoublesCriticalQuadruples() {
        reset();
        AdaptiveFlushState.applyControlMessage("{\"mode\":\"DEGRADED\",\"fail_per_s\":12.3}");
        assertEquals(120, AdaptiveFlushState.effectiveIntervalSec());
        AdaptiveFlushState.applyControlMessage("{\"mode\":\"CRITICAL\",\"capacity\":0.91}");
        assertEquals(240, AdaptiveFlushState.effectiveIntervalSec());
        assertEquals(2, AdaptiveFlushState.modeOrdinal());
    }

    @Test
    public void garbagePayloadIsIgnored() {
        reset();
        AdaptiveFlushState.applyControlMessage("hoàn toàn rác {{{");
        AdaptiveFlushState.applyControlMessage(null);
        AdaptiveFlushState.applyControlMessage("");
        assertEquals(AdaptiveFlushState.Mode.NORMAL, AdaptiveFlushState.currentMode());
        assertEquals(60, AdaptiveFlushState.effectiveIntervalSec());
    }

    @Test
    public void deescalationReturnsToBase() {
        reset();
        AdaptiveFlushState.applyControlMessage("CRITICAL");
        assertEquals(240, AdaptiveFlushState.effectiveIntervalSec());
        AdaptiveFlushState.applyControlMessage("{\"mode\":\"NORMAL\"}");
        assertEquals(60, AdaptiveFlushState.effectiveIntervalSec());
    }

    @Test
    public void baseIntervalChangesScaleWithMode() {
        AdaptiveFlushState.setBaseIntervalSec(30);
        AdaptiveFlushState.applyControlMessage("DEGRADED");
        assertEquals(60, AdaptiveFlushState.effectiveIntervalSec());
        reset();
    }

    // ── Hợp đồng phân bố v2: actions tường minh + mặc định theo mode ──────────

    @Test
    public void modeDefaultsFormThePolicyTable() {
        reset();
        assertEquals(6, AdaptiveFlushState.currentGzipLevel());
        assertEquals(AdaptiveFlushState.WindowScope.ALL, AdaptiveFlushState.currentWindowScope());
        assertTrue(AdaptiveFlushState.shouldDrainQueue());

        AdaptiveFlushState.applyControlMessage("{\"mode\":\"DEGRADED\"}");
        assertEquals(9, AdaptiveFlushState.currentGzipLevel());
        assertEquals(AdaptiveFlushState.WindowScope.COARSE, AdaptiveFlushState.currentWindowScope());
        assertFalse("DEGRADED giữ queue tới khi hồi phục", AdaptiveFlushState.shouldDrainQueue());
        reset();
    }

    @Test
    public void explicitActionsOverrideDefaultsKnobByKnob() {
        reset();
        AdaptiveFlushState.applyControlMessage(
            "{\"mode\":\"DEGRADED\",\"actions\":{\"flush_mult\":1,\"gzip_level\":3,"
            + "\"windows\":\"all\",\"drain\":\"always\"}}");
        assertEquals(60, AdaptiveFlushState.effectiveIntervalSec()); // mult 1 dù DEGRADED
        assertEquals(3, AdaptiveFlushState.currentGzipLevel());
        assertEquals(AdaptiveFlushState.WindowScope.ALL, AdaptiveFlushState.currentWindowScope());
        assertTrue(AdaptiveFlushState.shouldDrainQueue());
        reset();
    }

    @Test
    public void invalidActionValuesFallBackToModeDefaults() {
        reset();
        AdaptiveFlushState.applyControlMessage(
            "{\"mode\":\"CRITICAL\",\"actions\":{\"flush_mult\":7,\"gzip_level\":99,"
            + "\"windows\":\"medium\"}}");
        assertEquals(240, AdaptiveFlushState.effectiveIntervalSec()); // 7 không hợp lệ -> ×4
        assertEquals(9, AdaptiveFlushState.currentGzipLevel());       // 99 không hợp lệ -> 9
        assertEquals(AdaptiveFlushState.WindowScope.COARSE, AdaptiveFlushState.currentWindowScope());
        reset();
    }

    @Test
    public void windowDeferralOnlyAffectsFineWindowsInCoarseScope() {
        reset();
        assertFalse("NORMAL: không hoãn gì", AdaptiveFlushState.shouldDeferWindow(1, 15));
        AdaptiveFlushState.applyControlMessage("{\"mode\":\"DEGRADED\"}");
        assertTrue(AdaptiveFlushState.shouldDeferWindow(1, 15));
        assertTrue(AdaptiveFlushState.shouldDeferWindow(10, 15));
        assertFalse("cửa sổ thô vẫn publish live", AdaptiveFlushState.shouldDeferWindow(15, 15));
        assertFalse(AdaptiveFlushState.shouldDeferWindow(30, 15));
        reset();
    }

    @Test
    public void v1PayloadStaysFullyCompatible() {
        reset();
        AdaptiveFlushState.applyControlMessage("{\"mode\":\"CRITICAL\",\"capacity\":0.91}");
        assertEquals(240, AdaptiveFlushState.effectiveIntervalSec());
        AdaptiveFlushState.applyControlMessage("NORMAL"); // chuỗi thô kiểu v1
        assertEquals(60, AdaptiveFlushState.effectiveIntervalSec());
        assertEquals(AdaptiveFlushState.WindowScope.ALL, AdaptiveFlushState.currentWindowScope());
        reset();
    }
}
