#!/usr/bin/env bash
# Gỡ dữ liệu của thiết bị thử (plug >= 90; DEBS thật chỉ có plug 0–13) khỏi DB đám mây:
# trừ trung bình của chúng khỏi bảng gộp hộ/nhà (sumValue = tổng trung bình thiết bị,
# count = số thiết bị), xoá dòng thiết bị, dự báo và câu trả lời đã đệm của trợ lý có nhắc tới chúng. Nên chạy khi gateway đã dừng,
# vì gateway còn gửi lại lát đang mở (tới 30 phút) sẽ ghi lại dòng thiết bị thử.
source "$(dirname "$0")/lib.sh"
MIN_PLUG=90
J="h.houseId=d.houseId AND h.year=d.year AND h.month=d.month AND h.day=d.day AND h.sliceIndex=d.sliceIndex AND h.sliceGap=d.sliceGap"
OUT=$(cloud_sql "
SELECT COUNT(*) FROM fog_device_data WHERE deviceId >= $MIN_PLUG;
UPDATE fog_household_data h JOIN fog_device_data d ON $J AND h.householdId=d.householdId
  SET h.sumValue = h.sumValue - d.sumValue/d.count, h.count = h.count - 1
  WHERE d.deviceId >= $MIN_PLUG AND d.count > 0;
UPDATE fog_house_data h JOIN fog_device_data d ON $J
  SET h.sumValue = h.sumValue - d.sumValue/d.count, h.count = h.count - 1
  WHERE d.deviceId >= $MIN_PLUG AND d.count > 0;
DELETE FROM fog_household_data WHERE count <= 0;
DELETE FROM fog_house_data WHERE count <= 0;
DELETE FROM fog_device_data WHERE deviceId >= $MIN_PLUG;
DELETE FROM fog_forecast WHERE level = 'device'
  AND CAST(SUBSTRING_INDEX(SUBSTRING_INDEX(keyStr, ':', 3), ':', -1) AS UNSIGNED) >= $MIN_PLUG;
UPDATE assistant_log SET answer = NULL WHERE answer REGEXP '#(9[0-9]|[1-9][0-9][0-9])[^0-9]';
" -N)
ok "Đã gỡ ${OUT:-0} dòng của thiết bị thử (plug >= $MIN_PLUG) khỏi DB đám mây"
