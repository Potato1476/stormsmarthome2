package com.storm.iotdata.fog.storm;

import com.storm.iotdata.fog.AdaptiveFlushState;
import com.storm.iotdata.fog.GatewayConfig;
import org.apache.storm.spout.SpoutOutputCollector;
import org.apache.storm.task.TopologyContext;
import org.apache.storm.topology.base.BaseRichSpout;
import org.apache.storm.topology.OutputFieldsDeclarer;
import org.apache.storm.tuple.Fields;
import org.apache.storm.tuple.Values;
import org.eclipse.paho.client.mqttv3.MqttClient;
import org.eclipse.paho.client.mqttv3.MqttConnectOptions;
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

    /** Subscriber điều khiển: mọi lỗi chỉ log — không bao giờ được làm gãy spout. */
    private void subscribeControlTopic() {
        try {
            controlClient = new MqttClient(config.getCloudMqttUrl(),
                                           "gateway-control-" + config.getGatewayId(),
                                           new MemoryPersistence());
            MqttConnectOptions opts = new MqttConnectOptions();
            opts.setAutomaticReconnect(true);
            opts.setConnectionTimeout(10);
            controlClient.connect(opts);
            controlClient.subscribe(config.getControlTopic(), (topic, msg) ->
                    AdaptiveFlushState.applyControlMessage(new String(msg.getPayload(), "UTF-8")));
            System.out.printf("[Spout_trigger-%s] Adaptive ON — subscribed %s @ %s%n",
                    config.getGatewayId(), config.getControlTopic(), config.getCloudMqttUrl());
        } catch (Exception e) {
            System.err.printf("[Spout_trigger-%s] control subscribe failed (chạy tiếp với mode NORMAL): %s%n",
                    config.getGatewayId(), e.getMessage());
        }
    }

    @Override
    public void nextTuple() {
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

    @Override
    public void close() {
        try {
            if (controlClient != null) controlClient.disconnect();
        } catch (Exception ignored) {}
    }

    @Override
    public void declareOutputFields(OutputFieldsDeclarer declarer) {
        declarer.declareStream("trigger", new Fields("intervalSec"));
    }
}
