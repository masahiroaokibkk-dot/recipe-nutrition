package jp.kindlecapture;

import android.content.Context;
import android.content.SharedPreferences;

/** 画面とサービスで共有する設定。 */
final class Settings {
    /** true: 縦書き・マンガ(左へ進む) / false: 横書き(右へ進む) */
    boolean rightToLeft = true;
    int maxPages = 500;
    boolean pdf = true;

    static Settings load(Context c) {
        SharedPreferences p = prefs(c);
        Settings s = new Settings();
        s.rightToLeft = p.getBoolean("rtl", s.rightToLeft);
        s.maxPages = p.getInt("max", s.maxPages);
        s.pdf = p.getBoolean("pdf", s.pdf);
        return s;
    }

    void save(Context c) {
        prefs(c).edit().putBoolean("rtl", rightToLeft).putInt("max", maxPages)
                .putBoolean("pdf", pdf).apply();
    }

    private static SharedPreferences prefs(Context c) {
        return c.getSharedPreferences("settings", Context.MODE_PRIVATE);
    }
}
