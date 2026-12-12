"""各阶段视图共享的紧凑标题条渲染辅助函数。"""

from __future__ import annotations

import streamlit as st


def render_strip(left_html: str, right_html: str = "") -> None:
    """渲染紧凑的数据视图顶部说明条。"""
    right_part = f"<span>{right_html}</span>" if right_html else ""
    st.markdown(
        f'<div class="section-strip"><span>{left_html}</span>{right_part}</div>',
        unsafe_allow_html=True,
    )
