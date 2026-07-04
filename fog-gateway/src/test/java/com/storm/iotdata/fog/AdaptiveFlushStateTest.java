package com.storm.iotdata.fog;

import org.junit.Test;
import static org.junit.Assert.assertEquals;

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
}
