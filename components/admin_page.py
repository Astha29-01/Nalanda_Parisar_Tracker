import streamlit as st
from pathlib import Path
import pandas as pd
from components.login import (
    load_users,
    save_users,
    load_login_logs
)


# ==========================================
# FILE PATHS
# ==========================================

PDF_UPLOAD_PATH = Path(
    "data/raw/nalanda_parisar.pdf"
)

PDF_EXTRACTION_STATE_FILE = Path(
    "data/processed/"
    "pdf_image_extraction_state.json"
)


# ==========================================
# ADMIN ACCESS
# ==========================================

def current_user_is_admin():
    current_role = str(
        st.session_state.get(
            "role",
            ""
        )
        or ""
    ).strip().casefold()

    return current_role == "admin"


def require_admin():
    if current_user_is_admin():
        return True

    st.error(
        "Only an Admin can access this page."
    )

    st.stop()

    return False


# ==========================================
# USER ROLE MANAGEMENT
# ==========================================

def show_user_role_management():
    if not current_user_is_admin():
        st.error(
            "Only an Admin can manage user roles."
        )
        return

    users = load_users()

    if users.empty:
        st.info(
            "No registered users were found."
        )
        return

    st.subheader(
        "User Role Management"
    )

    st.caption(
        (
            "Select a registered user and assign "
            "either the User or Admin role."
        )
    )

    username_options = (
        users["username"]
        .fillna("")
        .astype(str)
        .str.strip()
        .tolist()
    )

    username_options = [
        username
        for username in username_options
        if username
    ]

    if not username_options:
        st.info(
            "No valid user accounts were found."
        )
        return

    selected_username_value = st.selectbox(
        "Select User",
        options=username_options,
        key="admin_role_user"
    )

    selected_username = str(
        selected_username_value
        or ""
    ).strip()

    selected_mask = (
        users["username"]
        .fillna("")
        .astype(str)
        .str.strip()
        .str.casefold()
        .eq(
            selected_username.casefold()
        )
    )

    if not selected_mask.any():
        st.error(
            "The selected user was not found."
        )
        return

    selected_user = users.loc[
        selected_mask
    ].iloc[0]

    current_user_role = str(
        selected_user.get(
            "role",
            "user"
        )
        or "user"
    ).strip().casefold()

    if current_user_role not in {
        "admin",
        "user"
    }:
        current_user_role = "user"

    selected_email = str(
        selected_user.get(
            "email",
            ""
        )
        or ""
    ).strip()

    selected_phone = str(
        selected_user.get(
            "phone",
            ""
        )
        or ""
    ).strip()

    user_detail_left, user_detail_right = (
        st.columns(2)
    )

    with user_detail_left:
        st.text_input(
            "Email",
            value=selected_email,
            disabled=True,
            key=(
                "admin_selected_email_"
                f"{selected_username}"
            )
        )

    with user_detail_right:
        st.text_input(
            "Phone",
            value=selected_phone,
            disabled=True,
            key=(
                "admin_selected_phone_"
                f"{selected_username}"
            )
        )

    selected_role_value = st.selectbox(
        "Role",
        options=[
            "user",
            "admin"
        ],
        index=(
            1
            if current_user_role
            == "admin"
            else 0
        ),
        format_func=lambda role: (
            str(role).title()
        ),
        key=(
            "admin_selected_role_"
            f"{selected_username}"
        )
    )

    selected_role = str(
        selected_role_value
        or "user"
    ).strip().casefold()

    current_role_display = (
        current_user_role.title()
    )

    st.caption(
        (
            f"Current role: "
            f"{current_role_display}"
        )
    )

    if st.button(
        "Update Role",
        key="admin_update_role",
        type="primary",
        width="stretch"
    ):
        logged_in_username = str(
            st.session_state.get(
                "username",
                ""
            )
            or ""
        ).strip().casefold()

        selected_username_key = (
            selected_username.casefold()
        )

        if (
            selected_role
            == current_user_role
        ):
            st.info(
                (
                    f"{selected_username} already "
                    f"has the "
                    f"{selected_role.title()} role."
                )
            )
            return

        if (
            selected_username_key
            == logged_in_username
            and selected_role != "admin"
        ):
            st.error(
                (
                    "You cannot remove your own "
                    "Admin role while logged in."
                )
            )
            return

        users.loc[
            selected_mask,
            "role"
        ] = selected_role
        if selected_role == "user":
            users.loc[
                selected_mask,
                "can_edit"
            ] = "false"
        else:
            users.loc[
                selected_mask,
                "can_edit"
            ] = "true"

        save_users(
            users
        )

        st.session_state[
            "admin_role_update_message"
        ] = (
            f"{selected_username} is now "
            f"an {selected_role.title()}."
        )

        st.rerun()


# ==========================================
# REGISTERED USER TABLE
# ==========================================

def show_registered_users():
    if not current_user_is_admin():
        st.error(
            "Only an Admin can view registered users."
        )
        return

    users = load_users()
    login_logs = load_login_logs()

    if users.empty:
        st.info(
            "No registered users were found."
        )
        return

    st.subheader(
        "Registered Users"
    )

    display_users = users.copy()

    if login_logs.empty:
        login_summary = pd.DataFrame(
            columns=[
                "username_key",
                "Last Login",
                "Login Count"
            ]
        )

    else:
        login_logs = login_logs.copy()

        login_logs["username_key"] = (
            login_logs["username"]
            .fillna("")
            .astype(str)
            .str.strip()
            .str.casefold()
        )

        login_logs["login_at_parsed"] = (
            pd.to_datetime(
                login_logs["login_at"],
                errors="coerce"
            )
        )

        login_summary = (
            login_logs.groupby(
                "username_key",
                as_index=False
            )
            .agg(
                **{
                    "Last Login": (
                        "login_at_parsed",
                        "max"
                    ),
                    "Login Count": (
                        "username",
                        "count"
                    )
                }
            )
        )

    display_users["username_key"] = (
        display_users["username"]
        .fillna("")
        .astype(str)
        .str.strip()
        .str.casefold()
    )

    display_users = display_users.merge(
        login_summary,
        on="username_key",
        how="left"
    )

    display_users["Role"] = (
        display_users["role"]
        .fillna("user")
        .astype(str)
        .str.strip()
        .replace("", "user")
        .str.title()
    )

    display_users["Access"] = (
        display_users["active"]
        .fillna("true")
        .astype(str)
        .str.strip()
        .replace("", "true")
        .str.casefold()
        .map(
            {
                "true": "Active",
                "false": "Disabled"
            }
        )
        .fillna("Active")
    )

    display_users["Project Editing"] = (
        display_users["can_edit"]
        .fillna("false")
        .astype(str)
        .str.strip()
        .str.casefold()
        .map({
            "true": "Enabled",
            "false": "View only",
        })
        .fillna("View only")
    )
    display_users.loc[
        display_users["role"].fillna("").astype(str).str.casefold().eq("admin"),
        "Project Editing"
    ] = "Enabled (Admin)"

    display_users["Registered At"] = (
        pd.to_datetime(
            display_users["registered_at"],
            errors="coerce"
        )
        .dt.strftime(
            "%d %b %Y, %I:%M %p"
        )
        .fillna("Not recorded")
    )

    display_users["Last Login"] = (
        pd.to_datetime(
            display_users["Last Login"],
            errors="coerce"
        )
        .dt.strftime(
            "%d %b %Y, %I:%M %p"
        )
        .fillna("Never")
    )

    display_users["Login Count"] = (
        pd.to_numeric(
            display_users["Login Count"],
            errors="coerce"
        )
        .fillna(0)
        .astype(int)
    )

    display_users = display_users.rename(
        columns={
            "username": "Username",
            "email": "Email",
            "phone": "Phone"
        }
    )

    # Phone values may be numeric in some rows and strings in others. Keep
    # the whole column as text so Streamlit can serialize the table to Arrow.
    display_users["Phone"] = (
        display_users["Phone"]
        .fillna("")
        .astype(str)
    )

    st.dataframe(
        display_users[
            [
                "Username",
                "Email",
                "Phone",
                "Role",
                "Access",
                "Project Editing",
                "Registered At",
                "Last Login",
                "Login Count"
            ]
        ],
        width="stretch",
        hide_index=True
    )


# ==========================================
# PDF UPLOAD
# ==========================================

def render_pdf_upload():
    st.subheader(
        "Update Project Report PDF"
    )

    st.caption(
        (
            "Upload a new project report PDF. "
            "The existing report will be replaced."
        )
    )

    uploaded_pdf = st.file_uploader(
        "Upload Updated PDF",
        type=[
            "pdf"
        ],
        key="updated_project_pdf"
    )

    if uploaded_pdf is None:
        return

    uploaded_size_mb = (
        len(
            uploaded_pdf.getvalue()
        )
        / (
            1024
            * 1024
        )
    )

    st.caption(
        (
            f"Selected file: "
            f"{uploaded_pdf.name} | "
            f"{uploaded_size_mb:.2f} MB"
        )
    )

    confirm_pdf_replace = st.checkbox(
        (
            "I understand that this will replace "
            "the existing project PDF."
        ),
        key="confirm_pdf_replace"
    )

    if st.button(
        "Save Updated PDF",
        key="save_updated_pdf",
        type="primary",
        disabled=not confirm_pdf_replace,
        width="stretch"
    ):
        try:
            uploaded_bytes = (
                uploaded_pdf.getvalue()
            )

            if not uploaded_bytes:
                st.error(
                    "The uploaded PDF is empty."
                )
                return

            PDF_UPLOAD_PATH.parent.mkdir(
                parents=True,
                exist_ok=True
            )

            PDF_UPLOAD_PATH.write_bytes(
                uploaded_bytes
            )

            if (
                PDF_EXTRACTION_STATE_FILE.exists()
            ):
                PDF_EXTRACTION_STATE_FILE.unlink()

        except OSError as error:
            st.error(
                (
                    "The PDF could not be saved: "
                    f"{error}"
                )
            )
            return

        st.session_state[
            "admin_pdf_update_message"
        ] = (
            "Project report PDF updated "
            "successfully."
        )

        st.rerun()

def show_login_history():
    if not current_user_is_admin():
        st.error(
            "Only an Admin can view login history."
        )
        return

    login_logs = load_login_logs()

    st.subheader(
        "User Login History"
    )

    st.caption(
        (
            "Review successful portal logins, "
            "including the account and login time."
        )
    )

    if login_logs.empty:
        st.info(
            "No login activity has been recorded yet."
        )
        return

    display_logs = login_logs.copy()

    display_logs["login_at"] = pd.to_datetime(
        display_logs["login_at"],
        errors="coerce"
    )

    display_logs = display_logs.sort_values(
        by="login_at",
        ascending=False
    )

    display_logs["login_at"] = (
        display_logs["login_at"]
        .dt.strftime(
            "%d %b %Y, %I:%M:%S %p"
        )
        .fillna("")
    )

    display_logs["role"] = (
        display_logs["role"]
        .fillna("user")
        .astype(str)
        .str.title()
    )

    display_logs = display_logs.rename(
        columns={
            "username": "Username",
            "email": "Email",
            "role": "Role",
            "login_at": "Login Time",
            "login_status": "Status"
        }
    )

    st.dataframe(
        display_logs[
            [
                "Username",
                "Email",
                "Role",
                "Login Time",
                "Status"
            ]
        ],
        width="stretch",
        hide_index=True
    )
    
def show_user_access_management():
    if not current_user_is_admin():
        st.error(
            "Only an Admin can manage user access."
        )
        return

    users = load_users()

    if users.empty:
        st.info(
            "No registered users were found."
        )
        return

    st.subheader(
        "User Access Management"
    )

    st.caption(
        (
            "Enable or disable portal access and grant project editing access. "
            "Users without editing access can view the dashboard only."
        )
    )

    usernames = (
        users["username"]
        .fillna("")
        .astype(str)
        .str.strip()
    )

    username_options = [
        username
        for username in usernames.tolist()
        if username
    ]

    selected_username = st.selectbox(
        "Select User Account",
        options=username_options,
        key="admin_access_user"
    )

    selected_mask = (
        users["username"]
        .fillna("")
        .astype(str)
        .str.strip()
        .str.casefold()
        .eq(
            str(
                selected_username
            ).strip().casefold()
        )
    )

    selected_user = users.loc[
        selected_mask
    ].iloc[0]

    currently_active = str(
        selected_user.get(
            "active",
            "true"
        )
        or "true"
    ).strip().casefold() == "true"

    access_status = st.radio(
        "Portal Access",
        options=[
            "Active",
            "Disabled"
        ],
        index=0 if currently_active else 1,
        horizontal=True,
        key=(
            "admin_access_status_"
            f"{selected_username}"
        )
    )

    new_active_value = (
        "true"
        if access_status == "Active"
        else "false"
    )

    selected_role = str(
        selected_user.get("role", "user") or "user"
    ).strip().casefold()
    currently_can_edit = (
        selected_role == "admin"
        or str(
            selected_user.get("can_edit", "false") or "false"
        ).strip().casefold() == "true"
    )
    edit_access = st.checkbox(
        "Project editing access",
        value=currently_can_edit,
        disabled=selected_role == "admin",
        help=(
            "Admins always have project edit access. For standard users, "
            "enable this to allow project changes; leave it off for view-only access."
        ),
        key=f"admin_edit_access_{selected_username}",
    )
    new_can_edit_value = "true" if edit_access else "false"

    if st.button(
        "Update User Access",
        type="primary",
        width="stretch",
        key="admin_update_user_access"
    ):
        logged_in_username = str(
            st.session_state.get(
                "username",
                ""
            )
            or ""
        ).strip().casefold()

        selected_username_key = str(
            selected_username
        ).strip().casefold()

        if (
            selected_username_key
            == logged_in_username
            and new_active_value == "false"
        ):
            st.error(
                (
                    "You cannot disable your own "
                    "account while logged in."
                )
            )
            return

        users.loc[
            selected_mask,
            "active"
        ] = new_active_value

        users.loc[
            selected_mask,
            "can_edit"
        ] = new_can_edit_value

        save_users(
            users
        )

        st.session_state[
            "admin_access_update_message"
        ] = (
            f"Portal access for "
            f"{selected_username} is now "
            f"{access_status}; project editing is "
            f"{'enabled' if new_can_edit_value == 'true' else 'disabled'}. "
            "The user must sign out and back in for permission changes to take effect."
        )

        st.rerun()
        
# ==========================================
# ADMIN DASHBOARD
# ==========================================

def show_admin_page():
    st.markdown(
        """
        <style>
        .stApp::before {
            display: none !important;
            background: transparent !important;
            opacity: 0 !important;
        }

        [data-testid="stAppViewContainer"] {
            background-color: #F7F9FC !important;
        }

        [data-testid="stMainBlockContainer"] {
            background-color: transparent !important;
        }
        </style>
        """,
        unsafe_allow_html=True
    )

    require_admin()

    role_update_message = (
        st.session_state.pop(
            "admin_role_update_message",
            None
        )
    )

    access_update_message = (
        st.session_state.pop(
            "admin_access_update_message",
            None
        )
    )

    if access_update_message:
        st.success(
            access_update_message
        )

    pdf_update_message = (
        st.session_state.pop(
            "admin_pdf_update_message",
            None
        )
    )

    st.title(
        "Admin Dashboard"
    )

    if role_update_message:
        st.success(
            role_update_message
        )

    if pdf_update_message:
        st.success(
            pdf_update_message
        )

    users = load_users()

    if users.empty:
        total_users = 0
        admin_users = 0
        standard_users = 0

    else:
        normalized_roles = (
            users["role"]
            .fillna("user")
            .astype(str)
            .str.strip()
            .str.casefold()
            .replace(
                "",
                "user"
            )
        )

        total_users = int(
            len(users)
        )

        admin_users = int(
            normalized_roles
            .eq("admin")
            .sum()
        )

        standard_users = int(
            normalized_roles
            .eq("user")
            .sum()
        )

    metric_1, metric_2, metric_3 = (
        st.columns(3)
    )

    metric_1.metric(
        "Total Users",
        total_users
    )

    metric_2.metric(
        "Admins",
        admin_users
    )

    metric_3.metric(
        "Standard Users",
        standard_users
    )

    st.divider()

    with st.container(
        key="admin_dashboard_tabs"
    ):
        (
            users_tab,
            login_tab,
            access_tab,
            role_tab,
            pdf_tab
        ) = st.tabs(
            [
                "Registered Users",
                "Login History",
                "Manage Access",
                "Manage Roles",
                "Update PDF"
            ]
        )

        with users_tab:
            show_registered_users()

        with login_tab:
            show_login_history()

        with access_tab:
            show_user_access_management()

        with role_tab:
            show_user_role_management()

        with pdf_tab:
            render_pdf_upload()
