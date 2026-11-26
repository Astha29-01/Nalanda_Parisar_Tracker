from datetime import datetime, timedelta
from email.message import EmailMessage
from pathlib import Path

import base64
import hashlib
import secrets
import smtplib

import bcrypt
import pandas as pd
import streamlit as st

import time
from services.postgres_store import (
    postgres_enabled,
    read_dataset as read_postgres_dataset,
    replace_dataset as replace_postgres_dataset,
)


USERS_FILE = Path(
    "data/reference/users.csv"
)
LOGIN_LOGS_FILE = Path(
    "data/audit/login_logs.csv"
)
RESET_TOKENS_FILE = Path(
    "data/processed/password_reset_tokens.csv"
)

BACKGROUND_IMAGE = Path(
    "assets/nalanda.png"
)


# ==================================================
# FILE AND IMAGE HELPERS
# ==================================================

def get_base64_image(image_path):
    with open(image_path, "rb") as image:
        return base64.b64encode(
            image.read()
        ).decode("utf-8")


def load_users():
    USERS_FILE.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    required_columns = [
        "username",
        "email",
        "phone",
        "password_hash",
        "role",
        "active",
        "can_edit",
        "registered_at"
    ]

    if not USERS_FILE.exists():
        users = pd.DataFrame(
            columns=required_columns
        )

        users.to_csv(
            USERS_FILE,
            index=False
        )

    postgres_users = read_postgres_dataset(
        "users",
        USERS_FILE,
        required_columns,
    )
    if postgres_users is not None:
        users = postgres_users.fillna("")
    else:
        users = pd.read_csv(
            USERS_FILE,
            dtype=str
        ).fillna("")

    for column in required_columns:
        if column not in users.columns:
            users[column] = ""

    users["role"] = (
        users["role"]
        .fillna("user")
        .astype(str)
        .str.strip()
        .replace("", "user")
        .str.casefold()
    )

    users["active"] = (
        users["active"]
        .fillna("true")
        .astype(str)
        .str.strip()
        .replace("", "true")
        .str.casefold()
    )

    users["can_edit"] = (
        users["can_edit"]
        .fillna("false")
        .astype(str)
        .str.strip()
        .replace("", "false")
        .str.casefold()
    )
    users.loc[
        users["role"].eq("admin"),
        "can_edit"
    ] = "true"

    return users[required_columns]

def load_login_logs():
    LOGIN_LOGS_FILE.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    required_columns = [
        "username",
        "email",
        "role",
        "login_at",
        "login_status"
    ]

    empty_logs = pd.DataFrame(
        columns=required_columns
    )

    if (
        not LOGIN_LOGS_FILE.exists()
        or LOGIN_LOGS_FILE.stat().st_size == 0
    ):
        empty_logs.to_csv(
            LOGIN_LOGS_FILE,
            index=False
        )

        return empty_logs

    try:
        login_logs = pd.read_csv(
            LOGIN_LOGS_FILE,
            dtype=str
        ).fillna("")

    except pd.errors.EmptyDataError:
        empty_logs.to_csv(
            LOGIN_LOGS_FILE,
            index=False
        )

        return empty_logs

    except pd.errors.ParserError:
        st.error(
            (
                "The login-history file is not in "
                "a valid CSV format."
            )
        )

        return empty_logs

    for column in required_columns:
        if column not in login_logs.columns:
            login_logs[column] = ""

    return login_logs[
        required_columns
    ]


def record_login(
    username,
    email,
    role,
    login_status="Successful"
):
    login_logs = load_login_logs()

    new_login = pd.DataFrame(
        [
            {
                "username": str(
                    username
                ).strip(),
                "email": str(
                    email
                ).strip(),
                "role": str(
                    role
                ).strip().casefold(),
                "login_at": (
                    datetime.now().isoformat(
                        timespec="seconds"
                    )
                ),
                "login_status": str(
                    login_status
                ).strip()
            }
        ]
    )

    login_logs = pd.concat(
        [
            login_logs,
            new_login
        ],
        ignore_index=True
    )

    login_logs.to_csv(
        LOGIN_LOGS_FILE,
        index=False
    )

def save_users(users):
    required_columns = [
        "username",
        "email",
        "phone",
        "password_hash",
        "role",
        "active",
        "can_edit",
        "registered_at",
    ]
    users = users.copy()
    for column in required_columns:
        if column not in users.columns:
            users[column] = ""
    users["can_edit"] = (
        users["can_edit"]
        .fillna("false")
        .astype(str)
        .str.strip()
        .replace("", "false")
        .str.casefold()
    )
    users.loc[
        users["role"].fillna("").astype(str).str.casefold().eq("admin"),
        "can_edit"
    ] = "true"

    USERS_FILE.parent.mkdir(
        parents=True,
        exist_ok=True
    )
    users[required_columns].to_csv(
        USERS_FILE,
        index=False
    )

    if postgres_enabled():
        replace_postgres_dataset(
            "users",
            users[required_columns],
            required_columns,
        )


def current_user_can_edit_projects():
    role = str(
        st.session_state.get("role", "") or ""
    ).strip().casefold()
    if role == "admin":
        return True

    return str(
        st.session_state.get("can_edit", "false") or "false"
    ).strip().casefold() == "true"


# ==================================================
# PASSWORD HELPERS
# ==================================================

def hash_password(password):
    return bcrypt.hashpw(
        password.encode("utf-8"),
        bcrypt.gensalt()
    ).decode("utf-8")


def verify_password(password, password_hash):
    try:
        return bcrypt.checkpw(
            password.encode("utf-8"),
            password_hash.encode("utf-8")
        )
    except (ValueError, TypeError):
        return False


def validate_password(password):
    if len(password) < 8:
        return (
            False,
            "Password must contain at least 8 characters."
        )

    if not any(character.isupper() for character in password):
        return (
            False,
            "Password must contain an uppercase letter."
        )

    if not any(character.islower() for character in password):
        return (
            False,
            "Password must contain a lowercase letter."
        )

    if not any(character.isdigit() for character in password):
        return (
            False,
            "Password must contain a number."
        )

    return True, ""


# ==================================================
# BASIC VALIDATION
# ==================================================

def valid_email(email):
    email = email.strip()

    return (
        "@" in email
        and "." in email.split("@")[-1]
        and " " not in email
    )


def valid_phone(phone):
    cleaned_phone = (
        phone.replace("+", "")
        .replace("-", "")
        .replace(" ", "")
        .replace("(", "")
        .replace(")", "")
    )

    return (
        cleaned_phone.isdigit()
        and 10 <= len(cleaned_phone) <= 15
    )


# ==================================================
# RESET TOKEN HELPERS
# ==================================================

def load_reset_tokens():
    RESET_TOKENS_FILE.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    columns = [
        "username",
        "email",
        "token_hash",
        "created_at",
        "expires_at",
        "used"
    ]

    if not RESET_TOKENS_FILE.exists():
        tokens = pd.DataFrame(
            columns=columns
        )

        tokens.to_csv(
            RESET_TOKENS_FILE,
            index=False
        )

        return tokens

    tokens = pd.read_csv(
        RESET_TOKENS_FILE,
        dtype=str
    ).fillna("")

    for column in columns:
        if column not in tokens.columns:
            tokens[column] = ""

    return tokens[columns]


def save_reset_tokens(tokens):
    tokens.to_csv(
        RESET_TOKENS_FILE,
        index=False
    )


def hash_reset_token(token):
    return hashlib.sha256(
        token.encode("utf-8")
    ).hexdigest()


def create_reset_token(username, email):
    raw_token = secrets.token_urlsafe(32)

    token_hash = hash_reset_token(
        raw_token
    )

    created_at = datetime.now()

    expires_at = (
        created_at + timedelta(minutes=30)
    )

    tokens = load_reset_tokens()

    if not tokens.empty:
        same_user_mask = (
            tokens["username"]
            .str.lower()
            .eq(username.lower())
        )

        tokens.loc[
            same_user_mask,
            "used"
        ] = "true"

    new_token = pd.DataFrame(
        [
            {
                "username": username,
                "email": email,
                "token_hash": token_hash,
                "created_at": created_at.isoformat(
                    timespec="seconds"
                ),
                "expires_at": expires_at.isoformat(
                    timespec="seconds"
                ),
                "used": "false"
            }
        ]
    )

    tokens = pd.concat(
        [tokens, new_token],
        ignore_index=True
    )

    save_reset_tokens(tokens)

    return raw_token


def find_valid_reset_token(raw_token):
    if not raw_token:
        return None, None

    token_hash = hash_reset_token(
        raw_token
    )

    tokens = load_reset_tokens()

    token_match = tokens[
        tokens["token_hash"].eq(token_hash)
        &
        tokens["used"].str.lower().eq("false")
    ]

    if token_match.empty:
        return None, None

    token_index = token_match.index[-1]

    token_row = token_match.loc[
        token_index
    ]

    try:
        expires_at = datetime.fromisoformat(
            token_row["expires_at"]
        )
    except ValueError:
        return None, None

    if datetime.now() > expires_at:
        return None, None

    return token_index, token_row


# ==================================================
# EMAIL
# ==================================================

def send_password_reset_email(
    recipient_email,
    username,
    raw_token
):
    email_config = st.secrets["email"]
    app_config = st.secrets["app"]

    base_url = (
        str(app_config["base_url"])
        .rstrip("/")
    )

    reset_url = (
        f"{base_url}/?reset_token={raw_token}"
    )

    message = EmailMessage()

    message["Subject"] = (
        "Reset your Nalanda Parisar password"
    )

    message["From"] = (
        f'{email_config["sender_name"]} '
        f'<{email_config["sender_email"]}>'
    )

    message["To"] = recipient_email

    message.set_content(
        f"""
Hello {username},

A password reset was requested for your
Nalanda Parisar Monitoring Platform account.

Open this link to reset your password:

{reset_url}

This link will expire in 30 minutes and can be
used only once.

If you did not request a password reset,
you can ignore this email.

Nalanda Parisar Monitoring Platform
        """.strip()
    )

    smtp_server = str(
        email_config["smtp_server"]
    )

    smtp_port = int(
        email_config["smtp_port"]
    )

    sender_email = str(
        email_config["sender_email"]
    )

    sender_password = str(
        email_config["sender_password"]
    )

    with smtplib.SMTP(
        smtp_server,
        smtp_port
    ) as smtp:
        smtp.starttls()

        smtp.login(
            sender_email,
            sender_password
        )

        smtp.send_message(
            message
        )


# ==================================================
# PASSWORD RESET SCREEN
# ==================================================

def render_reset_password_screen(
    raw_token
):
    token_index, token_row = (
        find_valid_reset_token(
            raw_token
        )
    )

    if token_row is None:
        st.error(
            "This reset link is invalid, expired, "
            "or has already been used."
        )

        if st.button(
            "Return to Login",
            use_container_width=True
        ):
            st.query_params.clear()
            st.rerun()

        return

    username = token_row["username"]

    st.markdown(
        """
        <div class="login-title">
            Reset Password
        </div>

        <div class="login-subtitle">
            Create a new secure password
        </div>
        """,
        unsafe_allow_html=True
    )

    col1, col2, col3 = st.columns(
        [3.5, 3, 3.5]
    )

    with col2:
        with st.form(
            "reset_password_form"
        ):
            new_password = st.text_input(
                "New Password",
                type="password",
                placeholder="Enter new password"
            )

            confirm_password = st.text_input(
                "Confirm Password",
                type="password",
                placeholder="Confirm new password"
            )

            update_password = (
                st.form_submit_button(
                    "Update Password",
                    use_container_width=True
                )
            )

            if update_password:
                password_valid, error_message = (
                    validate_password(
                        new_password
                    )
                )

                if not password_valid:
                    st.error(
                        error_message
                    )

                elif (
                    new_password
                    != confirm_password
                ):
                    st.error(
                        "Passwords do not match."
                    )

                else:
                    users = load_users()

                    user_mask = (
                        users["username"]
                        .str.lower()
                        .eq(username.lower())
                    )

                    if not user_mask.any():
                        st.error(
                            "The account no longer exists."
                        )
                        return

                    users.loc[
                        user_mask,
                        "password_hash"
                    ] = hash_password(
                        new_password
                    )

                    save_users(users)

                    tokens = load_reset_tokens()

                    tokens.loc[
                        token_index,
                        "used"
                    ] = "true"

                    save_reset_tokens(tokens)

                    st.query_params.clear()

                    st.success(
                        "Password updated successfully. You can now log in."
                    )

                    time.sleep(2)

                    st.query_params.clear()

                    st.session_state.clear()

                    st.rerun()


# ==================================================
# LOGIN PAGE
# ==================================================

def login_page():
    bg = get_base64_image(
        BACKGROUND_IMAGE
    )

    st.markdown(
        f"""
        <style>
        .stApp {{
            background-image:
                linear-gradient(
                    rgba(0, 0, 0, 0.40),
                    rgba(0, 0, 0, 0.40)
                ),
                url("data:image/png;base64,{bg}");

            background-size: cover;
            background-position: center;
            background-repeat: no-repeat;
            background-attachment: fixed;
        }}
        </style>
        """,
        unsafe_allow_html=True
    )

    reset_token = st.query_params.get(
        "reset_token"
    )

    if reset_token:
        render_reset_password_screen(
            reset_token
        )
        return

    col1, col2, col3 = st.columns(
        [3.5, 3, 3.5]
    )

    with col2:
        tab1, tab2, tab3 = st.tabs(
            [
                "Login",
                "Register",
                "Forgot Password"
            ]
        )

        # ==========================================
        # LOGIN
        # ==========================================

        with tab1:
            with st.form(
                "login_form"
            ):
                username = st.text_input(
                    "Username",
                    key="login_user",
                    placeholder="Enter username"
                )

                password = st.text_input(
                    "Password",
                    type="password",
                    key="login_pass",
                    placeholder="Enter password"
                )

                login_btn = (
                    st.form_submit_button(
                        "Login",
                        use_container_width=True
                    )
                )

                if login_btn:
                    login_started_at = time.perf_counter()
                    users = load_users()
                    users_loaded_at = time.perf_counter()

                    matching_user = users[
                        users["username"]
                        .str.lower()
                        .eq(username.strip().lower())
                    ]

                    if matching_user.empty:
                        st.error(
                            "Invalid username or password."
                        )

                    else:
                        user_row = matching_user.iloc[0]

                        password_hash = user_row[
                            "password_hash"
                        ]

                        account_active = str(
                            user_row.get(
                                "active",
                                "true"
                            )
                            or "true"
                        ).strip().casefold()

                        if account_active != "true":
                            st.error(
                                (
                                    "Access to this account has been "
                                    "disabled. Please contact an Admin."
                                )
                            )

                        elif not verify_password(
                            password,
                            password_hash
                        ):
                            st.error(
                                "Invalid username or password."
                            )

                        else:
                            password_verified_at = time.perf_counter()
                            logged_in_username = str(
                                user_row.get(
                                    "username",
                                    ""
                                )
                                or ""
                            ).strip()

                            logged_in_email = str(
                                user_row.get(
                                    "email",
                                    ""
                                )
                                or ""
                            ).strip()

                            logged_in_role = str(
                                user_row.get(
                                    "role",
                                    "user"
                                )
                                or "user"
                            ).strip().casefold()

                            st.session_state[
                                "logged_in"
                            ] = True

                            st.session_state[
                                "username"
                            ] = logged_in_username

                            st.session_state[
                                "role"
                            ] = logged_in_role

                            st.session_state[
                                "can_edit"
                            ] = str(
                                user_row.get(
                                    "can_edit",
                                    "false"
                                )
                                or "false"
                            ).strip().casefold()

                            st.session_state[
                                "email"
                            ] = logged_in_email

                            record_login(
                                username=logged_in_username,
                                email=logged_in_email,
                                role=logged_in_role,
                                login_status="Successful"
                            )

                            audit_logged_at = time.perf_counter()
                            print(
                                "[performance] login timings: "
                                f"load_users={users_loaded_at - login_started_at:.3f}s, "
                                f"password_verify={password_verified_at - users_loaded_at:.3f}s, "
                                f"record_login={audit_logged_at - password_verified_at:.3f}s, "
                                f"total={audit_logged_at - login_started_at:.3f}s"
                            )

                            st.rerun()

                        if not verify_password(
                            password,
                            password_hash
                        ):
                            st.error(
                                "Invalid username or password."
                            )

                        else:
                            st.session_state[
                                "logged_in"
                            ] = True

                            st.session_state[
                                "username"
                            ] = (
                                matching_user
                                .iloc[0]["username"]
                            )

                            st.session_state[
                                "role"
                            ] = (
                                matching_user
                                .iloc[0]["role"]
                            )

                            st.rerun()

        # ==========================================
        # REGISTER
        # ==========================================

        with tab2:
            with st.form(
                "register_form",
                clear_on_submit=True
            ):
                new_username = st.text_input(
                    "Username",
                    key="register_user",
                    placeholder="Create username"
                )

                new_email = st.text_input(
                    "Email Address",
                    key="register_email",
                    placeholder="Enter email address"
                )

                new_phone = st.text_input(
                    "Phone Number",
                    key="register_phone",
                    placeholder="Enter phone number"
                )

                new_password = st.text_input(
                    "Password",
                    type="password",
                    key="register_pass",
                    placeholder="Create password"
                )

                confirm_password = st.text_input(
                    "Confirm Password",
                    type="password",
                    key="register_confirm",
                    placeholder="Confirm password"
                )

                register_btn = (
                    st.form_submit_button(
                        "Register",
                        use_container_width=True
                    )
                )

                if register_btn:
                    users = load_users()

                    new_username = (
                        new_username.strip()
                    )

                    new_email = (
                        new_email.strip().lower()
                    )

                    new_phone = (
                        new_phone.strip()
                    )

                    username_exists = (
                        users["username"]
                        .str.lower()
                        .eq(new_username.lower())
                        .any()
                    )

                    email_exists = (
                        users["email"]
                        .str.lower()
                        .eq(new_email)
                        .any()
                    )

                    password_valid, error_message = (
                        validate_password(
                            new_password
                        )
                    )

                    if len(new_username) < 3:
                        st.error(
                            "Username must contain at "
                            "least 3 characters."
                        )

                    elif not valid_email(
                        new_email
                    ):
                        st.error(
                            "Enter a valid email address."
                        )

                    elif not valid_phone(
                        new_phone
                    ):
                        st.error(
                            "Enter a valid phone number."
                        )

                    elif username_exists:
                        st.error(
                            "Username already exists."
                        )

                    elif email_exists:
                        st.error(
                            "Email address is already registered."
                        )

                    elif not password_valid:
                        st.error(
                            error_message
                        )

                    elif (
                        new_password
                        != confirm_password
                    ):
                        st.error(
                            "Passwords do not match."
                        )

                    else:
                        new_user = pd.DataFrame(
                            [
                                {
                                    "username": new_username,
                                    "email": new_email,
                                    "phone": new_phone,
                                    "password_hash": (
                                        hash_password(
                                            new_password
                                        )
                                    ),
                                    "role": "user",
                                    "active": "true",
                                    "can_edit": "false",
                                    "registered_at": (
                                        datetime.now().isoformat(
                                            timespec="seconds"
                                        )
                                    )
                                }
                            ]
                        )

                        updated_users = pd.concat(
                            [users, new_user],
                            ignore_index=True
                        )

                        save_users(
                            updated_users
                        )

                        st.success(
                            "Registration successful. "
                            "Open the Login tab to sign in."
                        )

        # ==========================================
        # FORGOT PASSWORD
        # ==========================================

        with tab3:
            with st.form(
                "forgot_password_form",
                clear_on_submit=True
            ):
                reset_identifier = st.text_input(
                    "Username or Email Address",
                    key="reset_identifier",
                    placeholder=(
                        "Enter username or email"
                    )
                )

                reset_btn = (
                    st.form_submit_button(
                        "Send Reset Email",
                        use_container_width=True
                    )
                )

                if reset_btn:
                    users = load_users()

                    identifier = (
                        reset_identifier
                        .strip()
                        .lower()
                    )

                    matching_user = users[
                        users["username"]
                        .str.lower()
                        .eq(identifier)
                        |
                        users["email"]
                        .str.lower()
                        .eq(identifier)
                    ]

                    if matching_user.empty:
                        st.success(
                            "If an account matches the "
                            "information provided, a password "
                            "reset email will be sent."
                        )

                    else:
                        user_row = (
                            matching_user.iloc[0]
                        )

                        recipient_email = (
                            user_row["email"]
                        )

                        username = (
                            user_row["username"]
                        )

                        raw_token = (
                            create_reset_token(
                                username,
                                recipient_email
                            )
                        )

                        base_url = st.secrets["app"]["base_url"]

                        reset_url = (
                            f"{base_url}/?reset_token={raw_token}"
                        )

                        st.success(
                            f"Reset link generated:\n\n{reset_url}"
                        )

        # st.caption(
        #     "Forgot your password? Use the Forgot Password tab."
        # )


def logout_button():

    if st.button(
        "Logout",
        key="sidebar_logout",
        width="stretch"
    ):

        st.session_state.clear()

        st.rerun()
