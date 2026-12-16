package com.storm.iotdata.fog.storm;

import com.google.gson.Gson;
import com.storm.iotdata.fog.AdaptiveFlushState;
import com.storm.iotdata.fog.GatewayConfig;
import com.storm.iotdata.fog.alert.Alert;
import com.storm.iotdata.fog.alert.RouteRegistry;
import com.storm.iotdata.fog.alert.SlackNotifier;
import com.storm.iotdata.fog.anomaly.AnomalyDetector;
import com.storm.iotdata.fog.anomaly.AnomalyResult;
import com.storm.iotdata.fog.anomaly.DeviceLivenessTracker;
import com.storm.iotdata.fog.metrics.PrometheusMetricsServer;
import com.storm.iotdata.fog.models.AggregatedBatch;
import com.storm.iotdata.fog.models.AggregatedRecord;
import com.storm.iotdata.fog.telemetry.Tracing;
import io.opentelemetry.api.trace.Span;
import io.opentelemetry.api.trace.SpanKind;
import io.opentelemetry.context.Context;
import io.opentelemetry.context.Scope;
import java.util.concurrent.ConcurrentHashMap;
import org.apache.storm.task.OutputCollector;
import org.apache.storm.task.TopologyContext;
import org.apache.storm.topology.OutputFieldsDeclarer;
import org.apache.storm.topology.base.BaseRichBolt;
import org.apache.storm.tuple.Tuple;
import org.eclipse.paho.client.mqttv3.*;
import org.eclipse.paho.client.mqttv3.persist.MemoryPersistence;

import java.io.*;
import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.time.ZoneOffset;
import java.time.ZonedDateTime;
import java.util.*;
import java.util.zip.Deflater;
import java.util.zip.GZIPInputStream;
import java.util.zip.GZIPOutputStream;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * Core Fog Computing innovation:
 *
 * 1. LOGICAL FAN-OUT: instead of emitting 5 tuples for 5 window sizes,
 *    we update 5 in-memory counters per tuple — no physical network traffic.
 *
 * 2. INCREMENTAL AGGREGATION: only count+sum are stored, not raw tuples.
 *    Memory = O(devices × windows) = a few KB, not O(raw stream).
 *
 * 3. TRAFFIC SHAPING: flush to Cloud every 60 s regardless of input rate.
 *    Cloud never sees "fire-hose" spikes.
 *
 * 4. STORE-AND-FORWARD: if Cloud MQTT is unreachable, batches are queued
 *    to local disk and replayed when the connection recovers.
 *
 * 5. CUMULATIVE SEMANTICS: each flush contains full cumulative totals for
 *    every active time slice. Cloud uses REPLACE (not ADD) — idempotent.
 */
public class Bolt_ingest extends BaseRichBolt {

    private static final long CLEAN_THRESHOLD_MS = 3L * 60 * 60 * 1000; // 3 h
    // Shared across prepare() re-invocations (Storm rebalance/restart within same JVM)
    // so metrics counters survive topology restarts and port-already-in-use errors.
    private static final ConcurrentHashMap<String, PrometheusMetricsServer> METRIC_REGISTRY =
        new ConcurrentHashMap<>();

    private final GatewayConfig config;
    private transient OutputCollector collector;
    private transient PrometheusMetricsServer metrics;

    // windowMin -> (deviceSliceKey -> double[]{count, sum})
    // Key format: "houseId:householdId:plugId:year:month:day:sliceIndex"
    private final Map<Integer, Map<String, double[]>> accumulators = new HashMap<>();
    // windowMin -> (deviceSliceKey -> lastUpdateMs)
    private final Map<Integer, Map<String, Long>> lastUpdate = new HashMap<>();
    // [metrics] windowMin -> (deviceSliceKey -> max produced epoch-ms) for end-to-end latency
    private final Map<Integer, Map<String, Long>> eventTsAcc = new HashMap<>();

    private transient MqttClient cloudClient;
    private transient Gson gson;

    // Edge anomaly detection + multi-channel alerting (null when disabled)
    private transient AnomalyDetector anomalyDetector;
    private transient DeviceLivenessTracker liveness; // kênh SILENCE (dropout)
    private transient SlackNotifier slack;
    private transient MqttClient localAlertClient; // bus cảnh báo cục bộ, không phụ thuộc WAN
    private transient Map<String, Long> lastAlertAt; // deviceKey -> last alert epoch ms
    private transient Map<String, AnomalyResult.Severity> lastAlertSeverity; // deviceKey -> severity of that alert
    private long alertCooldownMs;

    private long windowStartMs = System.currentTimeMillis();
    private long processedInWindow = 0;

    public Bolt_ingest(GatewayConfig config) {
        this.config = config;
        for (int w : config.getWindowList()) {
            accumulators.put(w, new HashMap<>());
            lastUpdate.put(w, new HashMap<>());
            eventTsAcc.put(w, new HashMap<>());
        }
    }

    @Override
    public void prepare(Map stormConf, TopologyContext context, OutputCollector collector) {
        this.collector = collector;
        this.gson = new Gson();
        metrics = METRIC_REGISTRY.computeIfAbsent(config.getGatewayId(), id -> {
            try {
                return new PrometheusMetricsServer(config.getMetricsPort(), id);
            } catch (IOException e) {
                System.err.println("[Bolt_ingest] Failed to start metrics server: " + e.getMessage());
                return null;
            }
        });
        initCloudClient();
        ensureQueueDir();
        // Gauge khởi đầu bằng số lô thật còn trong file (hàng đợi sống qua restart);
        // nếu để 0 thì addQueueSize(-1) khi xả làm gauge âm.
        if (metrics != null) metrics.setQueueSize(countQueued());
        initAlerting();
    }

    private long countQueued() {
        File f = queueFile();
        if (!f.exists()) return 0;
        try (BufferedReader br = new BufferedReader(new FileReader(f))) {
            return br.lines().filter(l -> !l.trim().isEmpty()).count();
        } catch (IOException e) {
            return 0;
        }
    }

    private void initAlerting() {
        if (!config.isAlertEnabled()) {
            System.out.printf("[Bolt_ingest-%s] Alerting disabled (no SLACK_WEBHOOK_URL).%n", config.getGatewayId());
            return;
        }
        anomalyDetector = new AnomalyDetector(
                config.getAlertEwmaAlpha(), config.getAlertZThreshold(),
                config.getAlertHardCeilingW(), config.getAlertWarmup(),
                config.getAlertSpikeFloorW());
        liveness = new DeviceLivenessTracker(120, 8); // benchmark: bắt 7/7 dropout
        // Per-house routing: each house's alerts go to its own Slack channel, with
        // SLACK_WEBHOOK_URL as the admin catch-all for unmapped houses.
        RouteRegistry routes = RouteRegistry.fromJsonFile(
                config.getAlertRoutesFile(), config.getSlackWebhookUrl());
        slack = new SlackNotifier(routes, true, config.getAlertMinIntervalMs());
        if (metrics != null) slack.setDeliveryListener(metrics::recordAlertDelivery);
        lastAlertAt = new HashMap<>();
        lastAlertSeverity = new HashMap<>();
        alertCooldownMs = config.getAlertCooldownSec() * 1000L;
        System.out.printf("[Bolt_ingest-%s] Alerting ON: ceiling=%.0fW z>=%.1f floor=%.0fW warmup=%d cooldown=%ds routes=%d(+admin)%n",
                config.getGatewayId(), config.getAlertHardCeilingW(), config.getAlertZThreshold(),
                config.getAlertSpikeFloorW(), config.getAlertWarmup(), config.getAlertCooldownSec(), routes.size());
    }

    @Override
    public void execute(Tuple tuple) {
        try {
            if ("data".equals(tuple.getSourceStreamId())) {
                processData(tuple);
            } else if ("trigger".equals(tuple.getSourceStreamId())) {
                flush();
            }
            collector.ack(tuple);
        } catch (Exception e) {
            e.printStackTrace();
            collector.fail(tuple);
        }
    }

    private void processData(Tuple tuple) {
        long startNs = System.nanoTime();
        try {
            int houseId     = Integer.parseInt(tuple.getStringByField("houseId"));
            int householdId = Integer.parseInt(tuple.getStringByField("householdId"));
            int plugId      = Integer.parseInt(tuple.getStringByField("plugId"));
            long timestamp  = Long.parseLong(tuple.getStringByField("timestamp"));
            double value    = Double.parseDouble(tuple.getStringByField("value"));

            // Ngày và sliceIndex PHẢI cùng một múi giờ, nếu không một bản ghi
            // sẽ mang ngày của múi giờ này và chỉ số lát của múi giờ kia.
            //
            // Bản cũ dùng Date.getYear()/getMonth()/getDate() — các hàm này lấy
            // theo múi giờ mặc định của JVM — trong khi sliceIndex lại tính từ
            // epoch (UTC). Hai thứ chỉ tình cờ khớp vì container không đặt TZ
            // nên JVM chạy UTC; chỉ cần đặt TZ=Asia/Ho_Chi_Minh là dữ liệu lệch
            // 7 giờ giữa hai trường. Ở đây chốt UTC tường minh cho cả hai:
            // hành vi không đổi so với hiện tại, nhưng không còn phụ thuộc vào
            // biến môi trường của máy chạy.
            //
            // Hệ quả cho tầng hiển thị: sliceIndex mang giờ UTC, nên web phải
            // quy đổi sang giờ địa phương của người dùng trước khi vẽ biểu đồ
            // hay nói "giờ cao điểm" (xem cloud/webapp/.../services/timezone.js).
            ZonedDateTime utc = Instant.ofEpochSecond(timestamp).atZone(ZoneOffset.UTC);
            String year  = String.valueOf(utc.getYear());
            String month = String.format("%02d", utc.getMonthValue());
            String day   = String.format("%02d", utc.getDayOfMonth());
            long timeInDay = (timestamp * 1000L) % 86400000L;

            // Logical fan-out: update all window accumulators in one pass (no tuple emission)
            long now = System.currentTimeMillis();
            long producedMs = timestamp * 1000L; // [metrics] when the reading was produced
            for (int windowMin : config.getWindowList()) {
                int sliceIndex = (int) (timeInDay / (windowMin * 60000L));
                String key = houseId + ":" + householdId + ":" + plugId + ":"
                           + year + ":" + month + ":" + day + ":" + sliceIndex;
                double[] acc = accumulators.get(windowMin)
                                           .computeIfAbsent(key, k -> new double[]{0, 0});
                acc[0]++;           // count
                acc[1] += value;    // sum
                lastUpdate.get(windowMin).put(key, now);
                eventTsAcc.get(windowMin).merge(key, producedMs, Math::max); // [metrics]
            }

            processedInWindow++;
            if (metrics != null) metrics.incrementTuplesProcessed();

            // Real-time anomaly detection at the edge — runs on the raw reading,
            // so an alert fires within milliseconds, not after the 60s cloud flush.
            if (anomalyDetector != null) {
                detectAndAlert(houseId, householdId, plugId, value);
            }

        } finally {
            if (metrics != null) metrics.recordExecuteLatency(startNs);
        }
    }

    private void detectAndAlert(int houseId, int householdId, int plugId, double value) {
        String deviceKey = houseId + ":" + householdId + ":" + plugId;
        long now = System.currentTimeMillis();
        liveness.onSample(deviceKey, now);
        AnomalyResult result = anomalyDetector.update(deviceKey, value, now);
        if (!result.isAnomaly()) return;
        emitAlert(houseId, householdId, plugId, deviceKey, result, now);
    }

    /** Kênh SILENCE chạy theo tick flush — lỗi dropout không có mẫu đến để chấm. */
    private void checkSilenceAlerts(long now) {
        if (liveness == null) return;
        for (String deviceKey : liveness.checkSilent(now)) {
            String[] p = deviceKey.split(":");
            AnomalyResult result = AnomalyResult.silence(liveness.silentSec(deviceKey, now));
            emitAlert(Integer.parseInt(p[0]), Integer.parseInt(p[1]), Integer.parseInt(p[2]),
                      deviceKey, result, now);
        }
    }

    private void emitAlert(int houseId, int householdId, int plugId,
                           String deviceKey, AnomalyResult result, long now) {
        // Severity-aware cooldown: a device in cooldown only suppresses alerts of
        // the same or lower severity. A CRITICAL (hard-ceiling) alert always breaks
        // through a WARNING's cooldown — measured failure mode: baseline-noise
        // WARNINGs kept devices permanently in cooldown, swallowing 17/20 real
        // 720W spikes (BAO_CAO_ANOMALY_FOG.md §2).
        Long last = lastAlertAt.get(deviceKey);
        AnomalyResult.Severity lastSev = lastAlertSeverity.get(deviceKey);
        boolean inCooldown = last != null && now - last < alertCooldownMs;
        boolean escalates = lastSev == null || result.getSeverity().compareTo(lastSev) > 0;
        if (inCooldown && !escalates) {
            if (metrics != null) metrics.incrementAlertsSuppressed();
            return; // still in cooldown — don't spam the channel for the same device
        }
        lastAlertAt.put(deviceKey, now);
        lastAlertSeverity.put(deviceKey, result.getSeverity());

        Alert alert = new Alert(config.getGatewayId(), houseId, householdId, plugId, result, now);
        // Edge-autonomy: cảnh báo phát TRƯỚC HẾT lên broker cục bộ (topic
        // fog-alerts/<house>) — automation tại nhà (ngắt relay an toàn điện...)
        // nhận được trong mili giây, kể cả khi WAN/Slack chết hoàn toàn.
        publishLocalAlert(alert, houseId);
        if (slack.send(alert) && metrics != null) {
            metrics.incrementAlertsFired();
        }
        System.out.printf("[Bolt_ingest-%s] ALERT %s house=%d hh=%d plug=%d %s%n",
                config.getGatewayId(), result.getSeverity(), houseId, householdId, plugId, result.getReason());
    }

    /** Best-effort, không bao giờ chặn data path; client lazy + tự nối lại. */
    private void publishLocalAlert(Alert alert, int houseId) {
        try {
            String id = "gateway-alerts-" + config.getGatewayId();
            if (localAlertClient == null) {
                localAlertClient = SharedMqtt.get(config.getSourceMqttUrl(), id, c -> c.setTimeToWait(5000));
            }
            if (!localAlertClient.isConnected() && !SharedMqtt.everConnected(id)) {
                MqttConnectOptions opts = new MqttConnectOptions();
                opts.setAutomaticReconnect(true);
                opts.setMaxReconnectDelay(5000);
                opts.setConnectionTimeout(5);
                localAlertClient.connect(opts);
                SharedMqtt.markConnected(id);
            }
            MqttMessage msg = new MqttMessage(gson.toJson(alert).getBytes(StandardCharsets.UTF_8));
            msg.setQos(0);
            localAlertClient.publish(config.getLocalAlertTopic() + "/" + houseId, msg);
        } catch (Exception e) {
            System.err.printf("[Bolt_ingest-%s] local alert publish failed: %s%n",
                    config.getGatewayId(), e.getMessage());
        }
    }

    private void flush() {
        long flushStartNs = System.nanoTime();
        long now = System.currentTimeMillis();
        int published = 0;

        // SILENCE channel: kiểm thiết bị im lặng bất thường theo tick flush
        if (anomalyDetector != null) checkSilenceAlerts(now);

        // Reset per-window max counters before accumulating new window's data
        if (metrics != null) metrics.resetWindowMaxes();

        // Drain store-and-forward queue first (opportunistic retry). Under the
        // v2 placement contract the controller may hold the drain until the
        // incident clears (drain=normal_only) so deferred fine windows are not
        // re-pushed into a WAN/cloud that is still sick.
        boolean adaptive = config.isAdaptiveEnabled();
        if (!adaptive || AdaptiveFlushState.shouldDrainQueue()) {
            drainQueue();
        }

        // Publish one AggregatedBatch per window size
        int deferred = 0;
        for (int windowMin : config.getWindowList()) {
            Map<String, double[]> windowAcc = accumulators.get(windowMin);
            if (windowAcc.isEmpty()) continue;

            Map<String, Long> windowEventTs = eventTsAcc.get(windowMin);
            List<AggregatedRecord> records = new ArrayList<>(windowAcc.size());
            for (Map.Entry<String, double[]> e : windowAcc.entrySet()) {
                String[] p = e.getKey().split(":");
                // p: houseId:householdId:plugId:year:month:day:sliceIndex
                AggregatedRecord rec = new AggregatedRecord(
                    Integer.parseInt(p[0]), Integer.parseInt(p[1]), Integer.parseInt(p[2]),
                    p[3], p[4], p[5], Integer.parseInt(p[6]),
                    e.getValue()[0], e.getValue()[1]
                );
                Long ets = windowEventTs == null ? null : windowEventTs.get(e.getKey());
                rec.eventTsMs = ets == null ? 0L : ets; // [metrics] freshest produced epoch-ms
                records.add(rec);
            }

            AggregatedBatch batch = new AggregatedBatch(config.getGatewayId(), now, windowMin, records);
            if (adaptive && AdaptiveFlushState.shouldDeferWindow(windowMin, config.getCoarseMinWindow())) {
                // Placement decision: fine-grained window is served at the edge
                // during the incident; the batch rides the store-and-forward
                // queue and syncs to the cloud after recovery (zero loss).
                appendToQueue(gson.toJson(batch));
                if (metrics != null) {
                    metrics.incrementQueueEnqueued();
                    metrics.incrementWindowsDeferred();
                }
                deferred++;
            } else {
                publishOrQueue(batch);
                published++;
            }
        }

        // Update capacity metric and record flush duration
        long windowDuration = now - windowStartMs;
        if (metrics != null) {
            metrics.incrementFlushCount(published);
            metrics.updateCapacity(processedInWindow, windowDuration);
            metrics.recordFlushLatency(flushStartNs);
        }
        windowStartMs = now;
        processedInWindow = 0;

        // Clean accumulators older than threshold
        cleanOldSlices(now);

        System.out.printf("[Bolt_ingest-%s] flush: %d windows live, %d deferred, total accKeys=%d%n",
            config.getGatewayId(), published, deferred,
            accumulators.values().stream().mapToInt(Map::size).sum());
    }

    private void publishOrQueue(AggregatedBatch batch) {
        // [P5] Một span cho mỗi batch. OTel tắt → span rỗng, traceparent = null,
        // payload giống hệt bản trước (xem telemetry/Tracing.java).
        long freshest = 0L;
        for (AggregatedRecord r : batch.deviceRecords) freshest = Math.max(freshest, r.eventTsMs);
        Span span = Tracing.tracer().spanBuilder("gateway.flush_batch")
            .setSpanKind(SpanKind.PRODUCER)
            .setAttribute("fog.gateway_id", batch.gatewayId)
            .setAttribute("fog.window_min", batch.windowSizeMin)
            .setAttribute("fog.records", batch.deviceRecords.size())
            .setAttribute("fog.freshest_event_ms", freshest)
            .startSpan();
        batch.traceparent = Tracing.traceparent(Context.root().with(span));
        String json = gson.toJson(batch);
        try (Scope ignored = span.makeCurrent()) {
            byte[] raw = json.getBytes(StandardCharsets.UTF_8);
            byte[] payload = gzip(raw);
            span.setAttribute("fog.payload_bytes", payload.length);
            if (cloudClient == null || !cloudClient.isConnected()) {
                initCloudClient();
            }
            MqttMessage msg = new MqttMessage(payload);
            msg.setQos(1);
            msg.setRetained(false);
            cloudClient.publish(config.getAggTopic(), msg);
            if (metrics != null) {
                metrics.incrementMqttPublished();
                metrics.recordDelivered(batch.deviceRecords.size(), raw.length, payload.length);
            }
            span.setAttribute("fog.outcome", "published");
        } catch (Exception e) {
            restoreInterrupt(e);
            System.err.printf("[Bolt_ingest-%s] MQTT publish failed, queuing: %s%n",
                config.getGatewayId(), e.getMessage());
            appendToQueue(json);
            if (metrics != null) metrics.incrementQueueEnqueued();
            span.setAttribute("fog.outcome", "queued");
        } finally {
            span.end();
        }
    }

    private void appendToQueue(String json) {
        File f = queueFile();
        try (FileWriter fw = new FileWriter(f, true)) {
            fw.write(json + "\n");
            if (metrics != null) metrics.addQueueSize(1);
        } catch (IOException ex) {
            System.err.println("[Bolt_ingest] Failed to write queue: " + ex.getMessage());
        }
    }

    private void drainQueue() {
        File f = queueFile();
        if (!f.exists() || f.length() == 0) return;
        if (cloudClient == null || !cloudClient.isConnected()) return;

        List<String> remaining = new ArrayList<>();
        try (BufferedReader br = new BufferedReader(new FileReader(f))) {
            String line;
            while ((line = br.readLine()) != null) {
                line = line.trim();
                if (line.isEmpty()) continue;
                // [P5] Span xả hàng đợi là CON của span đã tạo batch, nên trên trace
                // khoảng trống giữa hai span chính là thời gian batch nằm chờ khi
                // mất WAN. traceparent trong dòng được thay bằng của span này để
                // phía cloud nối tiếp đúng chỗ. OTel tắt → không có traceparent, bỏ qua.
                String tp = extractTraceparent(line);
                Span drain = null;
                if (tp != null) {
                    drain = Tracing.tracer().spanBuilder("gateway.drain_publish")
                        .setSpanKind(SpanKind.PRODUCER)
                        .setParent(Tracing.fromTraceparent(tp))
                        .setAttribute("fog.gateway_id", config.getGatewayId())
                        .startSpan();
                    String ntp = Tracing.traceparent(Context.root().with(drain));
                    if (ntp != null) line = line.replace(tp, ntp);
                }
                try {
                    byte[] raw = line.getBytes(StandardCharsets.UTF_8);
                    byte[] payload = gzip(raw);
                    MqttMessage msg = new MqttMessage(payload);
                    msg.setQos(1);
                    cloudClient.publish(config.getAggTopic(), msg);
                    if (drain != null) drain.end();
                    if (metrics != null) {
                        metrics.incrementMqttPublished();
                        metrics.recordDelivered(countRecords(line), raw.length, payload.length);
                        metrics.incrementQueueDrained();
                        metrics.addQueueSize(-1);
                    }
                } catch (Exception e) {
                    restoreInterrupt(e);
                    if (drain != null) { drain.setAttribute("fog.outcome", "requeued"); drain.end(); }
                    remaining.add(line);
                }
            }
        } catch (IOException e) {
            System.err.println("[Bolt_ingest] Failed to read queue: " + e.getMessage());
            return;
        }

        // Rewrite queue with only remaining (failed) lines
        try (FileWriter fw = new FileWriter(f, false)) {
            for (String line : remaining) fw.write(line + "\n");
        } catch (IOException e) {
            System.err.println("[Bolt_ingest] Failed to rewrite queue: " + e.getMessage());
        }
        if (metrics != null) metrics.setQueueSize(remaining.size());
    }

    /** Số bản ghi trong một dòng JSON hàng đợi (đếm "sliceIndex" — mỗi bản ghi có đúng một). */
    static int countRecords(String json) {
        int n = 0, i = 0;
        while ((i = json.indexOf("\"sliceIndex\"", i)) >= 0) { n++; i++; }
        return n;
    }

    private void cleanOldSlices(long now) {
        for (int windowMin : config.getWindowList()) {
            Map<String, Long> lu = lastUpdate.get(windowMin);
            Map<String, double[]> acc = accumulators.get(windowMin);
            List<String> toRemove = new ArrayList<>();
            for (Map.Entry<String, Long> e : lu.entrySet()) {
                if (now - e.getValue() > CLEAN_THRESHOLD_MS) {
                    toRemove.add(e.getKey());
                }
            }
            Map<String, Long> ets = eventTsAcc.get(windowMin);
            for (String k : toRemove) {
                acc.remove(k);
                lu.remove(k);
                if (ets != null) ets.remove(k);
            }
        }
    }

    /**
     * Mỗi gateway chỉ có MỘT MqttClient "gateway-publisher-<gw>" trong suốt vòng đời.
     * Trước đây khi broker cloud khởi động lại, isConnected()=false trong lúc Paho đang
     * tự nối lại → hàm này tạo thêm client thứ hai CÙNG client ID (close(true) cũ ném
     * lỗi bị nuốt) → hai client đá nhau khỏi broker liên tục, hàng đợi không xả được.
     * Giờ: tạo client một lần; đã từng nối thì để Paho tự nối lại; chưa từng nối
     * (cloud chưa lên lúc khởi động) thì thử connect() lại trên CHÍNH client đó.
     */
    private void initCloudClient() {
        final String id = "gateway-publisher-" + config.getGatewayId();
        final String gw = config.getGatewayId();
        try {
            if (cloudClient == null) {
                cloudClient = SharedMqtt.get(config.getCloudMqttUrl(), id, c -> {
                    // publish QoS1 mặc định chờ PUBACK vô hạn → giới hạn để bolt không treo.
                    c.setTimeToWait(15000);
                    c.setCallback(new MqttCallbackExtended() {
                        @Override public void connectComplete(boolean reconnect, String serverURI) {
                            SharedMqtt.markConnected(id);
                            System.out.printf("[Bolt_ingest-%s] %s Cloud MQTT %s%n", gw,
                                    reconnect ? "Reconnected to" : "Connected to", serverURI);
                        }
                        @Override public void connectionLost(Throwable cause) {
                            System.err.printf("[Bolt_ingest-%s] Cloud MQTT connection lost: %s%n",
                                    gw, cause == null ? "?" : cause.getMessage());
                        }
                        @Override public void messageArrived(String topic, MqttMessage message) {}
                        @Override public void deliveryComplete(IMqttDeliveryToken token) {}
                    });
                });
            }
            // Đã từng nối → Paho tự nối lại; chỉ connect() khi chưa từng nối (cloud chưa lên lúc khởi động).
            if (cloudClient.isConnected() || SharedMqtt.everConnected(id)) return;
            MqttConnectOptions opts = new MqttConnectOptions();
            opts.setAutomaticReconnect(true);
            opts.setMaxReconnectDelay(5000);
            opts.setConnectionTimeout(10);
            cloudClient.connect(opts);
        } catch (MqttException e) {
            System.err.printf("[Bolt_ingest-%s] Cloud MQTT connect failed: %s%n", gw, e.getMessage());
        }
    }

    /**
     * Paho bọc InterruptedException trong MqttException và xoá cờ interrupt. Khi Storm
     * tắt worker (vd. heartbeat quá hạn), nó interrupt luồng bolt rồi join(); nếu cờ bị
     * nuốt, vòng lặp executor chạy mãi → join() treo vĩnh viễn, worker không được dựng
     * lại và gateway ngừng xử lý (gặp ở gw-07 khi diễn tập). Trả lại cờ để luồng thoát.
     */
    private static void restoreInterrupt(Throwable e) {
        for (Throwable t = e; t != null; t = t.getCause()) {
            if (t instanceof InterruptedException) { Thread.currentThread().interrupt(); return; }
        }
    }

    private File queueFile() {
        return new File(config.getQueueDir() + "/" + config.getGatewayId() + "/queue.jsonl");
    }

    private void ensureQueueDir() {
        queueFile().getParentFile().mkdirs();
    }

    /**
     * Nén để upload WAN. Khi adaptive bật, mức nén là núm phân bố do controller
     * đặt (NORMAL=6 cân bằng, DEGRADED/CRITICAL=9 — đổi thêm CPU biên lấy WAN).
     */
    private static final Pattern TRACEPARENT = Pattern.compile("\"traceparent\":\"([0-9a-f-]{55})\"");

    /** [P5] traceparent trong một dòng JSON của hàng đợi; null nếu batch được tạo khi OTel tắt. */
    private static String extractTraceparent(String json) {
        Matcher m = TRACEPARENT.matcher(json);
        return m.find() ? m.group(1) : null;
    }

    private byte[] gzip(byte[] data) throws IOException {
        final int level = config.isAdaptiveEnabled()
                ? AdaptiveFlushState.currentGzipLevel()
                : Deflater.DEFAULT_COMPRESSION;
        ByteArrayOutputStream bos = new ByteArrayOutputStream();
        try (GZIPOutputStream gos = new GZIPOutputStream(bos) {
            { def.setLevel(level); }
        }) {
            gos.write(data);
        }
        return bos.toByteArray();
    }

    @Override
    public void declareOutputFields(OutputFieldsDeclarer declarer) {
        // Terminal bolt — publishes to MQTT, emits nothing back into Storm
    }
}
