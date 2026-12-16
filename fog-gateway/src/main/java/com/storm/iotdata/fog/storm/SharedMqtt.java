package com.storm.iotdata.fog.storm;

import org.eclipse.paho.client.mqttv3.MqttClient;
import org.eclipse.paho.client.mqttv3.MqttException;
import org.eclipse.paho.client.mqttv3.persist.MemoryPersistence;

import java.util.Map;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;

/**
 * Mỗi client ID MQTT chỉ có MỘT đối tượng MqttClient trong cả JVM.
 *
 * Gateway chạy Storm LocalCluster: khi Storm dựng lại worker (vd. "HB is too old"),
 * bolt/spout mới được tạo trong CÙNG JVM, còn client của instance cũ vẫn sống và tự
 * nối lại (automaticReconnect). Nếu instance mới tạo client mới cùng ID, broker sẽ
 * đá qua đá lại hai kết nối ("already connected, closing old connection") mãi mãi →
 * không gửi được lô, hàng đợi không xả. Dùng chung một client theo ID loại bỏ hẳn
 * khả năng đó; client sống cùng JVM nên close() của bolt/spout KHÔNG ngắt nó.
 */
public final class SharedMqtt {

    public interface Setup { void apply(MqttClient c) throws MqttException; }

    private static final Map<String, MqttClient> CLIENTS = new ConcurrentHashMap<>();
    private static final Set<String> EVER_CONNECTED = ConcurrentHashMap.newKeySet();

    private SharedMqtt() {}

    /** Lấy client của ID này; lần đầu thì tạo và chạy setup (timeToWait…). */
    public static synchronized MqttClient get(String url, String clientId, Setup setup) throws MqttException {
        MqttClient c = CLIENTS.get(clientId);
        if (c == null) {
            c = new MqttClient(url, clientId, new MemoryPersistence());
            if (setup != null) setup.apply(c);
            CLIENTS.put(clientId, c);
        }
        return c;
    }

    /** Gọi trong connectComplete: từ đây Paho tự lo việc nối lại. */
    public static void markConnected(String clientId) { EVER_CONNECTED.add(clientId); }

    public static boolean everConnected(String clientId) { return EVER_CONNECTED.contains(clientId); }
}
