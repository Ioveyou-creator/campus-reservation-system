"""Campus Study Room & Equipment Reservation Management System (Streamlit + TiDB Cloud)."""

from __future__ import annotations

from datetime import date, time
import math
from typing import Any

import pandas as pd
import streamlit as st

from src.db import initialize_database
from src.repository import (
    DomainError,
    create_member,
    create_reservation,
    create_resource,
    delete_member,
    delete_reservation,
    delete_resource,
    get_dashboard_stats,
    get_related_resources,
    get_reservations_for_resource,
    list_categories,
    search_members,
    search_reservations,
    search_resources,
    update_member,
    update_reservation,
    update_resource,
)
from src.validators import VALID_RESERVATION_STATUSES, VALID_RESOURCE_STATUSES

st.set_page_config(
    page_title="캠퍼스 스터디룸·기자재 예약 관리 시스템",
    page_icon="🏫",
    layout="wide",
    initial_sidebar_state="expanded",
)

NAV_ITEMS = [
    ("홈", "🏠 홈"),
    ("조회", "🔍 조회"),
    ("등록", "➕ 등록"),
    ("수정", "✏️ 수정"),
    ("삭제", "🗑️ 삭제"),
    ("소개", "ℹ️ 소개"),
]

CUSTOM_CSS = """
<style>
.stApp {
    background-color: #F4F7FB;
}
.block-container {
    max-width: 100% !important;
    padding-top: 2.2rem !important;
    padding-left: 2rem !important;
    padding-right: 2rem !important;
    padding-bottom: 2rem !important;
}
div.stButton > button {
    padding: 0.4rem 0.45rem !important;
    white-space: nowrap !important;
    font-size: 0.85rem !important;
}
.detail-table th, .detail-table td {
    white-space: nowrap;
}
.hero-banner {
    background: linear-gradient(135deg, #1E3A8A 0%, #2563EB 100%);
    color: #FFFFFF;
    padding: 1rem 1.4rem;
    border-radius: 12px;
    margin-bottom: 0.9rem;
    box-shadow: 0 4px 14px rgba(30, 58, 138, 0.16);
}
.hero-banner h2 {
    margin: 0;
    font-size: 1.35rem;
    font-weight: 700;
    color: #FFFFFF;
}
.hero-banner p {
    margin: 0.25rem 0 0 0;
    font-size: 0.9rem;
    color: #DBEAFE;
}
.section-card {
    background: #FFFFFF;
    border: 1px solid #E2E8F0;
    border-radius: 10px;
    padding: 1rem 1.1rem;
    margin-bottom: 0.8rem;
}
.section-title {
    font-size: 1rem;
    font-weight: 700;
    color: #1E3A8A;
    margin-bottom: 0.6rem;
}
.stat-box {
    background: #FFFFFF;
    border: 1px solid #E2E8F0;
    border-radius: 10px;
    padding: 0.75rem 0.45rem;
    text-align: center;
}
.stat-label {
    font-size: 0.78rem;
    color: #475569;
    margin-bottom: 0.2rem;
    white-space: nowrap;
}
.stat-value {
    font-size: 1.55rem;
    font-weight: 800;
}
.stat-blue { color: #1D4ED8; }
.stat-green { color: #15803D; }
.stat-amber { color: #B45309; }
.stat-slate { color: #334155; }
.badge-ok {
    display: inline-block;
    padding: 0.15rem 0.55rem;
    border-radius: 999px;
    background: #DCFCE7;
    color: #166534;
    font-weight: 600;
    font-size: 0.82rem;
}
.badge-warn {
    display: inline-block;
    padding: 0.15rem 0.55rem;
    border-radius: 999px;
    background: #FEE2E2;
    color: #991B1B;
    font-weight: 600;
    font-size: 0.82rem;
}
</style>
"""


@st.cache_resource
def ensure_db_ready() -> dict[str, int]:
    """Ensure TiDB schema and initial seed data exist once per server process."""
    return initialize_database(seed_if_empty=True)


def _init_session_state() -> None:
    defaults = {
        "page": "조회",
        "selected_resource_id": None,
        "selected_reservation_id": None,
        "selected_member_id": None,
        "crud_subtab": "예약",
        "res_page_num": 1,
        "rsv_page_num": 1,
        "mem_page_num": 1,
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def _navigate(page: str, subtab: str | None = None) -> None:
    st.session_state["page"] = page
    if subtab:
        st.session_state["crud_subtab"] = subtab
    st.rerun()


def _render_header_and_sidebar(db_error: str | None) -> None:
    st.markdown(CUSTOM_CSS, unsafe_allow_html=True)

    with st.sidebar:
        st.markdown("### 📌 항목 메뉴")
        for key, label in NAV_ITEMS:
            btn_type = "primary" if st.session_state["page"] == key else "secondary"
            if st.button(label, key=f"side_{key}", width="stretch", type=btn_type):
                _navigate(key)

        st.divider()
        if db_error:
            st.error("TiDB 연결 오류")
        else:
            st.success("TiDB Cloud 연결 정상")
            st.caption("DB: `campus_reservation`")

    st.markdown(
        """
        <div class="hero-banner">
            <h2>🏫 캠퍼스 스터디룸·기자재 예약 관리 시스템</h2>
            <p>TiDB Cloud + Streamlit 기반 웹 데이터베이스 응용시스템 (검색 · 등록 · 수정 · 삭제)</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    cols = st.columns(len(NAV_ITEMS))
    for col, (key, label) in zip(cols, NAV_ITEMS):
        btn_type = "primary" if st.session_state["page"] == key else "secondary"
        if col.button(label, key=f"top_{key}", width="stretch", type=btn_type):
            _navigate(key)
    st.markdown("")


def _render_bottom_stats_and_actions(stats: dict[str, Any]) -> None:
    st.divider()
    left, right = st.columns([1.0, 1.25])

    with left:
        st.markdown("#### 📊 시스템 현황 통계")
        c1, c2, c3, c4 = st.columns(4)
        c1.markdown(
            f"""<div class="stat-box">
                <div class="stat-label">총 자원</div>
                <div class="stat-value stat-blue">{stats['total_resources']}</div>
            </div>""",
            unsafe_allow_html=True,
        )
        c2.markdown(
            f"""<div class="stat-box">
                <div class="stat-label">사용 가능</div>
                <div class="stat-value stat-green">{stats['available_resources']}</div>
            </div>""",
            unsafe_allow_html=True,
        )
        c3.markdown(
            f"""<div class="stat-box">
                <div class="stat-label">활성 예약</div>
                <div class="stat-value stat-amber">{stats['active_reservations']}</div>
            </div>""",
            unsafe_allow_html=True,
        )
        c4.markdown(
            f"""<div class="stat-box">
                <div class="stat-label">등록 회원</div>
                <div class="stat-value stat-slate">{stats['total_members']}</div>
            </div>""",
            unsafe_allow_html=True,
        )

    with right:
        st.markdown("#### ⚡ 빠른 작업")
        b1, b2, b3 = st.columns(3)
        if b1.button("➕ 새 예약", width="stretch", type="primary"):
            _navigate("등록", "예약")
        if b2.button("✏️ 자원 수정", width="stretch"):
            _navigate("수정", "자원")
        if b3.button("🗑️ 삭제 관리", width="stretch"):
            _navigate("삭제", "예약")


def _paginate(items: list[Any], page_key: str, page_size: int) -> tuple[list[Any], int, int]:
    total = len(items)
    total_pages = max(1, math.ceil(total / page_size))
    current = max(1, min(st.session_state[page_key], total_pages))
    st.session_state[page_key] = current
    start = (current - 1) * page_size
    end = start + page_size
    return items[start:end], current, total_pages


def _render_home_page(stats: dict[str, Any]) -> None:
    st.subheader("🏠 대시보드 요약")
    st.caption("캠퍼스 내 스터디룸, 1인 집중실, 대여용 기자재의 실시간 예약 현황을 한눈에 확인합니다.")

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("총 자원 수", f"{stats['total_resources']}건", f"점검중 {stats['maintenance_resources']}건")
    c2.metric("사용 가능 자원", f"{stats['available_resources']}건")
    c3.metric("활성 예약(예약완료/이용중)", f"{stats['active_reservations']}건", f"이용중 {stats['in_use_reservations']}건")
    c4.metric("등록 이용자", f"{stats['total_members']}명")

    col_left, col_right = st.columns([1.15, 1.0])
    with col_left:
        st.markdown("##### 📅 최근·예정 예약 현황")
        recent = search_reservations()[:8]
        if recent:
            df = pd.DataFrame(
                [
                    {
                        "예약ID": r["reservation_id"],
                        "이용일자": str(r["reserve_date"]),
                        "시간": f"{r['start_time_str']}~{r['end_time_str']}",
                        "자원명": r["resource_name"],
                        "예약자": f"{r['member_name']} ({r['student_no']})",
                        "상태": r["status"],
                    }
                    for r in recent
                ]
            )
            st.dataframe(df, width="stretch", hide_index=True)
        else:
            st.info("등록된 예약 내역이 없습니다.")

    with col_right:
        st.markdown("##### 📦 분류별 등록 자원 수")
        cat_df = pd.DataFrame(stats["category_breakdown"]).rename(
            columns={"category_name": "분류", "resource_count": "자원 수"}
        )
        if not cat_df.empty:
            st.bar_chart(cat_df.set_index("분류"))

        st.markdown("##### 📌 예약 상태별 분포")
        status_items = [
            {"상태": k, "건수": v} for k, v in stats["status_breakdown"].items()
        ]
        if status_items:
            st.dataframe(pd.DataFrame(status_items), width="stretch", hide_index=True)


def _render_search_resources_tab() -> None:
    categories = list_categories()
    cat_options = {"전체": None}
    for cat in categories:
        cat_options[cat["category_name"]] = cat["category_id"]

    with st.container(border=True):
        st.markdown("**🔍 검색 조건**")
        f1, f2, f3, f4, f5 = st.columns([2.2, 1.0, 1.1, 0.9, 0.95])
        keyword = f1.text_input(
            "검색 키워드",
            placeholder="자원명, 자원코드, 위치, 설명 등",
            key="res_kw",
        )
        search_by = f2.selectbox(
            "검색 기준",
            ["전체", "자원명", "자원코드", "위치", "설명"],
            key="res_by",
        )
        cat_label = f3.selectbox("분류", list(cat_options.keys()), key="res_cat")
        status_filter = f4.selectbox("상태", ["전체", "사용가능", "점검중"], key="res_status")
        f5.markdown("<div style='height:28px'></div>", unsafe_allow_html=True)
        if f5.button("검색", key="res_search_btn", width="stretch", type="primary"):
            st.session_state["res_page_num"] = 1

    rows = search_resources(
        keyword=keyword,
        search_by=search_by,
        category_id=cat_options[cat_label],
        status=status_filter,
    )

    left, right = st.columns([1.45, 1.0])
    with left:
        if not rows:
            st.markdown("##### 📋 검색 결과 (총 0건)")
            st.info("조건에 일치하는 자원이 없습니다.")
            return

        h_col, p_col = st.columns([2.4, 1.0])
        h_col.markdown(f"##### 📋 검색 결과 (총 {len(rows)}건)")
        page_size = p_col.selectbox("페이지당", [5, 10, 20], index=1, key="res_page_size")
        page_rows, cur_page, total_pages = _paginate(rows, "res_page_num", page_size)

        table_df = pd.DataFrame(
            [
                {
                    "자원ID": r["resource_id"],
                    "코드": r["resource_code"],
                    "자원명": r["resource_name"],
                    "분류": r["category_name"],
                    "위치": r["location"],
                    "정원/수량": r["capacity"],
                    "예약건": r["active_reservation_count"],
                    "상태": r["status"],
                }
                for r in page_rows
            ]
        )

        event = st.dataframe(
            table_df,
            width="stretch",
            hide_index=True,
            on_select="rerun",
            selection_mode="single-row",
            key="res_table_select",
        )
        if event.selection and event.selection.rows:
            picked_idx = event.selection.rows[0]
            st.session_state["selected_resource_id"] = page_rows[picked_idx]["resource_id"]

        nav1, nav2, nav3 = st.columns([1, 2, 1])
        if nav1.button("이전", key="res_prev", disabled=cur_page <= 1):
            st.session_state["res_page_num"] -= 1
            st.rerun()
        nav2.markdown(
            f"<div style='text-align:center; padding-top:6px;'>{cur_page} / {total_pages} 페이지</div>",
            unsafe_allow_html=True,
        )
        if nav3.button("다음", key="res_next", disabled=cur_page >= total_pages):
            st.session_state["res_page_num"] += 1
            st.rerun()

        # Explicit fallback selector synced with selection state
        id_map = {r["resource_id"]: r for r in rows}
        all_ids = list(id_map.keys())
        default_idx = (
            all_ids.index(st.session_state["selected_resource_id"])
            if st.session_state["selected_resource_id"] in id_map
            else 0
        )
        chosen_id = st.selectbox(
            "상세 조회할 자원 선택",
            options=all_ids,
            index=default_idx,
            format_func=lambda rid: f"[{id_map[rid]['resource_code']}] {id_map[rid]['resource_name']}",
            key="res_detail_picker",
        )
        st.session_state["selected_resource_id"] = chosen_id

    with right:
        selected_id = st.session_state["selected_resource_id"] or rows[0]["resource_id"]
        selected = next((r for r in rows if r["resource_id"] == selected_id), rows[0])
        st.session_state["selected_resource_id"] = selected["resource_id"]

        with st.container(border=True):
            st.markdown("##### 📄 선택한 자원 상세 정보")
            badge_cls = "badge-ok" if selected["status"] == "사용가능" else "badge-warn"
            desc_text = selected["description"] or "등록된 상세 설명이 없습니다."
            st.markdown(
                f"""
                <table style="width:100%; border-collapse:collapse; font-size:0.9rem;">
                    <tr><td style="padding:5px 8px; color:#475569; white-space:nowrap; width:110px;"><b>자원ID</b></td><td style="padding:5px 8px;"><code>{selected['resource_id']}</code></td></tr>
                    <tr><td style="padding:5px 8px; color:#475569; white-space:nowrap;"><b>자원코드</b></td><td style="padding:5px 8px;"><code>{selected['resource_code']}</code></td></tr>
                    <tr><td style="padding:5px 8px; color:#475569; white-space:nowrap;"><b>자원명</b></td><td style="padding:5px 8px;"><b>{selected['resource_name']}</b></td></tr>
                    <tr><td style="padding:5px 8px; color:#475569; white-space:nowrap;"><b>분류</b></td><td style="padding:5px 8px;">{selected['category_name']}</td></tr>
                    <tr><td style="padding:5px 8px; color:#475569; white-space:nowrap;"><b>위치</b></td><td style="padding:5px 8px;">{selected['location']}</td></tr>
                    <tr><td style="padding:5px 8px; color:#475569; white-space:nowrap;"><b>수용인원/수량</b></td><td style="padding:5px 8px;">{selected['capacity']}</td></tr>
                    <tr><td style="padding:5px 8px; color:#475569; white-space:nowrap;"><b>상태</b></td><td style="padding:5px 8px;"><span class="{badge_cls}">{selected['status']}</span></td></tr>
                </table>
                <div style="margin-top:8px; font-size:0.85rem; color:#475569;">설명: {desc_text}</div>
                """,
                unsafe_allow_html=True,
            )

        with st.container(border=True):
            st.markdown("##### 📅 해당 자원 최근 예약 내역")
            rsv_list = get_reservations_for_resource(selected["resource_id"], limit=5)
            if rsv_list:
                rows_html = "".join(
                    f"<tr>"
                    f"<td style='padding:4px 4px; white-space:nowrap;'>{str(x['reserve_date'])[2:]}</td>"
                    f"<td style='padding:4px 4px; white-space:nowrap;'>{x['start_time_str']}~{x['end_time_str']}</td>"
                    f"<td style='padding:4px 4px; white-space:nowrap;'>{x['member_name']}</td>"
                    f"<td style='padding:4px 4px; white-space:nowrap;'>{x['status']}</td>"
                    f"</tr>"
                    for x in rsv_list
                )
                st.markdown(
                    f"<table style='width:100%; border-collapse:collapse; font-size:0.79rem;'>"
                    f"<thead><tr style='border-bottom:1px solid #E2E8F0; color:#475569; text-align:left;'>"
                    f"<th style='padding:4px 4px;'>일자</th><th style='padding:4px 4px;'>시간</th>"
                    f"<th style='padding:4px 4px;'>예약자</th><th style='padding:4px 4px;'>상태</th>"
                    f"</tr></thead><tbody>{rows_html}</tbody></table>",
                    unsafe_allow_html=True,
                )
            else:
                st.caption("아직 등록된 예약 이력이 없습니다.")

        with st.container(border=True):
            st.markdown("##### 🔗 동일 분류 관련 자원")
            related = get_related_resources(
                selected["category_id"], selected["resource_id"], limit=4
            )
            if related:
                rel_html = "".join(
                    f"<tr>"
                    f"<td style='padding:4px 6px; white-space:nowrap;'><code>{x['resource_code']}</code></td>"
                    f"<td style='padding:4px 6px;'>{x['resource_name']}</td>"
                    f"<td style='padding:4px 6px; white-space:nowrap;'>{x['status']}</td>"
                    f"</tr>"
                    for x in related
                )
                st.markdown(
                    f"<table style='width:100%; border-collapse:collapse; font-size:0.84rem;'>"
                    f"<thead><tr style='border-bottom:1px solid #E2E8F0; color:#475569; text-align:left;'>"
                    f"<th style='padding:4px 6px;'>코드</th><th style='padding:4px 6px;'>자원명</th>"
                    f"<th style='padding:4px 6px;'>상태</th>"
                    f"</tr></thead><tbody>{rel_html}</tbody></table>",
                    unsafe_allow_html=True,
                )
            else:
                st.caption("동일 분류의 다른 자원이 없습니다.")


def _render_search_reservations_tab() -> None:
    with st.container(border=True):
        st.markdown("**🔍 예약 검색 조건**")
        c1, c2, c3, c4, c5 = st.columns([2.0, 1.0, 1.0, 1.1, 0.95])
        kw = c1.text_input(
            "검색 키워드", placeholder="자원명, 예약자, 학번, 이용목적", key="rsv_kw"
        )
        by = c2.selectbox("검색 기준", ["전체", "자원명", "예약자", "이용목적"], key="rsv_by")
        status_f = c3.selectbox(
            "예약 상태", ["전체", *VALID_RESERVATION_STATUSES], key="rsv_status_f"
        )
        use_date = c4.checkbox("특정 날짜만 보기", key="rsv_use_date")
        date_val = c4.date_input("이용 일자", value=date.today(), disabled=not use_date, key="rsv_date_f")
        c5.markdown("<div style='height:28px'></div>", unsafe_allow_html=True)
        if c5.button("검색", key="rsv_search_btn", width="stretch", type="primary"):
            st.session_state["rsv_page_num"] = 1

    rows = search_reservations(
        keyword=kw,
        search_by=by,
        status=status_f,
        reserve_date=date_val if use_date else None,
    )

    st.markdown(f"##### 📋 예약 목록 (총 {len(rows)}건)")
    if not rows:
        st.info("조건에 일치하는 예약 내역이 없습니다.")
        return

    page_size = st.selectbox("페이지당 건수", [5, 10, 20], index=1, key="rsv_page_size")
    page_rows, cur_page, total_pages = _paginate(rows, "rsv_page_num", page_size)

    df = pd.DataFrame(
        [
            {
                "예약ID": r["reservation_id"],
                "이용일자": str(r["reserve_date"]),
                "시간": f"{r['start_time_str']}~{r['end_time_str']}",
                "코드": r["resource_code"],
                "자원명": r["resource_name"],
                "예약자": r["member_name"],
                "학번": r["student_no"],
                "이용목적": r["purpose"],
                "상태": r["status"],
            }
            for r in page_rows
        ]
    )
    st.dataframe(df, width="stretch", hide_index=True)

    nav1, nav2, nav3 = st.columns([1, 2, 1])
    if nav1.button("이전", key="rsv_prev", disabled=cur_page <= 1):
        st.session_state["rsv_page_num"] -= 1
        st.rerun()
    nav2.markdown(
        f"<div style='text-align:center; padding-top:6px;'>{cur_page} / {total_pages} 페이지</div>",
        unsafe_allow_html=True,
    )
    if nav3.button("다음", key="rsv_next", disabled=cur_page >= total_pages):
        st.session_state["rsv_page_num"] += 1
        st.rerun()


def _render_search_members_tab() -> None:
    all_members = search_members()
    departments = ["전체"] + sorted({m["department"] for m in all_members})

    with st.container(border=True):
        c1, c2 = st.columns([2.2, 1.2])
        kw = c1.text_input("회원 검색", placeholder="학번, 이름, 학과, 이메일", key="mem_kw")
        dept = c2.selectbox("학과/소속", departments, key="mem_dept")

    rows = search_members(keyword=kw, department=dept)
    st.markdown(f"##### 👥 등록 이용자 목록 (총 {len(rows)}명)")
    if not rows:
        st.info("조건에 일치하는 회원이 없습니다.")
        return

    df = pd.DataFrame(
        [
            {
                "회원ID": m["member_id"],
                "학번": m["student_no"],
                "이름": m["name"],
                "학과": m["department"],
                "이메일": m["email"],
                "연락처": m["phone"],
                "예약건수": m["reservation_count"],
            }
            for m in rows
        ]
    )
    st.dataframe(df, width="stretch", hide_index=True)


def _render_search_page() -> None:
    st.subheader("🔍 데이터 조회 및 조건 검색")
    t1, t2, t3 = st.tabs(["🏢 스터디룸·기자재 조회", "📅 예약 내역 조회", "👥 이용자(회원) 조회"])
    with t1:
        _render_search_resources_tab()
    with t2:
        _render_search_reservations_tab()
    with t3:
        _render_search_members_tab()


def _render_create_page() -> None:
    st.subheader("➕ 신규 데이터 등록")
    mode = st.radio(
        "등록 대상 선택",
        ["예약", "자원", "회원"],
        index=["예약", "자원", "회원"].index(
            st.session_state.get("crud_subtab", "예약")
            if st.session_state.get("crud_subtab") in ("예약", "자원", "회원")
            else "예약"
        ),
        format_func=lambda x: {"예약": "📅 신규 예약 등록", "자원": "🏢 신규 자원 등록", "회원": "👤 신규 회원 등록"}[x],
        horizontal=True,
        key="create_mode_radio",
    )
    st.session_state["crud_subtab"] = mode

    if mode == "예약":
        members = search_members()
        resources = search_resources()
        if not members or not resources:
            st.warning("예약을 등록하려면 최소 1명 이상의 회원과 1개 이상의 자원이 필요합니다.")
        else:
            with st.form("create_reservation_form"):
                c1, c2 = st.columns(2)
                member_id = c1.selectbox(
                    "예약자(회원) 선택",
                    options=[m["member_id"] for m in members],
                    format_func=lambda mid: next(
                        f"{m['name']} ({m['student_no']} / {m['department']})"
                        for m in members
                        if m["member_id"] == mid
                    ),
                )
                resource_id = c2.selectbox(
                    "이용 자원 선택",
                    options=[r["resource_id"] for r in resources],
                    format_func=lambda rid: next(
                        f"[{r['resource_code']}] {r['resource_name']} ({r['status']})"
                        for r in resources
                        if r["resource_id"] == rid
                    ),
                )
                d1, d2, d3 = st.columns(3)
                r_date = d1.date_input("이용 일자", value=date.today())
                s_time = d2.time_input("시작 시각", value=time(10, 0))
                e_time = d3.time_input("종료 시각", value=time(12, 0))
                purpose = st.text_input("이용 목적", placeholder="예: 데이터베이스 팀 프로젝트 회의")
                submitted = st.form_submit_button("예약 등록하기", type="primary", width="stretch")

                if submitted:
                    try:
                        new_id = create_reservation(
                            member_id=member_id,
                            resource_id=resource_id,
                            reserve_date=r_date,
                            start_time=s_time,
                            end_time=e_time,
                            purpose=purpose,
                        )
                        st.success(f"예약이 성공적으로 등록되었습니다! (예약ID: {new_id})")
                    except DomainError as exc:
                        st.error(str(exc))

    elif mode == "자원":
        categories = list_categories()
        with st.form("create_resource_form"):
            c1, c2 = st.columns(2)
            cat_id = c1.selectbox(
                "자원 분류",
                options=[c["category_id"] for c in categories],
                format_func=lambda cid: next(
                    c["category_name"] for c in categories if c["category_id"] == cid
                ),
            )
            r_code = c2.text_input("자원 코드 (예: SR-401)", placeholder="SR-401")
            c3, c4 = st.columns(2)
            r_name = c3.text_input("자원명", placeholder="예: 공과대학 스터디룸 C")
            loc = c4.text_input("위치/보관 장소", placeholder="예: 공과대학 4층 401호")
            c5, c6 = st.columns(2)
            cap = c5.number_input("수용 인원 / 보유 수량", min_value=1, max_value=200, value=4)
            r_status = c6.selectbox("상태", list(VALID_RESOURCE_STATUSES))
            desc = st.text_area("상세 설명", placeholder="구비 장비 및 이용 안내 사항")
            submitted = st.form_submit_button("자원 등록하기", type="primary", width="stretch")

            if submitted:
                try:
                    new_id = create_resource(
                        category_id=cat_id,
                        resource_code=r_code,
                        resource_name=r_name,
                        location=loc,
                        capacity=int(cap),
                        status=r_status,
                        description=desc,
                    )
                    st.success(f"새 자원이 등록되었습니다! (자원ID: {new_id})")
                except DomainError as exc:
                    st.error(str(exc))

    else:
        with st.form("create_member_form"):
            c1, c2 = st.columns(2)
            sno = c1.text_input("학번", placeholder="2025108001")
            m_name = c2.text_input("이름", placeholder="홍길동")
            c3, c4 = st.columns(2)
            dept = c3.text_input("학과/소속", placeholder="컴퓨터공학과")
            phone = c4.text_input("연락처", placeholder="010-1234-5678")
            email = st.text_input("이메일", placeholder="hong@campus.ac.kr")
            submitted = st.form_submit_button("회원 등록하기", type="primary", width="stretch")

            if submitted:
                try:
                    new_id = create_member(sno, m_name, dept, email, phone)
                    st.success(f"회원이 등록되었습니다! (회원ID: {new_id})")
                except DomainError as exc:
                    st.error(str(exc))


def _render_update_page() -> None:
    st.subheader("✏️ 기존 데이터 수정")
    mode = st.radio(
        "수정 대상 선택",
        ["예약", "자원", "회원"],
        index=["예약", "자원", "회원"].index(
            st.session_state.get("crud_subtab", "예약")
            if st.session_state.get("crud_subtab") in ("예약", "자원", "회원")
            else "예약"
        ),
        format_func=lambda x: {"예약": "📅 예약 정보 수정", "자원": "🏢 자원 정보 수정", "회원": "👤 회원 정보 수정"}[x],
        horizontal=True,
        key="update_mode_radio",
    )
    st.session_state["crud_subtab"] = mode

    if mode == "예약":
        reservations = search_reservations()
        members = search_members()
        resources = search_resources()
        if not reservations:
            st.info("수정할 예약 내역이 없습니다.")
        else:
            rsv_map = {r["reservation_id"]: r for r in reservations}
            sel_id = st.selectbox(
                "수정할 예약 선택",
                options=list(rsv_map.keys()),
                format_func=lambda rid: (
                    f"[#{rid}] {rsv_map[rid]['reserve_date']} "
                    f"{rsv_map[rid]['start_time_str']}~{rsv_map[rid]['end_time_str']} | "
                    f"{rsv_map[rid]['resource_name']} - {rsv_map[rid]['member_name']} ({rsv_map[rid]['status']})"
                ),
                key="edit_rsv_picker",
            )
            cur = rsv_map[sel_id]
            mem_ids = [m["member_id"] for m in members]
            res_ids = [r["resource_id"] for r in resources]

            with st.form(f"edit_reservation_form_{sel_id}"):
                c1, c2 = st.columns(2)
                member_id = c1.selectbox(
                    "예약자",
                    options=mem_ids,
                    index=mem_ids.index(cur["member_id"]),
                    format_func=lambda mid: next(
                        f"{m['name']} ({m['student_no']})" for m in members if m["member_id"] == mid
                    ),
                )
                resource_id = c2.selectbox(
                    "이용 자원",
                    options=res_ids,
                    index=res_ids.index(cur["resource_id"]),
                    format_func=lambda rid: next(
                        f"[{r['resource_code']}] {r['resource_name']}"
                        for r in resources
                        if r["resource_id"] == rid
                    ),
                )
                d1, d2, d3, d4 = st.columns(4)
                r_date = d1.date_input("이용 일자", value=cur["reserve_date"])
                s_time = d2.time_input("시작 시각", value=cur["start_time_obj"])
                e_time = d3.time_input("종료 시각", value=cur["end_time_obj"])
                r_status = d4.selectbox(
                    "예약 상태",
                    options=list(VALID_RESERVATION_STATUSES),
                    index=list(VALID_RESERVATION_STATUSES).index(cur["status"]),
                )
                purpose = st.text_input("이용 목적", value=cur["purpose"])
                submitted = st.form_submit_button("예약 변경사항 저장", type="primary", width="stretch")

                if submitted:
                    try:
                        update_reservation(
                            reservation_id=sel_id,
                            member_id=member_id,
                            resource_id=resource_id,
                            reserve_date=r_date,
                            start_time=s_time,
                            end_time=e_time,
                            purpose=purpose,
                            status=r_status,
                        )
                        st.success("예약 정보가 수정되었습니다!")
                    except DomainError as exc:
                        st.error(str(exc))

    elif mode == "자원":
        resources = search_resources()
        categories = list_categories()
        if not resources:
            st.info("수정할 자원이 없습니다.")
        else:
            res_map = {r["resource_id"]: r for r in resources}
            all_ids = list(res_map.keys())
            default_idx = (
                all_ids.index(st.session_state["selected_resource_id"])
                if st.session_state["selected_resource_id"] in res_map
                else 0
            )
            sel_id = st.selectbox(
                "수정할 자원 선택",
                options=all_ids,
                index=default_idx,
                format_func=lambda rid: f"[{res_map[rid]['resource_code']}] {res_map[rid]['resource_name']}",
                key="edit_res_picker",
            )
            cur = res_map[sel_id]
            cat_ids = [c["category_id"] for c in categories]

            with st.form(f"edit_resource_form_{sel_id}"):
                c1, c2 = st.columns(2)
                cat_id = c1.selectbox(
                    "분류",
                    options=cat_ids,
                    index=cat_ids.index(cur["category_id"]),
                    format_func=lambda cid: next(
                        c["category_name"] for c in categories if c["category_id"] == cid
                    ),
                )
                r_code = c2.text_input("자원 코드", value=cur["resource_code"])
                c3, c4 = st.columns(2)
                r_name = c3.text_input("자원명", value=cur["resource_name"])
                loc = c4.text_input("위치", value=cur["location"])
                c5, c6 = st.columns(2)
                cap = c5.number_input(
                    "수용 인원/수량", min_value=1, max_value=200, value=int(cur["capacity"])
                )
                r_status = c6.selectbox(
                    "상태",
                    options=list(VALID_RESOURCE_STATUSES),
                    index=list(VALID_RESOURCE_STATUSES).index(cur["status"]),
                )
                desc = st.text_area("상세 설명", value=cur["description"] or "")
                submitted = st.form_submit_button("자원 변경사항 저장", type="primary", width="stretch")

                if submitted:
                    try:
                        update_resource(
                            resource_id=sel_id,
                            category_id=cat_id,
                            resource_code=r_code,
                            resource_name=r_name,
                            location=loc,
                            capacity=int(cap),
                            status=r_status,
                            description=desc,
                        )
                        st.success("자원 정보가 수정되었습니다!")
                    except DomainError as exc:
                        st.error(str(exc))

    else:
        members = search_members()
        if not members:
            st.info("수정할 회원이 없습니다.")
        else:
            mem_map = {m["member_id"]: m for m in members}
            sel_id = st.selectbox(
                "수정할 회원 선택",
                options=list(mem_map.keys()),
                format_func=lambda mid: f"{mem_map[mid]['name']} ({mem_map[mid]['student_no']})",
                key="edit_mem_picker",
            )
            cur = mem_map[sel_id]
            with st.form(f"edit_member_form_{sel_id}"):
                c1, c2 = st.columns(2)
                sno = c1.text_input("학번", value=cur["student_no"])
                m_name = c2.text_input("이름", value=cur["name"])
                c3, c4 = st.columns(2)
                dept = c3.text_input("학과/소속", value=cur["department"])
                phone = c4.text_input("연락처", value=cur["phone"])
                email = st.text_input("이메일", value=cur["email"])
                submitted = st.form_submit_button("회원 변경사항 저장", type="primary", width="stretch")

                if submitted:
                    try:
                        update_member(sel_id, sno, m_name, dept, email, phone)
                        st.success("회원 정보가 수정되었습니다!")
                    except DomainError as exc:
                        st.error(str(exc))


def _render_delete_page() -> None:
    st.subheader("🗑️ 데이터 삭제 및 무결성 관리")
    mode = st.radio(
        "삭제 대상 선택",
        ["예약", "자원", "회원"],
        index=["예약", "자원", "회원"].index(
            st.session_state.get("crud_subtab", "예약")
            if st.session_state.get("crud_subtab") in ("예약", "자원", "회원")
            else "예약"
        ),
        format_func=lambda x: {"예약": "📅 예약 삭제", "자원": "🏢 자원 삭제", "회원": "👤 회원 삭제"}[x],
        horizontal=True,
        key="delete_mode_radio",
    )
    st.session_state["crud_subtab"] = mode

    if mode == "예약":
        reservations = search_reservations()
        if not reservations:
            st.info("삭제할 예약 내역이 없습니다.")
        else:
            rsv_map = {r["reservation_id"]: r for r in reservations}
            sel_id = st.selectbox(
                "삭제할 예약 선택",
                options=list(rsv_map.keys()),
                format_func=lambda rid: (
                    f"[#{rid}] {rsv_map[rid]['reserve_date']} "
                    f"{rsv_map[rid]['start_time_str']}~{rsv_map[rid]['end_time_str']} | "
                    f"{rsv_map[rid]['resource_name']} - {rsv_map[rid]['member_name']}"
                ),
                key="del_rsv_picker",
            )
            cur = rsv_map[sel_id]
            st.warning(
                f"⚠️ **선택한 예약(#{sel_id})을 삭제하시겠습니까?**\n\n"
                f"- 자원: **{cur['resource_name']}** ({cur['resource_code']})\n"
                f"- 예약자: {cur['member_name']} ({cur['student_no']})\n"
                f"- 일시: {cur['reserve_date']} {cur['start_time_str']}~{cur['end_time_str']}\n"
                f"- 상태: {cur['status']}"
            )
            confirm = st.checkbox("삭제 대상 정보를 확인했으며 영구 삭제에 동의합니다.", key="del_rsv_confirm")
            if st.button("예약 삭제하기", type="primary", disabled=not confirm, key="del_rsv_btn"):
                try:
                    delete_reservation(sel_id)
                    st.success(f"예약(#{sel_id})이 삭제되었습니다.")
                    st.rerun()
                except DomainError as exc:
                    st.error(str(exc))

    elif mode == "자원":
        resources = search_resources()
        if not resources:
            st.info("삭제할 자원이 없습니다.")
        else:
            res_map = {r["resource_id"]: r for r in resources}
            sel_id = st.selectbox(
                "삭제할 자원 선택",
                options=list(res_map.keys()),
                format_func=lambda rid: f"[{res_map[rid]['resource_code']}] {res_map[rid]['resource_name']}",
                key="del_res_picker",
            )
            cur = res_map[sel_id]
            st.warning(
                f"⚠️ **선택한 자원(`{cur['resource_code']} - {cur['resource_name']}`)을 삭제하시겠습니까?**\n\n"
                "외래키 무결성 제약(`ON DELETE RESTRICT`)에 따라 예약 이력이 연결된 자원은 삭제가 차단됩니다."
            )
            confirm = st.checkbox("자원 삭제 내용을 확인했습니다.", key="del_res_confirm")
            if st.button("자원 삭제하기", type="primary", disabled=not confirm, key="del_res_btn"):
                try:
                    delete_resource(sel_id)
                    st.success(f"자원({cur['resource_name']})이 삭제되었습니다.")
                    st.rerun()
                except DomainError as exc:
                    st.error(str(exc))

    else:
        members = search_members()
        if not members:
            st.info("삭제할 회원이 없습니다.")
        else:
            mem_map = {m["member_id"]: m for m in members}
            sel_id = st.selectbox(
                "삭제할 회원 선택",
                options=list(mem_map.keys()),
                format_func=lambda mid: f"{mem_map[mid]['name']} ({mem_map[mid]['student_no']})",
                key="del_mem_picker",
            )
            cur = mem_map[sel_id]
            st.warning(
                f"⚠️ **선택한 회원(`{cur['name']} / {cur['student_no']}`)을 삭제하시겠습니까?**\n\n"
                "예약 기록이 존재하는 회원은 참조 무결성 보호를 위해 삭제할 수 없습니다."
            )
            confirm = st.checkbox("회원 삭제 내용을 확인했습니다.", key="del_mem_confirm")
            if st.button("회원 삭제하기", type="primary", disabled=not confirm, key="del_mem_btn"):
                try:
                    delete_member(sel_id)
                    st.success(f"회원({cur['name']})이 삭제되었습니다.")
                    st.rerun()
                except DomainError as exc:
                    st.error(str(exc))


def _render_about_page(stats: dict[str, Any]) -> None:
    st.subheader("ℹ️ 시스템 및 데이터베이스 설계 소개")
    c1, c2 = st.columns(2)
    with c1:
        with st.container(border=True):
            st.markdown("##### 🏗️ 아키텍처 및 기술 스택")
            st.markdown(
                """
                - **AI 개발 도구**: Antigravity 2.0
                - **웹 프레임워크**: Streamlit (Python 3.12)
                - **클라우드 데이터베이스**: TiDB Cloud Serverless (MySQL 호환, TLS/SSL 연결)
                - **배포 환경**: Streamlit Community Cloud (GitHub 연동)
                """
            )
        with st.container(border=True):
            st.markdown("##### 🔐 데이터 무결성 및 검증 규칙")
            st.markdown(
                """
                1. **정규화 (3NF)**: 분류(`categories`), 자원(`resources`), 이용자(`members`), 예약(`reservations`) 4개 테이블 분리
                2. **외래키(FK) 1:N 관계**:
                   - `categories (1) : resources (N)`
                   - `resources (1) : reservations (N)`
                   - `members (1) : reservations (N)`
                3. **중복 예약 방지**: 동일 자원·날짜의 겹치는 시간대(`예약완료`/`이용중`) 차단
                4. **참조 무결성 보호**: 예약 이력이 연결된 자원/회원 삭제 시 `ON DELETE RESTRICT` 및 사전 검증
                """
            )

    with c2:
        with st.container(border=True):
            st.markdown("##### 📊 실시간 TiDB 테이블 레코드 수")
            summary_df = pd.DataFrame(
                [
                    {"테이블명": "categories (자원 분류)", "레코드 수": len(list_categories())},
                    {"테이블명": "resources (스터디룸·기자재)", "레코드 수": stats["total_resources"]},
                    {"테이블명": "members (이용자/학생)", "레코드 수": stats["total_members"]},
                    {"테이블명": "reservations (예약 내역)", "레코드 수": stats["total_reservations"]},
                ]
            )
            st.dataframe(summary_df, width="stretch", hide_index=True)


def main() -> None:
    _init_session_state()

    db_error: str | None = None
    try:
        ensure_db_ready()
        stats = get_dashboard_stats()
    except Exception as exc:
        db_error = str(exc)
        stats = {
            "total_resources": 0,
            "available_resources": 0,
            "maintenance_resources": 0,
            "total_members": 0,
            "total_reservations": 0,
            "active_reservations": 0,
            "in_use_reservations": 0,
            "category_breakdown": [],
            "status_breakdown": {},
        }

    _render_header_and_sidebar(db_error)

    if db_error:
        st.error(f"데이터베이스 연결에 실패했습니다: {db_error}")
        st.info("`.streamlit/secrets.toml` 또는 Streamlit Cloud Secrets 설정을 확인해 주세요.")
        return

    page = st.session_state["page"]
    if page == "홈":
        _render_home_page(stats)
    elif page == "조회":
        _render_search_page()
    elif page == "등록":
        _render_create_page()
    elif page == "수정":
        _render_update_page()
    elif page == "삭제":
        _render_delete_page()
    elif page == "소개":
        _render_about_page(stats)

    _render_bottom_stats_and_actions(stats)


if __name__ == "__main__":
    main()
