"""Светлая и тёмная тема в стиле исходного HDFS Drive."""

from __future__ import annotations

import streamlit as st


def apply_theme(dark: bool) -> None:
    colors = (
        {
            "bg": "#101214",
            "surface": "#1f1f1f",
            "sidebar": "#151719",
            "text": "#e3e3e3",
            "muted": "#a8c7fa",
            "border": "#444746",
            "hover": "#2c2e30",
            "accent": "#8ab4f8",
        }
        if dark
        else {
            "bg": "#f7f9fc",
            "surface": "#ffffff",
            "sidebar": "#f7f9fc",
            "text": "#1f1f1f",
            "muted": "#5f6368",
            "border": "#e1e5ea",
            "hover": "#f0f4f9",
            "accent": "#0b57d0",
        }
    )
    st.markdown(
        f"""
        <style>
        :root {{ color-scheme: {'dark' if dark else 'light'}; }}
        html, body, .stApp, [data-testid="stAppViewContainer"] {{
            background: {colors['bg']} !important; color: {colors['text']} !important;
        }}
        [data-testid="stSidebar"] {{
            background: {colors['sidebar']} !important;
            border-right: 1px solid {colors['border']};
        }}
        [data-testid="stHeader"] {{ background: transparent !important; }}
        [data-testid="stMarkdownContainer"], [data-testid="stWidgetLabel"] {{
            color: {colors['text']} !important;
        }}
        [data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p {{
            color: {colors['muted']} !important;
        }}
        .monitor-brand {{
            display: flex; align-items: center; gap: .75rem; margin: .2rem 0 1.2rem;
            font-size: 1.28rem; font-weight: 600; color: {colors['text']};
        }}
        .monitor-mark {{
            width: 28px; height: 28px; border-radius: 8px;
            background: conic-gradient(from 30deg, #34a853 0 25%, #4285f4 0 50%,
                        #ea4335 0 75%, #fbbc04 0);
            box-shadow: inset 0 0 0 7px {colors['sidebar']};
        }}
        .readonly-note {{
            border-radius: 12px; padding: .7rem .8rem; margin-top: .8rem;
            color: {colors['muted']}; background: {colors['hover']}; font-size: .8rem;
        }}
        .test-pill {{
            display: inline-block; padding: .2rem .55rem; border-radius: 999px;
            background: #e6f4ea; color: #137333; font-size: .75rem; font-weight: 700;
        }}
        [data-testid="stMetric"] {{
            padding: .95rem 1rem; border: 1px solid {colors['border']};
            border-radius: 16px; background: {colors['surface']}; min-height: 122px;
        }}
        [data-testid="stMetricValue"] {{ font-size: 1.65rem !important; }}
        [data-testid="stVerticalBlockBorderWrapper"] {{
            border-color: {colors['border']} !important; border-radius: 16px !important;
            background: {colors['surface']} !important;
        }}
        .stButton > button {{
            border-radius: 18px !important; border: 1px solid {colors['border']} !important;
            color: {colors['text']} !important; background: {colors['surface']} !important;
        }}
        .stButton > button:hover {{
            border-color: {colors['accent']} !important; background: {colors['hover']} !important;
        }}
        [data-testid="stTextInput"] [data-baseweb="input"] {{
            border-radius: 24px !important; background: {colors['surface']} !important;
            border-color: {colors['border']} !important;
        }}
        [data-testid="stDataFrame"] {{
            border: 1px solid {colors['border']}; border-radius: 12px; overflow: hidden;
        }}
        [data-baseweb="tab-list"] {{ gap: .5rem; }}
        [data-baseweb="tab"] {{
            border-radius: 12px 12px 0 0; color: {colors['text']} !important;
        }}
        hr {{ border-color: {colors['border']} !important; }}
        </style>
        """,
        unsafe_allow_html=True,
    )
