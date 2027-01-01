package jp.kindlecapture;

import android.app.Activity;
import android.content.Intent;
import android.os.Bundle;
import android.text.InputType;
import android.view.View;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.RadioButton;
import android.widget.RadioGroup;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

/** 設定と、操作パネルの呼び出しを行う画面。 */
public class MainActivity extends Activity {
    private LinearLayout box;
    private TextView status;
    private RadioButton vertical;
    private EditText max;
    private CheckBox pdf;

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        Settings s = Settings.load(this);
        int pad = Math.round(20 * getResources().getDisplayMetrics().density);
        box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(pad, pad, pad, pad);

        status = text("", 16);
        button("ユーザー補助の設定を開く", v -> startActivity(
                new Intent(android.provider.Settings.ACTION_ACCESSIBILITY_SETTINGS)));

        text("本の種類", 16);
        RadioGroup group = new RadioGroup(this);
        vertical = new RadioButton(this);
        vertical.setId(View.generateViewId());
        vertical.setText("縦書き・マンガ(左へ進む)");
        RadioButton horizontal = new RadioButton(this);
        horizontal.setId(View.generateViewId());
        horizontal.setText("横書き(右へ進む)");
        group.addView(vertical);
        group.addView(horizontal);
        group.check(s.rightToLeft ? vertical.getId() : horizontal.getId());
        box.addView(group);

        text("最大ページ数", 16);
        max = new EditText(this);
        max.setInputType(InputType.TYPE_CLASS_NUMBER);
        max.setText(String.valueOf(s.maxPages));
        box.addView(max);

        pdf = new CheckBox(this);
        pdf.setText("撮影後に PDF にまとめる");
        pdf.setChecked(s.pdf);
        box.addView(pdf);

        button("Kindle を開いて撮影の準備をする", v -> openKindle());
        text("1. Kindle で撮影を始めるページを開き、メニューを消して本文だけにします。\n"
                + "2. 画面下のパネルで「開始」を押します。\n"
                + "3. 途中で止めるときは音量ボタンを押します。", 14);

        ScrollView scroll = new ScrollView(this);
        scroll.addView(box);
        setContentView(scroll);
    }

    @Override
    protected void onResume() {
        super.onResume();
        status.setText(CaptureService.instance != null
                ? "ユーザー補助: オン"
                : "ユーザー補助: オフ\n下のボタンから「Kindle 自動撮影」をオンにしてください。");
    }

    private void openKindle() {
        CaptureService service = CaptureService.instance;
        if (service == null) {
            toast("先にユーザー補助をオンにしてください");
            return;
        }
        Settings s = new Settings();
        try {
            s.maxPages = Integer.parseInt(max.getText().toString());
        } catch (NumberFormatException e) {
            s.maxPages = 0;
        }
        if (s.maxPages < 1) {
            toast("最大ページ数は 1 以上にしてください");
            return;
        }
        s.rightToLeft = vertical.isChecked();
        s.pdf = pdf.isChecked();
        s.save(this);
        Intent kindle = getPackageManager().getLaunchIntentForPackage(CaptureService.KINDLE);
        if (kindle == null) {
            toast("Kindle アプリが見つかりません");
            return;
        }
        startActivity(kindle);
        service.showPanel("最初のページを開いて「開始」を押してください\n停止は音量ボタンです");
    }

    private TextView text(String value, int sp) {
        TextView t = new TextView(this);
        t.setText(value);
        t.setTextSize(sp);
        t.setPadding(0, 24, 0, 8);
        box.addView(t);
        return t;
    }

    private void button(String label, View.OnClickListener action) {
        Button b = new Button(this);
        b.setText(label);
        b.setOnClickListener(action);
        box.addView(b);
    }

    private void toast(String message) {
        Toast.makeText(this, message, Toast.LENGTH_LONG).show();
    }
}
