#!/usr/bin/env bash
# ============================================================================
# Dựng/gỡ môi trường cho thí nghiệm ablation (xem tools/ablation_measure.py).
#
#   ./tools/ablation_env.sh mono <jar-trên-EC2> [SPLIT_PARALLELISM]  # nộp Monolithic (DB iotdata làm mới)
#   ./tools/ablation_env.sh mono_kill
#   ./tools/ablation_env.sh cloudacc_up            # gateway (cùng image/cấu hình) chạy TRÊN EC2
#   ./tools/ablation_env.sh cloudacc_down
#   ./tools/ablation_env.sh fog_up                 # gateway chạy tại BIÊN (máy local)
#   ./tools/ablation_env.sh fog_down
#
# Gateway ở B và C dùng CÙNG tham số: 40 nhà, cửa sổ 1,5,10,15,20,30, gửi lô 60 s,
# JVM -Xmx384m, giới hạn 1 vCPU / 1 GB (như gw-single của KB1-B); TẮT thích ứng,
# TẮT tracing, KHÔNG webhook Slack (không gửi cảnh báo thật trong lúc đo).
# ============================================================================
set -euo pipefail
EC2="${EC2:-13.55.158.135}"; KEY="${KEY:-$HOME/.ssh/storm.pem}"
R() { ssh -i "$KEY" -o LogLevel=ERROR "ec2-user@$EC2" "$@"; }
HOUSES="$(seq -s, 0 39)"
GW_ENV=(-e SOURCE_MQTT_PORT=1883 -e CLOUD_MQTT_PORT=1883 -e MQTT_DATA_TOPIC=iot-data
        -e GATEWAY_WINDOWS=1,5,10,15,20,30 -e FLUSH_INTERVAL_SEC=60 -e HOUSE_IDS="$HOUSES"
        -e METRICS_PORT=9091 -e QUEUE_DIR=/var/fog-queue
        -e "JAVA_OPTS=-Xmx384m -XX:+UseSerialGC -Djava.awt.headless=true"
        -e ADAPTIVE_FLUSH_ENABLED=false -e OTEL_ENABLED=false -e SLACK_WEBHOOK_URL=
        -e ALERT_ROUTES_FILE=/nonexistent -e ALERT_ENABLED=true -e ALERT_HARD_CEILING_W=3500
        -e ALERT_Z_THRESHOLD=4.5 --cpus 1.0 --memory 1g)
q() { printf '%q ' "$@"; }

case "${1:-}" in
  mono)
    JAR="${2:?jar trên EC2, vd /tmp/mono.jar}"; SPLIT="${3:-1}"   # SPLIT>1: fieldsGrouping, hết nhân 4
    R "docker exec cloud-nimbus storm kill iot-smarthome -w 5 >/dev/null 2>&1; sleep 12
       docker exec cloud-mysql mysql -uuser1 -pUet123 -e 'DROP DATABASE IF EXISTS iotdata; CREATE DATABASE iotdata;' 2>/dev/null
       docker cp $JAR cloud-nimbus:/tmp/mono.jar
       docker exec -e SPLIT_PARALLELISM=$SPLIT cloud-nimbus sh -c 'cd /tmp && storm jar /tmp/mono.jar com.storm.iotdata.MainTopo' 2>&1 | grep -E '^Sent|Exception'
       sleep 40; docker exec cloud-nimbus storm list 2>/dev/null | grep iot-smarthome" ;;
  mono_kill)
    R "docker exec cloud-nimbus storm kill iot-smarthome -w 5 2>&1 | tail -1; sleep 12" ;;
  cloudacc_up)
    R "docker rm -f gw-cloudacc >/dev/null 2>&1; docker run -d --name gw-cloudacc --network stormsmarthome2_fog_net \
       -p 127.0.0.1:9091:9091 -e GATEWAY_ID=gw-cloudacc -e SOURCE_MQTT_HOST=cloud-mqtt -e CLOUD_MQTT_HOST=cloud-mqtt \
       $(q "${GW_ENV[@]}") fog-gateway:abl >/dev/null && sleep 25 && docker ps --filter name=gw-cloudacc --format '{{.Status}}'" ;;
  cloudacc_down)
    R "docker rm -f gw-cloudacc >/dev/null 2>&1; echo removed" ;;
  fog_up)
    docker network create abl_net >/dev/null 2>&1 || true
    docker rm -f abl-mqtt gw-edge >/dev/null 2>&1 || true
    docker run -d --name abl-mqtt --network abl_net -p 1883:1883 \
      -v "$PWD/fog-gateway/mqtt/mosquitto.conf:/mosquitto/config/mosquitto.conf" eclipse-mosquitto:2.0 >/dev/null
    sleep 3
    docker run -d --name gw-edge --network abl_net -p 9091:9091 -e GATEWAY_ID=gw-edge \
      -e SOURCE_MQTT_HOST=abl-mqtt -e CLOUD_MQTT_HOST="$EC2" "${GW_ENV[@]}" fog-gateway:abl >/dev/null
    sleep 25; docker ps --filter name=gw-edge --format '{{.Status}}' ;;
  fog_down)
    docker rm -f abl-mqtt gw-edge >/dev/null 2>&1; echo removed ;;
  *) sed -n 2,16p "$0"; exit 1 ;;
esac
