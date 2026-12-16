package com.storm.iotdata.fog.models;

import java.io.Serializable;
import java.util.List;

public class AggregatedBatch implements Serializable {
    private static final long serialVersionUID = 1L;
    public String gatewayId;
    public long flushTimestamp;
    public int windowSizeMin;
    public List<AggregatedRecord> deviceRecords;
    /**
     * [P5] W3C traceparent của span đã tạo batch. null khi OpenTelemetry tắt —
     * Gson bỏ trường null nên payload khi đó giống hệt bản trước. Bên nhận phiên
     * bản cũ không có trường này vẫn đọc được (Gson bỏ qua trường lạ).
     */
    public String traceparent;

    public AggregatedBatch() {}

    public AggregatedBatch(String gatewayId, long flushTimestamp, int windowSizeMin,
                            List<AggregatedRecord> deviceRecords) {
        this.gatewayId = gatewayId;
        this.flushTimestamp = flushTimestamp;
        this.windowSizeMin = windowSizeMin;
        this.deviceRecords = deviceRecords;
    }
}
