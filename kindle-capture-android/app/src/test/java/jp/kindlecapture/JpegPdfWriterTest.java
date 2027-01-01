package jp.kindlecapture;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertTrue;

import org.junit.Test;

import java.io.ByteArrayOutputStream;
import java.nio.charset.StandardCharsets;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

public class JpegPdfWriterTest {
    @Test
    public void crossReferencePointsAtEveryObject() throws Exception {
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        try (JpegPdfWriter pdf = new JpegPdfWriter(out)) {
            pdf.addPage(new byte[] {(byte) 0xff, (byte) 0xd8, 1}, 300, 400);
            pdf.addPage(new byte[] {(byte) 0xff, (byte) 0xd8, 2, 3}, 300, 400);
        }
        String s = new String(out.toByteArray(), StandardCharsets.ISO_8859_1);
        assertTrue(s.contains("/Count 2"));
        Matcher m = Pattern.compile("(\\d{10}) 00000 n ").matcher(s);
        int id = 0;
        while (m.find()) {
            assertTrue(s.startsWith(++id + " 0 obj", Integer.parseInt(m.group(1))));
        }
        assertEquals(8, id);
    }
}
