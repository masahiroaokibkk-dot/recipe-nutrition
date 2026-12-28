import streamlit as st
import json
import os
from google import genai
from google.genai import types

# 1. 画面基本設定
st.set_page_config(page_title="栄養自動計算アプリ（レシピPDF・料理写真）", page_icon="🥗", layout="wide")

st.title("🥗 栄養自動計算アプリ")
st.caption("レシピPDFまたは料理の写真から、マヒドン大学（Thai FCD）等の標準栄養データに基づき配合・重量・栄養素を自動試算します。")

# 2. APIキー設定
# クラウド公開時は Streamlit の Secrets に GEMINI_API_KEY と APP_PASSWORD を登録すると、
# パスワードを知っている人だけがオーナーのAPIキーで利用できます。
def _get_secret(name):
    try:
        return st.secrets.get(name, "")
    except Exception:
        return ""

secret_api_key = _get_secret("GEMINI_API_KEY")
app_password = _get_secret("APP_PASSWORD")

with st.sidebar:
    st.header("⚙️ 設定")
    if secret_api_key and app_password:
        entered = st.text_input("🔒 アプリのパスワード", type="password")
        api_key = secret_api_key if entered == app_password else ""
        if entered and entered != app_password:
            st.error("パスワードが違います。")
    else:
        # 他の利用者とキーが混ざらないよう、os.environ には書き込まない
        api_key = st.text_input("Gemini API Key", type="password", value=os.environ.get("GEMINI_API_KEY", ""))


def render_nutrition_result(result_json, is_photo=False):
    st.success("✨ 計算が完了しました！")
    weight_label = f"推定 {result_json.get('calculated_weight_g')}g あたり" if is_photo else f"{result_json.get('calculated_weight_g')}g あたり"
    st.subheader(f"📊 【{result_json.get('dish_name', '料理')}】 栄養計算結果 ({weight_label})")

    if is_photo and result_json.get("estimation_basis"):
        st.info(f"🔍 **重量・配合の推定根拠:** {result_json['estimation_basis']}")

    tot = result_json.get("total_nutrition", {})

    # サマリーメトリクス（主要数値カード）
    m1, m2, m3, m4, m5, m6 = st.columns(6)
    m1.metric("カロリー", f"{tot.get('energy_kcal', 0)} kcal")
    m2.metric("タンパク質", f"{tot.get('protein_g', 0)} g")
    m3.metric("脂質", f"{tot.get('fat_g', 0)} g")
    m4.metric("炭水化物", f"{tot.get('carbohydrate_g', 0)} g")
    m5.metric("塩分相当量", f"{tot.get('salt_equivalent_g', 0)} g")
    m6.metric("ナトリウム", f"{tot.get('sodium_mg', 0)} mg")

    if tot.get("potassium_mg") is not None:
        st.caption(f"カリウム: {tot.get('potassium_mg', 0)} mg")

    # 材料ごとの詳細テーブル
    st.write("---")
    st.markdown("### 🥗 材料・調味料ごとの計算内訳")
    if "ingredient_breakdown" in result_json:
        st.dataframe(result_json["ingredient_breakdown"], use_container_width=True)

    st.caption(result_json.get("disclaimer", ""))


# 3. モード切り替えタブ
tab_photo, tab_pdf = st.tabs(["📸 料理の写真から推定", "📄 レシピPDFから計算"])

# --- タブ1: 料理の写真から推定 ---
with tab_photo:
    st.markdown("料理の写真を撮るかアップロードすると、**料理名・総重量・材料と調味料の配合・栄養素**を自動推定します。")
    st.caption("💡 スプーンや箸など大きさの目安になるものを一緒に写すと、重量の推定精度が上がります。")

    photo_source = st.radio(
        "画像の入力方法",
        ["📁 写真を選ぶ（スマホならカメラ起動も可）", "📷 アプリ内カメラで撮影する"],
        horizontal=True,
    )

    if photo_source == "📷 アプリ内カメラで撮影する":
        photo_file = st.camera_input("📷 料理を撮影してください")
    else:
        photo_file = st.file_uploader(
            "🖼️ 料理の写真をアップロード",
            type=["jpg", "jpeg", "png", "webp"],
            key="photo_uploader",
        )

    if photo_file:
        st.image(photo_file, caption="選択された料理の写真", width=360)

    col_p1, col_p2 = st.columns([1, 1])
    with col_p1:
        use_manual_weight = st.checkbox("総重量 (g) を自分で指定する（未チェックなら自動推定）", value=False)
        photo_weight_g = None
        if use_manual_weight:
            photo_weight_g = st.number_input(
                "⚖️ 実際に食べた食事量 (g)",
                min_value=1,
                value=250,
                step=10,
                key="photo_weight_input",
            )
    with col_p2:
        photo_memo = st.text_input(
            "📝 補足メモ（任意）",
            placeholder="例：ご飯は半分、スープは残した、油多め、料理名など",
            key="photo_memo_input",
        )

    if st.button("🚀 写真から配合・栄養を推定する", type="primary", use_container_width=True, key="btn_photo"):
        if not photo_file:
            st.error("料理の写真を撮影またはアップロードしてください。")
        elif not api_key:
            st.error("サイドバー（左上の ＞ ）でAPIキーまたはパスワードを入力してください。")
        else:
            try:
                with st.spinner("料理の写真を解析し、配合・重量・栄養素を推定中..."):
                    client = genai.Client(api_key=api_key)
                    img_bytes = photo_file.getvalue()
                    mime_type = photo_file.type or "image/jpeg"

                    img_part = types.Part.from_bytes(
                        data=img_bytes,
                        mime_type=mime_type,
                    )

                    weight_instruction = (
                        f"ユーザー指定の総重量は {photo_weight_g}g です。この総重量に合わせて各材料の分量(g)を配分してください。"
                        if photo_weight_g is not None
                        else "写真に写っている器のサイズ、盛り付けの厚み、周囲の食器などから、料理全体の総重量(g)と各材料の重量(g)を現実的に推定してください。"
                    )
                    memo_instruction = f"\n【ユーザーからの補足メモ】\n{photo_memo}" if photo_memo else ""

                    photo_prompt = f"""
あなたはタイ料理および臨床栄養学の専門AIアナリストです。
添付された料理の写真を解析し、料理名・推定総重量・材料と調味料の配合（重量gと構成比%）・栄養成分を算定してください。

【手順】
1. 写真から料理名を特定してください（複数品ある場合はまとめて記載）。
2. {weight_instruction}
3. 写真で見える具材だけでなく、調理に使われる代表的な見えない調味料・油脂（炒め油、ナンプラー、醤油、砂糖、塩、ココナッツミルク、ペースト類など）もタイ料理や一般料理の標準配合から推定して内訳に含めてください。
4. マヒドン大学の「Thai Food Composition Database (Thai FCD)」などのタイ公式栄養データベース（非該当の場合は標準食品成分表）を参照し、各材料の栄養素を計算・合算してください。{memo_instruction}

【出力条件】:
必ず以下の構造を持つ有効なJSONフォーマットのみで回答してください。説明文やマークダウンの補足は含めないでください。

{{
  "dish_name": "推定した料理名",
  "calculated_weight_g": 0,
  "estimation_basis": "器の大きさや具材の見え方からどのように総重量と配合を推定したかの簡潔な説明",
  "total_nutrition": {{
    "energy_kcal": 0,
    "protein_g": 0.0,
    "fat_g": 0.0,
    "carbohydrate_g": 0.0,
    "sodium_mg": 0,
    "potassium_mg": 0,
    "salt_equivalent_g": 0.0
  }},
  "ingredient_breakdown": [
    {{
      "ingredient": "材料・調味料名",
      "amount_g": 0.0,
      "ratio_pct": 0.0,
      "energy_kcal": 0,
      "sodium_mg": 0,
      "note": "推定根拠・標準データ補足"
    }}
  ],
  "disclaimer": "本計算結果は写真からのAI推定およびマヒドン大学Thai FCD等の標準データベースに基づく目安値です。見えない油・調味料や器の深さにより誤差が生じます。"
}}
"""

                    response = client.models.generate_content(
                        model="gemini-3.5-flash-lite",
                        contents=[img_part, photo_prompt],
                        config=types.GenerateContentConfig(
                            response_mime_type="application/json"
                        ),
                    )

                    result_json = json.loads(response.text)
                    render_nutrition_result(result_json, is_photo=True)

            except Exception as e:
                st.error(f"解析エラーが発生しました: {str(e)}")

# --- タブ2: レシピPDFから計算 ---
with tab_pdf:
    col1, col2 = st.columns([2, 1])

    with col1:
        uploaded_file = st.file_uploader("📄 レシピPDFファイルをアップロード", type=["pdf"], key="pdf_uploader")

    with col2:
        meal_weight_g = st.number_input(
            "⚖️ 実際に食べた食事量 (g)",
            min_value=1,
            value=200,
            step=10,
            help="実際に摂取した総重量（グラム）を入力してください。",
            key="pdf_weight_input",
        )

    if st.button("🚀 栄養計算を実行する", type="primary", use_container_width=True, key="btn_pdf"):
        if not uploaded_file:
            st.error("レシピPDFファイルをアップロードしてください。")
        elif not api_key:
            st.error("サイドバー（左上の ＞ ）でAPIキーまたはパスワードを入力してください。")
        else:
            try:
                with st.spinner("PDFを解析し、マヒドン大学データベースと照合して栄養計算中..."):
                    client = genai.Client(api_key=api_key)
                    pdf_bytes = uploaded_file.getvalue()

                    # PDFをGemini API用のPartオブジェクトに変換
                    pdf_part = types.Part.from_bytes(
                        data=pdf_bytes,
                        mime_type="application/pdf"
                    )

                    prompt = f"""
あなたはタイ料理および臨床栄養学の専門AIアナリストです。
添付されたレシピPDF資料を解析し、指定された食事量（{meal_weight_g}g）に対する栄養成分の算定を行ってください。

【手順】
1. PDF内の料理名、原材料・調味料一覧、および元の総出来上がり重量（g）を読み取ってください。
2. 今回実際に食べた重量（{meal_weight_g}g）に合わせて、各材料の分量を比例計算してください。
3. マヒドン大学の「Thai Food Composition Database (Thai FCD)」などのタイ公式栄養データベース（非該当の場合は標準食品成分表）を参照し、各材料の栄養素を計算・合算してください。

【出力条件】:
必ず以下の構造を持つ有効なJSONフォーマットのみで回答してください。説明文やマークダウンの補足は含めないでください。

{{
  "dish_name": "抽出した料理名",
  "calculated_weight_g": {meal_weight_g},
  "total_nutrition": {{
    "energy_kcal": 0,
    "protein_g": 0.0,
    "fat_g": 0.0,
    "carbohydrate_g": 0.0,
    "sodium_mg": 0,
    "potassium_mg": 0,
    "salt_equivalent_g": 0.0
  }},
  "ingredient_breakdown": [
    {{
      "ingredient": "材料名",
      "amount_g": 0.0,
      "energy_kcal": 0,
      "sodium_mg": 0,
      "note": "計算根拠・標準データ補足"
    }}
  ],
  "disclaimer": "本計算結果はマヒドン大学Thai FCD等の標準データベースに基づく推計値です。"
}}
"""

                    # Gemini 3.5 Flash-LiteでPDFとプロンプトを同時解析
                    # ※Gemini 3系はtemperatureを既定値のまま使うことが推奨されています
                    response = client.models.generate_content(
                        model="gemini-3.5-flash-lite",
                        contents=[pdf_part, prompt],
                        config=types.GenerateContentConfig(
                            response_mime_type="application/json"
                        ),
                    )

                    result_json = json.loads(response.text)
                    render_nutrition_result(result_json, is_photo=False)

            except Exception as e:
                st.error(f"解析エラーが発生しました: {str(e)}")
