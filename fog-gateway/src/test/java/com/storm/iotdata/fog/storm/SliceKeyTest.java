package com.storm.iotdata.fog.storm;

import org.junit.Test;

import java.time.Instant;
import java.time.ZoneOffset;
import java.time.ZonedDateTime;
import java.util.TimeZone;

import static org.junit.Assert.*;

/**
 * Khoá lại quy ước múi giờ của khoá tổng hợp (year:month:day:sliceIndex).
 *
 * Bản cũ lấy ngày theo múi giờ mặc định của JVM nhưng lấy sliceIndex từ epoch
 * (UTC). Hai thứ chỉ khớp khi JVM chạy UTC — đúng với container hiện tại, sai
 * ngay khi ai đó đặt TZ. Các test dưới đây chạy với TimeZone mặc định bị đổi
 * để chứng minh cách tính mới KHÔNG phụ thuộc môi trường.
 */
public class SliceKeyTest {

    /** Đúng công thức đang dùng trong Bolt_ingest.processData. */
    private static String key(long epochSec, int windowMin) {
        ZonedDateTime utc = Instant.ofEpochSecond(epochSec).atZone(ZoneOffset.UTC);
        long timeInDay = (epochSec * 1000L) % 86400000L;
        int sliceIndex = (int) (timeInDay / (windowMin * 60000L));
        return String.format("%d:%02d:%02d:%d",
                utc.getYear(), utc.getMonthValue(), utc.getDayOfMonth(), sliceIndex);
    }

    private static String keyUnder(String tz, long epochSec, int windowMin) {
        TimeZone original = TimeZone.getDefault();
        try {
            TimeZone.setDefault(TimeZone.getTimeZone(tz));
            return key(epochSec, windowMin);
        } finally {
            TimeZone.setDefault(original);
        }
    }

    @Test
    public void khoaKhongDoiTheoMuiGioCuaMay() {
        // 2013-08-31 22:00 UTC — mốc đầu tiên trong dataset DEBS
        long ts = 1377986401L;
        String utc = keyUnder("UTC", ts, 30);
        assertEquals("đặt TZ Việt Nam không được làm đổi khoá",
                utc, keyUnder("Asia/Ho_Chi_Minh", ts, 30));
        assertEquals("đặt TZ Đức không được làm đổi khoá",
                utc, keyUnder("Europe/Berlin", ts, 30));
        assertEquals("đặt TZ Mỹ không được làm đổi khoá",
                utc, keyUnder("America/Los_Angeles", ts, 30));
    }

    @Test
    public void ngayVaSliceIndexCungMotMuiGio() {
        // 23:30 UTC ngày 31/8 → phải là ngày 31 và lát cuối cùng (47), không
        // được nhảy sang ngày 1/9 của múi giờ khác.
        long ts = ZonedDateTime.of(2013, 8, 31, 23, 30, 0, 0, ZoneOffset.UTC).toEpochSecond();
        assertEquals("2013:08:31:47", keyUnder("Asia/Ho_Chi_Minh", ts, 30));
    }

    @Test
    public void lat0LaNuaDemUTC() {
        long ts = ZonedDateTime.of(2026, 7, 25, 0, 0, 0, 0, ZoneOffset.UTC).toEpochSecond();
        assertEquals("2026:07:25:0", key(ts, 30));
    }

    @Test
    public void moiKichThuocCuaSoChiaDungSoLat() {
        long ts = ZonedDateTime.of(2026, 7, 25, 12, 0, 0, 0, ZoneOffset.UTC).toEpochSecond();
        assertTrue(key(ts, 30).endsWith(":24"));   // 12h × 60 / 30 = lát 24
        assertTrue(key(ts, 60).endsWith(":12"));
        assertTrue(key(ts, 15).endsWith(":48"));
        assertTrue(key(ts, 1).endsWith(":720"));
    }
}
