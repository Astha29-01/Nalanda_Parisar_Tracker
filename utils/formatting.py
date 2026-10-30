from pathlib import Path
import streamlit as st
import base64


def load_css(css_file):

    css = Path(css_file).read_text(
        encoding="utf-8"
    )

    st.markdown(
        f"<style>{css}</style>",
        unsafe_allow_html=True
    )


def get_base64_image(image_path):

    with open(image_path, "rb") as image:

        return base64.b64encode(
            image.read()
        ).decode("utf-8")