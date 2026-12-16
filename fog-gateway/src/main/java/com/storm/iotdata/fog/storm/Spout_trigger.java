package com.storm.iotdata.fog.storm;

import com.storm.iotdata.fog.AdaptiveFlushState;
import com.storm.iotdata.fog.GatewayConfig;
import org.apache.storm.spout.SpoutOutputCollector;
import org.apache.storm.task.TopologyContext;
import org.apache.storm.topology.base.BaseRichSpout;
import org.apache.storm.topology.OutputFieldsDeclarer;
import org.apache.storm.tuple.Fields;
import org.apache.storm.tuple.Values;
import org.eclipse.paho.client.mqttv3.IMqttDeliveryToken;
import org.eclipse.paho.client.mqttv3.MqttCallbackExtended;
import org.eclipse.paho.client.mqttv3.MqttClient;
import org.eclipse.paho.client.mqttv3.MqttConnectOptions;
import org.eclipse.paho.client.mqttv3.MqttMessage;
import org.eclipse.paho.client.mqttv3.persist.MemoryPersistence;

import java.util.Map;

/**
 * Emits a "trigger" tuple every flushIntervalSec seconds.
 * Bolt_ingest flushes accumulated state to Cloud MQTT on each trigger.
 *
 * Adaptive mode (Cải tiến 11 — vòng điều khiển MAPE-K, mặc định TẮT):
 * khi ADAPTIVE_FLUSH_ENABLED=true, spout subscribe topic điều khiển
 * {@code fog-control} trên cloud MQTT. fog-controller (chạy cạnh Prometheus)
 * phát mode NORMAL/DEGRADED/CRITICAL theo sức khoẻ cloud; spout giãn nhịp
 * flush ×1/×2/×4 tương ứng — suy giảm CÓ KIỂM SOÁT thay vì để cloud sập.
 * Dữ liệu không mất: accumulator (count,sum) vẫn cộng dồn đầy đủ giữa các flush.
 */
public class Spout_trigger extends BaseRichSpout {

    private final GatewayConfig config;
    private SpoutOutputCollector collector;
    private transient MqttClient controlClient;
    private transient long lastControlAttemptMs;
    private static final long CONTROL_RETRY_MS = 15000L;

    public Spout_trigger(GatewayConfig config) {
        this.config = config;
    }

    @Override
    public void open(Map conf, TopologyContext context, SpoutOutputCollector collector) {
        this.collector = collector;
        AdaptiveFlushState.setBaseIntervalSec(config.getFlushIntervalSec());
        if (config.isAdaptiveEnabled()) {
            subscribeControlTopic();
        }
    }

    /**
     * Subscriber điều khiển: mọi lỗi chỉ log — không bao giờ được làm gãy spout.
     *
     * Đăng ký topic nằm trong connectComplete nên được làm lại sau MỖI lần nối
     * lại: với cleanSession mặc định, broker cloud khởi động lại (mất WAN) là mất
     * đăng ký; trước đây spout chỉ subscribe một lần nên sau sự cố không còn nhận
     * lệnh MAPE-K nữa (cùng lỗi đã sửa ở Spout_aggregated phía cloud). Lần nối
     * đầu thất bại (cloud chưa lên) được thử lại từ nextTuple mỗi 15 s.
     */
    private void subscribeControlTopic() {
        lastControlAttemptMs = System.currentTimeMillis();
        try {
            if (controlClient == null) {
              final String id = controlId();
              controlClient = SharedMqtt.get(config.getCloudMqttUrl(), id, client -> {
                client.setTimeToWait(15000);
                client.setCallback(new MqttCallbackExtended() {
                    @Override public void connectComplete(boolean reconnect, String serverURI) {
                        SharedMqtt.markConnected(id);
                        try {
                            client.subscribe(config.getControlTopic(), 1);
                            System.out.printf("[Spout_trigger-%s] Adaptive ON — %s %s @ %s%n",
                                    config.getGatewayId(), reconnect ? "re-subscribed" : "subscribed",
                                    config.getControlTopic(), serverURI);
                        } catch (Exception e) {
                            System.err.printf("[Spout_trigger-%s] control subscribe failed: %s%n",
                                    config.getGatewayId(), e.getMessage());
                        }
                    }
                    @Override public void messageArrived(String topic, MqttMessage msg) throws Exception {
                        AdaptiveFlushState.applyControlMessage(new String(msg.getPayload(), "UTF-8"));
                    }
                    @Override public void connectionLost(Throwable cause) {
                        System.err.printf("[Spout_trigger-%s] control connection lost: %s%n",
                                config.getGatewayId(), cause == null ? "?" : cause.getMessage());
                    }
                    @Override public void deliveryComplete(IMqttDeliveryToken token) {}
                });
              });
            }
            if (controlClient.isConnected() || SharedMqtt.everConnected(controlId())) return;
            MqttConnectOptions opts = new MqttConnectOptions();
            opts.setAutomaticReconnect(true);
            opts.setMaxReconnectDelay(5000);
            opts.setConnectionTimeout(10);
            controlClient.connect(opts);
        } catch (Exception e) {
            System.err.printf("[Spout_trigger-%s] control connect failed (mode giữ nguyên, thử lại sau %ds): %s%n",
                    config.getGatewayId(), CONTROL_RETRY_MS / 1000, e.getMessage());
        }
    }

    /** Lần nối đầu thất bại thì automaticReconnect của Paho không chạy — tự thử lại. */
    private void ensureControlConnected() {
        if (!config.isAdaptiveEnabled()) return;
        if (controlClient != null && controlClient.isConnected()) return;
        if (System.currentTimeMillis() - lastControlAttemptMs < CONTROL_RETRY_MS) return;
        // Đã từng nối thành công thì Paho tự nối lại; chỉ can thiệp khi chưa từng nối.
        if (controlClient != null && SharedMqtt.everConnected(controlId())) return;
        subscribeControlTopic();
    }

    @Override
    public void nextTuple() {
        ensureControlConnected();
        // Ngủ theo nhịp HIỆU DỤNG, cắt lát 1s để lệnh hạ mode áp dụng nhanh
        // (không phải đợi hết chu kỳ dài 240s mới nhận lệnh quay về NORMAL).
        int slept = 0;
        while (slept < AdaptiveFlushState.effectiveIntervalSec()) {
            try {
                Thread.sleep(1000L);
            } catch (InterruptedException e) {
                Thread.currentThread().interrupt();
                return;
            }
            slept++;
        }
        collector.emit("trigger", new Values(AdaptiveFlushState.effectiveIntervalSec()));
    }

    private String controlId() { return "gateway-control-" + config.getGatewayId(); }

    /** Client điều khiển dùng chung cả JVM (SharedMqtt) — không ngắt khi Storm dựng lại spout. */
    @Override
    public void close() {}

    @Override
    public void declareOutputFields(OutputFieldsDeclarer declarer) {
        declarer.declareStream("trigger", new Fields("intervalSec"));
    }
}
