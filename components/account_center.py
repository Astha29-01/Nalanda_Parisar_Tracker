from pathlib import Path

import bcrypt
import pandas as pd
import streamlit as st

from components.login import (
    load_users,
    save_users,
    load_login_logs
)

from components.admin_page import (
    show_registered_users,
    show_login_history,
    show_user_access_management,
    show_user_role_management,
    render_pdf_upload
)


ACTIVITY_LOG_FILE = Path(
    "data/audit/user_activity.csv"
)


def current_user_is_admin():
    current_role = str(
        st.session_state.get(
            "role",
            ""
        )
        or ""
    ).strip().casefold()

    return current_role == "admin"


def load_user_activity():
    required_columns = [
        "username",
        "action",
        "section",
        "details",
        "performed_at"
    ]

    empty_activity = pd.DataFrame(
        columns=required_columns
    )

    ACTIVITY_LOG_FILE.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    if (
        not ACTIVITY_LOG_FILE.exists()
        or ACTIVITY_LOG_FILE.stat().st_size == 0
    ):
        empty_activity.to_csv(
            ACTIVITY_LOG_FILE,
            index=False
        )

        return empty_activity

    try:
        activity = pd.read_csv(
            ACTIVITY_LOG_FILE,
            dtype=str
        ).fillna("")

    except (
        pd.errors.EmptyDataError,
        pd.errors.ParserError
    ):
        return empty_activity

    for column in required_columns:
        if column not in activity.columns:
            activity[column] = ""

    return activity[
        required_columns
    ]


def record_user_activity(
    action,
    section,
    details
):
    username = str(
        st.session_state.get(
            "username",
            ""
        )
        or ""
    ).strip()

    activity = load_user_activity()

    new_record = pd.DataFrame(
        [
            {
                "username": username,
                "action": str(action).strip(),
                "section": str(section).strip(),
                "details": str(details).strip(),
                "performed_at": (
                    pd.Timestamp.now().isoformat(
                        timespec="seconds"
                    )
                )
            }
        ]
    )

    activity = pd.concat(
        [
            activity,
            new_record
        ],
        ignore_index=True
    )

    activity.to_csv(
        ACTIVITY_LOG_FILE,
        index=False
    )


def show_my_profile():
    users = load_users()

    current_username = str(
        st.session_state.get(
            "username",
            ""
        )
        or ""
    ).strip()

    user_mask = (
        users["username"]
        .fillna("")
        .astype(str)
        .str.strip()
        .str.casefold()
        .eq(
            current_username.casefold()
        )
    )

    if not user_mask.any():
        st.error(
            "The signed-in account could not be found."
        )
        return

    user = users.loc[
        user_mask
    ].iloc[0]

    role = str(
        user.get(
            "role",
            "user"
        )
        or "user"
    ).strip().title()

    active = str(
        user.get(
            "active",
            "true"
        )
        or "true"
    ).strip().casefold()

    access_status = (
        "Active"
        if active == "true"
        else "Disabled"
    )

    st.subheader(
        "My Profile"
    )

    profile_left, profile_right = st.columns(
        2,
        gap="medium"
    )

    with profile_left:
        st.text_input(
            "Username",
            value=current_username,
            disabled=True,
            key="account_profile_username"
        )

        st.text_input(
            "Email",
            value=str(
                user.get(
                    "email",
                    ""
                )
                or ""
            ),
            disabled=True,
            key="account_profile_email"
        )

        st.text_input(
            "Phone",
            value=str(
                user.get(
                    "phone",
                    ""
                )
                or ""
            ),
            disabled=True,
            key="account_profile_phone"
        )

    with profile_right:
        st.text_input(
            "Role",
            value=role,
            disabled=True,
            key="account_profile_role"
        )

        st.text_input(
            "Account Status",
            value=access_status,
            disabled=True,
            key="account_profile_status"
        )

        registered_at = str(
            user.get(
                "registered_at",
                ""
            )
            or ""
        ).strip()

        if registered_at:
            parsed_registration = pd.to_datetime(
                registered_at,
                errors="coerce"
            )

            if pd.notna(parsed_registration):
                registered_at = (
                    parsed_registration.strftime(
                        "%d %b %Y, %I:%M %p"
                    )
                )

        st.text_input(
            "Registered At",
            value=(
                registered_at
                or "Not recorded"
            ),
            disabled=True,
            key="account_profile_registered"
        )

    login_logs = load_login_logs()

    if not login_logs.empty:
        account_logs = login_logs[
            login_logs["username"]
            .fillna("")
            .astype(str)
            .str.strip()
            .str.casefold()
            .eq(
                current_username.casefold()
            )
        ].copy()
    else:
        account_logs = pd.DataFrame()

    last_login = "Never"
    login_count = 0

    if not account_logs.empty:
        parsed_logins = pd.to_datetime(
            account_logs["login_at"],
            errors="coerce"
        ).dropna()

        login_count = int(
            len(account_logs)
        )

        if not parsed_logins.empty:
            last_login = (
                parsed_logins.max().strftime(
                    "%d %b %Y, %I:%M %p"
                )
            )

    metric_1, metric_2 = st.columns(2)

    metric_1.metric(
        "Last Login",
        last_login
    )

    metric_2.metric(
        "Login Count",
        login_count
    )


def show_change_password():
    users = load_users()

    current_username = str(
        st.session_state.get(
            "username",
            ""
        )
        or ""
    ).strip()

    user_mask = (
        users["username"]
        .fillna("")
        .astype(str)
        .str.strip()
        .str.casefold()
        .eq(
            current_username.casefold()
        )
    )

    if not user_mask.any():
        st.error(
            "The signed-in account could not be found."
        )
        return

    with st.form(
        "account_change_password_form"
    ):
        current_password = st.text_input(
            "Current Password",
            type="password"
        )

        new_password = st.text_input(
            "New Password",
            type="password"
        )

        confirm_password = st.text_input(
            "Confirm New Password",
            type="password"
        )

        update_password = (
            st.form_submit_button(
                "Change Password",
                type="primary",
                width="stretch"
            )
        )

    if not update_password:
        return

    existing_hash = str(
        users.loc[
            user_mask,
            "password_hash"
        ].iloc[0]
    )

    try:
        current_password_valid = bcrypt.checkpw(
            current_password.encode("utf-8"),
            existing_hash.encode("utf-8")
        )

    except (
        ValueError,
        TypeError
    ):
        current_password_valid = False

    if not current_password_valid:
        st.error(
            "The current password is incorrect."
        )
        return

    if len(new_password) < 8:
        st.error(
            "The new password must contain at least 8 characters."
        )
        return

    if new_password != confirm_password:
        st.error(
            "The new passwords do not match."
        )
        return

    new_password_hash = bcrypt.hashpw(
        new_password.encode("utf-8"),
        bcrypt.gensalt()
    ).decode("utf-8")

    users.loc[
        user_mask,
        "password_hash"
    ] = new_password_hash

    save_users(
        users
    )

    record_user_activity(
        action="Changed password",
        section="Account",
        details="Account password was changed."
    )

    st.success(
        "Password changed successfully."
    )


def show_my_activity():
    activity = load_user_activity()

    current_username = str(
        st.session_state.get(
            "username",
            ""
        )
        or ""
    ).strip()

    account_activity = activity[
        activity["username"]
        .fillna("")
        .astype(str)
        .str.strip()
        .str.casefold()
        .eq(
            current_username.casefold()
        )
    ].copy()

    st.subheader(
        "My Activity"
    )

    if account_activity.empty:
        st.info(
            "No recorded changes were found for this account."
        )
        return

    account_activity["performed_at"] = (
        pd.to_datetime(
            account_activity["performed_at"],
            errors="coerce"
        )
    )

    account_activity = (
        account_activity.sort_values(
            by="performed_at",
            ascending=False
        )
    )

    account_activity["performed_at"] = (
        account_activity["performed_at"]
        .dt.strftime(
            "%d %b %Y, %I:%M:%S %p"
        )
        .fillna("")
    )

    display_activity = account_activity.rename(
        columns={
            "action": "Action",
            "section": "Section",
            "details": "Details",
            "performed_at": "Date and Time"
        }
    )

    st.dataframe(
        display_activity[
            [
                "Action",
                "Section",
                "Details",
                "Date and Time"
            ]
        ],
        width="stretch",
        hide_index=True
    )

def show_user_activity():
    if not current_user_is_admin():
        st.error(
            "User Activity is available only to Admin accounts."
        )
        return

    activity = load_user_activity()

    st.subheader(
        "User Activity"
    )

    st.caption(
        (
            "Review website changes recorded for "
            "all registered users."
        )
    )

    if activity.empty:
        st.info(
            "No user activity has been recorded yet."
        )
        return

    display_activity = activity.copy()

    display_activity["performed_at"] = (
        pd.to_datetime(
            display_activity["performed_at"],
            errors="coerce"
        )
    )

    display_activity = (
        display_activity.sort_values(
            by="performed_at",
            ascending=False
        )
    )

    display_activity["performed_at"] = (
        display_activity["performed_at"]
        .dt.strftime(
            "%d %b %Y, %I:%M:%S %p"
        )
        .fillna("")
    )

    # ==========================================
    # USER FILTER
    # ==========================================

    username_options = sorted(
        [
            username
            for username in (
                display_activity["username"]
                .fillna("")
                .astype(str)
                .str.strip()
                .unique()
                .tolist()
            )
            if username
        ],
        key=str.casefold
    )

    selected_username = st.selectbox(
        "Filter by User",
        options=username_options,
        index=None,
        placeholder="All Users",
        key="admin_user_activity_filter"
    )

    if selected_username is not None:
        display_activity = (
            display_activity[
                display_activity[
                    "username"
                ]
                .fillna("")
                .astype(str)
                .str.strip()
                .str.casefold()
                .eq(
                    str(
                        selected_username
                    ).strip().casefold()
                )
            ]
            .copy()
        )

    # ==========================================
    # DISPLAY TABLE
    # ==========================================

    display_activity = display_activity.rename(
        columns={
            "username": "Username",
            "action": "Action",
            "section": "Section",
            "details": "Details",
            "performed_at": "Date and Time"
        }
    )

    st.caption(
        f"{len(display_activity)} activity record(s)"
    )

    st.dataframe(
        display_activity[
            [
                "Username",
                "Action",
                "Section",
                "Details",
                "Date and Time"
            ]
        ],
        width="stretch",
        hide_index=True,
        height=420
    )
    
def show_dashboard_management():
    if not current_user_is_admin():
        st.error(
            "Dashboard Management is available only to Admin accounts."
        )
        return

    management_action = st.selectbox(
        "Management Section",
        options=[
            "Registered Users",
            "Login History",
            "Manage Access",
            "Manage Roles",
            "Update PDF"
        ],
        key="account_dashboard_management_section"
    )

    st.divider()

    if management_action == "Registered Users":
        show_registered_users()

    elif management_action == "Login History":
        show_login_history()

    elif management_action == "Manage Access":
        show_user_access_management()

    elif management_action == "Manage Roles":
        show_user_role_management()

    elif management_action == "Update PDF":
        render_pdf_upload()


@st.dialog(
    "Account Center",
    width="large",
    on_dismiss="rerun"
)
def show_account_center(
    project_insights_manager=None,
    projects_df=None
):
    with st.container(
        key="account_center_content"
    ):
        account_sections = [
            "My Profile",
            "Change Password",
            "My Activity"
        ]

        # Admin-only sections
        if current_user_is_admin():
            account_sections.extend(
                [
                    "Registered Users",
                    "User Activity",
                    "Project Insights",
                    "Dashboard Management"
                ]
            )

        selected_section = st.radio(
            "Account section",
            options=account_sections,
            horizontal=True,
            label_visibility="collapsed",
            key="account_center_section"
        )

        st.divider()

        if selected_section == "My Profile":
            show_my_profile()

        elif selected_section == "Change Password":
            show_change_password()

        elif selected_section == "My Activity":
            show_my_activity()

        elif selected_section == "Registered Users":
            if current_user_is_admin():
                show_registered_users()

            else:
                st.error(
                    (
                        "Registered Users is available "
                        "only to Admin accounts."
                    )
                )

        elif selected_section == "User Activity":
            if current_user_is_admin():
                show_user_activity()

            else:
                st.error(
                    (
                        "User Activity is available "
                        "only to Admin accounts."
                    )
                )
        elif selected_section == "Project Insights":
            if not current_user_is_admin():
                st.error(
                    (
                        "Project Insights management "
                        "is available only to Admin accounts."
                    )
                )

            elif (
                project_insights_manager is None
                or projects_df is None
            ):
                st.warning(
                    (
                        "Project Insights data is not "
                        "available in the current view."
                    )
                )

            else:
                project_insights_manager(
                    projects_df
                )
                    
                    

        elif selected_section == "Dashboard Management":
            if current_user_is_admin():
                show_dashboard_management()

            else:
                st.error(
                    (
                        "Dashboard Management is available "
                        "only to Admin accounts."
                    )
                )