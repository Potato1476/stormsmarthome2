package com.storm.iotdata.fog.storm;

import com.google.gson.Gson;
import com.storm.iotdata.fog.models.AggregatedBatch;
import com.storm.iotdata.fog.models.AggregatedRecord;
import org.junit.Test;

import java.util.Arrays;

import static org.junit.Assert.assertEquals;

/** Bộ đếm bản ghi của lô xả từ hàng đợi phải khớp số bản ghi thật trong JSON Gson sinh ra. */
public class RecordCountTest {

    @Test
    public void countsRecordsInSerializedBatch() {
        AggregatedBatch b = new AggregatedBatch("gw-01", 0L, 5, Arrays.asList(
            new AggregatedRecord(1, 0, 1, "2026", "12", "16", 10, 3, 30.0),
            new AggregatedRecord(1, 0, 2, "2026", "12", "16", 10, 2, 20.0),
            new AggregatedRecord(2, 1, 4, "2026", "12", "16", 11, 1, 5.0)));
        assertEquals(3, Bolt_ingest.countRecords(new Gson().toJson(b)));
    }

    @Test
    public void emptyBatchHasNoRecords() {
        assertEquals(0, Bolt_ingest.countRecords("{\"gatewayId\":\"gw-01\",\"deviceRecords\":[]}"));
    }
}
