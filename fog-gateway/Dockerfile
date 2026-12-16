# syntax=docker/dockerfile:1
# Multi-stage build — produces linux/arm64-compatible image.
# Build: docker buildx build --platform linux/amd64,linux/arm64 -t fog-gateway:latest .

# BUILDPLATFORM: Maven chạy native trên máy build (jar không phụ thuộc CPU), chỉ
# stage JRE cuối là theo kiến trúc đích → build arm64 cho Pi không cần QEMU chạy Maven.
FROM --platform=$BUILDPLATFORM maven:3.8-eclipse-temurin-8 AS builder
WORKDIR /build
# Máy build không có tuyến IPv6: không ép IPv4 thì Maven chết ở bước tải dependency
# với 'Network is unreachable' (repo.maven.apache.org trả cả bản ghi AAAA).
ENV MAVEN_OPTS="-Djava.net.preferIPv4Stack=true"
COPY pom.xml .
# Cache dependency downloads separately for faster rebuilds
RUN mvn dependency:go-offline -q
COPY src ./src
RUN mvn package -DskipTests -q
RUN echo "Build complete: $(ls -lh target/fog-gateway-1.0-jar-with-dependencies.jar)"

FROM eclipse-temurin:8-jre-jammy
LABEL maintainer="fog-gateway"
WORKDIR /app

COPY --from=builder /build/target/fog-gateway-1.0-jar-with-dependencies.jar /app/fog-gateway.jar

RUN mkdir -p /var/fog-queue /tmp/fog-storm && \
    printf '%s\n' \
      'storm.metricstore.class: "org.apache.storm.metricstore.NullMetricStore"' \
      '# 8 JVM trên laptop, mỗi cái 1 vCPU: heartbeat worker trễ >30 s khi CPU nghẽn làm' \
      '# Storm giết và dựng lại worker không cần thiết. Nới lên 120 s.' \
      'supervisor.worker.timeout.secs: 120' \
      > /app/storm.yaml

# Tunable JVM flags — override via JAVA_OPTS env var.
# -Dstorm.conf.file is hardcoded here so it is never accidentally dropped when
# JAVA_OPTS is overridden from docker-compose or .env.gateway.
ENV JAVA_OPTS="-Xmx384m -XX:+UseSerialGC -Djava.awt.headless=true"

# Prometheus metrics port
EXPOSE 9091

ENTRYPOINT ["sh", "-c", "exec java $JAVA_OPTS -Dstorm.conf.file=/app/storm.yaml -jar /app/fog-gateway.jar"]
