import streamlit as st

def render_header():

    col1,col2,col3 = st.columns([1,6,1])

    with col1:
        st.image("assets/cg_logo.png", width=90)

    with col2:
        st.title("Nalanda Parisar Monitoring Platform")
        st.caption(
            "Urban Administration & Development Department"
        )

    with col3:
        st.image("assets/nalanda.png", width=90)