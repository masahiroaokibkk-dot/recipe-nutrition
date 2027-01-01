package jp.kindlecapture;

import java.io.Closeable;
import java.io.IOException;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

/**
 * JPEG を再圧縮せず 1 枚ずつ書き出す PDF ライター。
 * 標準の PdfDocument は全ページをメモリに持つため、数百ページの本には使えない。
 */
final class JpegPdfWriter implements Closeable {
    private static final double POINTS_PER_PIXEL = 72.0 / 150;

    private final OutputStream out;
    private final List<Long> offsets = new ArrayList<>();
    private long position;
    private int pages;

    JpegPdfWriter(OutputStream out) throws IOException {
        this.out = out;
        text("%PDF-1.4\n");
        write(new byte[] {'%', (byte) 0xe2, (byte) 0xe3, (byte) 0xcf, (byte) 0xd3, '\n'});
    }

    // オブジェクト番号: 1 = Catalog, 2 = Pages, n ページ目 = 3n (Page), 3n+1 (内容), 3n+2 (画像)
    void addPage(byte[] jpeg, int width, int height) throws IOException {
        int id = 3 * ++pages;
        double w = width * POINTS_PER_PIXEL;
        double h = height * POINTS_PER_PIXEL;
        begin();
        text(String.format(Locale.ROOT,
                "%d 0 obj\n<</Type/Page/Parent 2 0 R/MediaBox[0 0 %.2f %.2f]"
                        + "/Resources<</XObject<</I %d 0 R>>>>/Contents %d 0 R>>\nendobj\n",
                id, w, h, id + 2, id + 1));
        byte[] content = String.format(Locale.ROOT, "q %.2f 0 0 %.2f 0 0 cm /I Do Q", w, h)
                .getBytes(StandardCharsets.US_ASCII);
        begin();
        stream(id + 1, "", content);
        begin();
        stream(id + 2, "/Type/XObject/Subtype/Image/Width " + width + "/Height " + height
                + "/ColorSpace/DeviceRGB/BitsPerComponent 8/Filter/DCTDecode", jpeg);
    }

    @Override
    public void close() throws IOException {
        long catalog = position;
        text("1 0 obj\n<</Type/Catalog/Pages 2 0 R>>\nendobj\n");
        long tree = position;
        StringBuilder kids = new StringBuilder();
        for (int i = 1; i <= pages; i++) {
            kids.append(3 * i).append(" 0 R ");
        }
        text("2 0 obj\n<</Type/Pages/Count " + pages + "/Kids[" + kids + "]>>\nendobj\n");
        long xref = position;
        int size = offsets.size() + 3;
        text("xref\n0 " + size + "\n0000000000 65535 f \n");
        entry(catalog);
        entry(tree);
        for (long offset : offsets) {
            entry(offset);
        }
        text("trailer\n<</Size " + size + "/Root 1 0 R>>\nstartxref\n" + xref + "\n%%EOF\n");
        out.close();
    }

    private void begin() {
        offsets.add(position);
    }

    private void entry(long offset) throws IOException {
        text(String.format(Locale.ROOT, "%010d 00000 n \n", offset));
    }

    private void stream(int id, String dict, byte[] data) throws IOException {
        text(id + " 0 obj\n<<" + dict + "/Length " + data.length + ">>\nstream\n");
        write(data);
        text("\nendstream\nendobj\n");
    }

    private void text(String s) throws IOException {
        write(s.getBytes(StandardCharsets.US_ASCII));
    }

    private void write(byte[] b) throws IOException {
        out.write(b);
        position += b.length;
    }
}
