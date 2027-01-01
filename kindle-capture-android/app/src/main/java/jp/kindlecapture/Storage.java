package jp.kindlecapture;

import android.content.ContentResolver;
import android.content.ContentValues;
import android.graphics.Bitmap;
import android.net.Uri;
import android.os.FileUtils;
import android.provider.MediaStore;

import java.io.BufferedOutputStream;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

/** 1 冊分の保存先。画像は Pictures、PDF は Documents の KindleCapture に入る。 */
final class Storage {
    private static final class Page {
        final Uri uri;
        final int width;
        final int height;

        Page(Uri uri, int width, int height) {
            this.uri = uri;
            this.width = width;
            this.height = height;
        }
    }

    private final ContentResolver resolver;
    private final String name;
    private final List<Page> pages = new ArrayList<>();

    Storage(ContentResolver resolver, String name) {
        this.resolver = resolver;
        this.name = name;
    }

    void savePage(Bitmap bitmap, int number) throws IOException {
        ByteArrayOutputStream jpeg = new ByteArrayOutputStream();
        if (!bitmap.compress(Bitmap.CompressFormat.JPEG, 92, jpeg)) {
            throw new IOException("画像を変換できませんでした");
        }
        Uri uri = create(MediaStore.Images.Media.getContentUri(MediaStore.VOLUME_EXTERNAL_PRIMARY),
                String.format(Locale.ROOT, "page_%04d.jpg", number), "image/jpeg",
                "Pictures/KindleCapture/" + name);
        try (OutputStream out = open(uri)) {
            jpeg.writeTo(out);
        } catch (IOException e) {
            resolver.delete(uri, null, null);
            throw e;
        }
        pages.add(new Page(uri, bitmap.getWidth(), bitmap.getHeight()));
    }

    void savePdf() throws IOException {
        Uri uri = create(MediaStore.Files.getContentUri(MediaStore.VOLUME_EXTERNAL_PRIMARY),
                name + ".pdf", "application/pdf", "Documents/KindleCapture");
        try (JpegPdfWriter pdf = new JpegPdfWriter(new BufferedOutputStream(open(uri)))) {
            for (Page p : pages) {
                try (InputStream in = resolver.openInputStream(p.uri)) {
                    if (in == null) {
                        throw new IOException("撮影した画像を開けませんでした");
                    }
                    ByteArrayOutputStream jpeg = new ByteArrayOutputStream();
                    FileUtils.copy(in, jpeg);
                    pdf.addPage(jpeg.toByteArray(), p.width, p.height);
                }
            }
        } catch (IOException e) {
            resolver.delete(uri, null, null);
            throw e;
        }
    }

    private Uri create(Uri collection, String file, String mime, String dir) throws IOException {
        ContentValues v = new ContentValues();
        v.put(MediaStore.MediaColumns.DISPLAY_NAME, file);
        v.put(MediaStore.MediaColumns.MIME_TYPE, mime);
        v.put(MediaStore.MediaColumns.RELATIVE_PATH, dir);
        Uri uri = resolver.insert(collection, v);
        if (uri == null) {
            throw new IOException("保存先を作れませんでした");
        }
        return uri;
    }

    private OutputStream open(Uri uri) throws IOException {
        OutputStream out = resolver.openOutputStream(uri);
        if (out == null) {
            throw new IOException("保存先を開けませんでした");
        }
        return out;
    }
}
