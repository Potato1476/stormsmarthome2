package com.storm.iotdata.fog.telemetry;

import io.opentelemetry.api.OpenTelemetry;
import io.opentelemetry.api.trace.Tracer;
import io.opentelemetry.api.trace.propagation.W3CTraceContextPropagator;
import io.opentelemetry.context.Context;
import io.opentelemetry.context.propagation.TextMapGetter;
import io.opentelemetry.sdk.autoconfigure.AutoConfiguredOpenTelemetrySdk;

import java.util.Collections;
import java.util.HashMap;
import java.util.Map;

/**
 * OpenTelemetry cho đường dữ liệu fog (Phase P5) — TẮT MẶC ĐỊNH.
 *
 * Bật bằng OTEL_ENABLED=true. Mọi cấu hình còn lại theo biến CHUẨN OTEL_* của
 * autoconfigure, không tự chế:
 *   OTEL_SERVICE_NAME, OTEL_EXPORTER_OTLP_ENDPOINT, OTEL_EXPORTER_OTLP_PROTOCOL,
 *   OTEL_TRACES_SAMPLER=parentbased_traceidratio, OTEL_TRACES_SAMPLER_ARG=0.05,
 *   OTEL_METRICS_EXPORTER=none, OTEL_LOGS_EXPORTER=none
 *
 * Khi tắt dùng OpenTelemetry.noop(): span context không hợp lệ nên propagator
 * KHÔNG ghi traceparent → AggregatedBatch.traceparent = null → Gson bỏ trường
 * null khi serialize → payload gửi lên cloud GIỐNG HỆT TỪNG BYTE bản trước.
 * Số đo WAN/throughput đã công bố vì vậy không bị ảnh hưởng.
 *
 * Truyền ngữ cảnh qua PAYLOAD (trường traceparent), không qua MQTT user property:
 * client paho mqttv3 là MQTT 3.1.1, user property chỉ có từ MQTT 5.
 *
 * Bản sao giống hệt: fog-gateway/.../telemetry/Tracing.java (hai module Maven tách nhau).
 */
public final class Tracing {

    private static volatile OpenTelemetry otel;

    private static final TextMapGetter<Map<String, String>> GETTER =
        new TextMapGetter<Map<String, String>>() {
            @Override public Iterable<String> keys(Map<String, String> c) { return c.keySet(); }
            @Override public String get(Map<String, String> c, String k) { return c == null ? null : c.get(k); }
        };

    private Tracing() {}

    public static boolean enabled() {
        return "true".equalsIgnoreCase(System.getenv("OTEL_ENABLED"));
    }

    private static OpenTelemetry otel() {
        OpenTelemetry o = otel;
        if (o == null) {
            synchronized (Tracing.class) {
                if (otel == null) {
                    otel = enabled()
                        ? AutoConfiguredOpenTelemetrySdk.initialize().getOpenTelemetrySdk()
                        : OpenTelemetry.noop();
                }
                o = otel;
            }
        }
        return o;
    }

    public static Tracer tracer() {
        return otel().getTracer("com.storm.iotdata.fog");
    }

    /** W3C traceparent của `ctx`; null khi không có span hợp lệ (OTel tắt). */
    public static String traceparent(Context ctx) {
        Map<String, String> carrier = new HashMap<>();
        W3CTraceContextPropagator.getInstance().inject(ctx, carrier, Map::put);
        return carrier.get("traceparent");
    }

    /** Ngữ cảnh cha từ traceparent; null/sai định dạng → gốc (span mới thành trace mới). */
    public static Context fromTraceparent(String traceparent) {
        if (traceparent == null) return Context.root();
        return W3CTraceContextPropagator.getInstance().extract(
            Context.root(), Collections.singletonMap("traceparent", traceparent), GETTER);
    }
}
