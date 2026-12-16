package com.storm.iotdata.fog.metrics;

import com.sun.net.httpserver.HttpServer;

import java.io.IOException;
import java.io.OutputStream;
import java.net.InetSocketAddress;
import java.util.concurrent.atomic.AtomicLong;

/**
 * Lightweight embedded HTTP server that exposes Prometheus-format metrics
 * for the gateway LocalCluster (which has no external Storm UI).
 *
 * Prometheus scrapes http://gateway-host:METRICS_PORT/metrics
 */
public class PrometheusMetricsServer {

    private final String gatewayId;
    private final AtomicLong tuplesProcessed = new AtomicLong();
    private final AtomicLong flushCount      = new AtomicLong();
    private final AtomicLong mqttPublished   = new AtomicLong();
    private final AtomicLong queueSize       = new AtomicLong();

    // Store-and-forward queue event counters
    private final AtomicLong queueEnqueued = new AtomicLong();
    private final AtomicLong queueDrained  = new AtomicLong();

    // Anomaly alerting counters
    private final AtomicLong alertsFired      = new AtomicLong(); // anomalies dispatched to a channel
    private final AtomicLong alertsSuppressed = new AtomicLong(); // anomalies muted by per-device cooldown
    private final AtomicLong alertsDelivered  = new AtomicLong(); // Slack answered 2xx
    private final AtomicLong alertsFailed     = new AtomicLong(); // Slack non-2xx or network error

    // Placement actuator (AIOps v2): fine windows rerouted to the queue in COARSE scope
    private final AtomicLong windowsDeferred  = new AtomicLong();

    // Luồng dữ liệu qua biên (trang topology của AIOps): bản tin thô vào → bản ghi
    // gộp ra → byte JSON → byte sau GZIP. Bản tin thô do spout đếm; mỗi gateway là
    // một JVM nên bộ đếm tĩnh không lẫn giữa các gateway.
    private static final AtomicLong RAW_MSGS_IN    = new AtomicLong();
    private static final AtomicLong SHARD_DROPPED  = new AtomicLong();
    private static final AtomicLong OWN_MSGS       = new AtomicLong();
    private static final AtomicLong OWN_BYTES      = new AtomicLong();
    private static final AtomicLong PROP_DROPPED   = new AtomicLong();
    private final AtomicLong recordsSent  = new AtomicLong();
    private final AtomicLong jsonBytesOut = new AtomicLong();
    private final AtomicLong gzipBytesOut = new AtomicLong();

    // EMA of bolt execute latency; Double.NaN means "no measurement yet"
    private volatile double executeLatencyEmaMs = Double.NaN;
    // Max execute latency in the current flush window (reset after each flush)
    private volatile double executeLatencyMaxMs = 0.0;

    // EMA of flush() duration (MQTT publish to cloud); NaN until first flush
    private volatile double flushLatencyEmaMs = Double.NaN;
    // Max flush latency in the current measurement window
    private volatile double flushLatencyMaxMs = 0.0;

    // Capacity computed at each flush
    private volatile double capacity = 0.0;

    public PrometheusMetricsServer(int port, String gatewayId) throws IOException {
        this.gatewayId = gatewayId;
        HttpServer server = HttpServer.create(new InetSocketAddress("0.0.0.0", port), 0);
        server.createContext("/metrics", exchange -> {
            byte[] body = buildMetrics().getBytes("UTF-8");
            exchange.getResponseHeaders().set("Content-Type", "text/plain; version=0.0.4; charset=utf-8");
            exchange.sendResponseHeaders(200, body.length);
            try (OutputStream os = exchange.getResponseBody()) {
                os.write(body);
            }
        });
        server.setExecutor(null);
        server.start();
        System.out.printf("[PrometheusMetrics] gateway=%s listening on :%d/metrics%n", gatewayId, port);
    }

    private String buildMetrics() {
        String lbl = "{gateway_id=\"" + gatewayId + "\",tier=\"gateway\"}";
        StringBuilder sb = new StringBuilder();

        metric(sb, "fog_gateway_tuples_processed_total", "counter",
               "Total raw tuples processed by bolt-ingest", lbl, tuplesProcessed.get());
        metric(sb, "fog_gateway_flush_total", "counter",
               "Total flush operations (MQTT publishes attempted)", lbl, flushCount.get());
        metric(sb, "fog_gateway_mqtt_published_total", "counter",
               "MQTT messages successfully published to Cloud", lbl, mqttPublished.get());
        metric(sb, "fog_gateway_store_queue_size", "gauge",
               "Pending messages in store-and-forward queue", lbl, queueSize.get());
        metric(sb, "fog_gateway_queue_enqueued_total", "counter",
               "Batches added to store-and-forward queue (MQTT publish failed)", lbl, queueEnqueued.get());
        metric(sb, "fog_gateway_queue_drained_total", "counter",
               "Batches successfully drained from queue back to cloud", lbl, queueDrained.get());
        metric(sb, "fog_gateway_alerts_fired_total", "counter",
               "Anomaly alerts dispatched to an external channel (e.g. Slack)", lbl, alertsFired.get());
        metric(sb, "fog_gateway_alerts_suppressed_total", "counter",
               "Anomaly alerts muted by per-device cooldown", lbl, alertsSuppressed.get());
        metric(sb, "fog_gateway_alerts_delivered_total", "counter",
               "Alerts acknowledged by Slack with HTTP 2xx", lbl, alertsDelivered.get());
        metric(sb, "fog_gateway_alerts_delivery_failed_total", "counter",
               "Alerts Slack rejected (non-2xx) or that failed on the network", lbl, alertsFailed.get());
        metric(sb, "fog_gateway_windows_deferred_total", "counter",
               "Fine-grained window batches deferred to the queue by COARSE placement", lbl, windowsDeferred.get());

        metric(sb, "fog_gateway_raw_messages_in_total", "counter",
               "Raw MQTT messages received by the spout (all houses on the broker)", lbl, RAW_MSGS_IN.get());
        metric(sb, "fog_gateway_shard_dropped_total", "counter",
               "Messages of houses served by another gateway (shared broker in simulation)", lbl, SHARD_DROPPED.get());
        metric(sb, "fog_gateway_own_messages_total", "counter",
               "Raw messages of this gateway's own houses", lbl, OWN_MSGS.get());
        metric(sb, "fog_gateway_own_bytes_total", "counter",
               "Raw bytes of this gateway's own houses — what would cross the WAN without fog", lbl, OWN_BYTES.get());
        metric(sb, "fog_gateway_property_dropped_total", "counter",
               "Own-house messages dropped at the edge: cumulative readings (property != 1)", lbl, PROP_DROPPED.get());
        metric(sb, "fog_gateway_records_sent_total", "counter",
               "Aggregated (count,sum) records delivered to cloud (live + drained)", lbl, recordsSent.get());
        metric(sb, "fog_gateway_payload_json_bytes_total", "counter",
               "JSON bytes of batches delivered to cloud, before GZIP", lbl, jsonBytesOut.get());
        metric(sb, "fog_gateway_payload_gzip_bytes_total", "counter",
               "Bytes actually sent over WAN after GZIP", lbl, gzipBytesOut.get());

        // Execute latency: report 0 until first measurement to avoid NaN in output
        double execEma = Double.isNaN(executeLatencyEmaMs) ? 0.0 : executeLatencyEmaMs;
        dmetric(sb, "fog_gateway_bolt_execute_latency_ms", "gauge",
                "EMA of bolt-ingest execute latency per tuple (ms)", lbl, execEma);
        dmetric(sb, "fog_gateway_bolt_execute_latency_max_ms", "gauge",
                "Max bolt-ingest execute latency since last flush (ms)", lbl, executeLatencyMaxMs);

        // Flush latency: time for flush() to complete (includes MQTT publish to cloud)
        double flushEma = Double.isNaN(flushLatencyEmaMs) ? 0.0 : flushLatencyEmaMs;
        dmetric(sb, "fog_gateway_flush_latency_ms", "gauge",
                "EMA of flush duration including MQTT publish to cloud (ms)", lbl, flushEma);
        dmetric(sb, "fog_gateway_flush_latency_max_ms", "gauge",
                "Max flush duration since last reset (ms)", lbl, flushLatencyMaxMs);

        dmetric(sb, "fog_gateway_bolt_capacity", "gauge",
                "Approximate bolt capacity (0-1 scale, based on actual avg latency)", lbl, capacity);

        // Adaptive flush control loop (MAPE-K): quan sát mode + nhịp flush hiệu dụng
        metric(sb, "fog_gateway_adaptive_mode", "gauge",
               "Adaptive control mode: 0=NORMAL 1=DEGRADED 2=CRITICAL", lbl,
               com.storm.iotdata.fog.AdaptiveFlushState.modeOrdinal());
        metric(sb, "fog_gateway_flush_interval_effective_sec", "gauge",
               "Effective flush interval after adaptive multiplier", lbl,
               com.storm.iotdata.fog.AdaptiveFlushState.effectiveIntervalSec());

        // Quyết định phân bố ĐANG ÁP DỤNG tại gateway (4 núm của hợp đồng fog-control v2).
        // Đây là sự thật phía biên: trang phân bố của AIOps đọc các gauge này thay vì
        // tin vào quyết định controller đã gửi (gateway có thể chưa nhận, hoặc bản cũ).
        metric(sb, "fog_gateway_placement_flush_mult", "gauge",
               "Applied flush multiplier (1/2/4)", lbl,
               com.storm.iotdata.fog.AdaptiveFlushState.currentFlushMult());
        metric(sb, "fog_gateway_placement_gzip_level", "gauge",
               "Applied GZIP level for cloud payloads (1-9)", lbl,
               com.storm.iotdata.fog.AdaptiveFlushState.currentGzipLevel());
        metric(sb, "fog_gateway_placement_window_scope", "gauge",
               "Which windows ship live to cloud: 0=ALL 1=COARSE (fine windows held at edge)", lbl,
               com.storm.iotdata.fog.AdaptiveFlushState.currentWindowScope().ordinal());
        metric(sb, "fog_gateway_placement_drain_normal_only", "gauge",
               "Queue drain policy: 0=always 1=hold at edge until NORMAL", lbl,
               com.storm.iotdata.fog.AdaptiveFlushState.drainOnlyWhenNormal() ? 1 : 0);

        return sb.toString();
    }

    private void metric(StringBuilder sb, String name, String type, String help, String lbl, long val) {
        sb.append("# HELP ").append(name).append(' ').append(help).append('\n');
        sb.append("# TYPE ").append(name).append(' ').append(type).append('\n');
        sb.append(name).append(lbl).append(' ').append(val).append('\n');
    }

    private void dmetric(StringBuilder sb, String name, String type, String help, String lbl, double val) {
        sb.append("# HELP ").append(name).append(' ').append(help).append('\n');
        sb.append("# TYPE ").append(name).append(' ').append(type).append('\n');
        sb.append(name).append(lbl).append(' ').append(String.format("%.4f", val)).append('\n');
    }

    public void incrementTuplesProcessed()      { tuplesProcessed.incrementAndGet(); }
    public void incrementFlushCount(int n)      { flushCount.addAndGet(n); }
    public void incrementMqttPublished()        { mqttPublished.incrementAndGet(); }
    public void addQueueSize(int delta)         { queueSize.addAndGet(delta); }
    public void setQueueSize(long n)            { queueSize.set(n); }
    public void incrementQueueEnqueued()        { queueEnqueued.incrementAndGet(); }
    public void incrementQueueDrained()         { queueDrained.incrementAndGet(); }
    public void incrementAlertsFired()          { alertsFired.incrementAndGet(); }
    public void incrementAlertsSuppressed()     { alertsSuppressed.incrementAndGet(); }
    public void recordAlertDelivery(boolean ok) { (ok ? alertsDelivered : alertsFailed).incrementAndGet(); }
    public void incrementWindowsDeferred()      { windowsDeferred.incrementAndGet(); }
    public static void recordRawIn()            { RAW_MSGS_IN.incrementAndGet(); }
    public static void recordShardDrop()        { SHARD_DROPPED.incrementAndGet(); }
    public static void recordOwn(int bytes)     { OWN_MSGS.incrementAndGet(); OWN_BYTES.addAndGet(bytes); }
    public static void recordPropertyDrop()     { PROP_DROPPED.incrementAndGet(); }
    public void recordDelivered(int records, int jsonBytes, int gzipBytes) {
        recordsSent.addAndGet(records);
        jsonBytesOut.addAndGet(jsonBytes);
        gzipBytesOut.addAndGet(gzipBytes);
    }

    /**
     * Called after each data tuple is processed in Bolt_ingest.
     * Uses EMA (alpha=0.2) for responsiveness; also tracks window max.
     */
    public void recordExecuteLatency(long startNs) {
        double ms = (System.nanoTime() - startNs) / 1_000_000.0;
        if (Double.isNaN(executeLatencyEmaMs)) {
            executeLatencyEmaMs = ms;
        } else {
            executeLatencyEmaMs = executeLatencyEmaMs * 0.8 + ms * 0.2;
        }
        if (ms > executeLatencyMaxMs) {
            executeLatencyMaxMs = ms;
        }
    }

    /**
     * Called once per flush() completion. Measures actual MQTT publish duration.
     * Uses EMA (alpha=0.3) since flush happens infrequently.
     */
    public void recordFlushLatency(long startNs) {
        double ms = (System.nanoTime() - startNs) / 1_000_000.0;
        if (Double.isNaN(flushLatencyEmaMs)) {
            flushLatencyEmaMs = ms;
        } else {
            flushLatencyEmaMs = flushLatencyEmaMs * 0.7 + ms * 0.3;
        }
        if (ms > flushLatencyMaxMs) {
            flushLatencyMaxMs = ms;
        }
    }

    /**
     * Reset per-window max counters. Call at the start of each flush window
     * so max values reflect the window that just ended, then clear for next window.
     */
    public void resetWindowMaxes() {
        executeLatencyMaxMs = 0.0;
        flushLatencyMaxMs   = 0.0;
    }

    public void updateCapacity(long processedInWindow, long windowMs) {
        double avgLatencyMs = Double.isNaN(executeLatencyEmaMs) ? 0.0 : executeLatencyEmaMs;
        capacity = windowMs > 0 ? Math.min(1.0, (processedInWindow * avgLatencyMs) / windowMs) : 0;
    }
}
