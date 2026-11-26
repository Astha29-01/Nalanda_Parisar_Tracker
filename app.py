import streamlit as st

from config import page_config

from utils.formatting import load_css

from components.login import (
    login_page,
    logout_button
)

# ==========================================
# PAGE CONFIGURATION
# ==========================================

page_config()

load_css(
    "styles/dashboard.css"
)

def clear_project_dialog_state():
    dialog_state_keys = [
        "project_management_menu_open",
        "pending_management_action",
        "photo_management_enabled",
        "project_table_dialog_open",
        "reopen_previous_table",
        "progress_management_action",
        "financial_management_action",
        "project_information_management_action"
    ]

    for state_key in dialog_state_keys:
        st.session_state.pop(
            state_key,
            None
        )
# ==========================================
# SESSION STATE DEFAULTS
# ==========================================

session_defaults = {
    "logged_in": False,
    "username": None,
    "role": None,
    "can_edit": False,
    "selected_project": None,
    "selected_project_division": None,
    "selected_project_capacity": None
}
if "current_page" not in st.session_state:
    st.session_state["current_page"] = "dashboard"
for key, default_value in (
    session_defaults.items()
):
    if key not in st.session_state:
        st.session_state[
            key
        ] = default_value

# Apply chatbot navigation before the sidebar radio is created so Streamlit
# sees the requested destination on the next rerun.
chat_navigation_request = st.session_state.pop(
    "chat_navigation_request",
    None
)
if chat_navigation_request == "dashboard":
    st.session_state["current_page"] = "dashboard"
    st.session_state["main_navigation"] = "Dashboard"
elif chat_navigation_request == "admin":
    if str(st.session_state.get("role", "")).strip().casefold() == "admin":
        st.session_state["current_page"] = "admin"
        st.session_state["main_navigation"] = "Dashboard"
elif chat_navigation_request == "users":
    if str(st.session_state.get("role", "")).strip().casefold() == "admin":
        st.session_state["current_page"] = "dashboard"
        st.session_state["main_navigation"] = "Users"


# ==========================================
# LOGIN PAGE
# ==========================================

if not bool(
    st.session_state.get(
        "logged_in",
        False
    )
):
    login_page()

    st.stop()


# ==========================================
# AUTHENTICATED USER
# ==========================================

role = str(
    st.session_state.get(
        "role",
        "user"
    )
    or "user"
).strip().casefold()

username = str(
    st.session_state.get(
        "username",
        ""
    )
    or ""
).strip()

is_admin = (
    role == "admin"
)


# ==========================================
# SIDEBAR NAVIGATION
# ==========================================

with st.sidebar:
    st.markdown(
        (
            '<div class="sidebar-brand">'
            'Nalanda Parisar'
            '</div>'
        ),
        unsafe_allow_html=True
    )

    if username:
        st.caption(
            (
                f"Signed in as: "
                f"{username}"
            )
        )

    if is_admin:
        navigation_options = [
            "Dashboard",
            "Users"
        ]

    else:
        navigation_options = [
            "Dashboard"
        ]

    current_navigation = (
        st.session_state.get(
            "main_navigation"
        )
    )

    if (
        current_navigation
        not in navigation_options
    ):
        st.session_state[
            "main_navigation"
        ] = "Dashboard"

    page = st.radio(
        "Navigation",
        navigation_options,
        key="main_navigation"
    )

    # ==========================================
    # ADMIN / DASHBOARD ICON NAVIGATION
    # ==========================================

    current_page = st.session_state.get(
        "current_page",
        "dashboard"
    )

    if is_admin:
        if current_page == "admin":
            navigation_icon = "⌂"
            navigation_help = "Dashboard Home"
            navigation_target = "dashboard"
        else:
            navigation_icon = "⚙"
            navigation_help = "Admin Dashboard"
            navigation_target = "admin"

        if st.button(
            navigation_icon,
            key="compact_admin_navigation",
            help=navigation_help,
            width="content"
        ):
            clear_project_dialog_state()

            st.session_state[
                "current_page"
            ] = navigation_target

            st.session_state[
                "main_navigation"
            ] = "Dashboard"

            st.rerun()

    logout_button()


# ==========================================
# PAGE ROUTING
# ==========================================

if page == "Dashboard":
    current_page = st.session_state.get(
        "current_page",
        "dashboard"
    )

    current_role = str(
        st.session_state.get(
            "role",
            ""
        )
        or ""
    ).strip().casefold()


    if (
        current_page == "admin"
        and current_role == "admin"
    ):
        from components.admin_page import show_admin_page

        show_admin_page()

        # Critical:
        # Prevent dashboard and dialog code below
        # from running on the Admin page.
        st.stop()


    from components.dashboard_home import show_dashboard_home

    show_dashboard_home()

elif (
    page == "Users"
    and is_admin
):
    from components.admin_page import show_admin_page

    show_admin_page()

else:
    st.session_state[
        "main_navigation"
    ] = "Dashboard"

    st.rerun()
