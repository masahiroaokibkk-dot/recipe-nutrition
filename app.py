import streamlit as st
import json
import os
from google import genai
from google.genai import types

# 1. 画面基本設定
st.set_page_config(page_title="レシピPDF 栄養自動計算アプリ", page_icon="🥗", layout="wide")

st.title("🥗 レシピPDF 栄養自動計算アプリ")
st.caption("レシピPDFをアップロードし、食べた重量（g）を指定するだけで、マヒドン大学（Thai FCD）等の標準栄養データに基づき栄養素を自動試算します。")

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

# 3. メイン入力エリア
col1, col2 = st.columns([2, 1])

with col1:
    uploaded_file = st.file_uploader("📄 レシピPDFファイルをアップロード", type=["pdf"])

with col2:
    meal_weight_g = st.number_input(
        "⚖️ 実際に食べた食事量 (g)", 
        min_value=1, 
        value=200, 
        step=10, 
        help="実際に摂取した総重量（グラム）を入力してください。"
    )

# 4. 計算実行ボタン処理
if st.button("🚀 栄養計算を実行する", type="primary", use_container_width=True):
    if not uploaded_file:
        st.error("レシピPDFファイルをアップロードしてください。")
    elif not api_key:
        st.error("サイドバー（左上の ＞ ）でAPIキーまたはパスワードを入力してください。")
    else:
        try:
            with st.spinner("PDFを解析し、マヒドン大学データベースと照合して栄養計算中..."):
                client = genai.Client(api_key=api_key)
                pdf_bytes = uploaded_file.read()
                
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
                    model='gemini-3.5-flash-lite',
                    contents=[pdf_part, prompt],
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json"
                    )
                )

                result_json = json.loads(response.text)

                # 結果表示画面の構築
                st.success("✨ 計算が完了しました！")
                st.subheader(f"📊 【{result_json.get('dish_name', '料理')}】 栄養計算結果 ({result_json.get('calculated_weight_g')}g あたり)")

                tot = result_json.get("total_nutrition", {})
                
                # サマリーメトリクス（主要数値カード）
                m1, m2, m3, m4, m5, m6 = st.columns(6)
                m1.metric("カロリー", f"{tot.get('energy_kcal', 0)} kcal")
                m2.metric("タンパク質", f"{tot.get('protein_g', 0)} g")
                m3.metric("脂質", f"{tot.get('fat_g', 0)} g")
                m4.metric("炭水化物", f"{tot.get('carbohydrate_g', 0)} g")
                m5.metric("塩分相当量", f"{tot.get('salt_equivalent_g', 0)} g")
                m6.metric("ナトリウム", f"{tot.get('sodium_mg', 0)} mg")

                # 材料ごとの詳細テーブル
                st.write("---")
                st.markdown("### 🥗 材料・調味料ごとの計算内訳")
                if "ingredient_breakdown" in result_json:
                    st.dataframe(result_json["ingredient_breakdown"], use_container_width=True)

                st.caption(result_json.get("disclaimer", ""))

        except Exception as e:
            st.error(f"解析エラーが発生しました: {str(e)}")
