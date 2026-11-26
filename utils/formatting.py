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


@st.cache_data(show_spinner=False, max_entries=16)
def _cached_base64_image(image_path, modified_time_ns):
    # Include the file timestamp in the cache key so replacing an image
    # refreshes it on the next app rerun.
    with open(image_path, "rb") as image:
        return base64.b64encode(image.read()).decode("utf-8")


def get_base64_image(image_path):
    path = Path(image_path)
    modified_time_ns = path.stat().st_mtime_ns
    return _cached_base64_image(str(path), modified_time_ns)
