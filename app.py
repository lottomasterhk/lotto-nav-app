import streamlit as st
import streamlit.components.v1 as components
import random
import pandas as pd
import os
import json
from datetime import date, timedelta
import requests
import base64
import urllib.parse

# ===== 設定常數（Terry 之後填）=====
GA4_MEASUREMENT_ID = "G-JE3VLZDS0B"  # TODO: Terry 開 GA4 後填 G-XXXXXXXXXX
STRIPE_PAYMENT_LINK = "https://buy.stripe.com/00w6oG4ILdO87mlgA65Vu02"
STRIPE_CUSTOMER_PORTAL_URL = "https://billing.stripe.com/p/login/5kQfZga357pKbCBdnU5Vu00"
CONTACT_EMAIL = "lotto.admin.hk@gmail.com"  # 待 Terry 確認
BRAND_NAME = "MASTER LOTTO AI"
FREE_BET_COUNT = 5  # 免費版顯示頭 5 注，其餘 12 注 VIP 解鎖
TELEGRAM_CHANNEL_URL = "https://t.me/masterlottoai"
VIP_MONTHLY_PRICE = 48
TOTAL_BET_COST = 170  # 17 注 x $10

def ga4_event(event_name):
    """注入 GA4 事件；未填 ID 時唔做任何事。"""
    if not GA4_MEASUREMENT_ID:
        return
    components.html(f"""
    <script async src="https://www.googletagmanager.com/gtag/js?id={GA4_MEASUREMENT_ID}"></script>
    <script>
      window.dataLayer = window.dataLayer || [];
      function gtag(){{dataLayer.push(arguments);}}
      gtag('js', new Date());
      gtag('config', '{GA4_MEASUREMENT_ID}');
      gtag('event', '{event_name}');
    </script>""", height=0)

def _stripe_error_label(resp):
    """由 Stripe 錯誤回應抽錯誤類別（唔含 key 或內部細節），方便 debug。"""
    try:
        err = resp.json().get("error", {})
        label = err.get("code") or err.get("type") or "unknown_error"
    except Exception:
        label = "unknown_error"
    return f"{label} (HTTP {resp.status_code})"

def check_stripe_subscription(email):
    """查 Stripe 該電郵有冇 active/trialing 訂閱。回傳 (狀態, 訊息)。
    狀態：active / not_found / not_configured / error。
    唔用 cache，避免錯誤結果被 cache 住 10 分鐘。"""
    try:
        secret = str(st.secrets["STRIPE_SECRET_KEY"]).strip().strip('"').strip("'").strip()
    except Exception:
        return ("not_configured", "VIP 驗證系統設定中，請聯絡管理員：" + CONTACT_EMAIL)
    if not secret:
        return ("not_configured", "VIP 驗證系統設定中，請聯絡管理員：" + CONTACT_EMAIL)
    if secret.startswith("pk_"):
        return ("error", "驗證設定錯誤（publishable_key）：管理員誤用咗公開金鑰，請聯絡：" + CONTACT_EMAIL)
    if not (secret.startswith("sk_") or secret.startswith("rk_")):
        return ("error", "驗證設定錯誤（invalid_key_format）：金鑰格式唔正確，請聯絡：" + CONTACT_EMAIL)
    headers = {"Authorization": f"Bearer {secret}"}
    try:
        r = requests.get("https://api.stripe.com/v1/customers",
                         params={"email": email, "limit": 5},
                         headers=headers, timeout=15)
        if r.status_code != 200:
            return ("error", f"驗證暫時未能完成（{_stripe_error_label(r)}），請稍後再試或聯絡：" + CONTACT_EMAIL)
        customers = r.json().get("data", [])
        if not customers:
            return ("not_found", "搵唔到呢個電郵嘅有效 VIP 訂閱。請確認係付款時用嘅電郵，或先升級 VIP。")
        for cust in customers:
            r2 = requests.get("https://api.stripe.com/v1/subscriptions",
                              params={"customer": cust["id"], "status": "all", "limit": 10},
                              headers=headers, timeout=15)
            if r2.status_code != 200:
                return ("error", f"驗證暫時未能完成（{_stripe_error_label(r2)}），請稍後再試或聯絡：" + CONTACT_EMAIL)
            for sub in r2.json().get("data", []):
                if sub.get("status") in ("active", "trialing"):
                    return ("active", "驗證成功")
        return ("not_found", "搵唔到呢個電郵嘅有效 VIP 訂閱。請確認係付款時用嘅電郵，或先升級 VIP。")
    except requests.exceptions.Timeout:
        return ("error", "驗證暫時未能完成（timeout），請稍後再試或聯絡：" + CONTACT_EMAIL)
    except requests.exceptions.RequestException:
        return ("error", "驗證暫時未能完成（network_error），請稍後再試或聯絡：" + CONTACT_EMAIL)
    except Exception:
        return ("error", "驗證暫時未能完成（unexpected_error），請稍後再試或聯絡：" + CONTACT_EMAIL)

# ==========================================
# 1. 頁面基本設定與 SEO / Favicon / Google Tag 注入
# ==========================================
st.set_page_config(
    page_title="MASTER LOTTO AI | 六合彩 17 注全號覆蓋排陣・生命密碼・歷史回測",
    page_icon="logo.png",
    layout="centered",
    initial_sidebar_state="collapsed"
)

# 🌟 全面強化 SEO Meta 標籤、Google Search Console 驗證、Google Ads 追蹤代碼及 Open Graph 社交分享預覽
st.markdown("""
<meta name="google-site-verification" content="nbbI0OAcsp83w065H9PjLBf959kRLFx4kK16f1KJhfI" />
<meta name="description" content="迎接六合彩金多寶！17 注全號覆蓋排陣（17注買齊所有號碼分佈）結合個人生命密碼、剔除過往相同組合及歷史回測，幫你排好 17 注唔使再頭痛。">
<meta name="keywords" content="六合彩金多寶, 17 注全號覆蓋排陣, 17注買齊所有號碼, MASTER LOTTO AI, 六合彩生命密碼, 六合彩歷史回測, 剔除過往號碼, HK$48 VIP">
<meta name="author" content="MASTER LOTTO AI">

<!-- Open Graph / Social Media Sharing Tags (Facebook, WhatsApp 預覽優化) -->
<meta property="og:title" content="六合彩金多寶 17 注全號覆蓋排陣 | AI 生命密碼與歷史回測">
<meta property="og:description" content="17 注全號覆蓋排陣 ＋ 個人生命密碼 ＋ 剔除過往相同組合！自動幫你分佈計數，免費先睇 5 注，VIP 解鎖其餘 12 注。">
<meta property="og:type" content="website">

<!-- Structured Data (JSON-LD) 幫助 Google 蜘蛛更易理解網站結構 -->
<script type="application/ld+json">
{
  "@context": "https://schema.org",
  "@type": "WebSite",
  "name": "MASTER LOTTO AI",
  "url": "https://ai-masterlotto.streamlit.app",
  "description": "結合 17 注全號覆蓋排陣、六合彩金多寶策略、個人生命密碼與歷史回測的號碼導航系統。"
}
</script>

<!-- Google tag (gtag.js) -->
<script async src="https://www.googletagmanager.com/gtag/js?id=AW-18553406259"></script>
<script>
  window.dataLayer = window.dataLayer || [];
  function gtag(){dataLayer.push(arguments);}
  gtag('js', new Date());
  gtag('config', 'AW-18553406259');
</script>
""", unsafe_allow_html=True)

# 徹底隱藏 Streamlit 右下角所有官方選單、工具列及個人檔案跳轉連結
st.markdown("""
<style>
#MainMenu {visibility: hidden !important; display: none !important;}
footer {visibility: hidden !important; display: none !important;}
header {visibility: hidden !important; display: none !important;}
.stAppDeployButton {display: none !important; visibility: hidden !important;}
div[data-testid="stToolbar"] {visibility: hidden !important; display: none !important;}
div[class*="viewerBadge"] {display: none !important; visibility: hidden !important; pointer-events: none !important;}
div[class*="styles_viewerBadge"] {display: none !important; visibility: hidden !important;}
#GithubIcon {visibility: hidden !important; display: none !important;}
.viewerBadge_container__1QSob {display: hidden !important; visibility: hidden !important;}
.reportview-container .main footer {visibility: hidden !important;}

.stApp {
    color: #222222;
}

.main-title {
    text-align: center;
    color: #FF4B4B;
    font-size: 34px;
    font-weight: bold;
    margin-bottom: 5px;
}

.sub-title {
    text-align: center;
    color: #555555;
    font-size: 16px;
    margin-bottom: 14px;
}

.hero-badge-box {
    background: #fffaf0 !important;
    border: 2px solid #dd6b20;
    border-radius: 10px;
    padding: 12px 16px;
    text-align: center;
    color: #7b341e !important;
    font-size: 15px;
    line-height: 1.6;
    margin-bottom: 22px;
}

.section-card {
    background-color: #ffffff !important;
    color: #222222 !important;
    padding: 22px;
    border-radius: 12px;
    border: 1px solid #e0e0e0;
    box-shadow: 0 4px 12px rgba(0,0,0,0.05);
    margin-bottom: 20px;
}

.section-card h3, .section-card p, .section-card strong, .section-card li {
    color: #222222 !important;
}

.vip-card {
    background: linear-gradient(135deg, #f6d365 0%, #fda085 100%);
    padding: 30px;
    border-radius: 12px;
    text-align: center;
    color: #222222 !important;
    box-shadow: 0 6px 20px rgba(0,0,0,0.1);
    margin-bottom: 25px;
}

.pay-btn {
    background-color: #635bff;
    color: white !important;
    padding: 14px 32px;
    text-decoration: none;
    border-radius: 8px;
    font-weight: bold;
    font-size: 18px;
    display: inline-block;
    margin-top: 15px;
    box-shadow: 0 4px 10px rgba(99,91,255,0.3);
    transition: all 0.3s ease;
}

.pay-btn:hover {
    background-color: #5147df;
    transform: translateY(-2px);
}

.lucky-box {
    background: #f8f9fa !important;
    color: #222222 !important;
    border-left: 5px solid #38a169;
    padding: 15px;
    margin: 10px 0;
    border-radius: 4px;
}

.warning-box {
    background: #fff5f5 !important;
    color: #c53030 !important;
    border-left: 5px solid #e53e3e;
    padding: 15px;
    margin: 15px 0;
    border-radius: 4px;
}

.warning-box h4, .warning-box p, .warning-box li {
    color: #c53030 !important;
}

div.stSuccess {
    background-color: #d4edda !important;
    color: #155724 !important;
}
div.stSuccess p, div.stSuccess span {
    color: #155724 !important;
}

div.stInfo {
    background-color: #d1ecf1 !important;
    color: #0c5460 !important;
}
div.stInfo p, div.stInfo span {
    color: #0c5460 !important;
}

.stButton button {
    background-color: #ff4b4b !important;
    color: #ffffff !important;
    font-weight: bold !important;
    border: none !important;
}
.stButton button:hover {
    background-color: #e03e3e !important;
    color: #ffffff !important;
}

@keyframes glow-pulse {
    0% { box-shadow: 0 0 5px rgba(49,151,149, 0.4), 0 0 10px rgba(49,151,149, 0.2); border-color: #319795; }
    50% { box-shadow: 0 0 20px rgba(49,151,149, 0.8), 0 0 30px rgba(49,151,149, 0.4); border-color: #2b6cb0; }
    100% { box-shadow: 0 0 5px rgba(49,151,149, 0.4), 0 0 10px rgba(49,151,149, 0.2); border-color: #319795; }
}

.bonus-glow-card {
    background: #e6fffa !important;
    border: 3px solid #319795;
    padding: 24px;
    border-radius: 14px;
    margin-bottom: 20px;
    animation: glow-pulse 2.5s infinite;
}

.bonus-glow-card h3, .bonus-glow-card p {
    color: #2c7a7b !important;
}

.bet-row-card {
    background: #f8fafc !important;
    border: 1px solid #cbd5e0;
    border-radius: 8px;
    padding: 10px 14px;
    margin-bottom: 8px;
    color: #1a202c !important;
    font-weight: 600;
}

.locked-bet-card {
    background: #fffaf0 !important;
    border: 2px dashed #dd6b20;
    border-radius: 10px;
    padding: 16px;
    margin-top: 12px;
    margin-bottom: 14px;
    color: #7b341e !important;
}
</style>
""", unsafe_allow_html=True)

# 🔒 VIP 解鎖：只經電郵驗證（查 Stripe 訂閱狀態），URL 參數唔再解鎖
if "is_vip" not in st.session_state:
    st.session_state.is_vip = False
if not st.session_state.get("_ga4_app_open_sent"):
    ga4_event("app_open")
    st.session_state._ga4_app_open_sent = True


@st.cache_data(ttl=3600, show_spinner=False)
def load_historical_draws(csv_path="hkjc_marksix_results.csv"):
    """讀取歷史開彩 CSV（cache 1 小時），回傳已開出 6 字組合集合與總期數。
    效能：之前冇 cache，每次 rerun 都重讀 4,416 期兼 iterrows，係互動慢嘅主因。"""
    past_combos = set()
    draw_count = 0
    if os.path.exists(csv_path):
        try:
            df = pd.read_csv(csv_path, usecols=["ball_1", "ball_2", "ball_3", "ball_4", "ball_5", "ball_6"])
            for row in df.to_numpy():
                try:
                    combo = tuple(sorted(int(x) for x in row))
                    if len(combo) == 6:
                        past_combos.add(combo)
                        draw_count += 1
                except Exception:
                    continue
        except Exception:
            pass
    return past_combos, draw_count


def get_zone_label(bet_index):
    """按 17 注分佈安排標示每注重點覆蓋區段，幫客解決分佈頭痛"""
    if bet_index <= 6:
        return "低段字頭分佈區（1–17 號為主）"
    elif bet_index <= 12:
        return "中段字頭分佈區（18–34 號為主）"
    else:
        return "高段字頭＋全盤補位區（35–49 號＋平衡配搭）"


def generate_17_bets_by_bday_and_date(bday_value, target_date, past_combos):
    """
    以「個人生命密碼（出生日期） + 今日日期」鎖定生成 17 注，
    確保今日之內重整或重複點擊結果完全一樣；
    同時每注 6 個號碼唔重複、覆蓋 1-49 全部號碼，並比對過往開彩紀錄剔除已開出相同組合。
    """
    seed_key = f"life17plan|{bday_value}|{target_date}"
    rng = random.Random(seed_key)

    all_49 = list(range(1, 50))
    covered_pool = []
    # 17 注 x 6 = 102 個位置，打亂兩輪令 1-49 全部號碼均有機會納入
    for _ in range(2):
        batch = all_49.copy()
        rng.shuffle(batch)
        covered_pool.extend(batch)

    bets = []
    seen_in_today = set()

    for idx in range(17):
        chunk = covered_pool[idx * 6 : (idx + 1) * 6]
        unique_chunk = list(dict.fromkeys(chunk))
        while len(unique_chunk) < 6:
            candidate = rng.choice(all_49)
            if candidate not in unique_chunk:
                unique_chunk.append(candidate)

        combo = tuple(sorted(unique_chunk[:6]))
        attempts = 0
        while (combo in past_combos or combo in seen_in_today) and attempts < 300:
            combo = tuple(sorted(rng.sample(all_49, 6)))
            attempts += 1

        seen_in_today.add(combo)
        bets.append(list(combo))

    return bets


@st.cache_data(ttl=3600, show_spinner=False)
def generate_17_bets_cached(bday_iso, target_iso):
    """17 注生成 cache：同一生命密碼＋同一日結果固定，唔使每次 rerun 重新生成。
    用日期字串做 key，避免將 4,416 期組合 set 拎去 hash。"""
    past_combos, _ = load_historical_draws("hkjc_marksix_results.csv")
    return generate_17_bets_by_bday_and_date(
        date.fromisoformat(bday_iso), date.fromisoformat(target_iso), past_combos
    )


def build_copy_text(visible_bets, bday_value, target_date, is_vip_user):
    """整理成方便喺手機抄注或貼去群組夾份分帳嘅純文字"""
    header = f"【六合彩金多寶｜{target_date}｜生命密碼 {bday_value}】17 注全號覆蓋排陣整理\n"
    lines = [header]
    for i, nums in enumerate(visible_bets, start=1):
        nums_str = ", ".join(f"{n:02d}" for n in nums)
        lines.append(f"第{i:02d}注（$10）：{nums_str}")
    if not is_vip_user:
        lines.append("（免費版顯示頭 5 注；其餘 12 注升級 VIP 即可解鎖）")
    return "\n".join(lines)


# ===== 對獎 / 合購 / 提醒 / 往績 / 個人紀錄 =====

def prize_label(matched_count, has_special):
    """六合彩獎級（以香港賽馬會規則為準）：頭6、二5+特別、三5、四4+特別、五4、六3+特別、七3。"""
    if matched_count == 6:
        return "頭獎"
    if matched_count == 5 and has_special:
        return "二獎"
    if matched_count == 5:
        return "三獎"
    if matched_count == 4 and has_special:
        return "四獎"
    if matched_count == 4:
        return "五獎"
    if matched_count == 3 and has_special:
        return "六獎"
    if matched_count == 3:
        return "七獎"
    return "未中獎"


@st.cache_data(ttl=3600, show_spinner=False)
def load_draw_rows(csv_path="hkjc_marksix_results.csv"):
    """讀歷史攪珠 CSV，回傳由新至舊排序嘅 list（draw_id / draw_date / balls / extra）。"""
    rows = []
    if not os.path.exists(csv_path):
        return rows
    try:
        df = pd.read_csv(csv_path)
        ball_cols = [df[f"ball_{i}"].tolist() for i in range(1, 7)]
        extras = df["extra_ball"].tolist()
        dates = df["draw_date"].tolist() if "draw_date" in df.columns else [""] * len(df)
        ids = df["draw_id"].tolist() if "draw_id" in df.columns else [""] * len(df)
        for b1, b2, b3, b4, b5, b6, extra, draw_date, draw_id in zip(*ball_cols, extras, dates, ids):
            try:
                rows.append({
                    "draw_id": str(draw_id),
                    "draw_date": str(draw_date)[:10],
                    "balls": sorted((int(b1), int(b2), int(b3), int(b4), int(b5), int(b6))),
                    "extra": int(extra),
                })
            except Exception:
                continue
    except Exception:
        return []
    rows.sort(key=lambda r: r["draw_date"], reverse=True)
    return rows


def check_bets_against_draw(bets, draw_numbers, special_number):
    """逐注對獎，回傳 [(注號, 號碼, 中幾多個, 中特別號碼, 獎級), ...]"""
    draw_set = set(draw_numbers)
    results = []
    for idx, nums in enumerate(bets, start=1):
        matched = len(set(nums) & draw_set)
        has_special = special_number in nums
        results.append((idx, list(nums), matched, has_special, prize_label(matched, has_special)))
    return results


def render_prize_checker(bets, key_prefix, is_vip_user):
    """自動對獎：預填最近一期結果，用戶可改做今期號碼，即時對照已生成注數。"""
    rows = load_draw_rows()
    latest = rows[0] if rows else None
    default_balls = latest["balls"] if latest else [1, 2, 3, 4, 5, 6]
    default_extra = latest["extra"] if latest else 7

    st.markdown("""
    <div class="section-card" style="background: #f0fff4 !important; border: 2px solid #38a169;">
        <h3 style="color: #2f855a !important; margin-top: 0;">✅ 自動對獎（唔使自己逐注對）</h3>
        <p style="line-height: 1.7;">入今期攪珠嘅 <strong>6 個號碼＋特別號碼</strong>，系統即刻對照你上面生成嘅注數，話你知每注中幾多個、對應邊個獎級。獎級按香港賽馬會規則（頭獎中6、二獎中5＋特別、三獎中5、四獎中4＋特別、五獎中4、六獎中3＋特別、七獎中3）；派彩金額以馬會公佈為準。</p>
    </div>
    """, unsafe_allow_html=True)
    if latest:
        st.caption(f"已預填最近一期結果作示範：{latest['draw_date']}（期號 {latest['draw_id']}）號碼 {latest['balls']} ＋ 特別號碼 {latest['extra']}。今期開彩後改返今期號碼再撳對獎。")
    if not is_vip_user:
        st.caption(f"免費版對獎範圍：已解鎖嘅頭 {FREE_BET_COUNT} 注。升級 VIP 可一次過對齊全部 17 注。")

    cols = st.columns(7)
    draw_inputs = []
    for i in range(6):
        with cols[i]:
            draw_inputs.append(st.number_input(f"號碼{i+1}", min_value=1, max_value=49,
                                               value=int(default_balls[i]), key=f"{key_prefix}_draw_{i}"))
    with cols[6]:
        special_input = st.number_input("特別號碼", min_value=1, max_value=49,
                                        value=int(default_extra), key=f"{key_prefix}_draw_extra")

    if st.button("🔍 即刻對獎", use_container_width=True, key=f"{key_prefix}_btn_prize_check"):
        if len(set(draw_inputs)) < 6:
            st.error("⚠️ 6 個攪珠號碼唔可以重覆，請檢查。")
        elif special_input in draw_inputs:
            st.error("⚠️ 特別號碼唔可以同 6 個攪珠號碼重覆，請檢查。")
        else:
            results = check_bets_against_draw(bets, draw_inputs, int(special_input))
            wins = [r for r in results if r[4] != "未中獎"]
            # 存入 session_state，之後撳其他掣觸發 rerun 都保留顯示
            st.session_state[f"{key_prefix}_prize_result"] = {
                "draw": sorted(int(n) for n in draw_inputs),
                "special": int(special_input),
                "results": [(int(i), [int(x) for x in nums], int(m), bool(sp), lb)
                            for i, nums, m, sp, lb in results],
            }
            st.session_state[f"{key_prefix}_last_check_summary"] = (
                f"對獎 {sorted(draw_inputs)}+{int(special_input)}：{len(results)} 注，{len(wins)} 注中獎"
                + (f"（{', '.join('第%02d注%s' % (r[0], r[4]) for r in wins)}）" if wins else "")
            )

    saved_check = st.session_state.get(f"{key_prefix}_prize_result")
    if saved_check:
        results = saved_check["results"]
        wins = [r for r in results if r[4] != "未中獎"]
        st.markdown(f"**攪珠號碼：{saved_check['draw']} ＋ 特別號碼 {saved_check['special']}**")
        if wins:
            st.success(f"🎉 恭喜！{len(results)} 注入面有 {len(wins)} 注中獎（派彩金額以馬會公佈為準）。")
        else:
            st.info(f"今次 {len(results)} 注未有中獎注項。下期再接再厲，請理性投注。")
        for idx, nums, matched, has_special, label in results:
            mark = "🏆" if label != "未中獎" else "・"
            special_txt = "＋特別號碼" if has_special else ""
            st.markdown(f"{mark} 第 {idx:02d} 注 {nums}：中 {matched} 個{special_txt} → **{label}**")


def render_group_buy_calculator(key_prefix):
    """合購計算器：17 注 $170 + VIP $48/月，人數越多每人越平。"""
    st.markdown("""
    <div class="section-card" style="background: #fffaf0 !important; border: 2px solid #dd6b20;">
        <h3 style="color: #c05621 !important; margin-top: 0;">🤝 合購最抵：4 人夾份，每人注數成本約 $42.5</h3>
        <p style="line-height: 1.7;">17 注全號覆蓋每期注數成本 <strong>$170</strong>。一個人買晒貴，夾埋朋友同事就唔同：<strong>4 人合購每人約 $42.5</strong> 就買齊全號覆蓋排陣，連 VIP 月費分攤都係每人 $12。拉動下面人數即刻計俾你睇。</p>
    </div>
    """, unsafe_allow_html=True)
    people = st.slider("合購人數", min_value=1, max_value=10, value=4, key=f"{key_prefix}_group_people")
    bet_per_person = TOTAL_BET_COST / people
    vip_per_person = VIP_MONTHLY_PRICE / people
    c1, c2, c3 = st.columns(3)
    c1.metric("每人注數成本（每期）", f"${bet_per_person:.1f}")
    c2.metric("每人 VIP 分攤（每月）", f"${vip_per_person:.1f}")
    c3.metric("每人合共（首期連 VIP）", f"${bet_per_person + vip_per_person:.1f}")
    st.caption("合購分帳同派彩分配請事前同夾份朋友講清楚；本系統只提供排陣同計算參考，唔保證中獎。")
    invite_text = (
        f"我哋夾份買六合彩 17 注全號覆蓋排陣好唔好？17 注每期 $170，{people} 人夾份每人約 ${bet_per_person:.1f}，"
        f"VIP 月費分攤每人 ${vip_per_person:.1f}（7 日免費試用，隨時取消）。"
        "入嚟睇免費頭 5 注同合購計算：https://aimasterlotto.com （排陣只供參考，唔保證中獎，理性投注）"
    )
    st.markdown("**📣 拉朋友一齊夾：一鍵複製邀請訊息，貼去 WhatsApp 群**")
    render_copy_box(invite_text, "📋 一鍵複製合購邀請訊息")
    wa_url = "https://wa.me/?text=" + urllib.parse.quote(invite_text)
    st.markdown(f"[💬 用 WhatsApp 分享合購邀請]({wa_url})")



def render_free_backtest_once():
    """免費版心水號碼回測：每 session 免費查 1 組，查完提示升級 VIP 無限次。"""
    st.markdown("""
    <div class="section-card" style="background: #fffaf0 !important; border: 2px solid #dd6b20;">
        <h3 style="color: #c05621 !important; margin-top: 0;">🔍 心水號碼歷史回測（免費查 1 組）</h3>
        <p style="line-height: 1.7;">你買開嗰 <strong>6 個心水號碼</strong>，過去喺歷史開彩入面中過幾多次獎？免費版每人可查 <strong>1 組</strong>，即刻對照過往開彩紀錄，逐個獎級話你知。獎級按香港賽馬會規則（四獎中4＋特別、五獎中4、六獎中3＋特別、七獎中3）。回測只係歷史統計，唔代表將來，唔保證中獎。</p>
    </div>
    """, unsafe_allow_html=True)
    saved = st.session_state.get("free_backtest_result")
    if saved:
        st.markdown(saved, unsafe_allow_html=True)
        st.info("免費回測已用完。想再查其他組合、睇齊完整 17 注排陣同 17 注自動對獎，可以升級 VIP（7 日免費試用，隨時取消，試用期內唔收費）。")
        st.markdown(
            f'<div style="text-align: center; margin: 12px 0 20px 0;"><a href="{STRIPE_PAYMENT_LINK}" target="_blank" class="pay-btn">💎 升級 VIP 無限次回測（HK$48/月・7 日免費試用）</a></div>',
            unsafe_allow_html=True,
        )
        return
    cols = st.columns(3)
    picks = []
    defaults = [9, 25, 26, 28, 44, 45]
    for i in range(6):
        with cols[i % 3]:
            picks.append(st.number_input(f"心水號碼 {i+1}", min_value=1, max_value=49,
                                         value=defaults[i], key=f"free_pick_{i+1}"))
    if st.button("🔍 免費查一次（限 1 組）", use_container_width=True, key="btn_free_backtest"):
        if len(set(picks)) < 6:
            st.error("⚠️ 請確保 6 個心水號碼完全不重複！")
            return
        rows = load_draw_rows()
        if not rows:
            st.warning("⚠️ 歷史開彩數據暫時未能讀取，請稍後再試（今次唔計免費次數）。")
            return
        counts = {}
        pick_set = set(int(n) for n in picks)
        for row in rows:
            matched = len(pick_set & set(row["balls"]))
            label = prize_label(matched, row["extra"] in pick_set)
            if label != "未中獎":
                counts[label] = counts.get(label, 0) + 1
        order = ["頭獎", "二獎", "三獎", "四獎", "五獎", "六獎", "七獎"]
        desc = {"頭獎": "中6", "二獎": "中5＋特別", "三獎": "中5", "四獎": "中4＋特別",
                "五獎": "中4", "六獎": "中3＋特別", "七獎": "中3"}
        lines = "<br>".join(
            f"• <strong>{k}（{desc[k]}）</strong>：<strong>{counts.get(k, 0)}</strong> 次" for k in order
        )
        result_html = f"""
        <div class="lucky-box" style="border-left-color: #dd6b20;">
            <h4>📊 心水號碼 {sorted(pick_set)} 歷史回測結果（共對照 {len(rows)} 期）：</h4>
            <p style="font-size: 16px; line-height: 1.8;">{lines}</p>
            <p style="font-size: 14px;">歷史統計只供參考，唔代表將來表現，唔保證中獎，請理性投注。</p>
        </div>
        """
        st.session_state["free_backtest_result"] = result_html
        st.session_state["free_backtest_used"] = True
        st.rerun()


def render_reminder_signup(key_prefix):
    """每期提醒訂閱：mailto 最簡版（唔假裝入資料庫）＋ Telegram 頻道預留。"""
    st.markdown("""
    <div class="section-card" style="background: #ebf8ff !important; border: 2px solid #2b6cb0;">
        <h3 style="color: #2b6cb0 !important; margin-top: 0;">🔔 每期攪珠提醒（唔好錯過金多寶）</h3>
        <p style="line-height: 1.7;">訂閱後，每期攪珠前提醒你生成今期排陣、開彩後提醒你入嚟自動對獎。填電郵再撳下面按鈕，會開啟你嘅郵件 app 寄一封訂閱電郵俾我哋（本頁唔會將你電郵存入資料庫）。</p>
    </div>
    """, unsafe_allow_html=True)
    reminder_email = st.text_input("你的電郵", key=f"{key_prefix}_reminder_email", placeholder="you@example.com")
    subject = urllib.parse.quote("訂閱攪珠提醒")
    body = urllib.parse.quote(f"你好，我想訂閱 MASTER LOTTO AI 每期攪珠提醒。我的電郵：{reminder_email or '（請填寫）'}")
    st.markdown(
        f'<div style="text-align: center; margin: 10px 0 16px 0;">'
        f'<a href="mailto:{CONTACT_EMAIL}?subject={subject}&body={body}" class="pay-btn" style="background-color: #2b6cb0;">'
        f'📧 用電郵訂閱攪珠提醒</a></div>',
        unsafe_allow_html=True,
    )
    if TELEGRAM_CHANNEL_URL:
        st.markdown(
            f'<div style="text-align: center; margin: 10px 0 16px 0;">'
            f'<a href="{TELEGRAM_CHANNEL_URL}" target="_blank" rel="noopener" class="pay-btn" '
            f'style="background-color: #229ed9;">📣 加入 Telegram 頻道收每期提醒</a></div>',
            unsafe_allow_html=True,
        )
    else:
        st.caption("📣 Telegram 提醒頻道即將推出，敬請留意。")


@st.cache_data(ttl=3600, show_spinner=False)
def compute_track_record_stats():
    """往績 30 期回測 cache：之前每次 rerun 都重新生成 30 期 x 17 注再對獎。"""
    rows = load_draw_rows()[:30]
    prize_counts = {}
    winning_bets = 0
    total_bets = 0
    for row in rows:
        try:
            draw_day = date.fromisoformat(row["draw_date"])
        except Exception:
            continue
        bets = generate_17_bets_cached("1985-06-15", str(draw_day))
        for _idx, _nums, _matched, _special, label in check_bets_against_draw(bets, row["balls"], row["extra"]):
            total_bets += 1
            if label != "未中獎":
                winning_bets += 1
                prize_counts[label] = prize_counts.get(label, 0) + 1
    return {"prize_counts": prize_counts, "winning_bets": winning_bets, "total_bets": total_bets}


def render_track_record():
    """往績透明：最近 30 期，以固定示範生命密碼＋每期日期生成 17 注做回測統計。"""
    rows = load_draw_rows()[:30]
    st.markdown("""
    <div class="section-card">
        <h3 style="margin-top: 0;">📊 往績透明：最近 30 期排陣回測</h3>
        <p style="line-height: 1.7;">統計方法講清楚：用<strong>固定示範生命密碼（1985-06-15，即免費版預設）＋每期攪珠日期</strong>，按同一套 17 注排陣邏輯生成注數，再對照該期真實攪珠結果。呢個係回測模擬，唔係過去真實推介紀錄；過去表現唔代表將來，唔保證中獎。</p>
    </div>
    """, unsafe_allow_html=True)
    if len(rows) < 30:
        st.info("數據更新中：歷史攪珠數據未齊 30 期，齊備後會顯示回測統計。")
        return
    _stats = compute_track_record_stats()
    prize_counts = _stats["prize_counts"]
    winning_bets = _stats["winning_bets"]
    total_bets = _stats["total_bets"]
    c1, c2, c3 = st.columns(3)
    c1.metric("回測期數", f"{len(rows)} 期")
    c2.metric("總注數", f"{total_bets} 注")
    c3.metric("中獎注數（七獎或以上）", f"{winning_bets} 注")
    if prize_counts:
        order = ["頭獎", "二獎", "三獎", "四獎", "五獎", "六獎", "七獎"]
        st.markdown("**獎級分佈：** " + "｜".join(f"{k} {prize_counts[k]} 注" for k in order if k in prize_counts))
    else:
        st.markdown("**獎級分佈：** 最近 30 期回測未有中獎注項。")
    st.caption(f"回測範圍：{rows[-1]['draw_date']} 至 {rows[0]['draw_date']}。每期 17 注成本 $170，30 期合共 ${30 * TOTAL_BET_COST}。派彩金額以馬會公佈為準；回測只供參考，唔保證將來中獎，請理性投注。")


def render_personal_record():
    """個人紀錄（session 內）：今次生成同對獎摘要。"""
    records = st.session_state.get("personal_records", [])
    st.markdown("""
    <div class="section-card">
        <h3 style="margin-top: 0;">🗂️ 我的紀錄（今次瀏覽）</h3>
        <p style="line-height: 1.7;">以下係今次瀏覽嘅生成同對獎摘要，只存喺你今次 session，關閉瀏覽器就會清除，唔會上載儲存。</p>
    </div>
    """, unsafe_allow_html=True)
    if not records:
        st.caption("暫時未有紀錄。生成排陣或對獎之後，摘要會顯示喺呢度。")
    for rec in records[-5:]:
        st.markdown(f"・{rec}")
    for k in ("tab1_last_check_summary", "tab2_last_check_summary"):
        if st.session_state.get(k):
            st.markdown(f"・{st.session_state[k]}")



def render_copy_box(copy_text, btn_label="📋 一鍵複製號碼清單"):
    """提供一鍵複製按鈕＋可長按複製嘅文字框，方便手機用戶"""
    escaped_json = json.dumps(copy_text)
    components.html(
        f"""
        <div style="margin: 8px 0 14px 0;">
            <button onclick="copyLottoText()" style="
                background-color: #2b6cb0;
                color: #ffffff;
                border: none;
                border-radius: 8px;
                padding: 10px 18px;
                font-size: 15px;
                font-weight: bold;
                cursor: pointer;
                width: 100%;
            ">{btn_label}</button>
            <div id="copy-status" style="color: #2f855a; font-size: 13px; margin-top: 6px; font-weight: bold;"></div>
        </div>
        <script>
        function copyLottoText() {{
            const textToCopy = {escaped_json};
            const statusEl = document.getElementById("copy-status");
            if (navigator.clipboard && navigator.clipboard.writeText) {{
                navigator.clipboard.writeText(textToCopy).then(function() {{
                    statusEl.innerText = "✅ 已複製到剪貼簿，可直接貼去落注或群組分帳！";
                }}, function() {{
                    fallbackCopy(textToCopy, statusEl);
                }});
            }} else {{
                fallbackCopy(textToCopy, statusEl);
            }}
        }}
        function fallbackCopy(text, statusEl) {{
            const ta = document.createElement("textarea");
            ta.value = text;
            document.body.appendChild(ta);
            ta.select();
            try {{
                document.execCommand("copy");
                statusEl.innerText = "✅ 已複製到剪貼簿，可直接貼去落注或群組分帳！";
            }} catch (e) {{
                statusEl.innerText = "ℹ️ 請長按下方文字框手動全選複製。";
            }}
            document.body.removeChild(ta);
        }}
        </script>
        """,
        height=72,
    )
    st.text_area("方便抄注／夾份分帳純文字清單：", value=copy_text, height=150, label_visibility="collapsed")


def render_17_bets_module(bday_value, target_date, is_vip_user, key_prefix="main"):
    """一頁過渲染「17 注全號覆蓋排陣」分佈安排、計數、一鍵複製清單與免費/VIP 顯示"""
    _past_combos_set, total_past_draws = load_historical_draws("hkjc_marksix_results.csv")
    bets_17 = generate_17_bets_cached(str(bday_value), str(target_date))
    # 個人紀錄（session 內，同一日同一生命密碼只記一次）
    _record_key = f"{target_date}|{bday_value}|{is_vip_user}"
    _seen_keys = st.session_state.setdefault("personal_record_keys", set())
    if _record_key not in _seen_keys:
        _seen_keys.add(_record_key)
        st.session_state.setdefault("personal_records", []).append(
            f"{target_date} 生成 17 注排陣（{'VIP 完整版' if is_vip_user else '免費版頭 5 注'}，生命密碼 {bday_value}）"
        )
    covered_all_49 = sorted({num for row in bets_17 for num in row})

    st.markdown("""
    <div class="section-card" style="background: #f7fafc !important; border: 2px solid #2b6cb0;">
        <h3 style="color: #2b6cb0 !important; margin-top: 0;">🎯 六合彩金多寶 17 注全號覆蓋排陣 ＋ 個人生命密碼 ＋ 過往組合篩選</h3>
        <p style="line-height: 1.7;">
            <strong>唔使自己頭痛點分佈！系統已經幫你安排好 17 注（每注 $10，共 $170，17注買齊所有號碼分佈）：</strong><br>
            • <strong>第 01–06 注</strong>：重點涵蓋低段字頭，減少漏字<br>
            • <strong>第 07–12 注</strong>：重點涵蓋中段字頭，平衡分佈<br>
            • <strong>第 13–17 注</strong>：重點涵蓋高段字頭及跨區補位，將 1–49 號全面納入
        </p>
        <p style="line-height: 1.7;">
            <strong>點解全號覆蓋＋個人生命密碼＋剔除過往組合值得持續用？</strong><br>
            全盤覆蓋可避免只死守少數號碼；結合<strong>個人生命密碼</strong>與<strong>今日日期</strong>鎖定排陣，今日再按幾多次結果都一樣；再比對過往開彩紀錄剔除已開出相同組合，避開重覆舊牌面。每期隨最新開彩紀錄同當日生命密碼更新，持續訂閱 <strong>HK$48/月 VIP</strong> 即可每期有系統跟住買。
        </p>
    </div>
    """, unsafe_allow_html=True)

    c_m1, c_m2, c_m3 = st.columns(3)
    c_m1.metric("總注數／預算", "17 注 / $170")
    c_m2.metric("涵蓋號碼數目", f"{len(covered_all_49)} / 49 號")
    c_m3.metric("今日解鎖進度", "17 / 17 注" if is_vip_user else "5 / 17 注（12 注待解鎖）")

    if total_past_draws > 0:
        st.caption(f"✅ 已比對 {total_past_draws} 期過往開彩紀錄，並已按生命密碼（{bday_value}）及今日日期（{target_date}）鎖定今日 17 注。")
    else:
        st.caption(f"ℹ️ 已按生命密碼（{bday_value}）及今日日期（{target_date}）鎖定今日 17 注（今日內重複點擊結果完全一樣）。")

    if st.button("🔄 重新檢視今日鎖定組合", use_container_width=True, key=f"{key_prefix}_refresh_17"):
        st.rerun()

    if is_vip_user:
        st.success("💎 VIP 已解鎖：以下為今日完整 17 注分佈安排（已覆蓋 1–49 號，已篩選過往相同組合）")
        for idx_b, b_nums in enumerate(bets_17, start=1):
            zone_txt = get_zone_label(idx_b)
            st.markdown(
                f'<div class="bet-row-card">第 {idx_b:02d} 注（$10｜{zone_txt}）：{b_nums}</div>',
                unsafe_allow_html=True
            )
        vip_copy_str = build_copy_text(bets_17, bday_value, target_date, True)
        render_copy_box(vip_copy_str, "📋 一鍵複製全部 17 注清單")
    else:
        st.info("🎁 免費試看頭 **5 注**（已幫你排好分佈，今日生命密碼鎖定版）：")
        for idx_b in range(FREE_BET_COUNT):
            zone_txt = get_zone_label(idx_b + 1)
            st.markdown(
                f'<div class="bet-row-card">第 {idx_b+1:02d} 注（$10｜{zone_txt}）：{bets_17[idx_b]}</div>',
                unsafe_allow_html=True
            )
        free_copy_str = build_copy_text(bets_17[:FREE_BET_COUNT], bday_value, target_date, False)
        render_copy_box(free_copy_str, "📋 一鍵複製已解鎖 5 注清單")

        st.markdown("""
        <div class="locked-bet-card">
            <h4 style="color: #c05621; margin-top: 0;">🔒 仲有 12 注（第 06–17 注・中高段字頭＋全盤補位區）未解鎖！</h4>
            <p style="font-size: 15px; line-height: 1.65; margin-bottom: 0;">
                <strong>呢 12 注係成個排陣嘅中尾段分佈。</strong>齊 17 注先至完整覆蓋 1–49 號。立即升級成為 <strong>VIP 尊貴會員（僅需 HK$48/月）</strong>，即刻一次過拎齊全部 17 注，再加埋自動對獎全注檢查、「心水號碼歷史回測機」同「每日幸運導航」，期期有系統跟住買！4 人合購分攤 VIP 每人只係 $12/月。
            </p>
        </div>
        """, unsafe_allow_html=True)

        st.markdown("""
        <div style="text-align: center; margin: 16px 0 24px 0;">
            <a href="https://buy.stripe.com/00w6oG4ILdO87mlgA65Vu02" target="_blank" class="pay-btn" onclick="if(window.gtag){gtag('event','click_upgrade');gtag('event','begin_checkout');}" style="font-size: 18px; padding: 14px 28px;">
                💎 立即升級 VIP（HK$48/月）解鎖其餘 12 注
            </a>
        </div>
        """, unsafe_allow_html=True)
        st.caption("🎁 7 日免費試用：試用期內免費，之後 HK$48/月，可隨時取消。")

    # 自動對獎＋合購計算（免費版對頭 5 注，VIP 對全部 17 注）
    visible_bets = bets_17 if is_vip_user else bets_17[:FREE_BET_COUNT]
    render_prize_checker(visible_bets, key_prefix, is_vip_user)
    render_group_buy_calculator(key_prefix)


# ==========================================
# 2. 頁面頂部：置中顯示公司 Company Logo 與標題
# ==========================================
col_logo1, col_logo2, col_logo3 = st.columns([1, 2, 1])
with col_logo2:
    st.image("company_logo.png", use_container_width=True)

st.markdown('<div class="main-title">🔮 六合彩金多寶・17 注全號覆蓋排陣</div>', unsafe_allow_html=True)
st.markdown('<div class="sub-title">17 注全號覆蓋排陣 ＋ 個人【生命密碼】分析 ＋ 歷史回測，自動幫你分佈計數，幫您有系統咁分佈號碼</div>', unsafe_allow_html=True)
st.markdown("""
<div class="hero-badge-box">
    <strong>🏆 迎接六合彩金多寶！唔使再頭痛 17 注點樣分佈！</strong>系統自動按 <strong>低／中／高段字頭</strong> 排好 <strong>17 注（共 $170，涵蓋 1–49 號）</strong>，結合<strong>個人生命密碼</strong>及<strong>剔除過往相同組合</strong>，免費先睇 5 注，<strong>VIP（HK$48/月）</strong>解鎖其餘 12 注！
</div>
""", unsafe_allow_html=True)

# 建立橫向分頁標籤
tab1, tab2, tab3 = st.tabs(["🏠 今日免費號碼", "💎 VIP 尊貴會員專區", "⚙️ 會員帳戶管理"])

# --- Tab 1：首頁／免費試用 ---
with tab1:
    st.markdown("""
    <div class="section-card">
        <h3>🍀 您的個人化生命密碼（免費體驗）</h3>
        <p>用你嘅<strong>個人生命密碼</strong>（出生日期）加今日日期，有系統咁分佈號碼，唔好集中晒喺同一區段。出生日期只用於即時生成排陣，唔會儲存。排陣只供參考，唔保證中獎，請理性投注。</p>
    </div>
    """, unsafe_allow_html=True)

    # 書籤參數：?p= 係出生日期嘅編碼（唔係加密，唔好分享連結俾人）
    _default_bday = date(1985, 6, 15)
    try:
        _p = st.query_params.get("p", "")
        if _p:
            _default_bday = date.fromisoformat(base64.urlsafe_b64decode(_p.encode()).decode())
    except Exception:
        pass
    col1, col2 = st.columns([2, 1])
    with col1:
        free_birthday = st.date_input("🎂 請填寫您的【真實出生日期】：", value=_default_bday, key="free_bday")
    _bookmark_code = base64.urlsafe_b64encode(str(free_birthday).encode()).decode()
    st.caption(f"🔖 書籤連結（下次入嚟自動填返生命密碼）：https://ai-masterlotto.streamlit.app/?p={_bookmark_code} —— 連結入面係編碼咗嘅出生日期，唔係加密，請勿分享俾其他人。")
        
    col_a, col_b, col_c = st.columns([1, 2, 1])
    with col_b:
        if st.button("🎲 立即生成今日免費生命密碼號碼", use_container_width=True):
            ga4_event("generate_numbers")
            random.seed(str(free_birthday) + str(date.today()))
            free_numbers = sorted(random.sample(range(1, 50), 6))
            st.success(f"🎯 依據您的生命密碼（{free_birthday}）推算出的免費基礎號碼：**{free_numbers}**")
            st.info("💡 提示：此為基礎隨機運算號碼。若要解鎖「生命密碼多組深度推演」與「心水號碼歷史回測機」，請升級 VIP！")

    # --- 一頁過加入：17 注全號覆蓋排陣（免費看 5 注，VIP 解鎖其餘 12 注） ---
    render_17_bets_module(free_birthday, date.today(), st.session_state.is_vip, key_prefix="tab1")
    render_reminder_signup("tab1")
    render_track_record()
    render_personal_record()

    render_free_backtest_once()

    # --- 核心賣點 ---
    st.markdown("""
    <div class="section-card" style="background: #fffaf0; border: 2px solid #dd6b20;">
        <h3 style="color: #c05621; margin-top: 0;">🔍 停一停！你平時買開嗰 6 個「心水號碼」，究竟過去幾十年幫你中過幾多次獎？</h3>
        <p style="font-size: 16px; color: #2d3748; line-height: 1.6;">
            上面免費查咗 1 組之後，想查埋其他心水組合？<br>
            <strong>VIP 會員可無限次使用【心水號碼歷史回測機】</strong>：<br>
            輸入唔同嘅 6 個心水號碼，翻查過往歷史開彩紀錄，睇下每組中過幾多次<strong>頭獎至七獎</strong>，用真實歷史統計做參考。
        </p>
    </div>
    """, unsafe_allow_html=True)

    # --- VIP 特點 ---
    st.markdown("""
    <div class="warning-box" style="background: #fff5f5; border-left: 5px solid #e53e3e; padding: 18px; border-radius: 8px;">
        <h3 style="color: #c53030; margin-top: 0;">💎 VIP 有咩功能？（HK$48/月・7 日免費試用・隨時取消）</h3>
        <p style="font-size: 15px; color: #2d3748;">
            免費版睇頭 5 注、免費查 1 組心水號碼；VIP 解鎖完整排陣同全部進階功能：
        </p>
        <ul style="font-size: 15px; color: #2d3748; line-height: 1.8;">
            <li>🎯 <strong>17 注全號覆蓋排陣 ＋ 過往組合篩選</strong>：自動幫你分佈低／中／高段字頭（共 17 注、$170，涵蓋 1–49 號），結合個人生命密碼與今日日期鎖定，並剔除已開出相同組合，VIP 完整解鎖全部 17 注！</li>
            <li>🔍 <strong>心水號碼歷史回測機</strong>：無限次查唔同組合過去中過幾多次各個獎級（免費版限查 1 組）。</li>
            <li>🧬 <strong>生命密碼深度推演</strong>：按你嘅出生日期同今日日期，生成 3 組互不撞號嘅參考組合。</li>
            <li>✅ <strong>17 注自動對獎</strong>：開彩後一次過對齊全部 17 注，逐注顯示獎級。</li>
            <li>🔄 <strong>剔除過往相同組合</strong>：比對歷史開彩紀錄，避開完全重覆嘅舊組合。</li>
            <li>📊 <strong>AI 生命密碼推演</strong>：按出生日期同今日日期推演一組參考號碼＋特別號（娛樂參考，唔保證中獎）。</li>
            <li>🧭 <strong>幸運方位／投注站／時段導航</strong>：每日娛樂參考指引。</li>
            <li>🤝 <strong>合買分帳管理</strong>：與同事、朋友夾份時，計好每人認購份數同應付金額，清楚無爭拗。</li>
            <li>🎨 <strong>開運顏色穿搭指引</strong>：明日幸運顏色參考（娛樂性質）。</li>
        </ul>
    </div>
    """, unsafe_allow_html=True)

    # --- 動態發光特效的今日限定 BONUS 預告 ---
    st.markdown("""
    <div class="bonus-glow-card">
        <h3 style="margin-top: 0;">🎁 ✨ 【VIP BONUS】明日幸運顏色與穿搭指引（娛樂參考）</h3>
        <p style="font-size: 15px; line-height: 1.6; margin-bottom: 0;">
            VIP 額外附送明日開運顏色同穿搭參考，唔使再為「明天返工著咩衫」頭痛（娛樂參考）。
        </p>
    </div>
    """, unsafe_allow_html=True)

    # --- 根據是否已付費（VIP 狀態）動態切換按鈕區 ---
    if st.session_state.is_vip:
        st.markdown("""
        <div style="background: #e6fffa; border: 2px solid #319795; padding: 20px; border-radius: 12px; text-align: center; margin: 25px 0;">
            <h3 style="color: #2c7a7b; margin-top: 0;">🎉 恭喜您！您的 VIP 尊貴會員資格已成功啟動！</h3>
            <p style="font-size: 16px; color: #2d3748; margin-bottom: 15px;">
                <strong>✨ 專屬提示</strong>：您的生命密碼與歷史回測權限已全數開通。<br>
                溫馨提示：請勿將帳號借予他人使用。
            </p>
            <p style="font-size: 15px; color: #2b6cb0; font-weight: bold;">
                👉 請直接點擊上方分頁標籤：【💎 VIP 尊貴會員專區】開始使用！
            </p>
        </div>
        """, unsafe_allow_html=True)
    else:
        st.markdown("""
        <div style="text-align: center; margin: 25px 0;">
            <a href="https://buy.stripe.com/00w6oG4ILdO87mlgA65Vu02" target="_blank" class="pay-btn" onclick="if(window.gtag){gtag('event','click_upgrade');gtag('event','begin_checkout');}" style="font-size: 20px; padding: 16px 36px;">
                💎 立即解鎖生命密碼導航與全部 VIP 功能（僅需 HK$48/月）
            </a>
            <p style="color: #718096; font-size: 13px; margin-top: 8px;">🔒 Stripe 官方加密結帳，隨時可自主取消訂閱，一杯咖啡錢換取專業數據導航！</p>
        </div>
        """, unsafe_allow_html=True)

# --- Tab 2：VIP 尊貴會員專區 ---
with tab2:
    if st.session_state.is_vip:
        st.success("🎉 歡迎回來，尊貴的 VIP 會員！您的生命密碼導航與歷史回測機已全面啟動。")

        # --- 玄學安全警示（防借人） ---
        st.markdown("""
        <div style="background: #fffaf0; border-left: 5px solid #dd6b20; padding: 12px 15px; margin-bottom: 20px; border-radius: 4px;">
            <p style="font-size: 14px; color: #c05621; margin: 0;">
                溫馨提示：請勿將帳號借予他人使用。所有排陣同推演只供參考，唔保證中獎，請理性投注。
            </p>
        </div>
        """, unsafe_allow_html=True)

        # --- VIP 功能 1：心水號碼歷史回測機 (讀取 CSV) ---
        st.markdown("""
        <div class="section-card" style="background: #fffaf0 !important; border-color: #dd6b20;">
            <h3 style="color: #c05621 !important;">🔍 心水號碼歷史回測機（VIP 無限次）</h3>
            <p style="color: #222222 !important;">輸入你嘅 <strong>6 個心水號碼</strong>，系統對照過往歷史開彩紀錄，話你知中過幾多次頭獎至七獎。獎級按香港賽馬會規則（四獎中4＋特別、五獎中4、六獎中3＋特別、七獎中3）。</p>
        </div>
        """, unsafe_allow_html=True)

        col_c1, col_c2, col_c3 = st.columns(3)
        with col_c1:
            num1 = st.number_input("號碼 1", min_value=1, max_value=49, value=9, key="num1")
            num2 = st.number_input("號碼 2", min_value=1, max_value=49, value=25, key="num2")
        with col_c2:
            num3 = st.number_input("號碼 3", min_value=1, max_value=49, value=26, key="num3")
            num4 = st.number_input("號碼 4", min_value=1, max_value=49, value=28, key="num4")
        with col_c3:
            num5 = st.number_input("號碼 5", min_value=1, max_value=49, value=44, key="num5")
            num6 = st.number_input("號碼 6", min_value=1, max_value=49, value=45, key="num6")

        user_pick = [num1, num2, num3, num4, num5, num6]

        if st.button("🔍 執行心水號碼歷史回測", use_container_width=True, key="btn_check_history"):
            if len(set(user_pick)) < 6:
                st.error("⚠️ 請確保輸入的 6 個號碼完全不重複！")
            else:
                user_pick_set = set(user_pick)
                rows = load_draw_rows()
                if rows:
                    try:
                        win_1, win_2, win_3, win_4, win_5, win_6, win_7 = 0, 0, 0, 0, 0, 0, 0
                        for row in rows:
                            matched_count = len(user_pick_set.intersection(row["balls"]))
                            has_special = row["extra"] in user_pick_set
                            if matched_count == 6:
                                win_1 += 1
                            elif matched_count == 5 and has_special:
                                win_2 += 1
                            elif matched_count == 5:
                                win_3 += 1
                            elif matched_count == 4 and has_special:
                                win_4 += 1
                            elif matched_count == 4:
                                win_5 += 1
                            elif matched_count == 3 and has_special:
                                win_6 += 1
                            elif matched_count == 3:
                                win_7 += 1
                        st.markdown(f"""
                        <div class="lucky-box" style="border-left-color: #dd6b20;">
                            <h4>📊 心水號碼組合【 {sorted(list(user_pick_set))} 】歷史回測結果：</h4>
                            <p style="font-size: 16px; line-height: 1.8;">
                                • 🥇 <strong>頭獎 (中 6 個)</strong>：<strong>{win_1}</strong> 次<br>
                                • 🥈 <strong>二獎 (中 5 個＋特別號碼)</strong>：<strong>{win_2}</strong> 次<br>
                                • 🥉 <strong>三獎 (中 5 個)</strong>：<strong>{win_3}</strong> 次<br>
                                • 🏅 <strong>四獎 (中 4 個＋特別號碼)</strong>：<strong>{win_4}</strong> 次<br>
                                • 🎟️ <strong>五獎 (中 4 個)</strong>：<strong>{win_5}</strong> 次<br>
                                • 🎟️ <strong>六獎 (中 3 個＋特別號碼)</strong>：<strong>{win_6}</strong> 次<br>
                                • 🎟️ <strong>七獎 (中 3 個)</strong>：<strong>{win_7}</strong> 次
                            </p>
                            <hr style="border-top: 1px dashed #cbd5e0; margin: 10px 0;">
                            <p style="font-size: 14px; color: #742a2a;">
                                歷史統計只供參考，唔代表將來表現，唔保證中獎，請理性投注。
                            </p>
                        </div>
                        """, unsafe_allow_html=True)
                        
                    except Exception as e:
                        st.error(f"⚠️ 讀取歷史 CSV 數據時發生錯誤：{e}")
                else:
                    st.warning("⚠️ 找不到 `hkjc_marksix_results.csv` 檔案，請確保已將檔案上載至 GitHub 根目錄。")

        st.markdown("---")

        st.markdown("""
        <div class="section-card" style="background: #fdf6e2 !important; border-color: #d69e2e;">
            <h3 style="color: #b7791f !important;">🔑 【核心設定】請輸入您的真實出生日期（生命密碼引擎）</h3>
            <p style="color: #222222 !important;">以下生命密碼推演同 17 注全號覆蓋排陣，係按你輸入嘅出生日期同今日日期即時生成；出生日期只用於生成排陣，唔會儲存。請核對日期準確。</p>
        </div>
        """, unsafe_allow_html=True)

        vip_birthday = st.date_input("🎂 請輸入您的出生日期（VIP 深度推演用）：", value=date(1977, 8, 20), key="vip_bday")

        # --- VIP 專區同步顯示完整 17 注全號覆蓋排陣 ---
        render_17_bets_module(vip_birthday, date.today(), True, key_prefix="tab2")

        st.markdown("---")

        # --- VIP 核心功能 1：生命密碼推演 (以今日日期鎖定) ---
        st.markdown("""
        <div class="section-card">
            <h3>🧬 1. 生命密碼深度推演（參考組合生成）</h3>
            <p>按你嘅出生日期同今日日期，生成 3 組互相不撞號嘅參考組合（娛樂參考，唔保證中獎）：</p>
        </div>
        """, unsafe_allow_html=True)

        pick_count = st.selectbox("🎯 請選擇您心儀的組合字數：", [6, 7, 8, 9, 10], index=0, key="vip_pick_count")

        if st.button("✨ 按生命密碼生成 3 組參考組合", use_container_width=True, key="btn_life_code"):
            # 🌟 鎖定今日日期 + 生日，確保今日之內多次點擊結果完全一致
            seed_str = str(vip_birthday) + str(pick_count) + str(date.today())
            random.seed(seed_str)
            all_pool = list(range(1, 50))
            group1 = sorted(random.sample(all_pool, pick_count))
            remaining_pool = [n for n in all_pool if n not in group1]
            group2 = sorted(random.sample(remaining_pool, pick_count))
            remaining_pool_2 = [n for n in remaining_pool if n not in group2]
            group3 = sorted(random.sample(remaining_pool_2, pick_count))

            st.markdown(f"""
            <div class="lucky-box">
                <h4>🌟 專屬生命密碼推薦（生辰：{vip_birthday} ｜ 日期：{date.today()}）：</h4>
                <p style="font-size: 17px; font-weight: bold; line-height: 1.6;">
                    • 第一組：{group1}<br>
                    • 第二組：{group2}<br>
                    • 第三組：{group3}<br>
                </p>
            </div>
            """, unsafe_allow_html=True)
            st.info("💡 提示：今日結果已鎖定，今日內再撳結果一樣。")

        st.markdown("---")

        # --- VIP 核心功能 2：AI 生命密碼推演 (以今日日期鎖定) ---
        st.markdown("""
        <div class="section-card">
            <h3>📊 2. AI 生命密碼推演</h3>
            <p>按你嘅出生日期同今日日期推演一組參考號碼＋特別號。呢個係生命密碼推演，唔係冷熱數據預測，唔保證中獎：</p>
        </div>
        """, unsafe_allow_html=True)

        if st.button("✨ 執行 AI 生命密碼推演", use_container_width=True, key="btn_ai_calc"):
            # 🌟 鎖定今日日期 + 生日，確保今日之內 AI 預測號碼恆常不變
            ai_seed = str(vip_birthday).replace("-", "") + str(date.today()).replace("-", "") + "ai_core"
            random.seed(ai_seed)
            
            ai_main = sorted(random.sample(range(1, 50), 6))
            ai_extra = random.randint(1, 49)
            
            st.balloons()
            st.success(f"🎯 **AI 生命密碼推演號碼（今日鎖定版）**：{ai_main} ＋ 特別號：【**{ai_extra}**】")
            st.write(f"今日（{date.today()}）按出生日期 **{vip_birthday}** 推演，今日內重整或再按結果完全一致。只供娛樂參考，唔保證中獎。")

        st.markdown("---")

        # --- VIP 核心功能 3：個人幸運方位、時間與地點導航 (以今日日期鎖定) ---
        st.markdown("""
        <div class="section-card">
            <h3>🧭 3. 個人幸運方位、時間與地點導航</h3>
            <p>方位、投注站同時段都係娛樂參考，唔影響攪珠結果：</p>
        </div>
        """, unsafe_allow_html=True)

        # 🌟 嚴格鎖定今日日期 + 生日，確保今日之內的幸運方位、投注站與黃金時段 100% 固定不變！
        nav_seed = str(vip_birthday).replace("-", "") + str(date.today()).replace("-", "") + "nav_direction"
        rng_nav = random.Random(nav_seed)

        directions = [
            ("正南方（南離宮）", "娛樂參考：今日方位建議"),
            ("正北方（北坎宮）", "娛樂參考：今日方位建議"),
            ("正東方（東震宮）", "娛樂參考：今日方位建議"),
            ("西北方（乾金位）", "娛樂參考：今日方位建議"),
            ("西南方（坤土位）", "娛樂參考：今日方位建議")
        ]
        
        home_spots = [
            "客廳正南方或書房工作桌前",
            "露台或近窗戶之開揚通風處",
            "客廳梳化中央或飯桌東南位",
            "安靜無干擾之睡房私人角落"
        ]

        shops = [
            "屯門市廣場投注站 或 元朗青山公路投注站",
            "荃灣青山公路投注站 或 葵芳興芳路投注站",
            "旺角亞皆老街投注站 或 尖沙咀漢口道投注站",
            "銅鑼灣謝斐道投注站 或 灣仔軒尼詩道投注站",
            "沙田廣場投注站 或 大埔廣場投注站"
        ]

        time_slots = [
            "下午 15:15 至 17:00（娛樂參考時段）",
            "下午 13:00 至 14:30（娛樂參考時段）",
            "晚上 19:30 至 21:00（娛樂參考時段）",
            "上午 10:00 至 11:30（娛樂參考時段）"
        ]

        chosen_dir, dir_desc = rng_nav.choice(directions)
        chosen_home = rng_nav.choice(home_spots)
        chosen_shop = rng_nav.choice(shops)
        chosen_time = rng_nav.choice(time_slots)

        st.markdown(f"""
| 項目 | 今日精準指引（日期：{date.today()} ｜ 生日：{vip_birthday}） |
| :--- | :--- |
| 🌟 **今日吉利方位** | **{chosen_dir}** — {dir_desc} |
| 🏠 **屋企下注吉位** | 建議在 **{chosen_home}** 打開手機進行網上投注 |
| 🏢 **推薦香港投注站** | **{chosen_shop}**（娛樂參考） |
| ⏰ **最佳黃金時段** | **{chosen_time}** |
        """, unsafe_allow_html=True)

        st.markdown("---")

        # --- VIP 核心功能 4：智慧合買 ---
        st.markdown("""
        <div class="section-card" style="background: #f0fff4 !important; border-color: #38a169;">
            <h3 style="color: #2f855a !important;">🤝 4. 智慧合買與分帳管理系統</h3>
            <p style="color: #222222 !important;">與親友夾份買彩票時，自動記錄成員認購份數與金額，避免混亂：</p>
        </div>
        """, unsafe_allow_html=True)

        with st.form("group_buy_form"):
            st.write("📝 **建立新一期合買名單**")
            group_name = st.text_input("合買群組名稱（例如：朋友夾份買六合彩）", "屯門老友記夾份團")
            total_shares = st.number_input("總共分為多少份？", min_value=1, max_value=100, value=10)
            amount_per_share = st.number_input("每份金額 (HKD)", min_value=10, max_value=1000, value=50)
            member_input = st.text_area("輸入成員與認購份數（格式：名字, 份數，每行一位）", "張三, 2\n李四, 3\n王五, 1")
            
            submitted = st.form_submit_button("📊 計算合買總金額與分帳清單")
            if submitted:
                lines = member_input.strip().split("\n")
                total_allocated = 0
                st.markdown(f"### 📋 【{group_name}】合買分配清單")
                for line in lines:
                    if "," in line:
                        name, shares = line.split(",")
                        shares_num = int(shares.strip())
                        total_allocated += shares_num
                        cost = shares_num * amount_per_share
                        st.write(f"• **{name.strip()}**：認購 {shares_num} 份（應付金額：**HK${cost}**）")
                
                st.info(f"💰 **總計**：已分出 {total_allocated} 份 / 總共 {total_shares} 份。")
                if total_allocated <= total_shares:
                    st.success("✅ 份數分配正常，隨時準備出擊！")
                else:
                    st.warning("⚠️ 注意：認購份數已超出總設定份數，請重新確認！")

        st.markdown("---")

        # --- 壓軸獨立拆出：有吸睛發光特效的今日限定 BONUS ---
        st.markdown("""
        <div class="bonus-glow-card">
            <h3 style="margin-top: 0;">🎁 ✨ 【VIP BONUS】明日幸運顏色與穿搭指引（娛樂參考）</h3>
            <p style="margin-bottom: 12px; line-height: 1.6;">
                VIP 額外附送：唔使再為「明天著咩衫」頭痛，系統幫您揀明日開運顏色參考（娛樂性質）：
            </p>
        </div>
        """, unsafe_allow_html=True)

        tomorrow_date = date.today() + timedelta(days=1)
        if st.button("✨ 一秒解決煩惱：生成【明天】專屬開運顏色與服飾", use_container_width=True, key="btn_lucky_color"):
            random.seed(str(vip_birthday) + str(tomorrow_date))
            color_pool = [
                ("墨綠色 / 森林綠", "沉穩大方，特別適合開會或返工穿着"),
                ("珍珠白 / 米灰色", "百搭清爽，令人感覺整潔冷靜"),
                ("寶藍色 / 深海藍", "低調專業，適合日常決策場合"),
                ("香檳金 / 暖卡其", "暖色調顯得精神奕奕，適合日常返工穿着"),
                ("紫紅色 / 暗朱紅色", "顏色鮮明，令人感覺自信有精神")
            ]
            chosen_color, color_meaning = random.choice(color_pool)
            st.markdown(f"""
            <div class="lucky-box" style="border-left-color: #319795;">
                <h4>🌟 您的【{tomorrow_date.strftime('%Y-%m-%d')}（明天）】開運顏色穿搭指南（娛樂參考）：</h4>
                <p style="font-size: 16px; line-height: 1.6;">
                    • 🎯 <strong>明天開運主色調</strong>: <span style="color: #2b6cb0; font-weight: bold; font-size: 18px;">{chosen_color}</span><br>
                    • 👔 <strong>穿搭建議</strong>: 唔使再頭痛！上衣/外套直接揀呢個色系，今晚準備好，明天出門返工精神奕奕出門！<br>
                    • 📈 <strong>顏色感覺</strong>: {color_meaning}
                </p>
            </div>
            """, unsafe_allow_html=True)

    else:
        st.markdown("### 🔐 已付款會員：電郵驗證解鎖")
        st.write("輸入你付款時用嘅電郵，系統會查核 Stripe 訂閱狀態，有效訂閱即刻解鎖全部 17 注同 VIP 功能。")
        vip_email = st.text_input("付款電郵", key="vip_email_input", placeholder="you@example.com")
        if st.button("驗證並解鎖 VIP", key="btn_verify_vip"):
            if not vip_email or "@" not in vip_email:
                st.warning("請輸入正確電郵地址。")
            else:
                status, msg = check_stripe_subscription(vip_email.strip().lower())
                if status == "active":
                    st.session_state.is_vip = True
                    st.success("✅ 驗證成功，VIP 已解鎖！")
                    st.rerun()
                elif status == "not_configured":
                    st.info(msg)
                else:
                    st.error(msg)
        st.markdown("---")
        st.markdown("""
        <div class="vip-card">
            <h1 style="margin-bottom: 10px;">💎 MASTER LOTTO AI VIP</h1>
            <p style="font-size: 16px; margin-bottom: 10px;">
                <strong>17 注全號覆蓋排陣 ＋ 個人生命密碼 ＋ 心水號碼歷史回測</strong><br>
                解鎖其餘 12 注、無限次回測、17 注自動對獎、3 組深度推演、幸運導航、合買分帳同開運穿搭。7 日免費試用，隨時取消。
            </p>
            <h2 style="color: #d93838; margin-top: 5px;">💰 僅需 HK$48 / 月</h2>
        </div>
        """, unsafe_allow_html=True)

        st.markdown("""
        <div style="text-align: center; margin: 30px 0;">
            <a href="https://buy.stripe.com/00w6oG4ILdO87mlgA65Vu02" target="_blank" class="pay-btn" onclick="if(window.gtag){gtag('event','click_upgrade');gtag('event','begin_checkout');}">
                💳 立即線上信用卡升級 VIP（$48/月・解鎖全套 17 注與全部 VIP 功能）
            </a>
            <p style="color: #777777; font-size: 13px; margin-top: 10px;">🔒 由 Stripe 官方安全加密提供支援，隨時可取消訂閱。🎁 7 日免費試用，之後 HK$48/月。🤝 4 人合購：注數每人約 $42.5，VIP 分攤每人 $12/月。</p>
        </div>
        """, unsafe_allow_html=True)

# --- Tab 3：會員帳戶管理 ---
with tab3:
    st.markdown("""
    <div class="section-card">
        <h3>⚙️ 帳戶與訂閱管理</h3>
        <p>如果您已經是我們的 VIP 會員，您可以隨時前往管理中心查看訂單、更新信用卡或取消訂閱：</p>
    </div>
    """, unsafe_allow_html=True)

    if STRIPE_CUSTOMER_PORTAL_URL:
        st.markdown(f'<div style="text-align: center; margin-top: 20px;"><a href="{STRIPE_CUSTOMER_PORTAL_URL}" target="_blank" style="background-color: #f0f2f6; color: #333333; padding: 10px 20px; text-decoration: none; border-radius: 6px; font-weight: bold; border: 1px solid #d0d7de; display: inline-block;">🔗 前往 Stripe 顧客管理中心（取消訂閱）</a></div>', unsafe_allow_html=True)
    st.markdown(f"""
    <div class="section-card">
        <h3>取消訂閱</h3>
        <p>你可以隨時取消 VIP 訂閱，取消後可用至當期完結。方法：用付款電郵登入 Stripe 顧客管理中心取消；或電郵聯絡我哋代為處理：<a href="mailto:{CONTACT_EMAIL}">{CONTACT_EMAIL}</a>（請用付款電郵寄出，並註明「取消 VIP 訂閱」）。</p>
        <h3>常見問題</h3>
        <p><strong>7 日免費試用取消收唔收費？</strong>試用期內取消唔收費，試用完先開始收 HK$48/月。</p>
        <p><strong>合購點分錢？</strong>17 注每期 $170，4 人夾份每人約 $42.5，VIP 分攤每人 $12；派彩分配請事前同朋友講清楚。</p>
        <p><strong>出生日期點處理？</strong>只用於即時生成排陣，唔會儲存或出售。</p>
        <h3>服務條款・退款・私隱（摘要）</h3>
        <p>本服務提供號碼排陣同歷史數據參考，屬娛樂資訊，不保證中獎，投注決定同風險由用戶自行承擔。VIP 為按月訂閱（HK$48/月），可隨時取消；已開始嘅訂閱期一般不設退款，如有重覆扣款等異常請聯絡我哋跟進。出生日期只用於即時生成排陣，唔會儲存或出售；付款電郵只用於驗證訂閱狀態。18 歲以下人士不得使用投注相關服務，請理性投注，量力而為。</p>
        <p>聯絡：<a href="mailto:{CONTACT_EMAIL}">{CONTACT_EMAIL}</a></p>
    </div>
    """, unsafe_allow_html=True)

# 頁尾資訊
st.markdown("---")
st.markdown("<p style='text-align: center; color: gray; font-size: 12px;'>© 2026 MASTER LOTTO AI. All rights reserved. 僅供娛樂與數據參考，不保證中獎。18 歲以下人士不得投注，請理性投注。聯絡：lotto.admin.hk@gmail.com</p>", unsafe_allow_html=True)
