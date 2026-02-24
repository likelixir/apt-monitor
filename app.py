import streamlit as st
import pandas as pd
import requests
import urllib3
import xml.etree.ElementTree as ET
import plotly.express as px
import plotly.graph_objects as go
from datetime import datetime, timedelta
from collections import defaultdict

# 공공데이터포털 SSL 인증서 문제 우회
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# ──────────────────────────────────────────────
# 설정
# ──────────────────────────────────────────────
API_KEY = st.secrets["API_KEY"]
API_URL = "https://apis.data.go.kr/1613000/RTMSDataSvcAptTradeDev/getRTMSDataSvcAptTradeDev"

DISTRICTS = {
    "강남구": "11680",
    "송파구": "11710",
    "서초구": "11650",
}

DISTRICT_COLORS = {
    "강남구": "#E85D2A",
    "송파구": "#2A6BE8",
    "서초구": "#1DA65C",
}

# ──────────────────────────────────────────────
# 페이지 설정
# ──────────────────────────────────────────────
st.set_page_config(
    page_title="서울 아파트 실거래가 모니터",
    page_icon="🏢",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ──────────────────────────────────────────────
# 스타일
# ──────────────────────────────────────────────
st.markdown("""
<style>
    @import url('https://fonts.googleapis.com/css2?family=Noto+Sans+KR:wght@300;400;500;600;700;800;900&display=swap');

    html, body, [class*="st-"] {
        font-family: 'Noto Sans KR', sans-serif;
    }

    .main .block-container {
        padding-top: 2rem;
        padding-bottom: 2rem;
        max-width: 1200px;
    }

    h1, h2, h3 {
        font-family: 'Noto Sans KR', sans-serif !important;
        font-weight: 800 !important;
    }

    .stat-card {
        background: white;
        border-radius: 14px;
        padding: 20px 24px;
        border: 1px solid #ebebf0;
        box-shadow: 0 1px 4px rgba(0,0,0,0.04);
        text-align: center;
    }
    .stat-label {
        font-size: 12px;
        font-weight: 700;
        color: #999;
        text-transform: uppercase;
        letter-spacing: 1px;
        margin-bottom: 6px;
    }
    .stat-value {
        font-size: 26px;
        font-weight: 800;
        color: #111827;
        letter-spacing: -0.5px;
    }
    .stat-value.orange { color: #E85D2A; }
    .stat-value.blue { color: #2A6BE8; }

    .header-container {
        background: linear-gradient(135deg, #111827 0%, #1e293b 100%);
        padding: 28px 32px;
        border-radius: 16px;
        margin-bottom: 24px;
    }
    .header-title {
        font-size: 26px;
        font-weight: 800;
        color: white;
        margin: 0;
        letter-spacing: -0.5px;
    }
    .header-sub {
        font-size: 13px;
        color: rgba(255,255,255,0.5);
        margin-top: 4px;
    }

    div[data-testid="stSidebar"] {
        background: #fafafa;
    }
    div[data-testid="stSidebar"] .block-container {
        padding-top: 2rem;
    }

    .apt-row {
        background: white;
        border-radius: 12px;
        padding: 16px 20px;
        margin-bottom: 8px;
        border: 1px solid #ebebf0;
        transition: box-shadow 0.15s;
    }
    .apt-row:hover {
        box-shadow: 0 3px 12px rgba(0,0,0,0.06);
    }
    .apt-name {
        font-size: 16px;
        font-weight: 700;
        color: #111827;
        margin-bottom: 2px;
    }
    .apt-info {
        font-size: 12px;
        color: #999;
    }
    .apt-price {
        font-size: 22px;
        font-weight: 800;
        color: #111827;
        text-align: right;
    }
    .apt-area {
        font-size: 12px;
        color: #999;
        text-align: right;
    }
    .apt-pyeong {
        font-size: 11px;
        color: #bbb;
        text-align: right;
    }

    .dist-tag {
        display: inline-block;
        padding: 2px 10px;
        border-radius: 5px;
        font-size: 11px;
        font-weight: 700;
        margin-right: 6px;
    }
    .dist-gangnam { background: #FFF3ED; color: #E85D2A; }
    .dist-songpa { background: #EEF4FF; color: #2A6BE8; }
    .dist-seocho { background: #EDFCF3; color: #1DA65C; }

    .stTabs [data-baseweb="tab-list"] {
        gap: 8px;
    }
    .stTabs [data-baseweb="tab"] {
        border-radius: 10px;
        padding: 8px 20px;
        font-weight: 600;
    }

    .footer {
        text-align: center;
        font-size: 11px;
        color: #bbb;
        padding: 24px 0 0;
        line-height: 1.7;
    }
</style>
""", unsafe_allow_html=True)


# ──────────────────────────────────────────────
# API 호출
# ──────────────────────────────────────────────
@st.cache_data(ttl=3600, show_spinner=False)
def fetch_data(district_code, deal_ymd):
    """국토교통부 API에서 실거래가 데이터를 가져옵니다."""
    all_items = []
    page = 1

    while True:
        url = (
            f"{API_URL}"
            f"?serviceKey={API_KEY}"
            f"&LAWD_CD={district_code}"
            f"&DEAL_YMD={deal_ymd}"
            f"&numOfRows=1000"
            f"&pageNo={page}"
        )

        try:
            res = requests.get(url, timeout=15, verify=False)
            res.raise_for_status()
            
            text = res.text.strip()
            root = ET.fromstring(text)
            
            # 결과 코드 확인
            result_code = root.findtext(".//resultCode")
            if result_code != "00" and result_code != "000":
                result_msg = root.findtext(".//resultMsg") or "알 수 없는 오류"
                st.error(f"API 오류: {result_msg} (코드: {result_code})")
                return []
            
            # 전체 건수
            total_count = int(root.findtext(".//totalCount") or "0")
            
            # item 파싱
            items_found = root.findall(".//item")
            if not items_found:
                break
            
            for item_el in items_found:
                item = {}
                for child in item_el:
                    item[child.tag] = (child.text or "").strip()
                all_items.append(item)
        except requests.exceptions.RequestException as e:
            st.error(f"API 호출 실패: {e}")
            return []
        except ET.ParseError as e:
            st.error(f"XML 파싱 실패: {e}")
            return []

        if page * 1000 >= total_count:
            break
        page += 1

    return all_items


def load_all_data(selected_districts, deal_ymd):
    """선택된 구의 데이터를 모두 가져와 DataFrame으로 반환합니다."""
    all_records = []

    for dist_name in selected_districts:
        dist_code = DISTRICTS[dist_name]
        items = fetch_data(dist_code, deal_ymd)

        for item in items:
            price_str = str(item.get("dealAmount", "0")).replace(",", "").strip()
            price = int(price_str) if price_str.isdigit() else 0
            area = float(item.get("excluUseAr", 0) or 0)
            pyeong = round(area / 3.3058, 1)

            all_records.append({
                "구": dist_name,
                "아파트명": item.get("aptNm", ""),
                "동": item.get("umdNm", ""),
                "지번": item.get("jibun", ""),
                "전용면적(㎡)": round(area, 2),
                "평수": pyeong,
                "거래금액(만원)": price,
                "층": item.get("floor", ""),
                "건축년도": item.get("buildYear", ""),
                "거래일": f"{item.get('dealYear','')}.{str(item.get('dealMonth','')).zfill(2)}.{str(item.get('dealDay','')).zfill(2)}",
                "거래유형": item.get("dealingGbn", "").strip(),
                "등록일": item.get("rgstDate", ""),
            })

    df = pd.DataFrame(all_records)
    return df


def format_price(price):
    """만원 단위를 억/만 표시로 변환"""
    if price >= 10000:
        eok = price // 10000
        remain = price % 10000
        if remain > 0:
            return f"{eok}억 {remain:,}만"
        return f"{eok}억"
    return f"{price:,}만"


def format_price_short(price):
    if price >= 10000:
        return f"{price/10000:.1f}억"
    return f"{price:,}만"


# ──────────────────────────────────────────────
# 헤더
# ──────────────────────────────────────────────
st.markdown("""
<div class="header-container">
    <p class="header-title">🏢 서울 아파트 실거래가 모니터</p>
    <p class="header-sub">국토교통부 실거래가 공개시스템 API · 강남구 · 송파구 · 서초구</p>
</div>
""", unsafe_allow_html=True)

# ──────────────────────────────────────────────
# 사이드바
# ──────────────────────────────────────────────
with st.sidebar:
    st.markdown("### 🔍 조회 조건")
    st.markdown("---")

    # 지역 선택
    st.markdown("**지역 선택**")
    selected_districts = []
    cols = st.columns(3)
    for i, (name, code) in enumerate(DISTRICTS.items()):
        with cols[i]:
            if st.checkbox(name, value=True, key=f"dist_{name}"):
                selected_districts.append(name)

    st.markdown("")

    # 기간 선택
    now = datetime.now()
    month_options = []
    month_labels = []
    for i in range(12):
        d = datetime(now.year, now.month, 1) - timedelta(days=30 * i)
        val = d.strftime("%Y%m")
        label = f"{d.year}년 {d.month}월"
        # 중복 방지
        if val not in month_options:
            month_options.append(val)
            month_labels.append(label)

    selected_month_label = st.selectbox(
        "**계약 년월**",
        month_labels,
        index=1,  # 전월 기본
    )
    selected_month = month_options[month_labels.index(selected_month_label)]

    st.markdown("")

    # 조회 버튼
    fetch_clicked = st.button(
        "📊 실거래가 조회",
        use_container_width=True,
        type="primary",
    )

    st.markdown("---")

    # 필터
    st.markdown("### 🎯 필터")

    search_name = st.text_input("아파트명 검색", placeholder="예: 래미안, 헬리오시티")

    st.markdown("**전용면적 (㎡)**")
    area_cols = st.columns(2)
    with area_cols[0]:
        area_min = st.number_input("최소", min_value=0, max_value=500, value=0, step=10, key="area_min")
    with area_cols[1]:
        area_max = st.number_input("최대", min_value=0, max_value=500, value=300, step=10, key="area_max")

    st.markdown("**거래금액 (억원)**")
    price_cols = st.columns(2)
    with price_cols[0]:
        price_min = st.number_input("최소", min_value=0.0, max_value=100.0, value=0.0, step=0.5, key="price_min", format="%.1f")
    with price_cols[1]:
        price_max = st.number_input("최대", min_value=0.0, max_value=100.0, value=100.0, step=0.5, key="price_max", format="%.1f")

    sort_options = {
        "가격 높은순": ("거래금액(만원)", False),
        "가격 낮은순": ("거래금액(만원)", True),
        "면적 넓은순": ("전용면적(㎡)", False),
        "면적 좁은순": ("전용면적(㎡)", True),
        "최신 거래순": ("거래일", False),
        "이름순": ("아파트명", True),
    }
    sort_choice = st.selectbox("**정렬**", list(sort_options.keys()))

    st.markdown("---")
    st.markdown(
        '<p style="font-size:11px; color:#bbb; text-align:center;">'
        '데이터: 국토교통부 실거래가 공개시스템<br>'
        '<a href="https://fin.land.naver.com/home" target="_blank" style="color:#03C75A;">네이버 부동산</a>에서 시세도 확인하세요'
        '</p>',
        unsafe_allow_html=True
    )


# ──────────────────────────────────────────────
# 메인 콘텐츠
# ──────────────────────────────────────────────

# 세션에 데이터 저장
if "df" not in st.session_state:
    st.session_state.df = pd.DataFrame()
    st.session_state.loaded = False

if fetch_clicked and selected_districts:
    with st.spinner("🔄 데이터를 불러오는 중..."):
        df = load_all_data(selected_districts, selected_month)
        st.session_state.df = df
        st.session_state.loaded = True
        st.session_state.query_info = f"{selected_month_label} · {', '.join(selected_districts)}"

if not st.session_state.loaded:
    st.markdown("""
    <div style="text-align:center; padding: 80px 20px;">
        <div style="font-size: 52px; margin-bottom: 16px;">🏠</div>
        <div style="font-size: 20px; font-weight: 800; color: #333; margin-bottom: 8px;">
            지역과 기간을 선택하고 조회하세요
        </div>
        <div style="font-size: 14px; color: #999; line-height: 1.6;">
            사이드바에서 조건을 선택한 후 <strong>실거래가 조회</strong> 버튼을 눌러주세요.<br>
            국토교통부에 신고된 실제 거래가격 기준입니다.
        </div>
    </div>
    """, unsafe_allow_html=True)
    st.stop()

df = st.session_state.df

if df.empty:
    st.warning("해당 기간에 거래 데이터가 없습니다. 다른 기간을 선택해 보세요.")
    st.stop()

# ──────────────────────────────────────────────
# 필터 적용
# ──────────────────────────────────────────────
filtered = df.copy()

if search_name.strip():
    filtered = filtered[filtered["아파트명"].str.contains(search_name.strip(), case=False, na=False)]

filtered = filtered[
    (filtered["전용면적(㎡)"] >= area_min) &
    (filtered["전용면적(㎡)"] <= area_max) &
    (filtered["거래금액(만원)"] >= price_min * 10000) &
    (filtered["거래금액(만원)"] <= price_max * 10000)
]

# 정렬
sort_col, sort_asc = sort_options[sort_choice]
filtered = filtered.sort_values(sort_col, ascending=sort_asc).reset_index(drop=True)

# ──────────────────────────────────────────────
# 조회 정보
# ──────────────────────────────────────────────
st.markdown(
    f'<p style="font-size:13px; color:#888; margin-bottom: 4px;">'
    f'📅 {st.session_state.get("query_info", "")} '
    f'· 전체 {len(df):,}건 중 <strong style="color:#111;">{len(filtered):,}건</strong> 표시</p>',
    unsafe_allow_html=True,
)

# ──────────────────────────────────────────────
# 통계 카드
# ──────────────────────────────────────────────
if not filtered.empty:
    prices = filtered["거래금액(만원)"]
    avg_p = int(prices.mean())
    max_p = int(prices.max())
    min_p = int(prices.min())
    median_p = int(prices.median())

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        st.markdown(f"""
        <div class="stat-card">
            <div class="stat-label">거래 건수</div>
            <div class="stat-value">{len(filtered):,}건</div>
        </div>""", unsafe_allow_html=True)
    with c2:
        st.markdown(f"""
        <div class="stat-card">
            <div class="stat-label">평균 거래가</div>
            <div class="stat-value">{format_price_short(avg_p)}</div>
        </div>""", unsafe_allow_html=True)
    with c3:
        st.markdown(f"""
        <div class="stat-card">
            <div class="stat-label">최고 거래가</div>
            <div class="stat-value orange">{format_price_short(max_p)}</div>
        </div>""", unsafe_allow_html=True)
    with c4:
        st.markdown(f"""
        <div class="stat-card">
            <div class="stat-label">최저 거래가</div>
            <div class="stat-value blue">{format_price_short(min_p)}</div>
        </div>""", unsafe_allow_html=True)

    st.markdown("<br>", unsafe_allow_html=True)

# ──────────────────────────────────────────────
# 탭: 리스트 / 차트 / 테이블
# ──────────────────────────────────────────────
tab_list, tab_chart, tab_table = st.tabs(["📋 거래 리스트", "📊 분석 차트", "📄 전체 테이블"])

# ── 거래 리스트 ──
with tab_list:
    if filtered.empty:
        st.info("필터 조건에 맞는 결과가 없습니다.")
    else:
        # 페이지네이션
        page_size = 30
        total_pages = max(1, (len(filtered) + page_size - 1) // page_size)
        page_num = st.number_input("페이지", min_value=1, max_value=total_pages, value=1, step=1, key="page")
        start_idx = (page_num - 1) * page_size
        end_idx = min(start_idx + page_size, len(filtered))

        st.markdown(f'<p style="font-size:12px; color:#aaa;">{start_idx+1}~{end_idx} / {len(filtered)}건 (페이지 {page_num}/{total_pages})</p>', unsafe_allow_html=True)

        for _, row in filtered.iloc[start_idx:end_idx].iterrows():
            dist = row["구"]
            dist_class = {"강남구": "gangnam", "송파구": "songpa", "서초구": "seocho"}.get(dist, "")

            price_display = format_price(row["거래금액(만원)"])
            pyeong_price = format_price(int(row["거래금액(만원)"] / (row["평수"] if row["평수"] > 0 else 1)))

            st.markdown(f"""
            <div class="apt-row">
                <div style="display:flex; justify-content:space-between; align-items:flex-start; gap:16px; flex-wrap:wrap;">
                    <div style="flex:1; min-width:220px;">
                        <div style="margin-bottom:6px;">
                            <span class="dist-tag dist-{dist_class}">{dist}</span>
                            <span class="dist-tag" style="background:#f5f5fa; color:#666;">{row['동']}</span>
                            <span style="font-size:11px; color:#bbb;">{row['거래일']}</span>
                        </div>
                        <div class="apt-name">{row['아파트명']}</div>
                        <div class="apt-info">{row['지번']} · {row['층']}층 · 건축 {row['건축년도']}년</div>
                    </div>
                    <div style="min-width:150px;">
                        <div class="apt-area">전용 {row['전용면적(㎡)']}㎡ ({row['평수']}평)</div>
                        <div class="apt-price">{price_display}</div>
                        <div class="apt-pyeong">평당 {pyeong_price}</div>
                    </div>
                </div>
            </div>
            """, unsafe_allow_html=True)

# ── 분석 차트 ──
with tab_chart:
    if filtered.empty:
        st.info("데이터가 없습니다.")
    else:
        chart1, chart2 = st.columns(2)

        with chart1:
            st.markdown("##### 구별 거래 건수")
            dist_counts = filtered["구"].value_counts().reset_index()
            dist_counts.columns = ["구", "건수"]
            colors = [DISTRICT_COLORS.get(d, "#888") for d in dist_counts["구"]]
            fig1 = px.bar(
                dist_counts, x="구", y="건수",
                color="구",
                color_discrete_map=DISTRICT_COLORS,
                text="건수",
            )
            fig1.update_layout(
                showlegend=False, height=350,
                plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)",
                font=dict(family="Noto Sans KR"),
                xaxis=dict(title=""), yaxis=dict(title="", gridcolor="#f0f0f0"),
            )
            fig1.update_traces(textposition="outside")
            st.plotly_chart(fig1, use_container_width=True)

        with chart2:
            st.markdown("##### 구별 평균 거래가")
            dist_avg = filtered.groupby("구")["거래금액(만원)"].mean().reset_index()
            dist_avg.columns = ["구", "평균(만원)"]
            dist_avg["평균(억)"] = (dist_avg["평균(만원)"] / 10000).round(2)
            fig2 = px.bar(
                dist_avg, x="구", y="평균(억)",
                color="구",
                color_discrete_map=DISTRICT_COLORS,
                text="평균(억)",
            )
            fig2.update_layout(
                showlegend=False, height=350,
                plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)",
                font=dict(family="Noto Sans KR"),
                xaxis=dict(title=""), yaxis=dict(title="억원", gridcolor="#f0f0f0"),
            )
            fig2.update_traces(texttemplate="%{text:.1f}억", textposition="outside")
            st.plotly_chart(fig2, use_container_width=True)

        # 가격 분포 히스토그램
        st.markdown("##### 거래가 분포")
        filtered_chart = filtered.copy()
        filtered_chart["거래금액(억)"] = filtered_chart["거래금액(만원)"] / 10000
        fig3 = px.histogram(
            filtered_chart, x="거래금액(억)", color="구",
            color_discrete_map=DISTRICT_COLORS,
            nbins=30, barmode="overlay", opacity=0.7,
        )
        fig3.update_layout(
            height=400,
            plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)",
            font=dict(family="Noto Sans KR"),
            xaxis=dict(title="거래금액 (억원)", gridcolor="#f0f0f0"),
            yaxis=dict(title="건수", gridcolor="#f0f0f0"),
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        )
        st.plotly_chart(fig3, use_container_width=True)

        # 면적 vs 가격 산점도
        st.markdown("##### 면적 vs 거래가")
        fig4 = px.scatter(
            filtered_chart, x="전용면적(㎡)", y="거래금액(억)",
            color="구",
            color_discrete_map=DISTRICT_COLORS,
            hover_data=["아파트명", "동", "층"],
            opacity=0.6,
        )
        fig4.update_layout(
            height=450,
            plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)",
            font=dict(family="Noto Sans KR"),
            xaxis=dict(title="전용면적 (㎡)", gridcolor="#f0f0f0"),
            yaxis=dict(title="거래금액 (억원)", gridcolor="#f0f0f0"),
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        )
        st.plotly_chart(fig4, use_container_width=True)

        # 아파트별 Top 10
        st.markdown("##### 아파트별 평균 거래가 Top 10")
        apt_avg = (
            filtered.groupby(["아파트명", "구"])
            .agg(평균가=("거래금액(만원)", "mean"), 건수=("거래금액(만원)", "count"))
            .reset_index()
            .sort_values("평균가", ascending=False)
            .head(10)
        )
        apt_avg["평균(억)"] = (apt_avg["평균가"] / 10000).round(2)
        apt_avg["라벨"] = apt_avg["아파트명"] + " (" + apt_avg["구"] + ")"

        fig5 = px.bar(
            apt_avg, x="평균(억)", y="라벨",
            color="구",
            color_discrete_map=DISTRICT_COLORS,
            orientation="h",
            text="평균(억)",
        )
        fig5.update_layout(
            height=420,
            plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)",
            font=dict(family="Noto Sans KR"),
            xaxis=dict(title="억원", gridcolor="#f0f0f0"),
            yaxis=dict(title="", autorange="reversed"),
            showlegend=False,
        )
        fig5.update_traces(texttemplate="%{text:.1f}억", textposition="outside")
        st.plotly_chart(fig5, use_container_width=True)


# ── 전체 테이블 ──
with tab_table:
    if filtered.empty:
        st.info("데이터가 없습니다.")
    else:
        display_df = filtered.copy()
        display_df["거래금액"] = display_df["거래금액(만원)"].apply(format_price)
        display_df["면적"] = display_df.apply(lambda r: f'{r["전용면적(㎡)"]}㎡ ({r["평수"]}평)', axis=1)

        show_cols = ["구", "아파트명", "동", "면적", "거래금액", "층", "건축년도", "거래일", "거래유형"]
        st.dataframe(
            display_df[show_cols],
            use_container_width=True,
            height=600,
            hide_index=True,
        )

        # CSV 다운로드
        csv = filtered.to_csv(index=False).encode("utf-8-sig")
        st.download_button(
            label="📥 CSV 다운로드",
            data=csv,
            file_name=f"아파트_실거래가_{selected_month}.csv",
            mime="text/csv",
        )

# ──────────────────────────────────────────────
# 푸터
# ──────────────────────────────────────────────
st.markdown("""
<div class="footer">
    데이터 출처: 국토교통부 실거래가 공개시스템 (data.go.kr)<br>
    실거래 신고 기준이며, 등기 전 취소 건이 포함될 수 있습니다.
</div>
""", unsafe_allow_html=True)
