from io import BytesIO
import importlib
import subprocess
import shutil
import threading
from contextlib import nullcontext
import os
from typing import Any
from uuid import uuid4
from reportlab.lib import colors
from reportlab.lib.enums import (
    TA_CENTER,
    TA_LEFT
)
from reportlab.lib.pagesizes import (
    A4,
    landscape
)
from reportlab.lib.styles import (
    ParagraphStyle,
    getSampleStyleSheet
)
from reportlab.lib.units import mm
from reportlab.platypus import (
    Flowable,
    Image as PDFImage,
    KeepInFrame,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle
)

import plotly.graph_objects as go
from agents.nalanda_agent import run_agent
from agents.response_formatter import format_agent_response
from components.account_center import (
    show_account_center
)
from components.login import current_user_can_edit_projects

from components.nalanda_chatbot import (
    show_floating_nalanda_chatbot
)
import json
import importlib

folium = importlib.import_module(
    "folium"
)

shapely_geometry = importlib.import_module(
    "shapely.geometry"
)

shapely_ops = importlib.import_module(
    "shapely.ops"
)

streamlit_folium_module = importlib.import_module(
    "streamlit_folium"
)

st_folium = (
    streamlit_folium_module.st_folium
)

import re
import time

import base64
import streamlit.components.v1 as components

import pandas as pd
import plotly.express as px
import streamlit as st

import hashlib
from datetime import datetime
from html import escape
from PIL import (
    Image,
    ImageChops,
    ImageDraw
)
from pathlib import Path
from utils.formatting import get_base64_image


from services.pdf_image_extractor import (
    PDF_SOURCE_FILE,
    extract_pdf_images_if_updated,
    get_file_signature,
    load_extraction_state,
)
from services.postgres_store import (
    append_record as append_postgres_record,
    delete_project_records as delete_postgres_project_records,
    delete_record as delete_postgres_record,
    postgres_enabled,
    read_dataset as read_postgres_dataset,
    replace_dataset as replace_postgres_dataset,
    upsert_record as upsert_postgres_record,
)
DATA_FILE = (
    "data/raw/Data_Nalanda_Projects.xlsx"
)
PROJECT_UPDATES_FILE = Path(
    "data/project_updates.csv"
)
DELETE_AUDIT_FILE = Path(
    "data/admin_delete_audit.csv"
)
CHHATTISGARH_MAP_IMAGE = (
    "assets/chhattisgarh_map.png"
)
DELETED_PROJECTS_FILE = Path(
    "data/deleted_projects.csv"
)
PDF_FILE = (
    "data/raw/nalanda_pdf_dashboard_project_data.csv"
)
HEADER_IMAGE = "assets/Designer_4.png"
CHHATTISGARH_LOGO = "assets/cg_logo.webp"
PROJECT_IMAGE_ROOT = Path("assets/project_images")
WORK_PLAN_ROOT = Path(
    "data/project_work_plans"
)
SITE_LAYOUT_ROOT = Path(
    "data/project_site_layouts"
)
FINANCIAL_TRANSACTIONS_FILE = Path(
    "data/project_financial_transactions.csv"
)
PROJECT_INSIGHTS_CONFIG_FILE = Path(
    "data/project_insights_config.csv"
)

CHHATTISGARH_BOUNDARY_FILE = (
    Path(__file__).resolve().parent.parent
    / "assets"
    / "chhattisgarh_boundary.geojson"
)

PROJECT_INSIGHTS_HOVER_HTML = """
<div
    id="project-insights-hover-probe"
    style="
        display: none;
        width: 0;
        height: 0;
        overflow: hidden;
    "
    aria-hidden="true"
></div>
"""

PROJECT_INSIGHTS_HOVER_JS = """
export default function(component) {
    const setStateValue = (
        component
        && component.setStateValue
    );

    if (
        typeof setStateValue
        !== "function"
    ) {
        return;
    }

    let currentTarget = null;
    let lastHoverState = false;

    const updateHoverState = (
        isHovered
    ) => {
        if (
            lastHoverState
            === isHovered
        ) {
            return;
        }

        lastHoverState = isHovered;

        setStateValue(
            "hovered",
            isHovered
        );
    };

    const handleMouseEnter = () => {
        updateHoverState(true);
    };

    const handleMouseLeave = () => {
        updateHoverState(false);
    };

    const disconnectTarget = () => {
        if (!currentTarget) {
            return;
        }

        currentTarget.removeEventListener(
            "mouseenter",
            handleMouseEnter
        );

        currentTarget.removeEventListener(
            "mouseleave",
            handleMouseLeave
        );

        currentTarget = null;
    };

    const connectTarget = () => {
        const target = (
            document.querySelector(
                ".st-key-project_insights_tabs_panel"
            )
        );

        if (
            !target
            || target === currentTarget
        ) {
            return;
        }

        disconnectTarget();

        currentTarget = target;

        currentTarget.addEventListener(
            "mouseenter",
            handleMouseEnter
        );

        currentTarget.addEventListener(
            "mouseleave",
            handleMouseLeave
        );
    };

    connectTarget();

    const observer = (
        new MutationObserver(
            connectTarget
        )
    );

    observer.observe(
        document.body,
        {
            childList: true,
            subtree: true
        }
    );

    return () => {
        observer.disconnect();
        disconnectTarget();
    };
}
"""

streamlit_components_v2 = (
    importlib.import_module(
        "streamlit.components.v2"
    )
)

project_insights_hover_component = (
    streamlit_components_v2.component(
        "nalanda_project_insights_hover",
        html=PROJECT_INSIGHTS_HOVER_HTML,
        js=PROJECT_INSIGHTS_HOVER_JS
    )
)

def clean_coordinate(value):
    # This function must receive one scalar value.
    # Handle accidental Series/list input safely.
    if isinstance(value, pd.Series):
        valid_values = (
            value
            .replace(
                {
                    "": pd.NA,
                    "-": pd.NA,
                    "\\-": pd.NA,
                    "nan": pd.NA,
                    "None": pd.NA
                }
            )
            .dropna()
        )

        if valid_values.empty:
            return None

        value = valid_values.iloc[0]

    elif isinstance(
        value,
        (
            list,
            tuple
        )
    ):
        valid_values = [
            item
            for item in value
            if item is not None
            and str(item).strip() not in {
                "",
                "-",
                "\\-",
                "nan",
                "None"
            }
        ]

        if not valid_values:
            return None

        value = valid_values[0]

    if value is None:
        return None

    try:
        if bool(pd.isna(value)):
            return None
    except (
        TypeError,
        ValueError
    ):
        return None

    text = str(value).strip().upper()

    if text in {
        "",
        "-",
        "\\-",
        "NAN",
        "NONE",
        "<NA>"
    }:
        return None

    direction = None

    if "S" in text:
        direction = "S"
    elif "W" in text:
        direction = "W"
    elif "N" in text:
        direction = "N"
    elif "E" in text:
        direction = "E"

    # Degrees, minutes and seconds format
    dms_match = re.search(
        r"(\d+(?:\.\d+)?)\D+"
        r"(\d+(?:\.\d+)?)\D+"
        r"(\d+(?:\.\d+)?)",
        text
    )

    if dms_match:
        degrees = float(
            dms_match.group(1)
        )
        minutes = float(
            dms_match.group(2)
        )
        seconds = float(
            dms_match.group(3)
        )

        coordinate = (
            degrees
            + minutes / 60
            + seconds / 3600
        )

    else:
        decimal_match = re.search(
            r"-?\d+(?:\.\d+)?",
            text
        )

        if not decimal_match:
            return None

        coordinate = float(
            decimal_match.group()
        )

    if direction in {"S", "W"}:
        coordinate = -abs(
            coordinate
        )

    return coordinate


def current_user_is_admin():
    user_role = str(
        st.session_state.get(
            "role",
            st.session_state.get(
                "user_role",
                ""
            )
        )
    ).strip().casefold()

    return user_role == "admin"

def current_user_can_edit_project_data():
    return (
        current_user_is_admin()
        or current_user_can_edit_projects()
    )

def require_project_edit_access():
    if current_user_can_edit_project_data():
        return True

    st.error(
        "Your account has view-only access. Ask an Admin to grant project editing access."
    )
    return False

def require_admin():
    if not current_user_is_admin():
        st.error(
            "Only an Admin can delete dashboard data."
        )

        return False

    return True

PROJECT_ADMIN_OVERRIDES_FILE = Path(
    "data/project_admin_overrides.csv"
)

PROJECT_ADMIN_OVERRIDE_COLUMNS = [
    "division",
    "ulb",
    "seating_capacity_clean",
    "project_name",
    "status",
    "seating_capacity",
    "admin_sanction_date",
    "tender_date",
    "work_order_date",
    "work_duration_months",
    "contractor_name",
    "current_completion_date",
    "ulb_engineer_name",
    "pmc_team",
    "sanctioned_amount_lakhs",
    "amount_issued_lakhs",
    "spent_amount_lakhs",
    "updated_at",
    "updated_by"
]

DELETE_AUDIT_COLUMNS = [
    "deleted_at",
    "deleted_by",
    "action",
    "division",
    "ulb",
    "seating_capacity_clean",
    "record_type",
    "record_details"
]
def delete_uploaded_project_photos(
    division,
    ulb,
    capacity
):
    if not require_admin():
        return False

    image_directory = (
        get_project_image_directory(
            ulb,
            capacity
        )
    )

    deleted_files = []

    for image_path in (
        image_directory.iterdir()
    ):
        if (
            image_path.is_file()
            and image_path.name.startswith(
                "user_"
            )
        ):
            image_path.unlink()
            deleted_files.append(
                image_path.name
            )

    if not deleted_files:
        raise ValueError(
            "No user-uploaded photographs were found."
        )

    record_delete_audit(
        action="Delete uploaded photographs",
        division=division,
        ulb=ulb,
        capacity=capacity,
        record_type="Project photographs",
        record_details=", ".join(
            deleted_files
        )
    )

    get_project_images.clear()

    return True

def record_delete_audit(
    action,
    division,
    ulb,
    capacity,
    record_type,
    record_details=""
):
    if postgres_enabled():
        deleted_by = str(
            st.session_state.get(
                "email",
                st.session_state.get(
                    "username",
                    "Admin"
                )
            )
        ).strip()
        audit_record = {
            "deleted_at": pd.Timestamp.now().isoformat(),
            "deleted_by": deleted_by,
            "action": str(action),
            "division": str(division).strip(),
            "ulb": str(ulb).strip(),
            "seating_capacity_clean": float(capacity),
            "record_type": str(record_type),
            "record_details": str(record_details),
        }
        read_postgres_dataset(
            "delete_audit",
            DELETE_AUDIT_FILE,
            DELETE_AUDIT_COLUMNS,
        )
        append_postgres_record("delete_audit", audit_record)
        return

    DELETE_AUDIT_FILE.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    if DELETE_AUDIT_FILE.exists():
        try:
            audit_df = pd.read_csv(
                DELETE_AUDIT_FILE
            )

        except (
            OSError,
            pd.errors.EmptyDataError,
            pd.errors.ParserError
        ):
            audit_df = pd.DataFrame(
                columns=DELETE_AUDIT_COLUMNS
            )

    else:
        audit_df = pd.DataFrame(
            columns=DELETE_AUDIT_COLUMNS
        )

    deleted_by = str(
        st.session_state.get(
            "email",
            st.session_state.get(
                "username",
                "Admin"
            )
        )
    ).strip()

    audit_record = {
        "deleted_at": (
            pd.Timestamp.now().isoformat()
        ),
        "deleted_by": deleted_by,
        "action": str(action),
        "division": str(division).strip(),
        "ulb": str(ulb).strip(),
        "seating_capacity_clean": (
            float(capacity)
        ),
        "record_type": str(record_type),
        "record_details": str(
            record_details
        )
    }

    audit_df = pd.concat(
        [
            audit_df,
            pd.DataFrame(
                [audit_record]
            )
        ],
        ignore_index=True
    )

    audit_df[
        DELETE_AUDIT_COLUMNS
    ].to_csv(
        DELETE_AUDIT_FILE,
        index=False
    )
    
def get_project_match_mask(
    data_df,
    division,
    ulb,
    capacity
):
    if data_df.empty:
        return pd.Series(
            False,
            index=data_df.index,
            dtype=bool
        )

    required_columns = {
        "division",
        "ulb",
        "seating_capacity_clean"
    }

    if not required_columns.issubset(
        data_df.columns
    ):
        return pd.Series(
            False,
            index=data_df.index,
            dtype=bool
        )

    capacity_number = pd.to_numeric(
        pd.Series([capacity]),
        errors="coerce"
    ).iloc[0]

    if pd.isna(capacity_number):
        return pd.Series(
            False,
            index=data_df.index,
            dtype=bool
        )

    data_capacity = pd.to_numeric(
        data_df[
            "seating_capacity_clean"
        ],
        errors="coerce"
    )

    return (
        data_df["division"]
        .fillna("")
        .astype(str)
        .str.strip()
        .str.casefold()
        .eq(normalize_text(division))
        &
        data_df["ulb"]
        .fillna("")
        .astype(str)
        .str.strip()
        .str.casefold()
        .eq(normalize_text(ulb))
        &
        data_capacity.eq(
            float(capacity_number)
        )
    )
    
def clean_dashboard_data(df):
    df = df.copy()

    numeric_columns = [
        "progress_percent_clean",
        "seating_capacity_clean"
    ]

    for column in numeric_columns:
        if column in df.columns:
            df[column] = pd.to_numeric(
                df[column],
                errors="coerce"
            )

    for column in [
        "division",
        "ulb",
        "ulb_type",
        "project_completion_status",
        "contractor_name",
        "ontime_delayed",
        "delay_reasons"
    ]:
        if column in df.columns:
            df[column] = (
                df[column]
                .fillna("Not Available")
                .astype(str)
                .str.strip()
            )

    progress = df[
        "progress_percent_clean"
    ].fillna(0)

    status_text = (
        df["ontime_delayed"]
        .fillna("")
        .astype(str)
        .str.strip()
    )

    on_time_mask = status_text.str.fullmatch(
        r"On\s*Time",
        case=False,
        na=False
    )

    delayed_mask = status_text.str.contains(
        "Delayed",
        case=False,
        na=False,
        regex=False
    )

    not_started_mask = (
        status_text.eq("")
        | status_text.eq("-")
        | status_text.str.casefold().isin(
            {
                "nan",
                "none",
                "not available"
            }
        )
    )

    df["dashboard_status"] = "Not Started"

    df.loc[
        on_time_mask,
        "dashboard_status"
    ] = "On Time"

    df.loc[
        delayed_mask,
        "dashboard_status"
    ] = "Delayed"

    df.loc[
        not_started_mask,
        "dashboard_status"
    ] = "Not Started"

    df.loc[
        progress >= 100,
        "dashboard_status"
    ] = "Completed"

    if "ulb_type" not in df.columns:
        df["ulb_type"] = "Not Mapped"

    df["ulb_type"] = (
        df["ulb_type"]
        .fillna("Not Mapped")
        .astype(str)
        .str.replace(
            r"\s+",
            " ",
            regex=True
        )
        .str.strip()
    )

    invalid_ulb_type_mask = (
        df["ulb_type"]
        .str.casefold()
        .isin(
            {
                "",
                "nan",
                "none",
                "-",
                "not available"
            }
        )
    )

    df.loc[
        invalid_ulb_type_mask,
        "ulb_type"
    ] = "Not Mapped"

    tender_progress = pd.to_numeric(
        df["progress_percent_clean"],
        errors="coerce"
    )

    df["dashboard_tender_status"] = (
        "Tender Not Floated"
    )

    df.loc[
        tender_progress.notna()
        & tender_progress.gt(0),
        "dashboard_tender_status"
    ] = "Tender Floated"

    return df


def get_display_table(df):
    available_columns = [
        "division",
        "ulb",
        "ulb_type",
        "seating_capacity_clean",
        "progress_percent_clean",
        "dashboard_status",
        "contractor_name",
        "project_completion_status"
    ]

    selected_columns = [
        column
        for column in available_columns
        if column in df.columns
    ]

    table = df[selected_columns].copy()

    table = table.rename(
        columns={
            "division": "Division",
            "ulb": "ULB",
            "ulb_type": "ULB Type",
            "seating_capacity_clean": "Seating Capacity",
            "progress_percent_clean": "Physical Progress (%)",
            "dashboard_status": "Current Status",
            "contractor_name": "Contractor",
            "project_completion_status": "Project Status"
        }
    )

    return table

def open_division(division):
    st.session_state["division_filter"] = str(
        division
    )

    st.session_state.pop(
        "ulb_type_filter",
        None
    )

    st.session_state.pop(
        "ulb_filter",
        None
    )

    st.session_state.pop(
        "capacity_filter",
        None
    )

    st.session_state["selected_project"] = None

    st.session_state[
        "selected_project_division"
    ] = None

    st.session_state[
        "selected_project_capacity"
    ] = None

    st.rerun()

def clear_selected_project():
    st.session_state[
        "selected_project"
    ] = None

    st.session_state[
        "selected_project_division"
    ] = None

    st.session_state[
        "selected_project_capacity"
    ] = None


def return_to_dashboard_home():
    clear_selected_project()

    for key in [
        "division_filter",
        "ulb_type_filter",
        "ulb_filter",
        "capacity_filter",
        "project_status_filter",
        "tender_status_filter",
        "pending_division_filter",
        "pending_project_status_filter",
        "pending_tender_status_filter"
    ]:
        st.session_state.pop(
            key,
            None
        )

    st.session_state.pop(
        "project_return_state",
        None
    )

    st.session_state.pop(
        "reopen_previous_table",
        None
    )

    st.session_state.pop(
        "restore_dashboard_navigation",
        None
    )

def save_dashboard_return_state(
    source="dashboard"
):
    current_table_context = (
        st.session_state.get(
            "active_project_table_context"
        )
    )

    if current_table_context is not None:
        saved_table_context = {
            "title": current_table_context.get(
                "title"
            ),
            "table_df": (
                current_table_context.get(
                    "table_df"
                ).copy()
                if isinstance(
                    current_table_context.get(
                        "table_df"
                    ),
                    pd.DataFrame
                )
                else None
            )
        }
    else:
        saved_table_context = None

    st.session_state[
        "project_return_state"
    ] = {
        "source": source,

        "division_filter": (
            st.session_state.get(
                "division_filter"
            )
        ),

        "ulb_type_filter": (
            st.session_state.get(
                "ulb_type_filter"
            )
        ),

        "ulb_filter": (
            st.session_state.get(
                "ulb_filter"
            )
        ),

        "capacity_filter": (
            st.session_state.get(
                "capacity_filter"
            )
        ),

        "project_status_filter": (
            st.session_state.get(
                "project_status_filter"
            )
        ),

        "tender_status_filter": (
            st.session_state.get(
                "tender_status_filter"
            )
        ),

        "active_project_table_context": (
            saved_table_context
        )
    }
    
def restore_dashboard_return_state():
    return_state = (
        st.session_state.get(
            "project_return_state"
        )
    )

    if not return_state:
        return

    filter_defaults = {
        "division_filter": None,
        "ulb_type_filter": None,
        "ulb_filter": None,
        "capacity_filter": None,
        "project_status_filter": None,
        "tender_status_filter": None
    }

    for key, default_value in (
        filter_defaults.items()
    ):
        saved_value = return_state.get(
            key,
            default_value
        )

        st.session_state[key] = saved_value

    table_context = return_state.get(
        "active_project_table_context"
    )

    if table_context is not None:
        st.session_state[
            "active_project_table_context"
        ] = table_context

def open_project(
    ulb,
    division,
    capacity,
    source="dashboard",
    full_app_rerun=False
):
    capacity_value = pd.to_numeric(
        pd.Series([capacity]),
        errors="coerce"
    ).iloc[0]

    if pd.isna(capacity_value):
        st.error(
            "This project does not have a "
            "valid seating capacity."
        )

        return

    save_dashboard_return_state(
        source=source
    )

    st.session_state[
        "selected_project"
    ] = str(ulb).strip()

    st.session_state[
        "selected_project_division"
    ] = str(division).strip()

    st.session_state[
        "selected_project_capacity"
    ] = float(capacity_value)

    if full_app_rerun:
        st.rerun(
            scope="app"
        )
    else:
        st.rerun()
    
def render_clickable_popup_table(
    table_df,
    table_key,
    height=420,
    show_header=True,
    use_container=True
):
    display_df = table_df.reset_index(
        drop=True
    )

    required_columns = {
        "Division",
        "ULB",
        "Seating Capacity"
    }

    if not required_columns.issubset(
        display_df.columns
    ):
        st.dataframe(
            display_df,
            width="stretch",
            height=height,
            hide_index=True
        )

        return

    visible_columns = list(
        display_df.columns
    )

    column_widths = []

    for column in visible_columns:
        if column == "Division":
            column_widths.append(1.0)

        elif column == "ULB":
            column_widths.append(1.2)

        elif column == "ULB Type":
            column_widths.append(1.1)

        elif column == "Seating Capacity":
            column_widths.append(0.75)

        elif column == "Physical Progress (%)":
            column_widths.append(0.9)

        elif column == "Current Status":
            column_widths.append(1.1)

        elif column == "Contractor":
            column_widths.append(2.0)

        elif column == "Project Status":
            column_widths.append(1.5)

        else:
            column_widths.append(1.0)

    table_context = (
        st.container(
            border=True,
            height=height
        )
        if use_container
        else nullcontext()
    )

    with table_context:
        if show_header:
            header_columns = st.columns(
                column_widths,
                gap="small"
            )

            for column_index, column in enumerate(
                visible_columns
            ):
                with header_columns[column_index]:
                    st.markdown(
                        (
                            '<div class="popup-table-header">'
                            f'{escape(str(column))}'
                            '</div>'
                        ),
                        unsafe_allow_html=True
                    )

        for row_index, row in display_df.iterrows():
            row_columns = st.columns(
                column_widths,
                gap="small"
            )

            division = display_value(
                row["Division"]
            )

            ulb = display_value(
                row["ULB"]
            )

            capacity = row["Seating Capacity"]

            for column_index, column in enumerate(
                visible_columns
            ):
                raw_value = row[column]

                # Display decimal numeric values with
                # exactly two decimal places.
                if column == "Physical Progress (%)":
                    numeric_value = pd.to_numeric(
                        pd.Series([raw_value]),
                        errors="coerce"
                    ).iloc[0]

                    if pd.notna(numeric_value):
                        value = f"{float(numeric_value):.2f}"
                    else:
                        value = display_value(raw_value)

                else:
                    value = display_value(raw_value)

                with row_columns[column_index]:
                    if column == "Division":
                        if st.button(
                            value,
                            key=(
                                f"{table_key}_division_"
                                f"{row_index}"
                            ),
                            width="stretch"
                        ):
                            open_division(
                                division
                            )

                    elif column == "ULB":
                        if st.button(
                            value,
                            key=(
                                f"{table_key}_ulb_"
                                f"{row_index}"
                            ),
                            width="stretch"
                        ):
                            open_project(
                                ulb=row["ULB"],
                                division=row["Division"],
                                capacity=row["Seating Capacity"],
                                source="table"
                            )

                    else:
                        st.markdown(
                            (
                                '<div class="popup-table-cell">'
                                f'{escape(value)}'
                                '</div>'
                            ),
                            unsafe_allow_html=True
                        )


def render_filterable_table(
    table_df,
    table_key,
    height=420
):
    original_df = table_df.copy()

    filtered_df = table_df.copy()

    visible_columns = list(
        table_df.columns
    )

    column_widths = []

    for column in visible_columns:
        if column == "Division":
            column_widths.append(1.0)

        elif column == "ULB":
            column_widths.append(1.2)

        elif column == "ULB Type":
            column_widths.append(1.1)

        elif column == "Seating Capacity":
            column_widths.append(0.75)

        elif column == "Physical Progress (%)":
            column_widths.append(0.9)

        elif column == "Current Status":
            column_widths.append(1.1)

        elif column == "Contractor":
            column_widths.append(2.0)

        elif column == "Project Status":
            column_widths.append(1.5)

        else:
            column_widths.append(1.0)

    # st.markdown(
    #     '<div class="excel-filter-label">'
    #     'COLUMN FILTERS'
    #     '</div>',
    #     unsafe_allow_html=True
    # )
    with st.container(
        border=True,
        height=height,
        key=f"{table_key}_filterable_table"
    ):
        filter_columns = st.columns(
            column_widths,
            gap="small"
        )

        active_filter_count = 0

        for column_index, column in enumerate(
            visible_columns
        ):
            original_series = (
                original_df[column]
            )

            numeric_series = pd.to_numeric(
                original_series,
                errors="coerce"
            )

            non_empty_count = (
                original_series
                .replace("", pd.NA)
                .notna()
                .sum()
            )

            numeric_count = (
                numeric_series
                .notna()
                .sum()
            )

            is_numeric = (
                non_empty_count > 0
                and numeric_count
                == non_empty_count
            )

            filter_key_prefix = (
                f"{table_key}_column_"
                f"{column_index}"
            )

            with filter_columns[column_index]:
                with st.popover(
                    column,
                    key=(
                        f"{filter_key_prefix}_popover"
                    ),
                    width="stretch"
                ):
                    st.markdown(
                        f"**Filter {column}**"
                    )

                    if is_numeric:
                        minimum_value = float(
                            numeric_series.min()
                        )

                        maximum_value = float(
                            numeric_series.max()
                        )

                        if minimum_value == maximum_value:
                            st.number_input(
                                column,
                                value=minimum_value,
                                disabled=True,
                                key=(
                                    f"{filter_key_prefix}"
                                    "_fixed"
                                )
                            )

                        else:
                            selected_range = st.slider(
                                column,
                                min_value=minimum_value,
                                max_value=maximum_value,
                                value=(
                                    minimum_value,
                                    maximum_value
                                ),
                                key=(
                                    f"{filter_key_prefix}"
                                    "_range"
                                ),
                                label_visibility=(
                                    "collapsed"
                                )
                            )

                            if selected_range != (
                                minimum_value,
                                maximum_value
                            ):
                                active_filter_count += 1

                                current_numeric = pd.to_numeric(
                                    filtered_df[column],
                                    errors="coerce"
                                )

                                filtered_df = filtered_df[
                                    current_numeric.between(
                                        selected_range[0],
                                        selected_range[1],
                                        inclusive="both"
                                    )
                                ]

                    else:
                        available_values = sorted(
                            original_series
                            .fillna("Not Available")
                            .astype(str)
                            .unique()
                            .tolist()
                        )

                        selected_values = (
                            st.multiselect(
                                column,
                                options=available_values,
                                key=(
                                    f"{filter_key_prefix}"
                                    "_values"
                                ),
                                placeholder=(
                                    "Select values"
                                ),
                                label_visibility=(
                                    "collapsed"
                                )
                            )
                        )

                        if selected_values:
                            active_filter_count += 1

                            filtered_df = filtered_df[
                                filtered_df[column]
                                .fillna("Not Available")
                                .astype(str)
                                .isin(selected_values)
                            ]

                    column_search = st.text_input(
                        f"Search {column}",
                        key=(
                            f"{filter_key_prefix}"
                            "_search"
                        ),
                        placeholder=(
                            f"Search {column}"
                        ),
                        label_visibility="collapsed"
                    )

                    if column_search:
                        active_filter_count += 1

                        column_search_value = (
                            column_search
                            .strip()
                            .casefold()
                        )

                        filtered_df = filtered_df[
                            filtered_df[column]
                            .fillna("")
                            .astype(str)
                            .str.casefold()
                            .str.contains(
                                column_search_value,
                                regex=False,
                                na=False
                            )
                        ]

        result_text = (
            f"Showing {len(filtered_df)} "
            f"of {len(original_df)} records"
        )

        if active_filter_count > 0:
            result_text += (
                f" • {active_filter_count} "
                "active column filter"
            )

            if active_filter_count != 1:
                result_text += "s"

        # st.caption(
        #     result_text
        # )

        render_clickable_popup_table(
            table_df=filtered_df,
            table_key=table_key,
            height=height,
            show_header=False,
            use_container=False
        )

    return filtered_df, result_text
def handle_project_table_dismiss():
    st.session_state[
        "project_table_dialog_open"
    ] = False

    st.session_state.pop(
        "active_project_table_context",
        None
    )

    st.session_state.pop(
        "pending_tender_table",
        None
    )

@st.dialog(
    " ",
    width="large",
    on_dismiss=handle_project_table_dismiss
)
def show_kpi_table(
    title,
    table_df
):
    st.session_state[
        "project_table_dialog_open"
    ] = True

    st.session_state[
        "active_project_table_context"
    ] = {
        "title": title,
        "table_df": (
            table_df.copy()
            if isinstance(
                table_df,
                pd.DataFrame
            )
            else None
        )
    }

    # Used only for scoped dialog CSS.
    st.markdown(
        '<div class="project-kpi-dialog-marker"></div>',
        unsafe_allow_html=True
    )

    # Dynamic title at the top.
    st.markdown(
        (
            '<div class="project-kpi-dialog-title">'
            f'{escape(str(title))}'
            '</div>'
        ),
        unsafe_allow_html=True
    )

    # Record count and download button row.
    (
        result_count_column,
        download_column
    ) = st.columns(
        [4.5, 1.35],
        gap="small",
        vertical_alignment="center"
    )

    with result_count_column:
        result_count_placeholder = st.empty()

    with download_column:
        download_placeholder = st.empty()

    display_df = get_display_table(
        table_df
    )

    table_key = (
        "project_table_"
        + title.lower()
        .replace(" ", "_")
        .replace("/", "_")
        .replace("%", "percent")
    )

    (
        filtered_df,
        result_text
    ) = render_filterable_table(
        display_df,
        table_key=table_key,
        height=420
    )

    result_count_placeholder.markdown(
        (
            '<div class="project-table-result-count">'
            f'{escape(result_text)}'
            '</div>'
        ),
        unsafe_allow_html=True
    )

    csv_data = (
        filtered_df
        .to_csv(index=False)
        .encode("utf-8")
    )

    download_placeholder.download_button(
        label="Download",
        data=csv_data,
        file_name=(
            title.lower()
            .replace(" ", "_")
            .replace("/", "_")
            + ".csv"
        ),
        mime="text/csv",
        key=(
            "download_project_table_"
            + table_key
        ),
        width="stretch",
        on_click="ignore"
    )

def render_kpi_button(
    column,
    value,
    label,
    key,
    table_df
):
    with column:
        selected = st.button(
            f"{value}\n{label}",
            key=key,
            width="stretch"
        )

        if selected:
            show_kpi_table(
                label,
                table_df
            )

def find_first_column(
    df,
    possible_columns
):
    for column in possible_columns:
        if column in df.columns:
            return column

    return None

def get_financial_year(date_value):
    if pd.isna(date_value):
        return "Not Available"

    date_value = pd.Timestamp(
        date_value
    )

    if date_value.month >= 4:
        start_year = date_value.year
        end_year = date_value.year + 1

    else:
        start_year = date_value.year - 1
        end_year = date_value.year

    return (
        f"{start_year}-"
        f"{str(end_year)[-2:]}"
    )

def get_project_record_key(
    division,
    ulb,
    capacity
):
    capacity_number = pd.to_numeric(
        pd.Series([capacity]),
        errors="coerce"
    ).iloc[0]

    capacity_key = (
        ""
        if pd.isna(capacity_number)
        else f"{float(capacity_number):g}"
    )

    return (
        normalize_text(division),
        normalize_text(ulb),
        capacity_key
    )


def load_project_updates():
    update_columns = [
        "division",
        "ulb",
        "seating_capacity_clean",
        "progress_percent_clean",
        "library_building",
        "boundary_wall",
        "shop_cafeteria",
        "other_works",
        "delay_reasons",
        "backup_plan",
        "date_updated",
        "updated_at"
    ]

    # Dashboard reads use the local mirror so a cold database connection
    # cannot delay the initial page render. Edit paths mirror writes to both.
    if not PROJECT_UPDATES_FILE.exists():
        return pd.DataFrame(
            columns=update_columns
        )

    try:
        updates_df = pd.read_csv(
            PROJECT_UPDATES_FILE
        )

    except (
        OSError,
        pd.errors.EmptyDataError,
        pd.errors.ParserError
    ):
        return pd.DataFrame(
            columns=update_columns
        )

    for column in update_columns:
        if column not in updates_df.columns:
            updates_df[column] = pd.NA

    return updates_df[
        update_columns
    ]



def save_project_update(
    division,
    ulb,
    capacity,
    physical_progress,
    library_building,
    boundary_wall,
    shop_cafeteria,
    other_works,
    delay_reason,
    backup_plan
):
    if not require_project_edit_access():
        raise PermissionError(
            "Project editing access is required to update progress."
        )

    PROJECT_UPDATES_FILE.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    updates_df = load_project_updates()

    required_columns = [
        "division",
        "ulb",
        "seating_capacity_clean",
        "progress_percent_clean",
        "library_building",
        "boundary_wall",
        "shop_cafeteria",
        "other_works",
        "delay_reasons",
        "backup_plan",
        "date_updated",
        "updated_at"
    ]

    for column in required_columns:
        if column not in updates_df.columns:
            updates_df[column] = pd.NA

    capacity_number = pd.to_numeric(
        pd.Series([capacity]),
        errors="coerce"
    ).iloc[0]

    if pd.isna(capacity_number):
        raise ValueError(
            "Invalid project seating capacity."
        )

    division_key = normalize_text(
        division
    )

    ulb_key = normalize_text(
        ulb
    )

    if updates_df.empty:
        matching_mask = pd.Series(
            False,
            index=updates_df.index,
            dtype=bool
        )

    else:
        existing_capacity = pd.to_numeric(
            updates_df[
                "seating_capacity_clean"
            ],
            errors="coerce"
        )

        matching_mask = (
            updates_df["division"]
            .fillna("")
            .astype(str)
            .str.strip()
            .str.casefold()
            .eq(division_key)
            &
            updates_df["ulb"]
            .fillna("")
            .astype(str)
            .str.strip()
            .str.casefold()
            .eq(ulb_key)
            &
            existing_capacity.eq(
                float(capacity_number)
            )
        )

    updated_datetime = pd.Timestamp.now()

    update_record = {
        "division": str(division).strip(),
        "ulb": str(ulb).strip(),
        "seating_capacity_clean": float(
            capacity_number
        ),
        "progress_percent_clean": float(
            physical_progress
        ),
        "library_building": (
            str(library_building).strip()
        ),
        "boundary_wall": (
            str(boundary_wall).strip()
        ),
        "shop_cafeteria": (
            str(shop_cafeteria).strip()
        ),
        "other_works": (
            str(other_works).strip()
        ),
        "delay_reasons": (
            str(delay_reason).strip()
        ),
        "backup_plan": (
            str(backup_plan).strip()
        ),
        "date_updated": (
            updated_datetime.strftime(
                "%Y-%m-%d"
            )
        ),
        "updated_at": (
            updated_datetime.isoformat()
        )
    }

    if matching_mask.any():
        matching_index = (
            updates_df.index[
                matching_mask
            ][0]
        )

        for column, value in (
            update_record.items()
        ):
            updates_df.at[
                matching_index,
                column
            ] = value

    else:
        updates_df = pd.concat(
            [
                updates_df,
                pd.DataFrame(
                    [update_record]
                )
            ],
            ignore_index=True
        )

    updates_df[
        required_columns
    ].to_csv(
        PROJECT_UPDATES_FILE,
        index=False
    )

    if postgres_enabled():
        upsert_postgres_record(
            "project_updates",
            update_record,
        )

FINANCIAL_TRANSACTION_COLUMNS = [
    "transaction_id",
    "division",
    "ulb",
    "seating_capacity_clean",
    "transaction_type",
    "amount_lakhs",
    "transaction_date",
    "remarks",
    "created_at"
]


def load_financial_transactions():
    postgres_transactions = read_postgres_dataset(
        "financial_transactions",
        FINANCIAL_TRANSACTIONS_FILE,
        FINANCIAL_TRANSACTION_COLUMNS,
    )
    if postgres_transactions is not None:
        if not postgres_transactions.empty:
            postgres_transactions["amount_lakhs"] = pd.to_numeric(
                postgres_transactions["amount_lakhs"],
                errors="coerce",
            )
            postgres_transactions["transaction_date"] = pd.to_datetime(
                postgres_transactions["transaction_date"],
                errors="coerce",
            )
        return postgres_transactions[FINANCIAL_TRANSACTION_COLUMNS]

    if not FINANCIAL_TRANSACTIONS_FILE.exists():
        return pd.DataFrame(
            columns=FINANCIAL_TRANSACTION_COLUMNS
        )

    try:
        transactions_df = pd.read_csv(
            FINANCIAL_TRANSACTIONS_FILE
        )

    except (
        OSError,
        pd.errors.EmptyDataError,
        pd.errors.ParserError
    ):
        return pd.DataFrame(
            columns=FINANCIAL_TRANSACTION_COLUMNS
        )

    for column in FINANCIAL_TRANSACTION_COLUMNS:
        if column not in transactions_df.columns:
            transactions_df[column] = pd.NA

    transactions_df["amount_lakhs"] = (
        pd.to_numeric(
            transactions_df[
                "amount_lakhs"
            ],
            errors="coerce"
        )
    )

    transactions_df["transaction_date"] = (
        pd.to_datetime(
            transactions_df[
                "transaction_date"
            ],
            errors="coerce"
        )
    )
    
    missing_id_mask = (
        transactions_df["transaction_id"]
        .fillna("")
        .astype(str)
        .str.strip()
        .eq("")
    )

    if missing_id_mask.any():
        transactions_df.loc[
            missing_id_mask,
            "transaction_id"
        ] = [
            uuid4().hex
            for _ in range(
                int(missing_id_mask.sum())
            )
        ]

        transactions_df.to_csv(
            FINANCIAL_TRANSACTIONS_FILE,
            index=False
        )

    return transactions_df[
        FINANCIAL_TRANSACTION_COLUMNS
    ]

def delete_financial_transaction(
    transaction_id
):
    if not require_admin():
        return False

    transactions_df = (
        load_financial_transactions()
    )

    transaction_match = (
        transactions_df[
            "transaction_id"
        ]
        .fillna("")
        .astype(str)
        .eq(str(transaction_id))
    )

    if not transaction_match.any():
        raise ValueError(
            "The selected transaction was not found."
        )

    transaction_row = (
        transactions_df.loc[
            transaction_match
        ].iloc[0]
    )

    remaining_transactions = (
        transactions_df.loc[
            ~transaction_match
        ].copy()
    )

    if postgres_enabled():
        delete_postgres_record(
            "financial_transactions",
            f"transaction:{transaction_id}",
        )
    else:
        remaining_transactions.to_csv(
            FINANCIAL_TRANSACTIONS_FILE,
            index=False
        )

    record_delete_audit(
        action="Delete transaction",
        division=transaction_row[
            "division"
        ],
        ulb=transaction_row["ulb"],
        capacity=transaction_row[
            "seating_capacity_clean"
        ],
        record_type=transaction_row[
            "transaction_type"
        ],
        record_details=(
            f"Amount: "
            f"{transaction_row['amount_lakhs']} "
            f"Lakhs; Date: "
            f"{transaction_row['transaction_date']}; "
            f"Remarks: "
            f"{transaction_row['remarks']}"
        )
    )

    return True

def get_project_financial_transactions(
    division,
    ulb,
    capacity,
    transactions_df=None,
):
    if transactions_df is None:
        transactions_df = load_financial_transactions()

    if transactions_df.empty:
        return transactions_df

    capacity_number = pd.to_numeric(
        pd.Series([capacity]),
        errors="coerce"
    ).iloc[0]

    if pd.isna(capacity_number):
        return pd.DataFrame(
            columns=FINANCIAL_TRANSACTION_COLUMNS
        )

    transaction_capacity = pd.to_numeric(
        transactions_df[
            "seating_capacity_clean"
        ],
        errors="coerce"
    )

    project_transactions = transactions_df[
        (
            transactions_df["division"]
            .fillna("")
            .astype(str)
            .str.strip()
            .str.casefold()
            == normalize_text(division)
        )
        &
        (
            transactions_df["ulb"]
            .fillna("")
            .astype(str)
            .str.strip()
            .str.casefold()
            == normalize_text(ulb)
        )
        &
        (
            transaction_capacity
            == float(capacity_number)
        )
    ].copy()

    project_transactions[
        "transaction_date"
    ] = pd.to_datetime(
        project_transactions[
            "transaction_date"
        ],
        errors="coerce"
    )

    return project_transactions.sort_values(
        by=[
            "transaction_date",
            "created_at"
        ],
        ascending=[
            False,
            False
        ],
        na_position="last"
    )

def get_project_financial_summary(
    project_row,
    transactions_df=None,
):
    division = project_row.get(
        "division"
    )
    ulb = project_row.get(
        "ulb"
    )
    capacity = project_row.get(
        "seating_capacity_clean"
    )

    transactions_df = (
        get_project_financial_transactions(
            division=division,
            ulb=ulb,
            capacity=capacity,
            transactions_df=transactions_df,
        )
    )

    opening_sanctioned = pd.to_numeric(
        pd.Series([
            project_row.get(
                "sanctioned_amount_lakhs"
            )
        ]),
        errors="coerce"
    ).iloc[0]

    opening_released = pd.to_numeric(
        pd.Series([
            project_row.get(
                "amount_issued_lakhs"
            )
        ]),
        errors="coerce"
    ).iloc[0]

    opening_expenditure = pd.to_numeric(
        pd.Series([
            project_row.get(
                "spent_amount_lakhs"
            )
        ]),
        errors="coerce"
    ).iloc[0]

    opening_sanctioned = (
        0.0
        if pd.isna(opening_sanctioned)
        else float(opening_sanctioned)
    )
    opening_released = (
        0.0
        if pd.isna(opening_released)
        else float(opening_released)
    )
    opening_expenditure = (
        0.0
        if pd.isna(opening_expenditure)
        else float(opening_expenditure)
    )

    sanctioned_additions = 0.0
    released_additions = 0.0
    expenditure_additions = 0.0
    revised_sanctioned = None

    if not transactions_df.empty:
        transaction_amounts = pd.to_numeric(
            transactions_df["amount_lakhs"],
            errors="coerce"
        ).fillna(0.0)

        sanctioned_transactions = (
            transactions_df[
                transactions_df[
                    "transaction_type"
                ].eq("Sanctioned")
            ].copy()
        )

        released_additions = float(
            transaction_amounts[
                transactions_df[
                    "transaction_type"
                ].eq("Released")
            ].sum()
        )

        expenditure_additions = float(
            transaction_amounts[
                transactions_df[
                    "transaction_type"
                ].eq("Expenditure")
            ].sum()
        )

        if not sanctioned_transactions.empty:
            sanctioned_transactions[
                "transaction_date"
            ] = pd.to_datetime(
                sanctioned_transactions[
                    "transaction_date"
                ],
                errors="coerce"
            )

            sanctioned_transactions[
                "created_at_parsed"
            ] = pd.to_datetime(
                sanctioned_transactions[
                    "created_at"
                ],
                errors="coerce"
            )

            sanctioned_transactions = (
                sanctioned_transactions.sort_values(
                    by=[
                        "transaction_date",
                        "created_at_parsed"
                    ],
                    ascending=[True, True],
                    na_position="last"
                )
            )

            revised_value = pd.to_numeric(
                pd.Series([
                    sanctioned_transactions
                    .iloc[-1]
                    .get("amount_lakhs")
                ]),
                errors="coerce"
            ).iloc[0]

            if not pd.isna(revised_value):
                revised_sanctioned = float(
                    revised_value
                )

    total_sanctioned = (
        revised_sanctioned
        if revised_sanctioned is not None
        else opening_sanctioned
    )

    return {
        "opening_sanctioned": opening_sanctioned,
        "opening_released": opening_released,
        "opening_expenditure": opening_expenditure,
        "sanctioned_additions": sanctioned_additions,
        "released_additions": released_additions,
        "expenditure_additions": expenditure_additions,
        "revised_sanctioned": revised_sanctioned,
        "total_sanctioned": total_sanctioned,
        "total_released": (
            opening_released
            + released_additions
        ),
        "total_expenditure": (
            opening_expenditure
            + expenditure_additions
        ),
        "transactions": transactions_df
    }

def save_financial_transaction(
    division,
    ulb,
    capacity,
    transaction_type,
    amount_lakhs,
    transaction_date,
    remarks=""
):
    if not require_project_edit_access():
        raise PermissionError(
            "Project editing access is required to add financial transactions."
        )

    amount_number = pd.to_numeric(
        pd.Series([amount_lakhs]),
        errors="coerce"
    ).iloc[0]

    capacity_number = pd.to_numeric(
        pd.Series([capacity]),
        errors="coerce"
    ).iloc[0]

    if pd.isna(amount_number):
        raise ValueError(
            "Enter a valid transaction amount."
        )

    if float(amount_number) <= 0:
        raise ValueError(
            "Transaction amount must be greater than zero."
        )

    if pd.isna(capacity_number):
        raise ValueError(
            "Invalid project seating capacity."
        )

    valid_transaction_types = {
        "Sanctioned",
        "Released",
        "Expenditure"
    }

    if transaction_type not in valid_transaction_types:
        raise ValueError(
            "Invalid financial transaction type."
        )

    transaction_date_value = pd.to_datetime(
        transaction_date,
        errors="coerce"
    )

    if pd.isna(transaction_date_value):
        raise ValueError(
            "Enter a valid transaction date."
        )

    FINANCIAL_TRANSACTIONS_FILE.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    transactions_df = (
        load_financial_transactions()
    )

    new_transaction = {
        "division": str(division).strip(),
        "ulb": str(ulb).strip(),
        "seating_capacity_clean": float(
            capacity_number
        ),
        "transaction_type": (
            transaction_type
        ),
        "amount_lakhs": float(
            amount_number
        ),
        "transaction_date": (
            transaction_date_value.strftime(
                "%Y-%m-%d"
            )
        ),
        "remarks": str(remarks).strip(),
        "created_at": (
            pd.Timestamp.now().isoformat()
        ),
        "transaction_id": uuid4().hex,
    }

    if postgres_enabled():
        upsert_postgres_record(
            "financial_transactions",
            new_transaction,
        )
        return

    transactions_df = pd.concat(
        [
            transactions_df,
            pd.DataFrame(
                [new_transaction]
            )
        ],
        ignore_index=True
    )

    transactions_df.to_csv(
        FINANCIAL_TRANSACTIONS_FILE,
        index=False
    )

def load_project_admin_overrides():
    if not PROJECT_ADMIN_OVERRIDES_FILE.exists():
        return pd.DataFrame(
            columns=PROJECT_ADMIN_OVERRIDE_COLUMNS
        )

    try:
        overrides_df = pd.read_csv(
            PROJECT_ADMIN_OVERRIDES_FILE
        )

    except (
        OSError,
        pd.errors.EmptyDataError,
        pd.errors.ParserError
    ):
        return pd.DataFrame(
            columns=PROJECT_ADMIN_OVERRIDE_COLUMNS
        )

    for column in PROJECT_ADMIN_OVERRIDE_COLUMNS:
        if column not in overrides_df.columns:
            overrides_df[column] = pd.NA

    return overrides_df[
        PROJECT_ADMIN_OVERRIDE_COLUMNS
    ]


def save_project_admin_overrides(
    overrides_df
):
    PROJECT_ADMIN_OVERRIDES_FILE.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    overrides_df[
        PROJECT_ADMIN_OVERRIDE_COLUMNS
    ].to_csv(
        PROJECT_ADMIN_OVERRIDES_FILE,
        index=False
    )

    if postgres_enabled():
        replace_postgres_dataset(
            "project_admin_overrides",
            overrides_df,
            PROJECT_ADMIN_OVERRIDE_COLUMNS,
        )
        return


def get_admin_override_mask(
    overrides_df,
    division,
    ulb,
    capacity
):
    if overrides_df.empty:
        return pd.Series(
            False,
            index=overrides_df.index,
            dtype=bool
        )

    override_capacity = pd.to_numeric(
        overrides_df[
            "seating_capacity_clean"
        ],
        errors="coerce"
    )

    capacity_number = pd.to_numeric(
        pd.Series([capacity]),
        errors="coerce"
    ).iloc[0]

    if pd.isna(capacity_number):
        return pd.Series(
            False,
            index=overrides_df.index,
            dtype=bool
        )

    return (
        overrides_df["division"]
        .fillna("")
        .astype(str)
        .str.strip()
        .str.casefold()
        .eq(normalize_text(division))
        &
        overrides_df["ulb"]
        .fillna("")
        .astype(str)
        .str.strip()
        .str.casefold()
        .eq(normalize_text(ulb))
        &
        override_capacity.eq(
            float(capacity_number)
        )
    )


def save_project_admin_fields(
    project_row: pd.Series,
    updated_fields: dict[str, Any]
) -> bool:

    if not require_project_edit_access():
        raise PermissionError(
            "Project editing access is required to edit project information."
        )

    division = project_row.get(
        "division"
    )

    ulb = project_row.get(
        "ulb"
    )

    capacity = project_row.get(
        "seating_capacity_clean"
    )

    capacity_number = pd.to_numeric(
        pd.Series([capacity]),
        errors="coerce"
    ).iloc[0]

    if pd.isna(capacity_number):
        raise ValueError(
            "Invalid project seating capacity."
        )

    overrides_df = (
        load_project_admin_overrides()
    )

    matching_mask = get_admin_override_mask(
        overrides_df,
        division,
        ulb,
        capacity_number
    )

    updated_by = str(
        st.session_state.get(
            "username",
            "Admin"
        )
        or "Admin"
    ).strip()
    base_record: dict[str, Any] = {
        column: pd.NA
        for column
        in PROJECT_ADMIN_OVERRIDE_COLUMNS
    }

    base_record["division"] = str(
        division
    ).strip()

    base_record["ulb"] = str(
        ulb
    ).strip()

    base_record[
        "seating_capacity_clean"
    ] = float(
        capacity_number
    )

    base_record[
        "updated_at"
    ] = pd.Timestamp.now().isoformat()

    base_record[
        "updated_by"
    ] = updated_by

    for column, value in (
        updated_fields.items()
    ):
        if (
            column
            in PROJECT_ADMIN_OVERRIDE_COLUMNS
        ):
            base_record[column] = value

    if matching_mask.any():
        matching_index = (
            overrides_df.index[
                matching_mask
            ][0]
        )

        for column, value in (
            updated_fields.items()
        ):
            if (
                column
                in PROJECT_ADMIN_OVERRIDE_COLUMNS
            ):
                overrides_df.at[
                    matching_index,
                    column
                ] = value

        overrides_df.at[
            matching_index,
            "updated_at"
        ] = pd.Timestamp.now().isoformat()

        overrides_df.at[
            matching_index,
            "updated_by"
        ] = updated_by

    else:
        overrides_df = pd.concat(
            [
                overrides_df,
                pd.DataFrame(
                    [base_record]
                )
            ],
            ignore_index=True
        )

    if postgres_enabled():
        saved_record = (
            overrides_df.loc[matching_index].to_dict()
            if matching_mask.any()
            else base_record
        )
        upsert_postgres_record(
            "project_admin_overrides",
            saved_record,
        )
    else:
        save_project_admin_overrides(
            overrides_df
        )

    return True

PROJECT_INFORMATION_COLUMNS = [
    "project_name",
    "status",
    "seating_capacity",
    "admin_sanction_date",
    "tender_date",
    "work_order_date",
    "work_duration_months",
    "contractor_name",
    "current_completion_date",
    "ulb_engineer_name",
    "pmc_team"
]


def safe_date_input_value(value):
    parsed_date = pd.to_datetime(
        value,
        errors="coerce",
        dayfirst=True
    )

    if pd.isna(parsed_date):
        return None

    return parsed_date.date()


@st.dialog(
    "Manage Project Information",
    width="large",
    on_dismiss="rerun"
)
def show_project_information_admin_dialog(
    project_row
):
    if not current_user_can_edit_project_data():
        st.error(
            "Your account does not have project editing access."
        )
        return

    information_action = st.radio(
        "Project information action",
        options=(
            ["Edit Information", "Delete Admin Edits"]
            if current_user_is_admin()
            else ["Edit Information"]
        ),
        horizontal=True,
        label_visibility="collapsed",
        key="project_information_management_action"
    )

    if information_action == "Edit Information":
        with st.form(
            "edit_project_information_form"
        ):
            project_name = st.text_input(
                "Project Name",
                value=str(
                    project_row.get(
                        "project_name",
                        ""
                    )
                    or ""
                )
            )

            status = st.text_input(
                "Status",
                value=str(
                    project_row.get(
                        "status",
                        ""
                    )
                    or ""
                )
            )

            seating_capacity = st.number_input(
                "Seating Capacity",
                min_value=0.0,
                value=float(
                    pd.to_numeric(
                        pd.Series(
                            [
                                project_row.get(
                                    "seating_capacity",
                                    0
                                )
                            ]
                        ),
                        errors="coerce"
                    ).fillna(0).iloc[0]
                ),
                step=1.0
            )

            left_column, right_column = (
                st.columns(2)
            )

            with left_column:
                sanction_date = st.date_input(
                    "Sanction Date",
                    value=safe_date_input_value(
                        project_row.get(
                            "admin_sanction_date"
                        )
                    )
                )

                work_order_date = st.date_input(
                    "Work Order Date",
                    value=safe_date_input_value(
                        project_row.get(
                            "work_order_date"
                        )
                    )
                )

                completion_date = st.date_input(
                    "Completion Date",
                    value=safe_date_input_value(
                        project_row.get(
                            "current_completion_date"
                        )
                    )
                )

                ulb_engineer = st.text_input(
                    "ULB Engineer",
                    value=str(
                        project_row.get(
                            "ulb_engineer_name",
                            ""
                        )
                        or ""
                    )
                )

            with right_column:
                tender_date = st.date_input(
                    "Tender Date",
                    value=safe_date_input_value(
                        project_row.get(
                            "tender_date"
                        )
                    )
                )

                work_duration = st.text_input(
                    "Project Timeline",
                    value=str(
                        project_row.get(
                            "work_duration_months",
                            ""
                        )
                        or ""
                    )
                )

                contractor_name = st.text_input(
                    "Contractor Name",
                    value=str(
                        project_row.get(
                            "contractor_name",
                            ""
                        )
                        or ""
                    )
                )

                pmc_team = st.text_input(
                    "PMC Team Member",
                    value=str(
                        project_row.get(
                            "pmc_team",
                            ""
                        )
                        or ""
                    )
                )

            save_information = (
                st.form_submit_button(
                    "Save Project Information",
                    type="primary",
                    width="stretch"
                )
            )

        if save_information:
            updated_fields = {
                "project_name": (
                    project_name.strip()
                ),
                "status": status.strip(),
                "seating_capacity": float(
                    seating_capacity
                ),
                "admin_sanction_date": (
                    sanction_date.isoformat()
                    if sanction_date
                    else pd.NA
                ),
                "tender_date": (
                    tender_date.isoformat()
                    if tender_date
                    else pd.NA
                ),
                "work_order_date": (
                    work_order_date.isoformat()
                    if work_order_date
                    else pd.NA
                ),
                "work_duration_months": (
                    work_duration.strip()
                ),
                "contractor_name": (
                    contractor_name.strip()
                ),
                "current_completion_date": (
                    completion_date.isoformat()
                    if completion_date
                    else pd.NA
                ),
                "ulb_engineer_name": (
                    ulb_engineer.strip()
                ),
                "pmc_team": (
                    pmc_team.strip()
                )
            }

            save_project_admin_fields(
                project_row,
                updated_fields
            )

            st.session_state[
                "project_admin_message"
            ] = (
                "Project information updated."
            )

            st.rerun(
                scope="app"
            )

    elif information_action == "Delete Admin Edits":
        st.warning(
            (
                "This removes only Admin-entered "
                "project-information overrides. "
                "The original source values will return."
            )
        )

        confirm_delete = st.checkbox(
            (
                "I understand that the original "
                "project values will be restored."
            ),
            key="confirm_delete_project_information"
        )

        if st.button(
            "Delete Project Information Edits",
            type="primary",
            disabled=not confirm_delete,
            width="stretch",
            key="delete_project_information_edits"
        ):
            try:
                delete_project_admin_fields(
                    project_row,
                    PROJECT_INFORMATION_COLUMNS,
                    (
                        "Delete project information "
                        "overrides"
                    )
                )

            except ValueError as error:
                st.error(
                    str(error)
                )
                return

            st.session_state[
                "project_admin_message"
            ] = (
                "Project information edits deleted."
            )

            st.rerun(
                scope="app"
            )

def has_actual_value(
    value: Any
) -> bool:
    if value is None:
        return False

    try:
        missing_value = bool(
            pd.isna(value)
        )
    except (
        TypeError,
        ValueError
    ):
        missing_value = False

    if missing_value:
        return False

    value_text = str(
        value
    ).strip()

    return value_text.casefold() not in {
        "",
        "nan",
        "none",
        "<na>",
        "nat"
    }

def delete_project_admin_fields(
    project_row,
    columns_to_delete,
    action_name
):
    if not require_admin():
        return False

    division = project_row.get(
        "division"
    )

    ulb = project_row.get(
        "ulb"
    )

    capacity = project_row.get(
        "seating_capacity_clean"
    )

    overrides_df = (
        load_project_admin_overrides()
    )

    matching_mask = get_admin_override_mask(
        overrides_df,
        division,
        ulb,
        capacity
    )

    if not matching_mask.any():
        raise ValueError(
            (
                "No Admin-entered data exists "
                "for this section."
            )
        )

    matching_index = (
        overrides_df.index[
            matching_mask
        ][0]
    )

    for column in columns_to_delete:
        if column in overrides_df.columns:
            overrides_df.at[
                matching_index,
                column
            ] = pd.NA

    editable_columns = [
        column
        for column
        in PROJECT_ADMIN_OVERRIDE_COLUMNS
        if column not in {
            "division",
            "ulb",
            "seating_capacity_clean",
            "updated_at",
            "updated_by"
        }
    ]

    remaining_values = (
        overrides_df.loc[
            [matching_index],
            editable_columns
        ]
    )

    remaining_value_list: list[Any] = (
        remaining_values
        .to_numpy()
        .ravel()
        .tolist()
    )

    has_remaining_values = any(
        has_actual_value(
            value
        )
        for value
        in remaining_value_list
    )

    if not has_remaining_values:
        overrides_df = overrides_df.drop(
            index=matching_index
        )

    if postgres_enabled():
        if has_remaining_values:
            upsert_postgres_record(
                "project_admin_overrides",
                overrides_df.loc[matching_index].to_dict(),
            )
        else:
            delete_postgres_project_records(
                "project_admin_overrides",
                division,
                ulb,
                capacity,
            )
    else:
        save_project_admin_overrides(
            overrides_df.reset_index(
                drop=True
            )
        )

    record_delete_audit(
        action=action_name,
        division=division,
        ulb=ulb,
        capacity=capacity,
        record_type="Admin override",
        record_details=(
            "Deleted fields: "
            + ", ".join(
                columns_to_delete
            )
        )
    )

    return True

def _load_normalized_projects_from_excel():
    projects_df = pd.read_excel(
        DATA_FILE,
        sheet_name=0,
        header=[2, 3],
        engine="openpyxl"
    )

    flattened_columns = []

    for main_header, sub_header in projects_df.columns:
        main_header = str(main_header).strip()
        sub_header = str(sub_header).strip()

        main_header = (
            main_header
            .replace("\n", " ")
            .replace("\r", " ")
        )

        sub_header = (
            sub_header
            .replace("\n", " ")
            .replace("\r", " ")
        )

        main_header = " ".join(
            main_header.split()
        )

        sub_header = " ".join(
            sub_header.split()
        )

        if (
            sub_header
            and not sub_header.startswith("Unnamed:")
            and sub_header.casefold() != "nan"
        ):
            final_header = sub_header
        else:
            final_header = main_header

        flattened_columns.append(
            final_header
        )

    projects_df.columns = flattened_columns

    # ==========================================
    # FIX SHIFTED COLUMNS IN ORIGINAL EXCEL
    # ==========================================
    corrected_columns = list(
        projects_df.columns
    )
    
    # Column D contains ULB Type in the current Excel
    # file, but its Excel heading is blank.
    # Column D contains ULB Type.
    if len(corrected_columns) >= 4:
        corrected_columns[3] = "ulb_type"

    # Columns after ULB Type are shifted by one.
    if len(corrected_columns) >= 27:
        corrected_columns[16] = (
            "library_building"
        )

        corrected_columns[17] = (
            "boundary_wall"
        )

        corrected_columns[18] = (
            "shop_cafeteria"
        )

        corrected_columns[19] = (
            "other_works"
        )

        corrected_columns[20] = (
            "project_completion_status"
        )

        corrected_columns[21] = (
            "current_completion_date"
        )

        corrected_columns[22] = (
            "ontime_delayed"
        )

        corrected_columns[23] = (
            "delay_reasons"
        )

        corrected_columns[24] = (
            "backup_plan"
        )

        corrected_columns[25] = (
            "latitude"
        )

        corrected_columns[26] = (
            "longitude"
        )

    projects_df.columns = corrected_columns

    column_mapping = {
        "S. No.": "serial_number",
        "S.No.": "serial_number",

        "Division": "division",
        "ULB Type": "ulb_type",
        "ULB type": "ulb_type",
        "ULB TYPE": "ulb_type",
        "ULB with Seating capacity": (
            "ulb_with_seating_capacity"
        ),

        "ULB with Seating Capacity": (
            "ulb_with_seating_capacity"
        ),

        "Administrative Sanction Date": (
            "admin_sanction_date"
        ),

        "Sanction Amount (in Lakh)": (
            "sanctioned_amount_lakhs"
        ),
        "Released Date": "released_date",
        "Release Date": "released_date",
        "Amount Issued Date": "released_date",
        "Expenditure Date": "expenditure_date",
        "Expense Date": "expenditure_date",

        "Tender Date": "tender_date",

        "Work Order Date": "work_order_date",

        "Work Timeline (Including rainy Season)": (
            "work_duration_months"
        ),

        "Amount Issued (in Lakh)": (
            "amount_issued_lakhs"
        ),

        "Expenditure Amount (in Lakh)": (
            "spent_amount_lakhs"
        ),

        "Contractor Name": "contractor_name",

        "ULB Engineer Name": (
            "ulb_engineer_name"
        ),

        "PMC: Bureau Veritas": "pmc_team",

        "Work status (at present) in %": (
            "progress_percentage_original"
        ),

        "Time spent so far": "time_spent",

        "Status": "status",

        "Actual Completion Date": (
            "current_completion_date"
        ),

        "Project completion status": (
            "ontime_delayed"
        ),

        "Reason(s)": "delay_reasons",

        "Backup Plan / Work Completion Plan": (
            "backup_plan"
        ),

        "Lattitude": "latitude",
        "Latitude": "latitude",
        "Longitude": "longitude",

        "Library Building": "library_building",

        "Boundary wall": "boundary_wall",
        "Boundary Wall": "boundary_wall",

        "Shop/ Cafeteria/ Kids Library": (
            "shop_cafeteria"
        ),

        "Other works": "other_works",
        "Other Works": "other_works",

        "Project completion status": (
            "ontime_delayed"
        ),

        "Reason(s)": "delay_reasons",

        "Backup Plan / Work Completion Plan": (
            "backup_plan"
        ),

        "Lattitude": "latitude",
        "Latitude": "latitude",
        "Longitude": "longitude"
    }

    projects_df = projects_df.rename(
        columns=column_mapping
    )
    
    # ==========================================
    # MERGE DUPLICATE EXCEL COLUMNS
    # ==========================================
    duplicate_column_names = (
        projects_df.columns[
            projects_df.columns.duplicated()
        ]
        .unique()
        .tolist()
    )

    for column_name in duplicate_column_names:
        matching_columns = projects_df.loc[
            :,
            projects_df.columns == column_name
        ]

        # Keep the first non-empty value from
        # duplicate columns, row by row.
        merged_column = (
            matching_columns
            .replace(
                {
                    "": pd.NA,
                    "-": pd.NA,
                    "\\-": pd.NA,
                    "nan": pd.NA,
                    "None": pd.NA
                }
            )
            .bfill(axis=1)
            .iloc[:, 0]
        )

        projects_df = projects_df.loc[
            :,
            projects_df.columns != column_name
        ]

        projects_df[column_name] = merged_column
    
    # ==========================================
    # SPLIT ULB AND SEATING CAPACITY
    # ==========================================

    if (
        "ulb_with_seating_capacity"
        in projects_df.columns
    ):
        combined_ulb = (
            projects_df[
                "ulb_with_seating_capacity"
            ]
            .fillna("")
            .astype(str)
            .str.replace(
                "\n",
                " ",
                regex=False
            )
            .str.replace(
                "\r",
                " ",
                regex=False
            )
            .str.replace(
                r"\s+",
                " ",
                regex=True
            )
            .str.strip()
        )

        projects_df["ulb"] = (
            combined_ulb
            .str.replace(
                r"\s+\d+(?:\.\d+)?\s*$",
                "",
                regex=True
            )
            .str.strip()
        )

        projects_df[
            "seating_capacity_clean"
        ] = pd.to_numeric(
            combined_ulb.str.extract(
                r"(\d+(?:\.\d+)?)\s*$",
                expand=False
            ),
            errors="coerce"
        )

        projects_df["seating_capacity"] = (
            projects_df[
                "seating_capacity_clean"
            ]
        )
    
    if "division" in projects_df.columns:
        projects_df["division"] = (
            projects_df["division"]
            .ffill()
            .astype(str)
            .str.strip()
        )
    # ==========================================
    # CLEAN PHYSICAL PROGRESS
    # ==========================================

    if "progress_percent_clean" not in projects_df.columns:
        projects_df["progress_percent_clean"] = pd.NA

    source_progress = None

    if "progress_percentage_original" in projects_df.columns:
        source_progress = pd.to_numeric(
            projects_df["progress_percentage_original"],
            errors="coerce"
        )

    existing_progress = pd.to_numeric(
        projects_df["progress_percent_clean"],
        errors="coerce"
    )

    if source_progress is not None:
        existing_progress = existing_progress.fillna(
            source_progress
        )

    decimal_progress_mask = (
        existing_progress.notna()
        & existing_progress.between(
            0,
            1,
            inclusive="both"
        )
    )

    existing_progress.loc[
        decimal_progress_mask
    ] = (
        existing_progress.loc[
            decimal_progress_mask
        ]
        * 100
    )

    projects_df["progress_percent_clean"] = (
        existing_progress.clip(
            lower=0,
            upper=100
        )
    )
    
    # ==========================================
    # CLEAN PROJECT COORDINATES
    # ==========================================

    if "latitude" not in projects_df.columns:
        projects_df["latitude"] = pd.NA

    if "longitude" not in projects_df.columns:
        projects_df["longitude"] = pd.NA

    projects_df["latitude"] = (
        projects_df["latitude"]
        .apply(clean_coordinate)
    )

    projects_df["longitude"] = (
        projects_df["longitude"]
        .apply(clean_coordinate)
    )

    projects_df.loc[
        ~projects_df["latitude"].between(
            17,
            25,
            inclusive="both"
        ),
        "latitude"
    ] = pd.NA

    projects_df.loc[
        ~projects_df["longitude"].between(
            79,
            85,
            inclusive="both"
        ),
        "longitude"
    ] = pd.NA
    # ==========================================
    # DEFAULTS FOR NEW EXCEL COLUMNS
    # ==========================================

    new_excel_column_defaults = {
        "project_name": pd.NA,
        "status": pd.NA,
        "admin_sanction_date": pd.NaT,
        "tender_date": pd.NaT,
        "released_date": pd.NaT,
        "expenditure_date": pd.NaT,
        "work_order_date": pd.NaT,
        "work_duration_months": pd.NA,
        "contractor_name": pd.NA,
        "ulb_engineer_name": pd.NA,
        "pmc_team": pd.NA,
        "time_spent": pd.NA,
        "library_building": pd.NA,
        "boundary_wall": pd.NA,
        "shop_cafeteria": pd.NA,
        "other_works": pd.NA,
        "project_completion_status": pd.NA,
        "ontime_delayed": pd.NA,
        "delay_reasons": pd.NA,
        "backup_plan": pd.NA,
        "latitude": pd.NA,
        "longitude": pd.NA
    }

    for (
        column,
        default_value
    ) in new_excel_column_defaults.items():
        if column not in projects_df.columns:
            projects_df[column] = default_value
            
    financial_column_defaults = {
        "sanctioned_amount_lakhs": 0.0,
        "amount_issued_lakhs": 0.0,
        "spent_amount_lakhs": 0.0
    }

    for (
        column,
        default_value
    ) in financial_column_defaults.items():
        if column not in projects_df.columns:
            projects_df[column] = default_value

    for column in [
        "sanctioned_amount_lakhs",
        "amount_issued_lakhs",
        "spent_amount_lakhs"
    ]:
        projects_df[column] = pd.to_numeric(
            projects_df[column],
            errors="coerce"
        ).fillna(0.0)
    
    work_status_columns = [
        "library_building",
        "boundary_wall",
        "shop_cafeteria",
        "other_works"
    ]

    missing_work_status_columns = [
        column
        for column in work_status_columns
        if column not in projects_df.columns
    ]

    if missing_work_status_columns:
        st.error(
            "Missing work-status columns: "
            + ", ".join(
                missing_work_status_columns
            )
        )

    required_columns = [
        "division",
        "ulb",
        "seating_capacity_clean",
        "progress_percent_clean"
    ]

    missing_columns = [
        column
        for column in required_columns
        if column not in projects_df.columns
    ]

    if missing_columns:
        raise ValueError(
            "Missing required Excel columns: "
            + ", ".join(
                missing_columns
            )
        )

    numeric_columns = [
        "seating_capacity",
        "seating_capacity_clean",
        "progress_percent_clean",
        "sanctioned_amount_lakhs",
        "amount_issued_lakhs",
        "spent_amount_lakhs"
    ]

    for column in numeric_columns:
        if column in projects_df.columns:
            projects_df[column] = (
                pd.to_numeric(
                    projects_df[column],
                    errors="coerce"
                )
            )

    date_columns = [
        "admin_sanction_date",
        "tender_date",
        "released_date",
        "expenditure_date",
        "work_order_date",
        "actual_completion_date",
        "current_completion_date",
        "date_updated"
    ]

    for column in date_columns:
        if column in projects_df.columns:
            projects_df[column] = (
                pd.to_datetime(
                    projects_df[column],
                    errors="coerce",
                    dayfirst=True
                )
            )

    projects_df[
        "financial_year"
    ] = projects_df[
        "admin_sanction_date"
    ].apply(
        get_financial_year
    )

    projects_df[
        "unreleased_amount"
    ] = (
        projects_df[
            "sanctioned_amount_lakhs"
        ].fillna(0)
        - projects_df[
            "amount_issued_lakhs"
        ].fillna(0)
    ).clip(
        lower=0
    )

    return projects_df


@st.cache_data(
    ttl=300,
    max_entries=5,
    show_spinner=False
)
def load_and_merge_data(file_modified_time):
    loader_started_at = time.perf_counter()

    def log_loader_stage(stage_name):
        stage_finished_at = time.perf_counter()
        print(
            "[performance] project loader "
            f"{stage_name}: "
            f"{stage_finished_at - loader_started_at:.3f}s elapsed"
        )

    # Excel is the source of truth for the base project list. PostgreSQL
    # remains the store for edits and other added records, loaded below.
    projects_df = _load_normalized_projects_from_excel()
    log_loader_stage(
        f"Excel base load ({len(projects_df)} rows)"
    )

    for column in [
        "admin_sanction_date",
        "tender_date",
        "released_date",
        "expenditure_date",
        "work_order_date",
        "actual_completion_date",
        "current_completion_date",
        "date_updated",
    ]:
        if column in projects_df.columns:
            projects_df[column] = pd.to_datetime(
                projects_df[column],
                errors="coerce",
                dayfirst=True,
            )
    log_loader_stage("project date parsing")

    project_updates_df = (
        load_project_updates()
    )
    log_loader_stage(
        f"project updates read ({len(project_updates_df)} rows)"
    )

    if not project_updates_df.empty:
        projects_df[
            "_division_update_key"
        ] = (
            projects_df["division"]
            .fillna("")
            .astype(str)
            .str.strip()
            .str.casefold()
        )

        projects_df[
            "_ulb_update_key"
        ] = (
            projects_df["ulb"]
            .fillna("")
            .astype(str)
            .str.strip()
            .str.casefold()
        )

        projects_df[
            "_capacity_update_key"
        ] = pd.to_numeric(
            projects_df[
                "seating_capacity_clean"
            ],
            errors="coerce"
        )

        project_updates_df[
            "_division_update_key"
        ] = (
            project_updates_df["division"]
            .fillna("")
            .astype(str)
            .str.strip()
            .str.casefold()
        )

        project_updates_df[
            "_ulb_update_key"
        ] = (
            project_updates_df["ulb"]
            .fillna("")
            .astype(str)
            .str.strip()
            .str.casefold()
        )

        project_updates_df[
            "_capacity_update_key"
        ] = pd.to_numeric(
            project_updates_df[
                "seating_capacity_clean"
            ],
            errors="coerce"
        )

        update_value_columns = [
            "progress_percent_clean",
            "library_building",
            "boundary_wall",
            "shop_cafeteria",
            "other_works",
            "delay_reasons",
            "backup_plan",
            "date_updated"
        ]

        update_data = (
            project_updates_df[
                [
                    "_division_update_key",
                    "_ulb_update_key",
                    "_capacity_update_key"
                ]
                + update_value_columns
            ]
            .drop_duplicates(
                subset=[
                    "_division_update_key",
                    "_ulb_update_key",
                    "_capacity_update_key"
                ],
                keep="last"
            )
            .rename(
                columns={
                    column: f"{column}_user_update"
                    for column in update_value_columns
                }
            )
        )

        projects_df = projects_df.merge(
            update_data,
            on=[
                "_division_update_key",
                "_ulb_update_key",
                "_capacity_update_key"
            ],
            how="left"
        )

        for column in update_value_columns:
            update_column = (
                f"{column}_user_update"
            )

            if update_column not in (
                projects_df.columns
            ):
                continue

            update_available = (
                projects_df[update_column]
                .notna()
            )

            if column in {
                "library_building",
                "boundary_wall",
                "shop_cafeteria",
                "other_works",
                "delay_reasons",
                "backup_plan"
            }:
                update_available = (
                    update_available
                    & projects_df[
                        update_column
                    ]
                    .astype(str)
                    .str.strip()
                    .ne("")
                )

            projects_df.loc[
                update_available,
                column
            ] = projects_df.loc[
                update_available,
                update_column
            ]

            projects_df.drop(
                columns=[
                    update_column
                ],
                inplace=True
            )

        projects_df.drop(
            columns=[
                "_division_update_key",
                "_ulb_update_key",
                "_capacity_update_key"
            ],
            inplace=True,
            errors="ignore"
        )

    if "date_updated" in projects_df.columns:
        projects_df["date_updated"] = (
            pd.to_datetime(
                projects_df["date_updated"],
                errors="coerce"
            )
        )
    else:
        projects_df["date_updated"] = pd.NaT

    admin_overrides_df = (
        load_project_admin_overrides()
    )
    log_loader_stage(
        f"admin overrides read ({len(admin_overrides_df)} rows)"
    )

    if not admin_overrides_df.empty:
        projects_df[
            "_admin_division_key"
        ] = (
            projects_df["division"]
            .fillna("")
            .astype(str)
            .str.strip()
            .str.casefold()
        )

        projects_df[
            "_admin_ulb_key"
        ] = (
            projects_df["ulb"]
            .fillna("")
            .astype(str)
            .str.strip()
            .str.casefold()
        )

        projects_df[
            "_admin_capacity_key"
        ] = pd.to_numeric(
            projects_df[
                "seating_capacity_clean"
            ],
            errors="coerce"
        )

        admin_overrides_df[
            "_admin_division_key"
        ] = (
            admin_overrides_df["division"]
            .fillna("")
            .astype(str)
            .str.strip()
            .str.casefold()
        )

        admin_overrides_df[
            "_admin_ulb_key"
        ] = (
            admin_overrides_df["ulb"]
            .fillna("")
            .astype(str)
            .str.strip()
            .str.casefold()
        )

        admin_overrides_df[
            "_admin_capacity_key"
        ] = pd.to_numeric(
            admin_overrides_df[
                "seating_capacity_clean"
            ],
            errors="coerce"
        )

        override_value_columns = [
            "project_name",
            "status",
            "seating_capacity",
            "admin_sanction_date",
            "tender_date",
            "work_order_date",
            "work_duration_months",
            "contractor_name",
            "current_completion_date",
            "ulb_engineer_name",
            "pmc_team",
            "sanctioned_amount_lakhs",
            "amount_issued_lakhs",
            "spent_amount_lakhs"
        ]

        override_merge_df = (
            admin_overrides_df[
                [
                    "_admin_division_key",
                    "_admin_ulb_key",
                    "_admin_capacity_key"
                ]
                + override_value_columns
            ]
            .drop_duplicates(
                subset=[
                    "_admin_division_key",
                    "_admin_ulb_key",
                    "_admin_capacity_key"
                ],
                keep="last"
            )
            .rename(
                columns={
                    column: (
                        f"{column}_admin_override"
                    )
                    for column
                    in override_value_columns
                }
            )
        )

        projects_df = projects_df.merge(
            override_merge_df,
            on=[
                "_admin_division_key",
                "_admin_ulb_key",
                "_admin_capacity_key"
            ],
            how="left"
        )

        for column in override_value_columns:
            override_column = (
                f"{column}_admin_override"
            )

            if (
                override_column
                not in projects_df.columns
            ):
                continue

            override_available = (
                projects_df[
                    override_column
                ].notna()
                &
                projects_df[
                    override_column
                ]
                .astype(str)
                .str.strip()
                .ne("")
            )

            projects_df.loc[
                override_available,
                column
            ] = projects_df.loc[
                override_available,
                override_column
            ]

            projects_df.drop(
                columns=[
                    override_column
                ],
                inplace=True
            )

        projects_df.drop(
            columns=[
                "_admin_division_key",
                "_admin_ulb_key",
                "_admin_capacity_key"
            ],
            inplace=True,
            errors="ignore"
        )
        
        for financial_column in [
            "sanctioned_amount_lakhs",
            "amount_issued_lakhs",
            "spent_amount_lakhs"
        ]:
            projects_df[
                financial_column
            ] = pd.to_numeric(
                projects_df[
                    financial_column
                ],
                errors="coerce"
            ).fillna(0.0)

        projects_df[
            "admin_sanction_date"
        ] = pd.to_datetime(
            projects_df[
                "admin_sanction_date"
            ],
            errors="coerce",
            dayfirst=True
        )

        projects_df[
            "financial_year"
        ] = projects_df[
            "admin_sanction_date"
        ].apply(
            get_financial_year
        )

        projects_df[
            "unreleased_amount"
        ] = (
            projects_df[
                "sanctioned_amount_lakhs"
            ]
            -
            projects_df[
                "amount_issued_lakhs"
            ]
        ).clip(
            lower=0
        )

    deleted_projects_df = (
        load_deleted_projects()
    )
    log_loader_stage(
        f"deleted projects read ({len(deleted_projects_df)} rows)"
    )

    if not deleted_projects_df.empty:
        deleted_project_keys = {
            get_project_record_key(
                row["division"],
                row["ulb"],
                row[
                    "seating_capacity_clean"
                ]
            )
            for _, row
            in deleted_projects_df.iterrows()
        }

        projects_df = projects_df[
            ~projects_df.apply(
                lambda row: (
                    get_project_record_key(
                        row["division"],
                        row["ulb"],
                        row[
                            "seating_capacity_clean"
                        ]
                    )
                    in deleted_project_keys
                ),
                axis=1
            )
        ].copy()

    projects_df = clean_dashboard_data(
        projects_df
    )
    log_loader_stage("dashboard data cleanup")

    return projects_df

@st.dialog(
    "Financial Details",
    width="large"
)
def show_finance_table(
    finance_df
):
    display_finance_df = finance_df.rename(
        columns={
            "division": "Division",
            "ulb": "ULB",
            "seating_capacity_clean": (
                "Seating Capacity"
            ),
            "financial_year": (
                "Financial Year"
            ),
            "sanctioned_amount_lakhs": (
                "Sanctioned Amount (Lakhs)"
            ),
            "amount_issued_lakhs": (
                "Released Amount (Lakhs)"
            ),
            "spent_amount_lakhs": (
                "Expenditure Amount (Lakhs)"
            ),
            "unreleased_amount": (
                "Pending for release(Lakhs)"
            )
        }
    )
    pending_column = (
        "Pending for release(Lakhs)"
    )

    if pending_column in display_finance_df.columns:
        display_finance_df[
            pending_column
        ] = pd.to_numeric(
            display_finance_df[
                pending_column
            ],
            errors="coerce"
        ).map(
            lambda value: (
                f"{value:.2f}"
                if pd.notna(value)
                else "-"
            )
        )


    # Title-row placeholders are created before
    # the table, so they remain above the table.
    (
        result_count_column,
        download_column
    ) = st.columns(
        [4.5, 1.8],
        gap="small",
        vertical_alignment="center"
    )

    with result_count_column:
        result_count_placeholder = st.empty()

    with download_column:
        download_placeholder = st.empty()

    (
        filtered_finance_df,
        financial_result_text
    ) = render_filterable_table(
        display_finance_df,
        table_key=(
            "financial_details_table"
        ),
        height=420
    )

    # Populate the earlier placeholder.
    result_count_placeholder.markdown(
        (
            '<div class="project-table-result-count">'
            f'{escape(financial_result_text)}'
            '</div>'
        ),
        unsafe_allow_html=True
    )

    csv_data = (
        filtered_finance_df
        .to_csv(index=False)
        .encode("utf-8")
    )

    # Populate the earlier download placeholder.
    download_placeholder.download_button(
        "Download",
        data=csv_data,
        file_name=(
            "nalanda_filtered_"
            "financial_details.csv"
        ),
        mime="text/csv",
        key="financial_details_download",
        width="stretch",
        on_click="ignore"
    )
    
def normalize_text(value):
    return (
        str(value)
        .strip()
        .lower()
    )


def safe_folder_name(value):
    safe_value = "".join(
        character
        if character.isalnum()
        else "_"
        for character in str(value)
    )

    return safe_value.strip("_")

def safe_component_key(*parts):
    key_text = "_".join(
        str(part)
        for part in parts
        if part is not None
    )

    key_text = re.sub(
        r"[^A-Za-z0-9_-]+",
        "_",
        key_text
    )

    # Bidirectional Streamlit components reserve "__".
    key_text = re.sub(
        r"_+",
        "_",
        key_text
    )

    key_text = key_text.strip(
        "_-"
    )

    return (
        key_text
        or "component"
    )
    
def format_field_name(column):
    return (
        str(column)
        .replace("_clean", "")
        .replace("_pdf", " PPT")
        .replace("_", " ")
        .title()
    )

def format_project_date(value):
    if pd.isna(value):
        return "Not Available"

    if isinstance(
        value,
        (
            pd.Timestamp,
            datetime
        )
    ):
        return value.strftime(
            "%d.%m.%Y"
        )

    value_text = str(value).strip()

    if value_text.casefold() in {
        "",
        "-",
        "nan",
        "none",
        "nat",
        "not available"
    }:
        return "Not Available"

    parsed_date = pd.to_datetime(
        value_text,
        errors="coerce",
        dayfirst=True
    )

    if pd.isna(parsed_date):
        return value_text

    return parsed_date.strftime(
        "%d.%m.%Y"
    )


def format_project_text(value):
    value_text = display_value(value)

    if value_text == "Not Available":
        return value_text

    return (
        value_text
        .replace("<br>", "\n")
        .replace("<br/>", "\n")
        .replace("<br />", "\n")
    )


def format_project_number(
    value,
    decimals=2,
    suffix=""
):
    number = pd.to_numeric(
        pd.Series([value]),
        errors="coerce"
    ).iloc[0]

    if pd.isna(number):
        return "Not Available"

    return (
        f"{float(number):,.{decimals}f}"
        f"{suffix}"
    )


def format_project_capacity(value):
    number = pd.to_numeric(
        pd.Series([value]),
        errors="coerce"
    ).iloc[0]

    if pd.isna(number):
        return "Not Available"

    return f"{float(number):g}"


def display_value(value):
    if pd.isna(value):
        return "Not Available"

    value_text = str(value).strip()

    if value_text in {
        "",
        "-",
        "nan",
        "None",
        "########"
    }:
        return "Not Available"

    return value_text

@st.cache_data(
    ttl=300,
    max_entries=2,
    show_spinner=False
)
def load_pdf_data(file_modified_time_ns):
    pdf_data_path = Path(
        PDF_FILE
    )

    if not pdf_data_path.exists():
        return pd.DataFrame()

    pdf_df = pd.read_csv(
        pdf_data_path
    )

    required_columns = [
        "division",
        "ulb",
        "seating_capacity_clean"
    ]

    for column in required_columns:
        if column not in pdf_df.columns:
            return pd.DataFrame()

    pdf_df["division_key"] = (
        pdf_df["division"]
        .fillna("")
        .astype(str)
        .str.strip()
        .str.lower()
    )

    pdf_df["ulb_key"] = (
        pdf_df["ulb"]
        .fillna("")
        .astype(str)
        .str.strip()
        .str.lower()
    )

    pdf_df["capacity_key"] = pd.to_numeric(
        pdf_df["seating_capacity_clean"],
        errors="coerce"
    )

    return pdf_df
    
def get_project_image_directory(
    ulb,
    capacity
):
    folder_name = (
        f"{safe_folder_name(ulb)}_"
        f"{int(float(capacity))}"
    )

    image_directory = (
        PROJECT_IMAGE_ROOT
        / folder_name
    )

    image_directory.mkdir(
        parents=True,
        exist_ok=True
    )

    return image_directory
@st.cache_data(
    ttl=300,
    max_entries=200,
    show_spinner=False
)
def get_project_images(
    ulb,
    capacity
):
    image_directory = (
        get_project_image_directory(
            ulb,
            capacity
        )
    )

    supported_extensions = {
        ".png",
        ".jpg",
        ".jpeg",
        ".webp"
    }

    project_images = [
        image_path
        for image_path
        in image_directory.iterdir()
        if image_path.is_file()
        and image_path.suffix.lower()
        in supported_extensions
    ]

    user_images = [
        image_path
        for image_path in project_images
        if image_path.name.startswith(
            "user_"
        )
    ]

    exact_pdf_images = [
        image_path
        for image_path in project_images
        if image_path.name.endswith(
            "_exact_displayed_photo.png"
        )
    ]

    other_pdf_images = [
        image_path
        for image_path in project_images
        if (
            image_path.name.startswith(
                "pdf_page_"
            )
            and image_path
            not in exact_pdf_images
        )
    ]

    def newest_first(image_paths):
        return sorted(
            image_paths,
            key=lambda image_path:
            image_path.stat().st_mtime,
            reverse=True
        )

    return (
        newest_first(user_images)
        + newest_first(exact_pdf_images)
        + newest_first(other_pdf_images)
    )

def delete_single_project_photo(
    project_row,
    image_path
):
    if not require_admin():
        return False

    selected_image_path = Path(
        image_path
    ).resolve()

    image_directory = (
        get_project_image_directory(
            project_row.get(
                "ulb"
            ),
            project_row.get(
                "seating_capacity_clean"
            )
        )
        .resolve()
    )

    if (
        selected_image_path.parent
        != image_directory
    ):
        raise ValueError(
            "Invalid project photograph path."
        )

    if not selected_image_path.exists():
        raise ValueError(
            (
                "The selected photograph "
                "no longer exists."
            )
        )

    deleted_name = (
        selected_image_path.name
    )

    selected_image_path.unlink()

    record_delete_audit(
        action="Delete project photograph",
        division=project_row.get(
            "division"
        ),
        ulb=project_row.get(
            "ulb"
        ),
        capacity=project_row.get(
            "seating_capacity_clean"
        ),
        record_type="Project photograph",
        record_details=deleted_name
    )

    return True

def get_latest_project_image(
    ulb,
    capacity
):
    project_images = get_project_images(
        ulb,
        capacity
    )

    if not project_images:
        return None

    return project_images[0]


def image_to_data_uri(image_path):
    image_path = Path(image_path)

    mime_types = {
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".webp": "image/webp"
    }

    mime_type = mime_types.get(
        image_path.suffix.lower(),
        "image/jpeg"
    )

    encoded_image = base64.b64encode(
        image_path.read_bytes()
    ).decode("utf-8")

    return (
        f"data:{mime_type};base64,"
        f"{encoded_image}"
    )
def render_project_table(
    project_df
):
    table_df = project_df[
        [
            "ulb",
            "division",
            "seating_capacity_clean",
            "dashboard_status",
            "progress_percent_clean"
        ]
    ].copy()

    table_df = table_df.sort_values(
        "progress_percent_clean",
        ascending=False,
        na_position="last"
    )

    table_df = table_df.rename(
        columns={
            "ulb": "Project / ULB",
            "division": "Division",
            "seating_capacity_clean": "Seating Capacity",
            "dashboard_status": "Status",
            "progress_percent_clean": "Physical Progress"
        }
    )

    table_df = table_df.reset_index(
        drop=True
    )

    selection_event = st.dataframe(
        table_df,
        width="stretch",
        height=250,
        hide_index=True,
        on_select="rerun",
        selection_mode="single-row",
        key="main_project_table",
        column_config={
            "Progress": (
                st.column_config.ProgressColumn(
                    "Progress",
                    min_value=0,
                    max_value=100,
                    format="%.1f%%"
                )
            )
        }
    )

    selected_rows = (
        selection_event.selection.rows
    )

    if selected_rows:
        selected_index = selected_rows[0]

        selected_row = table_df.iloc[
            selected_index
        ]

        st.session_state[
            "selected_project"
        ] = selected_row[
            "Project / ULB"
        ]

        st.session_state[
            "selected_project_division"
        ] = selected_row[
            "Division"
        ]

        st.session_state[
            "selected_project_capacity"
        ] = selected_row[
            "Seating Capacity"
        ]

        st.rerun()
        
    if selected_rows:
        selected_index = selected_rows[0]

        selected_row = table_df.iloc[
            selected_index
        ]

        division_action, project_action = (
            st.columns(2)
        )

        with division_action:
            if st.button(
                "Open Division",
                key="open_selected_division",
                width="stretch"
            ):
                st.session_state[
                    "division_filter"
                ] = selected_row["Division"]

                st.rerun()

        with project_action:
            if st.button(
                "Open Project",
                key="open_selected_project",
                width="stretch"
            ):
                st.session_state[
                    "selected_project"
                ] = selected_row[
                    "Project / ULB"
                ]

                st.session_state[
                    "selected_project_division"
                ] = selected_row[
                    "Division"
                ]

                st.session_state[
                    "selected_project_capacity"
                ] = selected_row[
                    "Seating Capacity"
                ]

                st.rerun()

def first_available_value(
    primary_value,
    fallback_value=None,
    zero_is_missing=False
):
    primary_text = display_value(
        primary_value
    )

    primary_numeric = pd.to_numeric(
        pd.Series([primary_value]),
        errors="coerce"
    ).iloc[0]

    primary_is_missing = (
        primary_text == "Not Available"
    )

    if (
        zero_is_missing
        and not pd.isna(primary_numeric)
        and float(primary_numeric) == 0
    ):
        primary_is_missing = True

    if not primary_is_missing:
        return primary_value

    fallback_text = display_value(
        fallback_value
    )

    if fallback_text != "Not Available":
        return fallback_value

    return None

def get_first_existing_value(
    row,
    possible_columns
):
    for column in possible_columns:
        if column not in row.index:
            continue

        value = row.get(column)

        if display_value(value) != "Not Available":
            return value

    return None


def get_pdf_project_row(
    pdf_df,
    division,
    ulb,
    capacity
):
    if pdf_df.empty:
        return pd.Series(dtype="object")

    capacity_value = pd.to_numeric(
        pd.Series([capacity]),
        errors="coerce"
    ).iloc[0]

    if pd.isna(capacity_value):
        return pd.Series(dtype="object")

    ulb_key = normalize_text(ulb)
    division_key = normalize_text(division)

    pdf_capacity = pd.to_numeric(
        pdf_df["capacity_key"],
        errors="coerce"
    )

    ulb_capacity_match = pdf_df[
        (
            pdf_df["ulb_key"] == ulb_key
        )
        &
        (
            pdf_capacity == float(capacity_value)
        )
    ].copy()

    if ulb_capacity_match.empty:
        return pd.Series(dtype="object")

    division_match = ulb_capacity_match[
        ulb_capacity_match["division_key"]
        == division_key
    ]

    if not division_match.empty:
        return division_match.iloc[0]

    return ulb_capacity_match.iloc[0]

def get_photo_caption(
    image_path,
    current_index,
    total_photos
):
    image_path = Path(
        image_path
    )

    image_name = (
        image_path.stem
    )

    if image_name.startswith(
        "user_"
    ):
        timestamp_text = (
            image_name.replace(
                "user_",
                "",
                1
            )
        )

        timestamp_parts = (
            timestamp_text.split("_")
        )

        if len(timestamp_parts) >= 2:
            datetime_text = (
                timestamp_parts[0]
                + "_"
                + timestamp_parts[1]
            )

            try:
                uploaded_datetime = (
                    datetime.strptime(
                        datetime_text,
                        "%Y%m%d_%H%M%S"
                    )
                )

                readable_datetime = (
                    uploaded_datetime.strftime(
                        "%d/%m/%Y %I:%M %p"
                    )
                )

                return (
                    f"Uploaded on "
                    f"{readable_datetime} "
                    f"• Photo "
                    f"{current_index + 1} "
                    f"of {total_photos}"
                )

            except ValueError:
                pass

    if image_name.startswith(
        "pdf_page_"
    ):
        return (
            "Extracted from project PDF "
            f"• Photo "
            f"{current_index + 1} "
            f"of {total_photos}"
        )

    try:
        modified_datetime = (
            datetime.fromtimestamp(
                image_path.stat().st_mtime
            )
        )

        readable_datetime = (
            modified_datetime.strftime(
                "%d %b %Y, %I:%M:%S %p"
            )
        )

        return (
            f"Added on "
            f"{readable_datetime} "
            f"• Photo "
            f"{current_index + 1} "
            f"of {total_photos}"
        )

    except OSError:
        return (
            f"Project photograph "
            f"{current_index + 1} "
            f"of {total_photos}"
        )

def clean_pdf_text(value):
    formatted_value = format_project_text(
        value
    )

    if formatted_value == "Not Available":
        return "Not Available"

    return (
        str(formatted_value)
        .replace("<br>", "\n")
        .replace("<br/>", "\n")
        .replace("<br />", "\n")
        .strip()
    )

def get_project_pdf_filename(
    project_name
):
    safe_name = "".join(
        character
        if (
            character.isalnum()
            or character in {
                " ",
                "_",
                "-"
            }
        )
        else "_"
        for character in str(project_name)
    )

    safe_name = "_".join(
        safe_name.split()
    )

    if not safe_name:
        safe_name = "project_details"

    return (
        f"{safe_name}_"
        "landscape_ppt_summary.pdf"
    )
    
def create_project_details_pdf(
    project_row,
    project_name,
    project_images=None
):


    pdf_buffer = BytesIO()
    page_size = landscape(A4)
    page_width, page_height = page_size

    document = SimpleDocTemplate(
        pdf_buffer,
        pagesize=page_size,
        leftMargin=7 * mm,
        rightMargin=7 * mm,
        topMargin=6 * mm,
        bottomMargin=7 * mm,
        title=project_name,
        author=(
            "Nalanda Parisar Project "
            "Monitoring Dashboard"
        )
    )

    styles = getSampleStyleSheet()

    navy = colors.HexColor("#0B4778")
    dark_blue = colors.HexColor("#073272")
    yellow = colors.HexColor("#FFE600")
    green = colors.HexColor("#299B50")
    red = colors.HexColor("#D94A4A")
    grey = colors.HexColor("#53627A")
    text_color = colors.HexColor("#2E2E38")
    border_color = colors.HexColor("#D6DFEA")
    light_blue = colors.HexColor("#EAF3FB")
    light_yellow = colors.HexColor("#FFF7CC")
    light_green = colors.HexColor("#EAF7EF")
    light_grey = colors.HexColor("#F5F7FA")
    white = colors.white

    usable_width = (
        page_width
        - document.leftMargin
        - document.rightMargin
    )

    usable_height = (
        page_height
        - document.topMargin
        - document.bottomMargin
    )

    title_style = ParagraphStyle(
        "DashboardPDFTitle",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=17,
        leading=19,
        alignment=TA_CENTER,
        textColor=navy,
        spaceAfter=1 * mm
    )

    subtitle_style = ParagraphStyle(
        "DashboardPDFSubtitle",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=7.5,
        leading=9,
        alignment=TA_CENTER,
        textColor=grey
    )

    panel_title_style = ParagraphStyle(
        "DashboardPanelTitle",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=8.5,
        leading=10,
        alignment=TA_LEFT,
        textColor=navy
    )

    field_label_style = ParagraphStyle(
        "DashboardFieldLabel",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=6.6,
        leading=7.5,
        textColor=grey
    )

    field_value_style = ParagraphStyle(
        "DashboardFieldValue",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=6.6,
        leading=7.5,
        textColor=text_color
    )

    small_value_style = ParagraphStyle(
        "DashboardSmallValue",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=6,
        leading=6.9,
        textColor=text_color
    )

    card_label_style = ParagraphStyle(
        "DashboardCardLabel",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=6.5,
        leading=7.5,
        alignment=TA_LEFT,
        textColor=grey
    )

    card_value_style = ParagraphStyle(
        "DashboardCardValue",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=12,
        leading=13,
        alignment=TA_LEFT,
        textColor=navy
    )

    card_unit_style = ParagraphStyle(
        "DashboardCardUnit",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=6.5,
        leading=7.5,
        alignment=TA_LEFT,
        textColor=grey
    )

    photo_caption_style = ParagraphStyle(
        "DashboardPhotoCaption",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=5.5,
        leading=6.5,
        alignment=TA_CENTER,
        textColor=grey
    )

    footer_style = ParagraphStyle(
        "DashboardFooter",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=5.5,
        leading=6,
        textColor=grey
    )

    def pdf_text(value):
        value_text = clean_pdf_text(
            value
        )

        return (
            escape(str(value_text))
            .replace(
                "\n",
                "<br/>"
            )
        )

    def safe_paragraph(
        value,
        style=None
    ):
        if style is None:
            style = field_value_style

        return Paragraph(
            pdf_text(value),
            style
        )

    def project_date(column_name):
        return format_project_date(
            project_row.get(
                column_name
            )
        )

    def project_number(
        column_name,
        decimals=2,
        suffix=""
    ):
        return format_project_number(
            project_row.get(
                column_name
            ),
            decimals=decimals,
            suffix=suffix
        )

    def get_work_value(
        possible_columns
    ):
        return get_first_existing_value(
            project_row,
            possible_columns
        )

    def create_panel(
        title,
        body,
        width,
        height=None
    ):
        panel = Table(
            [
                [
                    Paragraph(
                        escape(str(title)),
                        panel_title_style
                    )
                ],
                [
                    body
                ]
            ],
            colWidths=[width],
            rowHeights=(
                None
                if height is None
                else [
                    9 * mm,
                    height - 9 * mm
                ]
            )
        )

        panel.setStyle(
            TableStyle(
                [
                    (
                        "BOX",
                        (0, 0),
                        (-1, -1),
                        0.6,
                        border_color
                    ),
                    (
                        "BACKGROUND",
                        (0, 0),
                        (-1, 0),
                        white
                    ),
                    (
                        "LINEBELOW",
                        (0, 0),
                        (-1, 0),
                        0.6,
                        border_color
                    ),
                    (
                        "VALIGN",
                        (0, 0),
                        (-1, -1),
                        "TOP"
                    ),
                    (
                        "LEFTPADDING",
                        (0, 0),
                        (-1, -1),
                        5
                    ),
                    (
                        "RIGHTPADDING",
                        (0, 0),
                        (-1, -1),
                        5
                    ),
                    (
                        "TOPPADDING",
                        (0, 0),
                        (-1, 0),
                        4
                    ),
                    (
                        "BOTTOMPADDING",
                        (0, 0),
                        (-1, 0),
                        3
                    ),
                    (
                        "TOPPADDING",
                        (0, 1),
                        (-1, -1),
                        4
                    ),
                    (
                        "BOTTOMPADDING",
                        (0, 1),
                        (-1, -1),
                        4
                    )
                ]
            )
        )

        return panel

    def create_field_grid(
        fields,
        width,
        label_ratio=0.40
    ):
        label_width = width * label_ratio
        value_width = width - label_width

        rows = []

        for label, value in fields:
            rows.append(
                [
                    Paragraph(
                        escape(str(label)),
                        field_label_style
                    ),
                    safe_paragraph(value)
                ]
            )

        grid = Table(
            rows,
            colWidths=[
                label_width,
                value_width
            ]
        )

        grid.setStyle(
            TableStyle(
                [
                    (
                        "VALIGN",
                        (0, 0),
                        (-1, -1),
                        "TOP"
                    ),
                    (
                        "BACKGROUND",
                        (0, 0),
                        (0, -1),
                        light_grey
                    ),
                    (
                        "GRID",
                        (0, 0),
                        (-1, -1),
                        0.35,
                        border_color
                    ),
                    (
                        "LEFTPADDING",
                        (0, 0),
                        (-1, -1),
                        4
                    ),
                    (
                        "RIGHTPADDING",
                        (0, 0),
                        (-1, -1),
                        4
                    ),
                    (
                        "TOPPADDING",
                        (0, 0),
                        (-1, -1),
                        2.5
                    ),
                    (
                        "BOTTOMPADDING",
                        (0, 0),
                        (-1, -1),
                        2.5
                    )
                ]
            )
        )

        return grid

    def create_kpi_card(
        label,
        value,
        unit,
        width,
        background_color,
        top_color,
        value_color
    ):
        value_style = ParagraphStyle(
            f"KPIValue{label}",
            parent=card_value_style,
            textColor=value_color
        )

        card = Table(
            [
                [
                    Paragraph(
                        escape(str(label)),
                        card_label_style
                    )
                ],
                [
                    Paragraph(
                        escape(str(value)),
                        value_style
                    )
                ],
                [
                    Paragraph(
                        escape(str(unit)),
                        card_unit_style
                    )
                ]
            ],
            colWidths=[width],
            rowHeights=[
                10 * mm,
                14 * mm,
                8 * mm
            ]
        )

        card.setStyle(
            TableStyle(
                [
                    (
                        "BACKGROUND",
                        (0, 0),
                        (-1, -1),
                        background_color
                    ),
                    (
                        "BOX",
                        (0, 0),
                        (-1, -1),
                        0.5,
                        top_color
                    ),
                    (
                        "LINEABOVE",
                        (0, 0),
                        (-1, 0),
                        3,
                        top_color
                    ),
                    (
                        "VALIGN",
                        (0, 0),
                        (-1, -1),
                        "MIDDLE"
                    ),
                    (
                        "LEFTPADDING",
                        (0, 0),
                        (-1, -1),
                        7
                    ),
                    (
                        "RIGHTPADDING",
                        (0, 0),
                        (-1, -1),
                        5
                    ),
                    (
                        "TOPPADDING",
                        (0, 0),
                        (-1, -1),
                        2
                    ),
                    (
                        "BOTTOMPADDING",
                        (0, 0),
                        (-1, -1),
                        2
                    )
                ]
            )
        )

        return card



    division = clean_pdf_text(
        project_row.get(
            "division"
        )
    )

    ulb = clean_pdf_text(
        project_row.get(
            "ulb"
        )
    )

    capacity = format_project_capacity(
        project_row.get(
            "seating_capacity_clean"
        )
    )

    sanctioned_amount = project_number(
        "sanctioned_amount_lakhs"
    )

    released_amount = project_number(
        "amount_issued_lakhs"
    )

    expenditure_amount = project_number(
        "spent_amount_lakhs"
    )

    progress = project_number(
        "progress_percent_clean",
        decimals=2,
        suffix="%"
    )

    date_updated = format_project_date(
        get_first_existing_value(
            project_row,
            [
                "date_updated",
                "updated_date",
                "last_updated",
                "as_on_date"
            ]
        )
    )

    library_building = get_work_value(
        [
            "library_building",
            "library_building_status"
        ]
    )

    boundary_wall = get_work_value(
        [
            "boundary_wall",
            "boundary_wall_status"
        ]
    )

    shop_cafeteria = get_work_value(
        [
            "shop_cafeteria",
            (
                "shop_cafeteria_"
                "kids_library_status"
            )
        ]
    )

    other_works = get_work_value(
        [
            "other_works",
            "other_works_status"
        ]
    )

    header: list[Flowable] = [
        Paragraph(
            pdf_text(project_name),
            title_style
        ),
        Paragraph(
            (
                f"{pdf_text(division)} | "
                f"{pdf_text(ulb)} | "
                f"{pdf_text(capacity)} Seater | "
                "Project Monitoring Summary"
            ),
            subtitle_style
        ),
        Spacer(
            1,
            2 * mm
        ),
        Table(
            [[""]],
            colWidths=[
                usable_width
            ],
            rowHeights=[
                1.4 * mm
            ],
            style=TableStyle(
                [
                    (
                        "BACKGROUND",
                        (0, 0),
                        (-1, -1),
                        yellow
                    ),
                    (
                        "BOX",
                        (0, 0),
                        (-1, -1),
                        0,
                        yellow
                    )
                ]
            )
        ),
        Spacer(
            1,
            3 * mm
        )
    ]

    kpi_gap = 3 * mm

    kpi_card_width = (
        usable_width
        - (4 * kpi_gap)
    ) / 5
    
    financial_card = create_kpi_card(
        "Sanctioned Amount",
        f"INR {sanctioned_amount}",
        "Lakhs",
        kpi_card_width,
        light_blue,
        colors.HexColor("#268BD2"),
        navy
    )
    
    released_card = create_kpi_card(
        "Released Amount",
        f"INR {released_amount}",
        "Lakhs",
        kpi_card_width,
        light_yellow,
        yellow,
        colors.HexColor("#665500")
    )

    expenditure_card = create_kpi_card(
        "Expenditure Amount",
        f"INR {expenditure_amount}",
        "Lakhs",
        kpi_card_width,
        light_green,
        green,
        colors.HexColor("#145C2E")
    )

    progress_card = create_kpi_card(
        "Physical Progress",
        progress,
        (
            f"As on {date_updated}"
            if date_updated != "Not Available"
            else "Update date unavailable"
        ),
        kpi_card_width,
        light_blue,
        dark_blue,
        navy
    )

    status_value = display_value(
        project_row.get(
            "dashboard_status"
        )
    )

    status_color = (
        red
        if status_value == "Delayed"
        else green
    )

    status_card = create_kpi_card(
        "Current Status",
        status_value,
        display_value(
            project_row.get(
                "ontime_delayed"
            )
        ),
        kpi_card_width,
        colors.HexColor("#FFF0F0"),
        status_color,
        status_color
    )

    kpi_row = Table(
        [
            [
                financial_card,
                released_card,
                expenditure_card,
                progress_card,
                status_card
            ]
        ],
        colWidths=[
            kpi_card_width
        ] * 5
    )

    kpi_row.setStyle(
        TableStyle(
            [
                (
                    "VALIGN",
                    (0, 0),
                    (-1, -1),
                    "TOP"
                ),
                (
                    "LEFTPADDING",
                    (0, 0),
                    (-1, -1),
                    kpi_gap / 2
                ),
                (
                    "RIGHTPADDING",
                    (0, 0),
                    (-1, -1),
                    kpi_gap / 2
                ),
                (
                    "TOPPADDING",
                    (0, 0),
                    (-1, -1),
                    0
                ),
                (
                    "BOTTOMPADDING",
                    (0, 0),
                    (-1, -1),
                    0
                )
            ]
        )
    )

    main_gap = 3 * mm

    left_width = 91 * mm
    middle_width = 98 * mm
    right_width = (
        usable_width
        - left_width
        - middle_width
        - (2 * main_gap)
    )

    information_fields = [
        (
            "Division",
            division
        ),
        (
            "ULB",
            ulb
        ),
        (
            "Project Status",
            project_row.get(
                "status"
            )
        ),
        (
            "Seating Capacity",
            capacity
        ),
        (
            "Sanction Date",
            project_date(
                "admin_sanction_date"
            )
        ),
        (
            "Tender Date",
            project_date(
                "tender_date"
            )
        ),
        (
            "Work Order Date",
            project_date(
                "work_order_date"
            )
        ),
        (
            "Project Timeline",
            project_row.get(
                "work_duration_months"
            )
        ),
        (
            "Time Spent",
            project_row.get(
                "time_spent"
            )
        ),
        (
            "Expected Completion",
            project_date(
                "current_completion_date"
            )
        ),
        (
            "Contractor",
            project_row.get(
                "contractor_name"
            )
        ),
        (
            "ULB Engineer",
            project_row.get(
                "ulb_engineer_name"
            )
        ),
        (
            "PMC Team",
            project_row.get(
                "pmc_team"
            )
        )
    ]

    information_grid = create_field_grid(
        information_fields,
        left_width - 10,
        label_ratio=0.40
    )

    information_content: list[Flowable] = [
        information_grid
    ]

    information_panel = create_panel(
        "PROJECT INFORMATION",
        KeepInFrame(
            maxWidth=left_width - 10,
            maxHeight=94 * mm,
            content=information_content,
            mode="shrink"
        ),
        left_width
    )
            
    work_status_cells = [
        [
            Paragraph(
                "Library Building",
                field_label_style
            ),
            Paragraph(
                "Boundary Wall",
                field_label_style
            )
        ],
        [
            safe_paragraph(
                library_building,
                small_value_style
            ),
            safe_paragraph(
                boundary_wall,
                small_value_style
            )
        ],
        [
            Paragraph(
                "Shop Cafeteria",
                field_label_style
            ),
            Paragraph(
                "Other Works",
                field_label_style
            )
        ],
        [
            safe_paragraph(
                shop_cafeteria,
                small_value_style
            ),
            safe_paragraph(
                other_works,
                small_value_style
            )
        ]
    ]

    work_status_table = Table(
        work_status_cells,
        colWidths=[
            (middle_width - 10) / 2,
            (middle_width - 10) / 2
        ],
        rowHeights=[
            8 * mm,
            28 * mm,
            8 * mm,
            28 * mm
        ]
    )

    work_status_table.setStyle(
        TableStyle(
            [
                (
                    "GRID",
                    (0, 0),
                    (-1, -1),
                    0.4,
                    border_color
                ),
                (
                    "BACKGROUND",
                    (0, 0),
                    (-1, 0),
                    light_grey
                ),
                (
                    "BACKGROUND",
                    (0, 2),
                    (-1, 2),
                    light_grey
                ),
                (
                    "VALIGN",
                    (0, 0),
                    (-1, -1),
                    "TOP"
                ),
                (
                    "LEFTPADDING",
                    (0, 0),
                    (-1, -1),
                    4
                ),
                (
                    "RIGHTPADDING",
                    (0, 0),
                    (-1, -1),
                    4
                ),
                (
                    "TOPPADDING",
                    (0, 0),
                    (-1, -1),
                    3
                ),
                (
                    "BOTTOMPADDING",
                    (0, 0),
                    (-1, -1),
                    3
                )
            ]
        )
    )

    work_status_panel = create_panel(
        "WORK STATUS",
        work_status_table,
        middle_width,
        height=85 * mm
    )

    recovery_fields = [
        (
            "Delay Reason",
            project_row.get(
                "delay_reasons"
            )
        ),
        (
            "Backup Plan",
            project_row.get(
                "backup_plan"
            )
        )
    ]

    recovery_grid = create_field_grid(
        recovery_fields,
        middle_width - 10,
        label_ratio=0.25
    )

    recovery_content: list[Flowable] = [
        recovery_grid
    ]

    recovery_panel = create_panel(
        "DELAY AND RECOVERY PLAN",
        KeepInFrame(
            maxWidth=middle_width - 10,
            maxHeight=35 * mm,
            content=recovery_content,
            mode="shrink"
        ),
        middle_width,
        height=47 * mm
    )

    middle_column = Table(
        [
            [work_status_panel],
            [Spacer(1, 3 * mm)],
            [recovery_panel]
        ],
        colWidths=[middle_width]
    )

    middle_column.setStyle(
        TableStyle(
            [
                (
                    "VALIGN",
                    (0, 0),
                    (-1, -1),
                    "TOP"
                ),
                (
                    "LEFTPADDING",
                    (0, 0),
                    (-1, -1),
                    0
                ),
                (
                    "RIGHTPADDING",
                    (0, 0),
                    (-1, -1),
                    0
                ),
                (
                    "TOPPADDING",
                    (0, 0),
                    (-1, -1),
                    0
                ),
                (
                    "BOTTOMPADDING",
                    (0, 0),
                    (-1, -1),
                    0
                )
            ]
        )
    )

    photo_content: list[Flowable] = []

    valid_images = []

    if project_images:
        valid_images = [
            Path(image_path)
            for image_path in project_images
            if Path(image_path).exists()
        ]

    if valid_images:
        image_path = valid_images[0]

        try:
            project_image = PDFImage(
                str(image_path)
            )

            image_max_width = (
                right_width - 12
            )

            image_max_height = 76 * mm

            width_ratio = (
                image_max_width
                / float(
                    project_image.imageWidth
                )
            )

            height_ratio = (
                image_max_height
                / float(
                    project_image.imageHeight
                )
            )

            image_ratio = min(
                width_ratio,
                height_ratio,
                1.0
            )

            project_image.drawWidth = (
                float(
                    project_image.imageWidth
                )
                * image_ratio
            )

            project_image.drawHeight = (
                float(
                    project_image.imageHeight
                )
                * image_ratio
            )

            photo_content = [
                project_image,
                Spacer(
                    1,
                    1.5 * mm
                ),
                Paragraph(
                    pdf_text(
                        get_photo_caption(
                            image_path=image_path,
                            current_index=0,
                            total_photos=len(
                                valid_images
                            )
                        )
                    ),
                    photo_caption_style
                )
            ]


        except (
            OSError,
            ValueError,
            TypeError
        ):
            photo_content = []

    if not photo_content:
        no_photo_table = Table(
            [
                [
                    Paragraph(
                        "No project photograph available",
                        subtitle_style
                    )
                ]
            ],
            colWidths=[
                right_width - 12
            ],
            rowHeights=[
                68 * mm
            ]
        )

        no_photo_table.setStyle(
            TableStyle(
                [
                    (
                        "BACKGROUND",
                        (0, 0),
                        (-1, -1),
                        light_grey
                    ),
                    (
                        "BOX",
                        (0, 0),
                        (-1, -1),
                        0.4,
                        border_color
                    ),
                    (
                        "ALIGN",
                        (0, 0),
                        (-1, -1),
                        "CENTER"
                    ),
                    (
                        "VALIGN",
                        (0, 0),
                        (-1, -1),
                        "MIDDLE"
                    )
                ]
            )
        )

        photo_content = [
            no_photo_table
        ]

    photo_panel = create_panel(
        "LATEST PROJECT PHOTO",
        KeepInFrame(
            maxWidth=right_width - 10,
            maxHeight=88 * mm,
            content=photo_content,
            mode="shrink"
        ),
        right_width
    )

    details_row = Table(
        [
            [
                information_panel,
                middle_column,
                photo_panel
            ]
        ],
        colWidths=[
            left_width,
            middle_width,
            right_width
        ]
    )

    details_row.setStyle(
        TableStyle(
            [
                (
                    "VALIGN",
                    (0, 0),
                    (-1, -1),
                    "TOP"
                ),
                (
                    "BACKGROUND",
                    (0, 0),
                    (-1, -1),
                    colors.white
                ),
                (
                    "LEFTPADDING",
                    (0, 0),
                    (-1, -1),
                    main_gap / 2
                ),
                (
                    "RIGHTPADDING",
                    (0, 0),
                    (-1, -1),
                    main_gap / 2
                ),
                (
                    "TOPPADDING",
                    (0, 0),
                    (-1, -1),
                    0
                ),
                (
                    "BOTTOMPADDING",
                    (0, 0),
                    (-1, -1),
                    0
                )
            ]
        )
    )

    footer_table = Table(
        [
            [
                Paragraph(
                    (
                        "Nalanda Parisar Project "
                        "Monitoring Dashboard"
                    ),
                    footer_style
                ),
                Paragraph(
                    (
                        "Landscape project summary | "
                        "PPT-ready"
                    ),
                    footer_style
                )
            ]
        ],
        colWidths=[
            usable_width / 2,
            usable_width / 2
        ]
    )

    footer_table.setStyle(
        TableStyle(
            [
                (
                    "LINEABOVE",
                    (0, 0),
                    (-1, 0),
                    0.4,
                    border_color
                ),
                (
                    "ALIGN",
                    (1, 0),
                    (1, 0),
                    "RIGHT"
                ),
                (
                    "TOPPADDING",
                    (0, 0),
                    (-1, -1),
                    2
                ),
                (
                    "BOTTOMPADDING",
                    (0, 0),
                    (-1, -1),
                    0
                )
            ]
        )
    )

    page_content: list[Flowable] = []

    page_content.extend(
        header
    )

    page_content.extend(
        [
            kpi_row,
            Spacer(
                1,
                3 * mm
            ),
            details_row,
            Spacer(
                1,
                2.5 * mm
            ),
            footer_table
        ]
    )

    fitted_dashboard = KeepInFrame(
        maxWidth=usable_width,
        maxHeight=usable_height,
        content=page_content,
        mode="shrink",
        mergeSpace=True
    )

    document.build(
        [
            fitted_dashboard
        ]
    )

    pdf_buffer.seek(0)

    return pdf_buffer.getvalue()

FINANCIAL_OVERRIDE_COLUMNS = [
    "sanctioned_amount_lakhs",
    "amount_issued_lakhs",
    "spent_amount_lakhs"
]


@st.dialog(
    "Manage Financial Amounts",
    width="medium",
    on_dismiss="rerun"
)
def show_financial_amount_admin_dialog(
    project_row
):
    if not current_user_can_edit_project_data():
        st.error(
            (
                "Your account does not have "
                "project editing access."
            )
        )
        return

    financial_summary = (
        get_project_financial_summary(
            project_row
        )
    )

    financial_action = st.radio(
        "Financial management action",
        options=(
            ["Edit Overall Amounts", "Delete Amount Edits"]
            if current_user_is_admin()
            else ["Edit Overall Amounts"]
        ),
        horizontal=True,
        label_visibility="collapsed",
        key="financial_management_action"
    )

    if financial_action == "Edit Overall Amounts":
        st.caption(
            (
                "These values are the opening amounts. "
                "Existing additional transactions remain "
                "unchanged."
            )
        )

        with st.form(
            "edit_financial_amounts_form",
            clear_on_submit=False
        ):
            sanctioned_amount = st.number_input(
                "Sanctioned Amount (Lakhs)",
                min_value=0.0,
                value=float(
                    financial_summary[
                        "opening_sanctioned"
                    ]
                ),
                step=0.01,
                format="%.2f"
            )

            released_amount = st.number_input(
                "Released Amount (Lakhs)",
                min_value=0.0,
                value=float(
                    financial_summary[
                        "opening_released"
                    ]
                ),
                step=0.01,
                format="%.2f"
            )

            expenditure_amount = st.number_input(
                "Expenditure Amount (Lakhs)",
                min_value=0.0,
                value=float(
                    financial_summary[
                        "opening_expenditure"
                    ]
                ),
                step=0.01,
                format="%.2f"
            )

            save_financial_amounts = (
                st.form_submit_button(
                    "Save Overall Amounts",
                    type="primary",
                    width="stretch"
                )
            )

        if save_financial_amounts:
            try:
                save_project_admin_fields(
                    project_row,
                    {
                        "sanctioned_amount_lakhs": (
                            float(
                                sanctioned_amount
                            )
                        ),
                        "amount_issued_lakhs": (
                            float(
                                released_amount
                            )
                        ),
                        "spent_amount_lakhs": (
                            float(
                                expenditure_amount
                            )
                        )
                    }
                )

            except (
                OSError,
                ValueError
            ) as error:
                st.error(
                    (
                        "Financial amounts could "
                        f"not be saved: {error}"
                    )
                )
                return

            st.session_state[
                "project_admin_message"
            ] = (
                "Financial amounts updated successfully."
            )

            st.rerun(
                scope="app"
            )

    elif financial_action == "Delete Amount Edits":
        st.warning(
            (
                "This removes only Admin-entered "
                "financial amount edits. The original "
                "amounts will return. Transactions will "
                "not be deleted."
            )
        )

        confirm_financial_delete = st.checkbox(
            (
                "I understand that the original "
                "financial amounts will be restored."
            ),
            key="confirm_financial_override_delete"
        )

        if st.button(
            "Delete Financial Amount Edits",
            key="delete_financial_amount_edits",
            type="primary",
            disabled=not confirm_financial_delete,
            width="stretch"
        ):
            try:
                delete_project_admin_fields(
                    project_row,
                    FINANCIAL_OVERRIDE_COLUMNS,
                    (
                        "Delete financial amount "
                        "overrides"
                    )
                )

            except (
                OSError,
                ValueError
            ) as error:
                st.error(
                    str(error)
                )
                return

            st.session_state[
                "project_admin_message"
            ] = (
                "Financial amount edits deleted."
            )

            st.rerun(
                scope="app"
            )

@st.dialog(
    "Manage Project Progress",
    width="large",
    on_dismiss="rerun"
)
def show_project_update_form(
    project_row
):
    if not require_project_edit_access():
        return

    division = display_value(
        project_row.get(
            "division"
        )
    )

    ulb = display_value(
        project_row.get(
            "ulb"
        )
    )

    capacity = project_row.get(
        "seating_capacity_clean"
    )

    existing_progress = pd.to_numeric(
        pd.Series(
            [
                project_row.get(
                    "progress_percent_clean"
                )
            ]
        ),
        errors="coerce"
    ).iloc[0]

    if pd.isna(existing_progress):
        existing_progress = 0.0

    existing_progress = min(
        max(
            float(existing_progress),
            0.0
        ),
        100.0
    )

    def existing_text(
        possible_columns
    ):
        value = get_first_existing_value(
            project_row,
            possible_columns
        )

        formatted_value = (
            format_project_text(
                value
            )
        )

        if (
            formatted_value
            == "Not Available"
        ):
            return ""

        return formatted_value

    existing_library = existing_text(
        [
            "library_building",
            "library_building_status"
        ]
    )

    existing_boundary = existing_text(
        [
            "boundary_wall",
            "boundary_wall_status"
        ]
    )

    existing_shop = existing_text(
        [
            "shop_cafeteria",
            (
                "shop_cafeteria_"
                "kids_library_status"
            )
        ]
    )

    existing_other_works = existing_text(
        [
            "other_works",
            "other_works_status"
        ]
    )

    existing_delay_reason = existing_text(
        [
            "delay_reasons"
        ]
    )

    existing_backup_plan = existing_text(
        [
            "backup_plan"
        ]
    )

    st.caption(
        (
            f"{division} | {ulb} | "
            f"Capacity: "
            f"{display_value(capacity)}"
        )
    )

    is_progress_admin = current_user_is_admin()

    if is_progress_admin:
        progress_action = st.radio(
            "Progress management action",
            options=[
                "Update Progress",
                "Delete Progress Update"
            ],
            horizontal=True,
            label_visibility="collapsed",
            key="progress_management_action"
        )
    else:
        progress_action = "Update Progress"


    if progress_action == "Update Progress":
        with st.form(
            "project_update_form",
            clear_on_submit=False
        ):
            physical_progress = (
                st.number_input(
                    "Physical Progress (%)",
                    min_value=0.0,
                    max_value=100.0,
                    value=existing_progress,
                    step=0.1,
                    format="%.1f"
                )
            )

            st.markdown(
                "#### Work Status"
            )

            status_left, status_right = (
                st.columns(
                    2,
                    gap="medium"
                )
            )

            with status_left:
                library_building = (
                    st.text_area(
                        "Library Building",
                        value=existing_library,
                        height=110,
                        placeholder=(
                            "Enter Library Building "
                            "work status"
                        )
                    )
                )

                shop_cafeteria = (
                    st.text_area(
                        "Shop Cafeteria",
                        value=existing_shop,
                        height=110,
                        placeholder=(
                            "Enter Shop Cafeteria "
                            "work status"
                        )
                    )
                )

            with status_right:
                boundary_wall = (
                    st.text_area(
                        "Boundary Wall",
                        value=existing_boundary,
                        height=110,
                        placeholder=(
                            "Enter Boundary Wall "
                            "work status"
                        )
                    )
                )

                other_works = (
                    st.text_area(
                        "Other Works",
                        value=(
                            existing_other_works
                        ),
                        height=110,
                        placeholder=(
                            "Enter Other Works status"
                        )
                    )
                )

            delay_reason = st.text_area(
                "Delay Reason",
                value=existing_delay_reason,
                height=90,
                placeholder=(
                    "Enter the reason for delay, "
                    "if applicable"
                )
            )

            backup_plan = st.text_area(
                "Backup Plan",
                value=existing_backup_plan,
                height=90,
                placeholder=(
                    "Enter the recovery or "
                    "backup plan"
                )
            )

            save_update = (
                st.form_submit_button(
                    "Save Progress Update",
                    type="primary",
                    width="stretch"
                )
            )

        if save_update:
            work_status_values = [
                library_building,
                boundary_wall,
                shop_cafeteria,
                other_works
            ]

            if not any(
                str(value).strip()
                for value
                in work_status_values
            ):
                st.error(
                    (
                        "Enter at least one "
                        "Work Status."
                    )
                )
                return

            try:
                save_project_update(
                    division=division,
                    ulb=ulb,
                    capacity=capacity,
                    physical_progress=(
                        physical_progress
                    ),
                    library_building=(
                        library_building
                    ),
                    boundary_wall=(
                        boundary_wall
                    ),
                    shop_cafeteria=(
                        shop_cafeteria
                    ),
                    other_works=other_works,
                    delay_reason=delay_reason,
                    backup_plan=backup_plan
                )

            except (
                OSError,
                ValueError
            ) as error:
                st.error(
                    (
                        "The project update could "
                        f"not be saved: {error}"
                    )
                )
                return

            st.session_state[
                "project_admin_message"
            ] = (
                "Project progress updated successfully."
            )

            st.rerun(
                scope="app"
            )

        elif (
            is_progress_admin
            and progress_action
            == "Delete Progress Update"
        ):
            st.warning(
                (
                    "Deleting this update restores the "
                    "progress, work status, delay reason, "
                    "and backup plan from the original source."
                )
            )

            confirm_progress_delete = st.checkbox(
                (
                    "I understand that the saved progress "
                    "update will be removed."
                ),
                key="confirm_progress_update_delete"
            )

            if st.button(
                "Delete Progress Update",
                key="delete_progress_update",
                type="primary",
                disabled=not confirm_progress_delete,
                width="stretch"
            ):
                try:
                    delete_project_update(
                        division,
                        ulb,
                        capacity
                    )

                except (
                    OSError,
                    ValueError
                ) as error:
                    st.error(
                        str(error)
                    )
                    return

                st.session_state[
                    "project_admin_message"
                ] = (
                    "Project progress update deleted."
                )

                st.rerun(
                    scope="app"
                )

@st.dialog(
    " ",
    width="large",
    on_dismiss="rerun"
)
def show_financial_history(
    project_row,
    transaction_type
):
    st.markdown(
        '<div class="financial-history-marker"></div>',
        unsafe_allow_html=True
    )
    financial_summary = (
        get_project_financial_summary(
            project_row
        )
    )

    transactions_df = financial_summary[
        "transactions"
    ]

    summary_mapping = {
        "Sanctioned": {
            "opening": "opening_sanctioned",
            "addition": "sanctioned_additions",
            "total": "total_sanctioned"
        },
        "Released": {
            "opening": "opening_released",
            "addition": "released_additions",
            "total": "total_released"
        },
        "Expenditure": {
            "opening": "opening_expenditure",
            "addition": "expenditure_additions",
            "total": "total_expenditure"
        }
    }

    selected_mapping = (
        summary_mapping[
            transaction_type
        ]
    )

    opening_amount = financial_summary[
        selected_mapping["opening"]
    ]

    additional_amount = financial_summary[
        selected_mapping["addition"]
    ]

    total_amount = financial_summary[
        selected_mapping["total"]
    ]
    
    if transaction_type == "Sanctioned":
        transaction_date_label = (
            "Sanctioned Date"
        )

        opening_remarks = (
            "Initial Sanctioned Amount"
        )

        possible_opening_date_columns = [
            "admin_sanction_date"
        ]

    elif transaction_type == "Released":
        transaction_date_label = (
            "Released Date"
        )

        opening_remarks = (
            "Total Released Amount"
        )

        possible_opening_date_columns = [
            "released_date",
            "amount_issued_date",
            "fund_release_date",
            "release_date"
        ]

    elif transaction_type == "Expenditure":
        transaction_date_label = (
            "Expenditure Date"
        )

        opening_remarks = (
            "Total Expenditure Amount"
        )

        possible_opening_date_columns = [
            "expenditure_date",
            "spent_date",
            "expense_date"
        ]

    else:
        # Sanctioned popup remains unchanged
        transaction_date_label = (
            "Transaction Date"
        )

        opening_remarks = None
        possible_opening_date_columns = []

    opening_date_value = None

    if possible_opening_date_columns:
        opening_date_value = (
            get_first_existing_value(
                project_row,
                possible_opening_date_columns
            )
        )

    opening_date_text = (
        format_project_date(
            opening_date_value
        )
    )

    st.markdown(
        (
            '<div class="financial-amount-heading">'
            f'{escape(str(transaction_type))} Amount'
            '</div>'
        ),
        unsafe_allow_html=True
    )

    if transaction_type == "Sanctioned":
        revised_sanctioned = (
            financial_summary.get(
                "revised_sanctioned"
            )
        )

        sanctioned_summary_left, (
            sanctioned_summary_right
        ) = st.columns(
            2,
            gap="large"
        )

        sanctioned_summary_left.metric(
            "Initial Sanctioned Amount",
            (
                f"₹ "
                f"{float(opening_amount):,.2f} "
                "Lakhs"
            )
        )

        if revised_sanctioned is None:
            revised_sanctioned_text = (
                "-"
            )
        else:
            revised_sanctioned_text = (
                f"₹ "
                f"{float(revised_sanctioned):,.2f} "
                "Lakhs"
            )

        sanctioned_summary_right.metric(
            "Revised Sanctioned Amount",
            revised_sanctioned_text
        )

    else:
        st.metric(
            label=(
                f"Total {transaction_type} Amount"
            ),
            value=(
                f"₹ {total_amount:,.2f} Lakhs"
            )
        )

        with st.container(
            key="transaction_history_section"
        ):
            st.markdown(
                "#### Transaction History"
            )

            transaction_history = (
                transactions_df[
                    transactions_df[
                        "transaction_type"
                    ].eq(transaction_type)
                ].copy()
            )

            if transaction_type in {
                "Sanctioned",
                "Released",
                "Expenditure"
            }:
                history_column_widths = [
                    1.25,
                    1.35,
                    3.2,
                    0.8
                ]

                history_header_columns = st.columns(
                    history_column_widths,
                    gap="small"
                )

                history_header_columns[0].markdown(
                    f"**{transaction_date_label}**"
                )

                history_header_columns[1].markdown(
                    "**Amount**"
                )

                history_header_columns[2].markdown(
                    "**Remarks**"
                )

                if current_user_is_admin():
                    history_header_columns[3].markdown(
                        "**Action**"
                    )

                opening_record_columns = st.columns(
                    history_column_widths,
                    gap="small",
                    vertical_alignment="center"
                )

                opening_record_columns[0].write(
                    opening_date_text
                )

                opening_record_columns[1].write(
                    f"₹ {float(opening_amount):,.2f} Lakhs"
                )

                opening_record_columns[2].write(
                    opening_remarks
                )

                opening_record_columns[3].write(
                    ""
                )

                if not transaction_history.empty:
                    transaction_history = (
                        transaction_history.reset_index(
                            drop=True
                        )
                    )

                    for (
                        row_number,
                        transaction_row
                    ) in transaction_history.iterrows():
                        transaction_date_value = (
                            transaction_row.get(
                                "transaction_date"
                            )
                        )

                        if pd.isna(
                            transaction_date_value
                        ):
                            transaction_date_value = (
                                transaction_row.get(
                                    "created_at"
                                )
                            )

                        transaction_date_text = (
                            format_project_date(
                                transaction_date_value
                            )
                        )

                        transaction_amount = pd.to_numeric(
                            pd.Series(
                                [
                                    transaction_row.get(
                                        "amount_lakhs"
                                    )
                                ]
                            ),
                            errors="coerce"
                        ).iloc[0]

                        if pd.isna(transaction_amount):
                            transaction_amount = 0.0

                        transaction_columns = st.columns(
                            history_column_widths,
                            gap="small",
                            vertical_alignment="center"
                        )

                        transaction_columns[0].write(
                            transaction_date_text
                        )

                        transaction_columns[1].write(
                            (
                                f"₹ {float(transaction_amount):,.2f} "
                                "Lakhs"
                            )
                        )

                        transaction_columns[2].write(
                            display_value(
                                transaction_row.get(
                                    "remarks"
                                )
                            )
                        )

                        if current_user_is_admin():
                            with transaction_columns[3]:
                                if st.button(
                                    "Delete",
                                    key=(
                                        "delete_transaction_"
                                        f"{transaction_row['transaction_id']}"
                                    ),
                                    type="secondary",
                                    width="stretch"
                                ):
                                    st.session_state[
                                        "transaction_pending_delete"
                                    ] = str(
                                        transaction_row[
                                            "transaction_id"
                                        ]
                                    )

        pending_transaction_id = (
            st.session_state.get(
                "transaction_pending_delete"
            )
        )

        if pending_transaction_id:
            st.warning(
                (
                    "This transaction will be "
                    "permanently deleted and the "
                    "financial total will decrease."
                )
            )

            confirm_delete = st.checkbox(
                "I understand this action cannot be undone.",
                key=(
                    "confirm_financial_transaction_delete"
                )
            )

            confirm_column, cancel_column = (
                st.columns(2)
            )

            with confirm_column:
                if st.button(
                    "Confirm Delete",
                    key="confirm_delete_transaction",
                    type="primary",
                    disabled=not confirm_delete,
                    width="stretch"
                ):
                    try:
                        delete_financial_transaction(
                            pending_transaction_id
                        )

                    except (
                        OSError,
                        ValueError
                    ) as error:
                        st.error(str(error))

                        return

                    st.session_state.pop(
                        "transaction_pending_delete",
                        None
                    )

                    st.session_state[
                        "financial_transaction_success"
                    ] = (
                        "Financial transaction deleted."
                    )

                    st.rerun(
                        scope="app"
                    )

            with cancel_column:
                if st.button(
                    "Cancel",
                    key="cancel_delete_transaction",
                    width="stretch"
                ):
                    st.session_state.pop(
                        "transaction_pending_delete",
                        None
                    )

                    st.rerun()
                    
    st.divider()

    st.markdown(
        "#### Add Transaction Details"
    )

    st.caption(
        (
            f"Add a new {transaction_type.lower()} "
            "transaction for this project."
        )
    )

    division = project_row.get(
        "division"
    )

    ulb = project_row.get(
        "ulb"
    )

    capacity = project_row.get(
        "seating_capacity_clean"
    )

    transaction_form_key = (
        "add_financial_transaction_"
        + str(transaction_type)
        .strip()
        .casefold()
    )

    with st.form(
        transaction_form_key,
        clear_on_submit=True
    ):
        transaction_left, transaction_right = (
            st.columns(
                2,
                gap="medium"
            )
        )

        with transaction_left:
            transaction_amount_rupees = (
                st.number_input(
                    (
                        f"{transaction_type} "
                        "Amount (₹)"
                    ),
                    min_value=0.0,
                    value=0.0,
                    step=1000.0,
                    format="%.2f",
                    key=(
                        "transaction_amount_rupees_"
                        f"{transaction_type}"
                    ),
                    disabled=not current_user_can_edit_project_data(),
                    help=(
                        "Enter the transaction amount "
                        "in Indian Rupees."
                    )
                )
            )
            
            if transaction_amount_rupees > 0:
                transaction_lakhs_preview = (
                    float(
                        transaction_amount_rupees
                    )
                    / 100000
                )

                st.caption(
                    (
                        f"Equivalent dashboard value: "
                        f"₹ {transaction_lakhs_preview:,.5f} "
                        "Lakhs"
                    )
                )

        with transaction_right:
            transaction_date = st.date_input(
                transaction_date_label,
                value=None,
                format="YYYY/MM/DD",
                key=(
                    "transaction_date_"
                    f"{transaction_type}"
                ),
                disabled=not current_user_can_edit_project_data(),
            )

        transaction_remarks = st.text_area(
            "Remarks",
            placeholder=(
                "Enter transaction reference, "
                "description, or remarks"
            ),
            height=90,
            key=(
                "transaction_remarks_"
                f"{transaction_type}"
            ),
            disabled=not current_user_can_edit_project_data(),
        )

        add_transaction = (
            st.form_submit_button(
                "Add Transaction",
                type="primary",
                width="stretch",
                disabled=not current_user_can_edit_project_data()
            )
        )

    if add_transaction:
        if float(
            transaction_amount_rupees
        ) <= 0:
            st.error(
                (
                    "Transaction amount must be "
                    "greater than zero Rupees."
                )
            )
            return

        if transaction_date is None:
            st.error(
                (
                    f"Please select the "
                    f"{transaction_date_label}."
                )
            )
            return
        transaction_amount_lakhs = (
            float(
                transaction_amount_rupees
            )
            / 100000
        )

        try:
            save_financial_transaction(
                division=division,
                ulb=ulb,
                capacity=capacity,
                transaction_type=(
                    transaction_type
                ),
                amount_lakhs=(
                    transaction_amount_lakhs
                ),
                transaction_date=(
                    transaction_date
                ),
                remarks=(
                    transaction_remarks
                )
            )

        except (
            OSError,
            ValueError
        ) as error:
            st.error(
                (
                    "The financial transaction "
                    f"could not be added: {error}"
                )
            )
            return

        st.session_state[
            "financial_transaction_success"
        ] = (
            f"₹ {float(transaction_amount_rupees):,.2f} "
            f"added to {transaction_type}."
        )

        st.rerun(
            scope="app"
        )   
def delete_project_update(
    division,
    ulb,
    capacity
):
    if not require_admin():
        return False

    updates_df = load_project_updates()

    project_mask = get_project_match_mask(
        updates_df,
        division,
        ulb,
        capacity
    )

    deleted_count = int(
        project_mask.sum()
    )

    if deleted_count == 0:
        raise ValueError(
            "No user-entered project update was found."
        )

    updates_df.loc[
        ~project_mask
    ].to_csv(
        PROJECT_UPDATES_FILE,
        index=False
    )

    if postgres_enabled():
        delete_postgres_project_records(
            "project_updates",
            division,
            ulb,
            capacity,
        )

    record_delete_audit(
        action="Delete project update",
        division=division,
        ulb=ulb,
        capacity=capacity,
        record_type="Project update",
        record_details=(
            f"Deleted records: {deleted_count}"
        )
    )

    return True

def delete_all_project_transactions(
    division,
    ulb,
    capacity
):
    if not require_admin():
        return False

    transactions_df = (
        load_financial_transactions()
    )

    project_mask = get_project_match_mask(
        transactions_df,
        division,
        ulb,
        capacity
    )

    deleted_count = int(
        project_mask.sum()
    )

    if deleted_count == 0:
        raise ValueError(
            "No financial transactions were found."
        )

    if postgres_enabled():
        delete_postgres_project_records(
            "financial_transactions",
            division,
            ulb,
            capacity,
        )
    else:
        transactions_df.loc[
            ~project_mask
        ].to_csv(
            FINANCIAL_TRANSACTIONS_FILE,
            index=False
        )

    record_delete_audit(
        action="Delete project transactions",
        division=division,
        ulb=ulb,
        capacity=capacity,
        record_type="Financial transactions",
        record_details=(
            f"Deleted records: {deleted_count}"
        )
    )

    return True

DELETED_PROJECT_COLUMNS = [
    "division",
    "ulb",
    "seating_capacity_clean",
    "deleted_at",
    "deleted_by"
]


def load_deleted_projects():
    if not DELETED_PROJECTS_FILE.exists():
        return pd.DataFrame(
            columns=DELETED_PROJECT_COLUMNS
        )

    try:
        deleted_df = pd.read_csv(
            DELETED_PROJECTS_FILE
        )

    except (
        OSError,
        pd.errors.EmptyDataError,
        pd.errors.ParserError
    ):
        return pd.DataFrame(
            columns=DELETED_PROJECT_COLUMNS
        )

    for column in DELETED_PROJECT_COLUMNS:
        if column not in deleted_df.columns:
            deleted_df[column] = pd.NA

    return deleted_df[
        DELETED_PROJECT_COLUMNS
    ]


def delete_project_from_dashboard(
    division,
    ulb,
    capacity
):
    if not require_admin():
        return False

    deleted_df = load_deleted_projects()

    existing_mask = get_project_match_mask(
        deleted_df,
        division,
        ulb,
        capacity
    )

    if existing_mask.any():
        raise ValueError(
            "This project is already deleted."
        )

    deleted_by = str(
        st.session_state.get(
            "email",
            st.session_state.get(
                "username",
                "Admin"
            )
        )
    ).strip()

    deleted_record = {
        "division": str(division).strip(),
        "ulb": str(ulb).strip(),
        "seating_capacity_clean": float(
            capacity
        ),
        "deleted_at": (
            pd.Timestamp.now().isoformat()
        ),
        "deleted_by": deleted_by
    }

    deleted_df = pd.concat(
        [deleted_df, pd.DataFrame([deleted_record])],
        ignore_index=True
    )
    DELETED_PROJECTS_FILE.parent.mkdir(
        parents=True,
        exist_ok=True
    )
    deleted_df.to_csv(
        DELETED_PROJECTS_FILE,
        index=False
    )

    if postgres_enabled():
        upsert_postgres_record(
            "deleted_projects",
            deleted_record,
        )

    record_delete_audit(
        action="Delete project from dashboard",
        division=division,
        ulb=ulb,
        capacity=capacity,
        record_type="Project",
        record_details=(
            "Project hidden from dashboard."
        )
    )

    return True

def get_work_plan_directory(
    division,
    ulb,
    capacity
):
    project_folder_name = (
        f"{safe_folder_name(division)}_"
        f"{safe_folder_name(ulb)}_"
        f"{safe_folder_name(capacity)}"
    )

    work_plan_directory = (
        WORK_PLAN_ROOT
        / project_folder_name
    )

    work_plan_directory.mkdir(
        parents=True,
        exist_ok=True
    )

    return work_plan_directory



def get_project_work_plans(
    division,
    ulb,
    capacity
):
    work_plan_directory = (
        get_work_plan_directory(
            division=division,
            ulb=ulb,
            capacity=capacity
        )
    )

    work_plan_files = [
        file_path
        for file_path
        in work_plan_directory.iterdir()
        if (
            file_path.is_file()
            and file_path.suffix.lower()
            == ".pdf"
        )
    ]

    return sorted(
        work_plan_files,
        key=lambda file_path: (
            file_path.stat().st_mtime
        ),
        reverse=True
    )


def get_safe_pdf_filename(
    original_filename
):
    original_path = Path(
        str(original_filename)
    )

    safe_stem = safe_folder_name(
        original_path.stem
    )

    if not safe_stem:
        safe_stem = "work_plan"

    return f"{safe_stem}.pdf"


def save_project_work_plan(
    uploaded_pdf,
    division,
    ulb,
    capacity
):
    if not require_project_edit_access():
        raise PermissionError(
            "Project editing access is required to upload work plans."
        )

    if uploaded_pdf is None:
        raise ValueError(
            "Select a PDF file to upload."
        )

    uploaded_filename = str(
        uploaded_pdf.name
    ).strip()

    if not uploaded_filename.lower().endswith(
        ".pdf"
    ):
        raise ValueError(
            "Only PDF files can be uploaded."
        )

    uploaded_bytes = uploaded_pdf.getvalue()

    if not uploaded_bytes:
        raise ValueError(
            "The selected PDF is empty."
        )

    # Basic PDF-file validation
    if not uploaded_bytes.startswith(b"%PDF"):
        raise ValueError(
            "The selected file is not a valid PDF."
        )

    work_plan_directory = (
        get_work_plan_directory(
            division=division,
            ulb=ulb,
            capacity=capacity
        )
    )

    safe_filename = get_safe_pdf_filename(
        uploaded_filename
    )

    destination_path = (
        work_plan_directory
        / safe_filename
    )

    # Preserve existing PDFs instead of replacing them
    if destination_path.exists():
        timestamp_text = (
            pd.Timestamp.now().strftime(
                "%Y%m%d_%H%M%S_%f"
            )
        )

        destination_path = (
            work_plan_directory
            / (
                f"{destination_path.stem}_"
                f"{timestamp_text}.pdf"
            )
        )

    destination_path.write_bytes(
        uploaded_bytes
    )

    return destination_path


def delete_project_work_plan(
    work_plan_path,
    division,
    ulb,
    capacity
):
    if not current_user_is_admin():
        raise PermissionError(
            "Only an Admin can delete "
            "Work Plan PDFs."
        )

    work_plan_directory = (
        get_work_plan_directory(
            division=division,
            ulb=ulb,
            capacity=capacity
        ).resolve()
    )

    selected_path = Path(
        work_plan_path
    ).resolve()

    # Prevent deletion outside this project's folder
    if selected_path.parent != work_plan_directory:
        raise ValueError(
            "Invalid Work Plan file path."
        )

    if not selected_path.exists():
        raise ValueError(
            "The selected Work Plan PDF "
            "no longer exists."
        )

    if selected_path.suffix.lower() != ".pdf":
        raise ValueError(
            "Only Work Plan PDF files "
            "can be deleted."
        )

    deleted_filename = selected_path.name

    selected_path.unlink()

    record_delete_audit(
        action="Delete Work Plan PDF",
        division=division,
        ulb=ulb,
        capacity=capacity,
        record_type="Work Plan PDF",
        record_details=deleted_filename
    )

    return True

def get_site_layout_directory(
    division,
    ulb,
    capacity
):
    project_folder_name = (
        f"{safe_folder_name(division)}_"
        f"{safe_folder_name(ulb)}_"
        f"{safe_folder_name(capacity)}"
    )

    site_layout_directory = (
        SITE_LAYOUT_ROOT
        / project_folder_name
    )

    site_layout_directory.mkdir(
        parents=True,
        exist_ok=True
    )

    return site_layout_directory


def get_project_site_layouts(
    division,
    ulb,
    capacity
):
    site_layout_directory = (
        get_site_layout_directory(
            division=division,
            ulb=ulb,
            capacity=capacity
        )
    )

    supported_extensions = {
        ".png",
        ".jpg",
        ".jpeg",
        ".webp",
        ".pdf",
        ".docx",
        ".doc"
    }

    site_layout_files = [
        file_path
        for file_path
        in site_layout_directory.iterdir()
        if (
            file_path.is_file()
            and file_path.suffix.lower()
            in supported_extensions
            and not file_path.name.startswith(
                "preview_"
            )
        )
    ]

    return sorted(
        site_layout_files,
        key=lambda file_path: (
            file_path.stat().st_mtime
        ),
        reverse=True
    )


def save_project_site_layout(
    uploaded_file,
    division,
    ulb,
    capacity
):
    if not require_project_edit_access():
        raise PermissionError(
            "Project editing access is required to upload site layouts."
        )

    if uploaded_file is None:
        raise ValueError(
            "Select a Site Layout file."
        )

    supported_extensions = {
        ".png",
        ".jpg",
        ".jpeg",
        ".webp",
        ".pdf",
        ".docx",
        ".doc"
    }

    original_name = str(
        uploaded_file.name
    ).strip()

    file_suffix = Path(
        original_name
    ).suffix.lower()

    if file_suffix not in supported_extensions:
        raise ValueError(
            (
                "Supported file types are PNG, JPG, "
                "JPEG, WEBP, PDF, DOCX, and DOC."
            )
        )

    uploaded_bytes = uploaded_file.getvalue()

    if not uploaded_bytes:
        raise ValueError(
            "The selected file is empty."
        )

    if (
        file_suffix == ".pdf"
        and not uploaded_bytes.startswith(
            b"%PDF"
        )
    ):
        raise ValueError(
            "The selected file is not a valid PDF."
        )

    site_layout_directory = (
        get_site_layout_directory(
            division=division,
            ulb=ulb,
            capacity=capacity
        )
    )

    safe_stem = safe_folder_name(
        Path(original_name).stem
    )

    if not safe_stem:
        safe_stem = "site_layout"

    destination_path = (
        site_layout_directory
        / f"{safe_stem}{file_suffix}"
    )

    if destination_path.exists():
        timestamp_text = (
            pd.Timestamp.now().strftime(
                "%Y%m%d_%H%M%S_%f"
            )
        )

        destination_path = (
            site_layout_directory
            / (
                f"{safe_stem}_"
                f"{timestamp_text}"
                f"{file_suffix}"
            )
        )

    destination_path.write_bytes(
        uploaded_bytes
    )

    return destination_path


def delete_project_site_layout(
    site_layout_path,
    division,
    ulb,
    capacity
):
    if not current_user_is_admin():
        raise PermissionError(
            "Only an Admin can delete "
            "Site Layout Files."
        )

    site_layout_directory = (
        get_site_layout_directory(
            division=division,
            ulb=ulb,
            capacity=capacity
        ).resolve()
    )

    selected_path = Path(
        site_layout_path
    ).resolve()

    if selected_path.parent != (
        site_layout_directory
    ):
        raise ValueError(
            "Invalid Site Layout file path."
        )

    if not selected_path.exists():
        raise ValueError(
            "The selected Site Layout file "
            "no longer exists."
        )

    supported_extensions = {
        ".png",
        ".jpg",
        ".jpeg",
        ".webp",
        ".pdf",
        ".docx",
        ".doc"
    }

    if (
        selected_path.suffix.lower()
        not in supported_extensions
    ):
        raise ValueError(
            "Invalid Site Layout file type."
        )

    deleted_filename = selected_path.name

    selected_path.unlink()

    record_delete_audit(
        action="Delete Site Layout PDF",
        division=division,
        ulb=ulb,
        capacity=capacity,
        record_type="Site Layout PDF",
        record_details=deleted_filename
    )

    return True


def close_work_plan_pdf_viewer():
    st.session_state.pop(
        "pending_work_plan_pdf_viewer",
        None
    )


@st.dialog(
    "Work Plan PDF",
    width="large",
    on_dismiss=close_work_plan_pdf_viewer
)
def show_work_plan_pdf_viewer(
    pdf_path
):
    selected_pdf_path = Path(
        pdf_path
    )

    if (
        not selected_pdf_path.exists()
        or not selected_pdf_path.is_file()
        or selected_pdf_path.suffix.lower()
        != ".pdf"
    ):
        st.error(
            "The selected Work Plan PDF "
            "is unavailable."
        )
        return

    st.markdown(
        f"### {escape(selected_pdf_path.name)}"
    )

    try:
        import fitz

        selected_pdf_bytes = (
            selected_pdf_path.read_bytes()
        )

        pdf_document = fitz.open(
            stream=selected_pdf_bytes,
            filetype="pdf"
        )
        
        st.download_button(
            label="⬇ Download PDF",
            data=selected_pdf_bytes,
            file_name=selected_pdf_path.name,
            mime="application/pdf",
            key=(
                "download_work_plan_pdf_"
                + safe_folder_name(
                    selected_pdf_path.name
                )
            ),
            width="stretch"
        )

        if pdf_document.page_count == 0:
            pdf_document.close()

            st.warning(
                "The selected PDF has no pages."
            )
            return

        # Scrollable page area
        with st.container(
            height=680,
            border=True,
            key="work_plan_pdf_scroll_area"
        ):
            for page_index in range(
                pdf_document.page_count
            ):
                st.caption(
                    (
                        f"Page {page_index + 1} "
                        f"of {pdf_document.page_count}"
                    )
                )

                pdf_page = (
                    pdf_document.load_page(
                        page_index
                    )
                )

                # Smaller rendering scale:
                # 1.0 = smaller
                # 1.25 = recommended
                # 1.5 = larger
                page_pixmap = (
                    pdf_page.get_pixmap(
                        matrix=fitz.Matrix(
                            1.25,
                            1.25
                        ),
                        alpha=False
                    )
                )

                page_image_bytes = (
                    page_pixmap.tobytes(
                        "png"
                    )
                )

                st.image(
                    page_image_bytes,
                    width=760
                )

                if (
                    page_index
                    < pdf_document.page_count - 1
                ):
                    st.divider()

        pdf_document.close()

    except ImportError:
        st.error(
            (
                "PDF preview requires PyMuPDF. "
                "Add PyMuPDF to requirements.txt."
            )
        )

    except (
        OSError,
        RuntimeError,
        ValueError
    ) as error:
        st.error(
            (
                "The selected Work Plan PDF "
                f"could not be opened: {error}"
            )
        )



@st.dialog(
    "Work Plan",
    width="large",
    on_dismiss="rerun"
)
def show_work_plan_dialog(
    project_row,
    allow_upload=False
):
    if allow_upload and not current_user_can_edit_project_data():
        st.error("Your account has view-only access.")
        return

    division = display_value(
        project_row.get(
            "division"
        )
    )

    ulb = display_value(
        project_row.get(
            "ulb"
        )
    )

    capacity = project_row.get(
        "seating_capacity_clean"
    )

    project_key = (
        f"{safe_folder_name(division)}_"
        f"{safe_folder_name(ulb)}_"
        f"{safe_folder_name(capacity)}"
    )

    st.caption(
        (
            f"{division} | {ulb} | "
            f"Capacity: "
            f"{display_value(capacity)}"
        )
    )

    success_message = (
        st.session_state.pop(
            "work_plan_success_message",
            None
        )
    )

    if success_message:
        st.success(
            success_message
        )
    if allow_upload:
    # ==========================================
    # PDF UPLOAD
    # ==========================================
        st.markdown(
            "#### Upload Work Plan PDF"
        )

        st.caption(
            (
                "Uploaded PDFs will remain stored "
                "under this project. All users can "
                "review them, but only an Admin can "
                "delete them."
            )
        )

        uploader_version_key = (
            f"work_plan_uploader_version_"
            f"{project_key}"
        )

        if uploader_version_key not in (
            st.session_state
        ):
            st.session_state[
                uploader_version_key
            ] = 0

        uploader_version = (
            st.session_state[
                uploader_version_key
            ]
        )

        uploaded_work_plans = (
            st.file_uploader(
                "Select Work Plan PDFs",
                type=["pdf"],
                accept_multiple_files=True,
                key=(
                    f"work_plan_uploader_"
                    f"{project_key}_"
                    f"{uploader_version}"
                )
            )
        )

        if st.button(
            "Upload Work Plan PDFs",
            key=(
                f"upload_work_plan_"
                f"{project_key}"
            ),
            type="primary",
            width="stretch",
            disabled=not uploaded_work_plans
        ):
            uploaded_count = 0
            upload_errors = []

            for uploaded_pdf in (
                uploaded_work_plans
            ):
                try:
                    save_project_work_plan(
                        uploaded_pdf=uploaded_pdf,
                        division=division,
                        ulb=ulb,
                        capacity=capacity
                    )

                    uploaded_count += 1

                except (
                    OSError,
                    ValueError
                ) as error:
                    upload_errors.append(
                        (
                            f"{uploaded_pdf.name}: "
                            f"{error}"
                        )
                    )

            if uploaded_count > 0:
                st.session_state[
                    "work_plan_success_message"
                ] = (
                    f"{uploaded_count} Work Plan "
                    "PDF file"
                    + (
                        ""
                        if uploaded_count == 1
                        else "s"
                    )
                    + " uploaded successfully."
                )

            st.session_state[
                uploader_version_key
            ] += 1

            if upload_errors:
                st.session_state[
                    "work_plan_upload_errors"
                ] = upload_errors

            st.rerun()

        upload_errors = st.session_state.pop(
            "work_plan_upload_errors",
            []
        )

        for upload_error in upload_errors:
            st.error(
                upload_error
            )

        st.divider()

    # ==========================================
    # WORK PLAN FILE LIST + PDF VIEWER
    # ==========================================

    st.markdown(
        "#### Available Work Plan PDFs"
    )

    work_plan_files = get_project_work_plans(
        division=division,
        ulb=ulb,
        capacity=capacity
    )

    if not work_plan_files:
        st.session_state.pop(
            "pending_work_plan_delete",
            None
        )

        st.info(
            (
                "No Work Plan PDF has been "
                "uploaded for this project."
            )
        )

        return


    selected_pdf_key = (
        f"selected_work_plan_pdf_{project_key}"
    )

    available_pdf_names = [
        work_plan_path.name
        for work_plan_path in work_plan_files
    ]

    # Open the newest PDF initially.
    if (
        selected_pdf_key
        not in st.session_state
    ):
        st.session_state[
            selected_pdf_key
        ] = work_plan_files[0].name

    # Reset the selection if the selected PDF
    # was deleted.
    if (
        st.session_state[
            selected_pdf_key
        ]
        not in available_pdf_names
    ):
        st.session_state[
            selected_pdf_key
        ] = work_plan_files[0].name


    (
        work_plan_list_column,
        work_plan_viewer_column
    ) = st.columns(
        [1.05, 2.95],
        gap="medium",
        vertical_alignment="top"
    )


    # ==========================================
    # LEFT SIDE: PDF FILE TILES
    # ==========================================

    with work_plan_list_column:
        with st.container(
            height=650,
            border=True,
            key=(
                f"work_plan_file_list_"
                f"{project_key}"
            )
        ):
            for work_plan_path in work_plan_files:
                file_size_mb = (
                    work_plan_path.stat().st_size
                    / (1024 * 1024)
                )

                modified_text = (
                    datetime.fromtimestamp(
                        work_plan_path.stat().st_mtime
                    )
                    .strftime("%d.%m.%Y")
                )

                file_is_selected = (
                    st.session_state[
                        selected_pdf_key
                    ]
                    == work_plan_path.name
                )

                button_label = (
                    "📄\n"
                    f"{work_plan_path.stem}\n"
                    f"{file_size_mb:.2f} MB"
                )

                if st.button(
                    button_label,
                    key=(
                        "select_work_plan_pdf_"
                        f"{project_key}_"
                        f"{safe_folder_name(work_plan_path.name)}"
                    ),
                    type=(
                        "primary"
                        if file_is_selected
                        else "secondary"
                    ),
                    width="stretch"
                ):
                    st.session_state[
                        selected_pdf_key
                    ] = work_plan_path.name

                st.caption(
                    f"Uploaded {modified_text}"
                )

                try:
                    tile_pdf_bytes = (
                        work_plan_path.read_bytes()
                    )

                except OSError:
                    tile_pdf_bytes = None

                if current_user_is_admin():
                    (
                        download_column,
                        delete_column
                    ) = st.columns(
                        2,
                        gap="small"
                    )

                    with download_column:
                        if tile_pdf_bytes is not None:
                            st.download_button(
                                "Download",
                                data=tile_pdf_bytes,
                                file_name=(
                                    work_plan_path.name
                                ),
                                mime="application/pdf",
                                key=(
                                    "download_work_plan_"
                                    f"{project_key}_"
                                    f"{safe_folder_name(work_plan_path.name)}"
                                ),
                                width="stretch"
                            )

                    with delete_column:
                        if st.button(
                            "Delete",
                            key=(
                                "delete_work_plan_tile_"
                                f"{project_key}_"
                                f"{safe_folder_name(work_plan_path.name)}"
                            ),
                            width="stretch"
                        ):
                            st.session_state[
                                "pending_work_plan_delete"
                            ] = str(
                                work_plan_path
                            )

                    pending_delete_path = (
                        st.session_state.get(
                            "pending_work_plan_delete"
                        )
                    )

                    this_file_is_pending_delete = (
                        pending_delete_path is not None
                        and Path(
                            pending_delete_path
                        ).resolve()
                        == work_plan_path.resolve()
                    )

                    if this_file_is_pending_delete:
                        st.warning(
                            (
                                f"{work_plan_path.name} will be "
                                "permanently deleted."
                            )
                        )

                        confirm_delete_key = (
                            "confirm_work_plan_delete_"
                            f"{project_key}_"
                            f"{safe_folder_name(work_plan_path.name)}"
                        )

                        confirm_work_plan_delete = (
                            st.checkbox(
                                (
                                    "I understand that this PDF "
                                    "cannot be recovered."
                                ),
                                key=confirm_delete_key
                            )
                        )

                        (
                            confirm_column,
                            cancel_column
                        ) = st.columns(
                            2,
                            gap="small"
                        )

                        with confirm_column:
                            if st.button(
                                "Confirm Delete",
                                key=(
                                    "confirm_delete_work_plan_"
                                    f"{project_key}_"
                                    f"{safe_folder_name(work_plan_path.name)}"
                                ),
                                type="primary",
                                disabled=(
                                    not confirm_work_plan_delete
                                ),
                                width="stretch"
                            ):
                                try:
                                    delete_project_work_plan(
                                        work_plan_path=(
                                            work_plan_path
                                        ),
                                        division=division,
                                        ulb=ulb,
                                        capacity=capacity
                                    )

                                except (
                                    OSError,
                                    ValueError,
                                    PermissionError
                                ) as error:
                                    st.error(
                                        str(error)
                                    )

                                else:
                                    st.session_state.pop(
                                        "pending_work_plan_delete",
                                        None
                                    )

                                    st.session_state.pop(
                                        selected_pdf_key,
                                        None
                                    )

                                    st.session_state.pop(
                                        confirm_delete_key,
                                        None
                                    )

                                    st.session_state[
                                        "work_plan_success_message"
                                    ] = (
                                        "Work Plan PDF deleted "
                                        "successfully."
                                    )

                                    st.rerun()

                        with cancel_column:
                            if st.button(
                                "Cancel",
                                key=(
                                    "cancel_delete_work_plan_"
                                    f"{project_key}_"
                                    f"{safe_folder_name(work_plan_path.name)}"
                                ),
                                width="stretch"
                            ):
                                st.session_state.pop(
                                    "pending_work_plan_delete",
                                    None
                                )

                                st.session_state.pop(
                                    confirm_delete_key,
                                    None
                                )

                                st.rerun()

                elif tile_pdf_bytes is not None:
                    st.download_button(
                        "Download",
                        data=tile_pdf_bytes,
                        file_name=(
                            work_plan_path.name
                        ),
                        mime="application/pdf",
                        key=(
                            "download_work_plan_"
                            f"{project_key}_"
                            f"{safe_folder_name(work_plan_path.name)}"
                        ),
                        width="stretch"
                    )

                st.divider()


    # ==========================================
    # RIGHT SIDE: ORIGINAL PDF VIEWER
    # ==========================================

    selected_pdf_name = (
        st.session_state[
            selected_pdf_key
        ]
    )

    selected_pdf_path = next(
        (
            work_plan_path
            for work_plan_path in work_plan_files
            if (
                work_plan_path.name
                == selected_pdf_name
            )
        ),
        work_plan_files[0]
    )

    with work_plan_viewer_column:
        st.markdown(
            (
                '<div class="work-plan-viewer-title">'
                f'{escape(selected_pdf_path.name)}'
                '</div>'
            ),
            unsafe_allow_html=True
        )

        try:
            selected_pdf_bytes = (
                selected_pdf_path.read_bytes()
            )

            if not selected_pdf_bytes.startswith(
                b"%PDF"
            ):
                st.error(
                    "The selected file is not a valid PDF."
                )

            else:
                pdf_viewer_key = (
                    "work_plan_pdf_viewer_"
                    f"{project_key}_"
                    f"{safe_folder_name(selected_pdf_path.name)}"
                )

                work_plan_pdf_key = safe_component_key(
                    "work_plan_pdf_viewer",
                    project_key,
                    selected_pdf_path.stem
                )

                st.pdf(
                    selected_pdf_bytes,
                    height=760,
                    key=work_plan_pdf_key,
                    alt=(
                        "Work Plan PDF "
                        f"{selected_pdf_path.name}"
                    )
                )

        except OSError as error:
            st.error(
                (
                    "The selected Work Plan PDF "
                    f"could not be opened: {error}"
                )
            )


def get_site_layout_preview(
    site_layout_path
):
    site_layout_path = Path(
        site_layout_path
    )

    suffix = (
        site_layout_path.suffix.lower()
    )

    image_extensions = {
        ".png",
        ".jpg",
        ".jpeg",
        ".webp"
    }

    if suffix in image_extensions:
        return site_layout_path

    preview_directory = (
        site_layout_path.parent
        / "_previews"
    )

    preview_directory.mkdir(
        parents=True,
        exist_ok=True
    )

    preview_path = (
        preview_directory
        / (
            f"{site_layout_path.stem}_"
            "preview.png"
        )
    )

    if (
        preview_path.exists()
        and preview_path.stat().st_mtime
        >= site_layout_path.stat().st_mtime
    ):
        return preview_path

    source_pdf_path = None

    if suffix == ".pdf":
        source_pdf_path = (
            site_layout_path
        )

    elif suffix in {
        ".doc",
        ".docx"
    }:
        libreoffice_path = shutil.which(
            "libreoffice"
        )

        if libreoffice_path is None:
            return None

        conversion_result = subprocess.run(
            [
                libreoffice_path,
                "--headless",
                "--convert-to",
                "pdf",
                "--outdir",
                str(preview_directory),
                str(site_layout_path)
            ],
            capture_output=True,
            text=True,
            check=False
        )

        converted_pdf_path = (
            preview_directory
            / (
                f"{site_layout_path.stem}.pdf"
            )
        )

        if (
            conversion_result.returncode != 0
            or not converted_pdf_path.exists()
        ):
            return None

        source_pdf_path = (
            converted_pdf_path
        )

    if source_pdf_path is None:
        return None

    try:
        import fitz

        pdf_document = fitz.open(
            str(source_pdf_path)
        )

        if pdf_document.page_count == 0:
            pdf_document.close()
            return None

        first_page = pdf_document.load_page(
            0
        )

        preview_pixmap = (
            first_page.get_pixmap(
                matrix=fitz.Matrix(
                    1.8,
                    1.8
                ),
                alpha=False
            )
        )

        preview_pixmap.save(
            str(preview_path)
        )

        pdf_document.close()

        return preview_path

    except (
        ImportError,
        OSError,
        RuntimeError,
        ValueError
    ):
        return None

@st.dialog(
    "Site Layout",
    width="large",
    on_dismiss="rerun"
)
def show_site_layout_dialog(
    project_row,
    allow_upload=False
):
    if allow_upload and not current_user_can_edit_project_data():
        st.error("Your account has view-only access.")
        return

    division = display_value(
        project_row.get(
            "division"
        )
    )

    ulb = display_value(
        project_row.get(
            "ulb"
        )
    )

    capacity = project_row.get(
        "seating_capacity_clean"
    )

    project_key = (
        f"{safe_folder_name(division)}_"
        f"{safe_folder_name(ulb)}_"
        f"{safe_folder_name(capacity)}"
    )

    st.caption(
        (
            f"{division} | {ulb} | "
            f"Capacity: "
            f"{display_value(capacity)}"
        )
    )

    success_message = (
        st.session_state.pop(
            "site_layout_success_message",
            None
        )
    )

    if success_message:
        st.success(
            success_message
        )

    site_layout_files = (
        get_project_site_layouts(
            division=division,
            ulb=ulb,
            capacity=capacity
        )
    )

    st.markdown(
        (
            '<div class="panel-title">'
            'SITE LAYOUT'
            '</div>'
        ),
        unsafe_allow_html=True
    )

    layout_index_key = (
        f"site_layout_index_"
        f"{project_key}"
    )

    if layout_index_key not in (
        st.session_state
    ):
        st.session_state[
            layout_index_key
        ] = 0

    if site_layout_files:
        selected_layout_key = (
            f"selected_site_layout_{project_key}"
        )

        available_layout_names = [
            layout_path.name
            for layout_path in site_layout_files
        ]

        # Select the newest file initially.
        if (
            selected_layout_key
            not in st.session_state
        ):
            st.session_state[
                selected_layout_key
            ] = site_layout_files[0].name

        # Reset selection when the selected file
        # was removed.
        if (
            st.session_state[
                selected_layout_key
            ]
            not in available_layout_names
        ):
            st.session_state[
                selected_layout_key
            ] = site_layout_files[0].name

        (
            site_layout_list_column,
            site_layout_viewer_column
        ) = st.columns(
            [1.05, 2.95],
            gap="medium",
            vertical_alignment="top"
        )

        # ======================================
        # LEFT: SITE LAYOUT FILE TILES
        # ======================================

        with site_layout_list_column:
            with st.container(
                height=650,
                border=True,
                key=(
                    "site_layout_file_list_"
                    f"{project_key}"
                )
            ):
                for layout_path in site_layout_files:
                    layout_size_mb = (
                        layout_path.stat().st_size
                        / (1024 * 1024)
                    )

                    modified_text = (
                        datetime.fromtimestamp(
                            layout_path.stat().st_mtime
                        )
                        .strftime("%d.%m.%Y")
                    )

                    layout_is_selected = (
                        st.session_state[
                            selected_layout_key
                        ]
                        == layout_path.name
                    )

                    suffix = (
                        layout_path.suffix.lower()
                    )

                    if suffix == ".pdf":
                        file_icon = "📄"

                    elif suffix in {
                        ".png",
                        ".jpg",
                        ".jpeg",
                        ".webp"
                    }:
                        file_icon = "🖼️"

                    elif suffix in {
                        ".doc",
                        ".docx"
                    }:
                        file_icon = "📝"

                    else:
                        file_icon = "📁"

                    tile_label = (
                        f"{file_icon}\n"
                        f"{layout_path.stem}\n"
                        f"{layout_size_mb:.2f} MB"
                    )

                    if st.button(
                        tile_label,
                        key=(
                            "select_site_layout_"
                            f"{project_key}_"
                            f"{safe_folder_name(layout_path.name)}"
                        ),
                        type=(
                            "primary"
                            if layout_is_selected
                            else "secondary"
                        ),
                        width="stretch"
                    ):
                        st.session_state[
                            selected_layout_key
                        ] = layout_path.name

                    st.caption(
                        f"Uploaded {modified_text}"
                    )

                    try:
                        layout_file_bytes = (
                            layout_path.read_bytes()
                        )

                    except OSError:
                        layout_file_bytes = None

                    if current_user_is_admin():
                        (
                            layout_download_column,
                            layout_delete_column
                        ) = st.columns(
                            2,
                            gap="small"
                        )

                        with layout_download_column:
                            if layout_file_bytes is not None:
                                st.download_button(
                                    "Download",
                                    data=layout_file_bytes,
                                    file_name=layout_path.name,
                                    mime=(
                                        "application/pdf"
                                        if suffix == ".pdf"
                                        else "application/octet-stream"
                                    ),
                                    key=(
                                        "download_site_layout_"
                                        f"{project_key}_"
                                        f"{safe_folder_name(layout_path.name)}"
                                    ),
                                    width="stretch"
                                )

                        with layout_delete_column:
                            if st.button(
                                "Delete",
                                key=(
                                    "delete_site_layout_tile_"
                                    f"{project_key}_"
                                    f"{safe_folder_name(layout_path.name)}"
                                ),
                                width="stretch"
                            ):
                                st.session_state[
                                    "pending_site_layout_delete"
                                ] = str(layout_path)

                                st.session_state[
                                    "pending_site_layout_project_key"
                                ] = project_key

                        # This must remain inside the Admin block,
                        # but outside the Download/Delete columns.
                        pending_delete_path = st.session_state.get(
                            "pending_site_layout_delete"
                        )

                        pending_delete_project_key = st.session_state.get(
                            "pending_site_layout_project_key"
                        )

                        this_layout_is_pending_delete = (
                            pending_delete_path is not None
                            and pending_delete_project_key == project_key
                            and Path(pending_delete_path).resolve()
                            == layout_path.resolve()
                        )

                        if this_layout_is_pending_delete:
                            st.warning(
                                f"{layout_path.name} will be permanently deleted."
                            )

                            confirm_delete_key = (
                                "confirm_site_layout_delete_"
                                f"{project_key}_"
                                f"{safe_folder_name(layout_path.name)}"
                            )

                            confirm_site_layout_delete = st.checkbox(
                                (
                                    "I understand that this Site Layout "
                                    "file cannot be recovered."
                                ),
                                key=confirm_delete_key
                            )

                            confirm_column, cancel_column = st.columns(
                                2,
                                gap="small"
                            )

                            with confirm_column:
                                if st.button(
                                    "Confirm Delete",
                                    key=(
                                        "confirm_delete_site_layout_"
                                        f"{project_key}_"
                                        f"{safe_folder_name(layout_path.name)}"
                                    ),
                                    type="primary",
                                    disabled=not confirm_site_layout_delete,
                                    width="stretch"
                                ):
                                    try:
                                        delete_project_site_layout(
                                            site_layout_path=layout_path,
                                            division=division,
                                            ulb=ulb,
                                            capacity=capacity
                                        )
                                    except (
                                        OSError,
                                        ValueError,
                                        PermissionError
                                    ) as error:
                                        st.error(str(error))
                                    else:
                                        st.session_state.pop(
                                            "pending_site_layout_delete",
                                            None
                                        )
                                        st.session_state.pop(
                                            "pending_site_layout_project_key",
                                            None
                                        )
                                        st.session_state.pop(
                                            selected_layout_key,
                                            None
                                        )
                                        st.session_state.pop(
                                            confirm_delete_key,
                                            None
                                        )

                                        st.session_state[
                                            "site_layout_success_message"
                                        ] = (
                                            "Site Layout file deleted "
                                            "successfully."
                                        )

                                        st.rerun()

                            with cancel_column:
                                if st.button(
                                    "Cancel",
                                    key=(
                                        "cancel_delete_site_layout_"
                                        f"{project_key}_"
                                        f"{safe_folder_name(layout_path.name)}"
                                    ),
                                    width="stretch"
                                ):
                                    st.session_state.pop(
                                        "pending_site_layout_delete",
                                        None
                                    )
                                    st.session_state.pop(
                                        "pending_site_layout_project_key",
                                        None
                                    )
                                    st.session_state.pop(
                                        confirm_delete_key,
                                        None
                                    )

                                    st.rerun()

                    elif layout_file_bytes is not None:
                        st.download_button(
                            "Download",
                            data=layout_file_bytes,
                            file_name=layout_path.name,
                            mime=(
                                "application/pdf"
                                if suffix == ".pdf"
                                else "application/octet-stream"
                            ),
                            key=(
                                "download_site_layout_"
                                f"{project_key}_"
                                f"{safe_folder_name(layout_path.name)}"
                            ),
                            width="stretch"
                        )

                    st.divider()

        # ======================================
        # RIGHT: SELECTED FILE VIEWER
        # ======================================

        selected_layout_name = (
            st.session_state[
                selected_layout_key
            ]
        )

        selected_layout_path = next(
            (
                layout_path
                for layout_path in site_layout_files
                if (
                    layout_path.name
                    == selected_layout_name
                )
            ),
            site_layout_files[0]
        )

        selected_suffix = (
            selected_layout_path.suffix.lower()
        )

        with site_layout_viewer_column:
            st.markdown(
                (
                    '<div class="site-layout-viewer-title">'
                    f'{escape(selected_layout_path.name)}'
                    '</div>'
                ),
                unsafe_allow_html=True
            )

            try:
                if selected_suffix == ".pdf":
                    selected_layout_bytes = (
                        selected_layout_path.read_bytes()
                    )

                    if not selected_layout_bytes.startswith(
                        b"%PDF"
                    ):
                        st.error(
                            "The selected file is not "
                            "a valid PDF."
                        )

                    else:
                        site_layout_pdf_key = safe_component_key(
                            "site_layout_pdf_viewer",
                            project_key,
                            selected_layout_path.stem
                        )

                        st.pdf(
                            selected_layout_bytes,
                            height=650,
                            key=site_layout_pdf_key,
                            alt=(
                                "Site Layout PDF "
                                f"{selected_layout_path.name}"
                            )
                        )

                elif selected_suffix in {
                    ".png",
                    ".jpg",
                    ".jpeg",
                    ".webp"
                }:
                    with st.container(
                        height=650,
                        border=True,
                        key=(
                            "site_layout_image_viewer_"
                            f"{project_key}"
                        )
                    ):
                        st.image(
                            str(selected_layout_path),
                            width="stretch"
                        )

                elif selected_suffix in {
                    ".doc",
                    ".docx"
                }:
                    preview_path = (
                        get_site_layout_preview(
                            selected_layout_path
                        )
                    )

                    if (
                        preview_path is not None
                        and Path(preview_path).exists()
                    ):
                        with st.container(
                            height=650,
                            border=True,
                            key=(
                                "site_layout_document_viewer_"
                                f"{project_key}"
                            )
                        ):
                            st.image(
                                str(preview_path),
                                width="stretch"
                            )

                        st.caption(
                            (
                                "Document preview shown. "
                                "Use Download to open the "
                                "original document."
                            )
                        )

                    else:
                        st.info(
                            (
                                "A preview could not be "
                                "created for this document. "
                                "Use Download to open the "
                                "original file."
                            )
                        )

                else:
                    st.info(
                        (
                            "A preview is not available "
                            "for this file type. Use "
                            "Download to open the original."
                        )
                    )

            except OSError as error:
                st.error(
                    (
                        "The selected Site Layout file "
                        f"could not be opened: {error}"
                    )
                )

    else:
        st.info(
            (
                "No Site Layout file has been "
                "uploaded for this project."
            )
        )
        
    if allow_upload:
        st.divider()

        st.markdown(
            "#### Upload New Site Layout"
        )

        uploader_version_key = (
            "site_layout_uploader_version_"
            f"{project_key}"
        )

        if uploader_version_key not in (
            st.session_state
        ):
            st.session_state[
                uploader_version_key
            ] = 0

        uploader_version = (
            st.session_state[
                uploader_version_key
            ]
        )

        uploaded_files = st.file_uploader(
            "Upload Site Layout Files",
            type=[
                "png",
                "jpg",
                "jpeg",
                "webp",
                "pdf",
                "docx",
                "doc"
            ],
            accept_multiple_files=True,
            key=(
                "site_layout_uploader_"
                f"{project_key}_"
                f"{uploader_version}"
            ),
            help=(
                "Supported: PNG, JPG, JPEG, "
                "WEBP, PDF, DOCX, and DOC"
            )
        )

        if st.button(
            "Upload Site Layout Files",
            key=(
                "upload_site_layout_"
                f"{project_key}"
            ),
            type="primary",
            width="stretch",
            disabled=not uploaded_files
        ):
            uploaded_count = 0

            for uploaded_file in (
                uploaded_files
            ):
                try:
                    save_project_site_layout(
                        uploaded_file=(
                            uploaded_file
                        ),
                        division=division,
                        ulb=ulb,
                        capacity=capacity
                    )

                    uploaded_count += 1

                except (
                    OSError,
                    ValueError
                ) as error:
                    st.error(
                        (
                            f"{uploaded_file.name}: "
                            f"{error}"
                        )
                    )

            if uploaded_count > 0:
                st.session_state[
                    layout_index_key
                ] = 0

                st.session_state[
                    "site_layout_success_message"
                ] = (
                    f"{uploaded_count} Site Layout "
                    "file"
                    + (
                        ""
                        if uploaded_count == 1
                        else "s"
                    )
                    + " uploaded successfully."
                )

                st.session_state[
                    uploader_version_key
                ] += 1

                st.rerun()
                
def render_clickable_financial_card(
    column,
    project_row,
    transaction_type,
    label,
    total_amount,
    key
):
    amount_number = pd.to_numeric(
        pd.Series([total_amount]),
        errors="coerce"
    ).iloc[0]

    if pd.isna(amount_number):
        amount_number = 0.0

    amount_value = float(
        amount_number
    )

    if amount_value.is_integer():
        formatted_amount = (
            f"₹ {amount_value:,.0f}"
        )
    else:
        formatted_amount = (
            f"₹ {amount_value:,.2f}"
        )

    card_class_map = {
        "Sanctioned": "sanctioned",
        "Released": "released",
        "Expenditure": "expenditure"
    }

    card_class = card_class_map.get(
        transaction_type,
        "financial"
    )

    with column:
        with st.container(
            key=f"{key}_amount_card"
        ):
            if st.button(
                formatted_amount,
                key=key,
                width="stretch"
            ):
                show_financial_history(
                    project_row=project_row,
                    transaction_type=transaction_type
                )

            # Keep the label inside the same Streamlit
            # container, but outside the actual button
            st.markdown(
                (
                    '<div class="financial-label-outside '
                    f'{card_class}-outside-label">'
                    f'{escape(str(label))}'
                    '</div>'
                ),
                unsafe_allow_html=True
            )
def select_project_management_action(
    action
):
    st.session_state[
        "project_management_menu_open"
    ] = False

    st.session_state[
        "pending_management_action"
    ] = action

def close_project_management_menu():
    st.session_state[
        "project_management_menu_open"
    ] = False

    st.session_state.pop(
        "pending_management_action",
        None
    )
    
@st.dialog(
    "Edit / Delete Project",
    width="small",
    on_dismiss=close_project_management_menu
)
def show_project_management_menu(
    is_admin,
    can_edit=True,
):
    if not can_edit:
        st.info("This account has view-only access.")
        return

    st.caption(
        "Select the section that you want to manage."
    )

    if st.button(
        "Update Project Progress",
        key="management_menu_progress",
        width="stretch",
        on_click=select_project_management_action,
        args=("progress",)
    ):
        st.rerun(
            scope="app"
        )

    if st.button(
        "Upload Work Plan",
        key="management_menu_work_plan",
        width="stretch",
        on_click=select_project_management_action,
        args=("work_plan",)
    ):
        st.rerun(
            scope="app"
        )

    if st.button(
        "Upload Site Layout",
        key="management_menu_site_layout",
        width="stretch",
        on_click=select_project_management_action,
        args=("site_layout",)
    ):
        st.rerun(
            scope="app"
        )

    if st.button(
        "Upload Project Photos",
        key="management_menu_photo_upload",
        width="stretch",
        on_click=select_project_management_action,
        args=("photo_upload",)
    ):
        st.rerun(
            scope="app"
        )
    
    if can_edit:
        if st.button(
            "Project Information",
            key="management_menu_information",
            width="stretch",
            on_click=select_project_management_action,
            args=("information",)
        ):
            st.rerun(
                scope="app"
            )

        if st.button(
            "Financial Amounts",
            key="management_menu_financial",
            width="stretch",
            on_click=select_project_management_action,
            args=("financial",)
        ):
            st.rerun(
                scope="app"
            )

        if is_admin:
            photo_management_label = "Replace / Delete Photograph"
        else:
            photo_management_label = "Replace Photograph"

        if st.button(
            photo_management_label,
            key="management_menu_photos",
            width="stretch",
            on_click=select_project_management_action,
            args=("photos",)
        ):
            st.rerun(
                scope="app"
            )

    st.divider()

    st.caption(
        "Use Upload New Project Photo in the Photos "
        "section to add a photograph."
    )

def calculate_project_time_spent(
    work_order_date_value,
    project_timeline_value
):
    work_order_date = pd.to_datetime(
        work_order_date_value,
        errors="coerce",
        dayfirst=True
    )

    if pd.isna(work_order_date):
        return {
            "elapsed_months": 0.0,
            "display_months": 0,
            "timeline_months": 0.0,
            "percentage": 0.0,
            "is_available": False
        }

    timeline_match = re.search(
        r"-?\d+(?:\.\d+)?",
        str(project_timeline_value)
        .replace(",", "")
        .strip()
    )

    if timeline_match is None:
        return {
            "elapsed_months": 0.0,
            "display_months": 0,
            "timeline_months": 0.0,
            "percentage": 0.0,
            "is_available": False
        }

    timeline_months = float(
        timeline_match.group()
    )

    if timeline_months <= 0:
        return {
            "elapsed_months": 0.0,
            "display_months": 0,
            "timeline_months": 0.0,
            "percentage": 0.0,
            "is_available": False
        }

    present_date = (
        pd.Timestamp.today()
        .normalize()
    )

    work_order_date = (
        pd.Timestamp(work_order_date)
        .normalize()
    )

    if present_date < work_order_date:
        return {
            "elapsed_months": 0.0,
            "display_months": 0,
            "timeline_months": timeline_months,
            "percentage": 0.0,
            "is_available": True
        }

    # Complete calendar months between the
    # Work Order Date and the present date.
    completed_months = (
        (
            present_date.year
            - work_order_date.year
        )
        * 12
        +
        (
            present_date.month
            - work_order_date.month
        )
    )

    if (
        present_date.day
        < work_order_date.day
    ):
        completed_months -= 1

    completed_months = max(
        completed_months,
        0
    )

    # Include the current partial month for a
    # more accurate percentage calculation.
    month_start = (
        work_order_date
        + pd.DateOffset(
            months=completed_months
        )
    )

    next_month_date = (
        month_start
        + pd.DateOffset(months=1)
    )

    current_month_days = max(
        (
            next_month_date
            - month_start
        ).days,
        1
    )

    partial_month = min(
        max(
            (
                present_date
                - month_start
            ).days
            / current_month_days,
            0.0
        ),
        1.0
    )

    elapsed_months = (
        completed_months
        + partial_month
    )

    time_spent_percentage = (
        elapsed_months
        / timeline_months
        * 100
    )

    return {
        "elapsed_months": elapsed_months,
        "display_months": completed_months,
        "timeline_months": timeline_months,
        "percentage": time_spent_percentage,
        "is_available": True
    }

@st.dialog(
    "Upload Project Photos",
    width="large",
    on_dismiss="rerun"
)
def show_project_photo_upload_dialog(
    project_row
):
    if not require_project_edit_access():
        return

    division = display_value(
        project_row.get("division")
    )

    ulb = display_value(
        project_row.get("ulb")
    )

    capacity = project_row.get(
        "seating_capacity_clean"
    )

    project_upload_id = (
        safe_folder_name(division)
        + "_"
        + safe_folder_name(ulb)
        + "_"
        + safe_folder_name(capacity)
    )

    st.caption(
        (
            f"{division} | {ulb} | "
            f"Capacity: {display_value(capacity)}"
        )
    )

    success_message = st.session_state.pop(
        "project_photo_upload_success",
        None
    )

    if success_message:
        st.success(success_message)

    uploader_version_key = (
        "photo_uploader_version_"
        f"{project_upload_id}"
    )

    if uploader_version_key not in st.session_state:
        st.session_state[
            uploader_version_key
        ] = 0

    uploader_version = st.session_state[
        uploader_version_key
    ]

    uploaded_images = st.file_uploader(
        "Select Project Photos",
        type=[
            "png",
            "jpg",
            "jpeg",
            "webp"
        ],
        accept_multiple_files=True,
        key=(
            "project_photo_upload_"
            f"{project_upload_id}_"
            f"{uploader_version}"
        )
    )

    upload_clicked = st.button(
        "Upload Project Photos",
        key=(
            "confirm_project_photo_upload_"
            f"{project_upload_id}"
        ),
        type="primary",
        width="stretch",
        disabled=not uploaded_images
    )

    if not upload_clicked:
        return

    image_directory = (
        get_project_image_directory(
            ulb,
            capacity
        )
    )

    image_directory.mkdir(
        parents=True,
        exist_ok=True
    )

    existing_hashes = set()

    for existing_image in image_directory.iterdir():
        if (
            existing_image.is_file()
            and existing_image.suffix.lower()
            in {
                ".png",
                ".jpg",
                ".jpeg",
                ".webp"
            }
        ):
            try:
                existing_hash = hashlib.sha256(
                    existing_image.read_bytes()
                ).hexdigest()

                existing_hashes.add(
                    existing_hash
                )

            except OSError:
                continue

    uploaded_count = 0
    duplicate_count = 0
    upload_errors = []

    for uploaded_image in uploaded_images:
        try:
            uploaded_bytes = (
                uploaded_image.getvalue()
            )

            if not uploaded_bytes:
                upload_errors.append(
                    (
                        f"{uploaded_image.name}: "
                        "the selected file is empty."
                    )
                )
                continue

            uploaded_hash = hashlib.sha256(
                uploaded_bytes
            ).hexdigest()

            if uploaded_hash in existing_hashes:
                duplicate_count += 1
                continue

            extension = (
                Path(uploaded_image.name)
                .suffix
                .lower()
            )

            if extension not in {
                ".png",
                ".jpg",
                ".jpeg",
                ".webp"
            }:
                extension = ".jpg"

            safe_image_name = safe_folder_name(
                Path(uploaded_image.name).stem
            )

            if not safe_image_name:
                safe_image_name = "project_photo"

            timestamp_text = (
                pd.Timestamp.now().strftime(
                    "%Y%m%d_%H%M%S_%f"
                )
            )

            image_path = (
                image_directory
                / (
                    f"user_{timestamp_text}_"
                    f"{safe_image_name}"
                    f"{extension}"
                )
            )

            image_path.write_bytes(
                uploaded_bytes
            )

            existing_hashes.add(
                uploaded_hash
            )

            uploaded_count += 1

        except OSError as error:
            upload_errors.append(
                (
                    f"{uploaded_image.name}: "
                    f"{error}"
                )
            )

    get_project_images.clear()

    if uploaded_count > 0:
        message_parts = [
            (
                f"{uploaded_count} project photo"
                + (
                    ""
                    if uploaded_count == 1
                    else "s"
                )
                + " uploaded successfully."
            )
        ]

        if duplicate_count > 0:
            message_parts.append(
                (
                    f"{duplicate_count} duplicate "
                    "photo"
                    + (
                        ""
                        if duplicate_count == 1
                        else "s"
                    )
                    + " skipped."
                )
            )

        st.session_state[
            "project_photo_upload_success"
        ] = " ".join(message_parts)

    elif duplicate_count > 0:
        st.session_state[
            "project_photo_upload_success"
        ] = (
            "The selected photos are already "
            "stored for this project."
        )

    if upload_errors:
        st.session_state[
            "project_photo_upload_errors"
        ] = upload_errors

    st.session_state[
        uploader_version_key
    ] += 1

    st.rerun()

def show_project_detail(
    project_df,
    pdf_df
):
    project_row = project_df.iloc[0]

    project_admin_message = (
        st.session_state.pop(
            "project_admin_message",
            None
        )
    )

    if project_admin_message:
        st.success(
            project_admin_message
        )

    financial_transaction_success = (
        st.session_state.pop(
            "financial_transaction_success",
            None
        )
    )

    if financial_transaction_success:
        st.success(
            financial_transaction_success
        )

    division = display_value(
        project_row.get(
            "division"
        )
    )

    ulb = display_value(
        project_row.get(
            "ulb"
        )
    )

    capacity = display_value(
        project_row.get(
            "seating_capacity_clean"
        )
    )

    # Project header generated from ULB and seating capacity
    if capacity != "Not Available":
        try:
            capacity_display = str(int(float(capacity)))
        except (ValueError, TypeError):
            capacity_display = str(capacity)

        project_name = f"{ulb} - {capacity_display} Seating Capacity"
    else:
        project_name = ulb
        
    # Clear the previously generated PDF when
    # the user opens a different project
    PDF_TEMPLATE_VERSION = 2

    current_pdf_project_key = (
        f"{division}|{ulb}|{capacity}|"
        f"{PDF_TEMPLATE_VERSION}"
    )

    if (
        st.session_state.get("pdf_project_key")
        != current_pdf_project_key
    ):
        st.session_state.pop(
            "project_pdf_data",
            None
        )

        st.session_state.pop(
            "project_pdf_filename",
            None
        )

        st.session_state[
            "pdf_project_key"
        ] = current_pdf_project_key

    capacity_numeric = pd.to_numeric(
        pd.Series(
            [
                capacity
            ]
        ),
        errors="coerce"
    ).iloc[0]

    # Generate the A4 project PDF only after
    # ulb, capacity and project_name are defined.

    # project_pdf_images = []

    # if not pd.isna(
    #     capacity_numeric
    # ):
    #     project_pdf_images = get_project_images(
    #         ulb,
    #         capacity_numeric
    #     )

    # project_pdf_data = (
    #     create_project_details_pdf(
    #         project_row=project_row,
    #         project_images=project_pdf_images
    #     )
    # )

    # project_pdf_filename = (
    #     get_project_pdf_filename(
    #         project_name
    #     )
    # )

    capacity_numeric = pd.to_numeric(
        pd.Series([capacity]),
        errors="coerce"
    ).iloc[0]
    
    pdf_row = get_pdf_project_row(
        pdf_df=pdf_df,
        division=division,
        ulb=ulb,
        capacity=capacity
    )
    
    pdf_financial_year = (
        get_first_existing_value(
            pdf_row,
            [
                "financial_year_pdf",
                "financial_year"
            ]
        )
    )

    pdf_work_order_date = (
        get_first_existing_value(
            pdf_row,
            [
                "work_order_date_pdf",
                "work_order_date"
            ]
        )
    )

    pdf_work_duration = (
        get_first_existing_value(
            pdf_row,
            [
                "work_duration_months_pdf",
                "work_duration_months",
                "work_timeline_months"
            ]
        )
    )

    pdf_time_spent_percent = (
        get_first_existing_value(
            pdf_row,
            [
                "time_spent_percent_pdf",
                "time_spent_percent"
            ]
        )
    )

    pdf_time_spent_months = (
        get_first_existing_value(
            pdf_row,
            [
                "time_spent_months_pdf",
                "time_spent_months"
            ]
        )
    )

    pdf_progress = (
        get_first_existing_value(
            pdf_row,
            [
                "progress_percent_pdf",
                "progress_percent_clean",
                "progress_percent"
            ]
        )
    )

    pdf_sanctioned_amount = (
        get_first_existing_value(
            pdf_row,
            [
                "sanctioned_amount_lakhs_pdf",
                "sanctioned_amount_lakhs"
            ]
        )
    )

    pdf_released_lakhs = (
        get_first_existing_value(
            pdf_row,
            [
                "amount_issued_lakhs_pdf",
                "amount_issued_lakhs",
                "released_amount_lakhs"
            ]
        )
    )
    
    merged_financial_year = (
        first_available_value(
            project_row.get(
                "financial_year"
            ),
            pdf_financial_year
        )
    )

    merged_work_order_date = (
        first_available_value(
            project_row.get(
                "work_order_date"
            ),
            pdf_work_order_date
        )
    )

    merged_work_duration = (
        first_available_value(
            project_row.get(
                "work_duration_months"
            ),
            pdf_work_duration
        )
    )

    merged_time_spent_percent = (
        first_available_value(
            project_row.get(
                "time_spent_percent"
            ),
            pdf_time_spent_percent
        )
    )

    merged_time_spent_months = (
        first_available_value(
            project_row.get(
                "time_spent_months"
            ),
            pdf_time_spent_months
        )
    )

    merged_progress = (
        project_row.get(
            "progress_percent_clean"
        )
    )

    merged_sanctioned_amount = (
        first_available_value(
            project_row.get(
                "sanctioned_amount_lakhs"
            ),
            pdf_sanctioned_amount,
            zero_is_missing=True
        )
    )

    merged_released_lakhs = (
        first_available_value(
            project_row.get(
                "amount_issued_lakhs"
            ),
            pdf_released_lakhs,
            zero_is_missing=True
        )
    )
    
    is_admin = current_user_is_admin()
    can_edit_project_data = current_user_can_edit_project_data()

    management_button_label = (
        "✎ Manage Project"
        if can_edit_project_data
        else ""
    )
    
    progress_text = (
        str(merged_progress)
        .replace("%", "")
        .replace(",", "")
        .strip()
    )

    progress = pd.to_numeric(
        pd.Series(
            [
                merged_progress
            ]
        ),
        errors="coerce"
    ).iloc[0]

    progress = (
        0.0
        if pd.isna(progress)
        else float(progress)
    )

    progress = min(
        max(
            progress,
            0.0
        ),
        100.0
    )


    sanctioned_amount = pd.to_numeric(
        pd.Series(
            [
                merged_sanctioned_amount
            ]
        ),
        errors="coerce"
    ).iloc[0]

    released_amount = pd.to_numeric(
        pd.Series(
            [
                merged_released_lakhs
            ]
        ),
        errors="coerce"
    ).iloc[0]

    sanctioned_amount = (
        0.0
        if pd.isna(sanctioned_amount)
        else float(sanctioned_amount)
    )

    released_amount = (
        0.0
        if pd.isna(released_amount)
        else float(released_amount)
    )
    
    spent_amount = pd.to_numeric(
        pd.Series(
            [
                project_row.get(
                    "spent_amount_lakhs"
                )
            ]
        ),
        errors="coerce"
    ).iloc[0]

    spent_amount = (
        0.0
        if pd.isna(spent_amount)
        else float(spent_amount)
    )
    
    time_spent_result = (
        calculate_project_time_spent(
            work_order_date_value=(
                merged_work_order_date
            ),
            project_timeline_value=(
                merged_work_duration
            )
        )
    )

    time_spent_percent_value = (
        time_spent_result[
            "percentage"
        ]
    )

    elapsed_months_display = (
        time_spent_result[
            "display_months"
        ]
    )

    if time_spent_result[
        "is_available"
    ]:
        time_spent = (
            f"{time_spent_percent_value:.2f}% "
            f"({elapsed_months_display:02d} Months)"
        )

    else:
        time_spent = "Not Available"

    # Time Spent progress-bar width is capped at 100%,
    # while the displayed value can exceed 100%.
    time_spent_bar_width = min(
        max(
            float(time_spent_percent_value),
            0.0
        ),
        100.0
    )

    if time_spent_percent_value > 100:
        time_spent_bar_class = (
            "time-spent-bar-overdue"
        )

    elif time_spent_percent_value == 100:
        time_spent_bar_class = (
            "time-spent-bar-complete"
        )

    else:
        time_spent_bar_class = (
            "time-spent-bar-normal"
        )
            
    time_spent_is_overdue = (
        time_spent_percent_value > 100
    )

    time_spent_value_class = (
        "time-spent-overdue"
        if time_spent_is_overdue
        else "time-spent-normal"
    )

    time_spent_alert_icon = (
        "⚠ "
        if time_spent_is_overdue
        else ""
    )

    time_spent_helper_text = (
        "Project timeline exceeded"
        if time_spent_is_overdue
        else "\u00A0"
    )
        # else "Click Time Spent to view delay reasons"

    work_order_date = format_project_date(
        merged_work_order_date
    )
    
    date_updated_value = get_first_existing_value(
        project_row,
        [
            "date_updated",
            "updated_date",
            "last_updated",
            "as_on_date"
        ]
    )

    date_updated = format_project_date(
        date_updated_value
    )

    if date_updated == "Not Available":
        progress_update_text = "Update date not available"
    else:
        progress_update_text = (
            f"as on {date_updated}"
        )


    work_timeline = format_project_text(
        merged_work_duration
    )

    if (
        work_timeline != "Not Available"
        and "month" not in work_timeline.casefold()
    ):
        work_timeline = (
            f"{work_timeline} Months"
        )
    
    
    with st.container(
        key="project_detail_top_section"
    ):

        with st.container(
            key="project_detail_header_row"
        ):
            if can_edit_project_data:
                (
                    header_back,
                    header_title,
                    header_manage,
                    header_download,
                    header_home
                ) = st.columns(
                    [
                        1,
                        5.8,
                        1.25,
                        1.15,
                        1
                    ],
                    gap="small",
                    vertical_alignment="center"
                )
            else:
                (
                    header_back,
                    header_title,
                    header_download,
                    header_home
                ) = st.columns(
                    [
                        1,
                        7.05,
                        1.15,
                        1
                    ],
                    gap="small",
                    vertical_alignment="center"
                )

            with header_back:
                if st.button(
                    "← Back",
                    key="back_to_previous_view",
                    width="stretch"
                ):
                    return_state = (
                        st.session_state.get(
                            "project_return_state",
                            {}
                        )
                        or {}
                    )

                    return_source = str(
                        return_state.get(
                            "source",
                            "dashboard"
                        )
                    ).strip().casefold()

                    table_context = (
                        return_state.get(
                            "active_project_table_context"
                        )
                    )

                    clear_selected_project()

                    restore_dashboard_return_state()

                    st.session_state[
                        "project_table_dialog_open"
                    ] = False

                    if (
                        return_source == "table"
                        and table_context is not None
                    ):
                        st.session_state[
                            "reopen_previous_table"
                        ] = True
                    else:
                        st.session_state.pop(
                            "reopen_previous_table",
                            None
                        )

                    st.session_state[
                        "project_management_menu_open"
                    ] = False

                    st.session_state.pop(
                        "pending_management_action",
                        None
                    )

                    st.rerun()

            with header_title:
                st.markdown(
                    (
                        '<div class="project-detail-title">'
                        '<div class="project-detail-name">'
                        f'{escape(project_name)}'
                        '</div>'
                        '</div>'
                    ),
                    unsafe_allow_html=True
                )
                
            if can_edit_project_data:
                with header_manage:
                    if st.button(
                        management_button_label,
                        key="open_project_management_menu",
                        width="stretch"
                    ):
                        st.session_state.pop(
                            "pending_management_action",
                            None
                        )

                        st.session_state[
                            "project_management_menu_open"
                        ] = True

                    # st.rerun()
                    
            with header_download:
                pdf_is_ready = (
                    st.session_state.get(
                        "project_pdf_data"
                    )
                    is not None
                )

                if not pdf_is_ready:
                    if st.button(
                        "↓ PDF",
                        key="prepare_project_pdf",
                        width="stretch"
                    ):
                        with st.spinner(
                            "Preparing PDF..."
                        ):
                            project_pdf_images = []

                            if not pd.isna(
                                capacity_numeric
                            ):
                                project_pdf_images = (
                                    get_project_images(
                                        ulb,
                                        capacity_numeric
                                    )
                                )

                            project_pdf_data = (
                                create_project_details_pdf(
                                    project_row=project_row,
                                    project_name=project_name,
                                    project_images=(
                                        project_pdf_images
                                    )
                                )
                            )

                            st.session_state[
                                "project_pdf_data"
                            ] = project_pdf_data

                            st.session_state[
                                "project_pdf_filename"
                            ] = (
                                get_project_pdf_filename(
                                    project_name
                                )
                            )

                        st.rerun()

                else:
                    st.download_button(
                        label="↓ Download PDF",
                        data=st.session_state[
                            "project_pdf_data"
                        ],
                        file_name=st.session_state[
                            "project_pdf_filename"
                        ],
                        mime="application/pdf",
                        key="download_generated_project_pdf",
                        width="stretch"
                    )

            with header_home:
                if st.button(
                    "⌂ Home",
                    key="home_to_dashboard",
                    width="stretch"
                ):
                    st.session_state[
                        "project_management_menu_open"
                    ] = False

                    st.session_state.pop(
                        "pending_management_action",
                        None
                    )

                    return_to_dashboard_home()
                    st.rerun()

        # ==========================================
        # PROJECT MANAGEMENT DIALOG CONTROLLER
        # Only one dialog is called in each app run.
        # ==========================================
        pending_work_plan_pdf_viewer = (
            st.session_state.get(
                "pending_work_plan_pdf_viewer"
            )
        )

        if pending_work_plan_pdf_viewer:
            show_work_plan_pdf_viewer(
                pending_work_plan_pdf_viewer
            )
    
        pending_work_plan_pdf = (
            st.session_state.get(
                "pending_work_plan_pdf_viewer"
            )
        )

        if pending_work_plan_pdf:
            show_work_plan_pdf_viewer(
                pending_work_plan_pdf
            )
            
        pending_management_action = (
            st.session_state.pop(
                "pending_management_action",
                None
            )
        )

        management_menu_open = bool(
            st.session_state.get(
                "project_management_menu_open",
                False
            )
        )
        if pending_work_plan_pdf:
            pass

        elif pending_management_action == "progress":
            st.session_state[
                "project_management_menu_open"
            ] = False

            show_project_update_form(
                project_row
            )

        elif pending_management_action == "work_plan":
            st.session_state[
                "project_management_menu_open"
            ] = False

            show_work_plan_dialog(
                project_row,
                allow_upload=True
            )

        elif pending_management_action == "site_layout":
            st.session_state[
                "project_management_menu_open"
            ] = False

            show_site_layout_dialog(
                project_row,
                allow_upload=True
            )

        elif pending_management_action == "photo_upload":
            st.session_state[
                "project_management_menu_open"
            ] = False

            show_project_photo_upload_dialog(
                project_row
            )

        elif pending_management_action == "information":
            st.session_state[
                "project_management_menu_open"
            ] = False

            show_project_information_admin_dialog(
                project_row
            )

        elif pending_management_action == "financial":
            st.session_state[
                "project_management_menu_open"
            ] = False

            show_financial_amount_admin_dialog(
                project_row
            )

        elif pending_management_action == "photos":
            st.session_state[
                "project_management_menu_open"
            ] = False

            st.session_state[
                "photo_management_enabled"
            ] = True

            st.session_state[
                "project_admin_message"
            ] = (
                "Photo management opened in the "
                "Project Photos section."
            )

            # st.rerun(
            #     scope="app"
            # )

        elif management_menu_open:
            show_project_management_menu(
                is_admin=is_admin,
                can_edit=can_edit_project_data,
            )

        financial_summary = (
            get_project_financial_summary(
                project_row
            )
        )

        sanctioned_amount = financial_summary[
            "total_sanctioned"
        ]

        released_amount = financial_summary[
            "total_released"
        ]

        spent_amount = financial_summary[
            "total_expenditure"
        ]

        project_summary_height = 285
    

        with st.container(
            key="project_detail_summary_row"
        ):
            summary_left, summary_right = st.columns(
                [1.45, 1.55],
                gap="small",
                vertical_alignment="top"
            )

            with summary_left:
                with st.container(
                    border=True,
                    height=project_summary_height,
                    key="financial_snapshot_panel"
                ):
                    st.markdown(
                        (
                            '<div class="panel-title">'
                            'FINANCIAL SNAPSHOT (LAKHS)'
                            '</div>'
                        ),
                        unsafe_allow_html=True
                    )
                    (
                        sanctioned_column,
                        released_column,
                        spent_column
                    ) = st.columns(
                        3,
                        gap="small"
                    )

                    render_clickable_financial_card(
                        column=sanctioned_column,
                        project_row=project_row,
                        transaction_type="Sanctioned",
                        label="Sanctioned Amount",
                        total_amount=sanctioned_amount,
                        key="sanctioned_financial_card"
                    )

                    render_clickable_financial_card(
                        column=released_column,
                        project_row=project_row,
                        transaction_type="Released",
                        label="Released Amount",
                        total_amount=released_amount,
                        key="released_financial_card"
                    )

                    render_clickable_financial_card(
                        column=spent_column,
                        project_row=project_row,
                        transaction_type="Expenditure",
                        label="Expenditure Amount",
                        total_amount=spent_amount,
                        key="expenditure_financial_card"
                    )

            with summary_right:
                with st.container(
                    border=True,
                    height=project_summary_height,
                    key="project_progress_panel"
                ):
                    st.markdown(
                        (
                            '<div class="panel-title">'
                            'PROJECT PROGRESS'
                            '</div>'
                        ),
                        unsafe_allow_html=True
                    )

                    delay_reason = format_project_text(
                        project_row.get(
                            "delay_reasons"
                        )
                    )

                    backup_plan = format_project_text(
                        project_row.get(
                            "backup_plan"
                        )
                    )

                    safe_delay_reason = escape(
                        str(delay_reason)
                    ).replace(
                        "\n",
                        "<br>"
                    )

                    safe_backup_plan = escape(
                        str(backup_plan)
                    ).replace(
                        "\n",
                        "<br>"
                    )

                    work_fields = [
                        (
                            "Library Building",
                            [
                                "library_building",
                                "library_building_status"
                            ]
                        ),
                        (
                            "Boundary Wall",
                            [
                                "boundary_wall",
                                "boundary_wall_status"
                            ]
                        ),
                        (
                            "Shop Cafeteria",
                            [
                                "shop_cafeteria",
                                (
                                    "shop_cafeteria_"
                                    "kids_library_status"
                                )
                            ]
                        ),
                        (
                            "Other Works",
                            [
                                "other_works",
                                "other_works_status"
                            ]
                        )
                    ]

                    work_progress_html = []

                    for work_label, possible_columns in work_fields:
                        work_value = get_first_existing_value(
                            project_row,
                            possible_columns
                        )

                        work_value = format_project_text(
                            work_value
                        )

                        safe_work_value = escape(
                            str(work_value)
                        ).replace(
                            "\n",
                            "<br>"
                        )

                        work_progress_html.append(
                            (
                                '<div class="progress-popup-item">'
                                f'<strong>{escape(work_label)}</strong>'
                                f'<p>{safe_work_value}</p>'
                                '</div>'
                            )
                        )

                    progress_left, time_right = st.columns(
                        2,
                        gap="medium"
                    )

                    with progress_left:
                        with st.popover(
                            "Physical Progress",
                            help=(
                                "Click to view complete "
                                "work progress details"
                            ),
                            key="physical_progress_popover",
                            width="stretch"
                        ):
                            st.markdown(
                                (
                                    '<div class="progress-popup-title">'
                                    'WORK PROGRESS DETAILS'
                                    '</div>'

                                    '<div class="progress-popup-scroll">'
                                    + "".join(
                                        work_progress_html
                                    )
                                    + '</div>'
                                ),
                                unsafe_allow_html=True
                            )

                        st.markdown(
                            (
                                '<div class="clickable-progress-value '
                                'progress-value-container">'

                                '<div class="progress-main-value">'
                                f'{progress:g}%'
                                '</div>'

                                '<span class="progress-helper-text">'
                                f'{escape(progress_update_text)}'
                                '</span>'

                                '</div>'
                            ),
                            unsafe_allow_html=True
                        )

                        physical_progress_width = min(
                            max(
                                float(progress),
                                0.0
                            ),
                            100.0
                        )

                        st.markdown(
                            (
                                '<div class="project-progress-track">'

                                '<div class="project-progress-fill '
                                'physical-progress-fill" '

                                f'style="width: '
                                f'{physical_progress_width:.2f}%;">'

                                '</div>'
                                '</div>'
                            ),
                            unsafe_allow_html=True
                        )

                    with time_right:
                        with st.popover(
                            "Time Spent",
                            # help=(
                            #     "Click to view complete "
                            #     "delay reasons"
                            # ),
                            key="time_spent_popover",
                            width="stretch"
                        ):
                            st.markdown(
                                (
                                    '<div class="progress-popup-scroll">'

                                    '<div class="progress-popup-title '
                                    'delay-popup-title">'
                                    'DELAY REASONS'
                                    '</div>'

                                    '<div class="delay-popup-content">'
                                    f'{safe_delay_reason}'
                                    '</div>'

                                    '<div class="progress-popup-title '
                                    'backup-popup-title">'
                                    'BACKUP PLAN'
                                    '</div>'

                                    '<div class="backup-popup-content">'
                                    f'{safe_backup_plan}'
                                    '</div>'

                                    '</div>'
                                ),
                                unsafe_allow_html=True
                            )

                        st.markdown(
                            (
                                '<div class="clickable-progress-value '
                                'progress-value-container '
                                f'{time_spent_value_class}">'

                                '<div class="time-spent-value-row">'

                                f'<span class="time-spent-alert-icon">'
                                f'{time_spent_alert_icon}'
                                '</span>'

                                '<strong class="progress-main-value">'
                                f'{escape(time_spent)}'
                                '</strong>'

                                '</div>'

                                '<span class="progress-helper-text">'
                                f'{escape(time_spent_helper_text)}'
                                '</span>'

                                '</div>'
                            ),
                            unsafe_allow_html=True
                        )

                        st.markdown(
                            (
                                '<div class="project-progress-track">'
                                '<div class="project-progress-fill '
                                f'{time_spent_bar_class}" '
                                f'style="width: '
                                f'{time_spent_bar_width:.2f}%;">'
                                '</div>'
                                '</div>'
                            ),
                            unsafe_allow_html=True
                        )

                    # ==========================================
                    # SCHEDULE ROW AT BOTTOM OF PROGRESS PANEL
                    # ==========================================
                    with st.container(
                        key="project_schedule_bottom"
                    ):
                        schedule_left, schedule_right = (
                            st.columns(
                                2,
                                gap="medium"
                            )
                        )

                        with schedule_left:
                            st.markdown(
                                (
                                    '<div class="schedule-item">'
                                    '<span>Work Order Date</span>'
                                    f'<strong>'
                                    f'{escape(work_order_date)}'
                                    '</strong>'
                                    '</div>'
                                ),
                                unsafe_allow_html=True
                            )

                        with schedule_right:
                            st.markdown(
                                (
                                    '<div class="schedule-item">'
                                    '<span>Project Timeline</span>'
                                    f'<strong>'
                                    f'{escape(work_timeline)}'
                                    '</strong>'
                                    '</div>'
                                ),
                                unsafe_allow_html=True
                            )
    
    information_column, image_column = st.columns(
        [1.45, 1],
        gap="small",
        vertical_alignment="top"
    )

    with information_column:
        with st.container(
            border=True,
            key="project_information_panel"
        ):
            st.markdown(
                '<div class="panel-title">'
                'PROJECT INFORMATION'
                '</div>',
                unsafe_allow_html=True
            )
            information_fields = [
                (
                    "Division",
                    format_project_text(
                        project_row.get(
                            "division"
                        )
                    )
                ),
                (
                    "ULB",
                    format_project_text(
                        project_row.get(
                            "ulb"
                        )
                    )
                ),
                (
                    "ULB Type",
                    format_project_text(
                        project_row.get(
                            "ulb_type"
                        )
                    )
                ),
                (
                    "Seating Capacity",
                    format_project_capacity(
                        project_row.get(
                            "seating_capacity"
                        )
                    )
                ),
                (
                    "Current Status",
                    format_project_text(
                        project_row.get(
                            "dashboard_status"
                        )
                    )
                ),
                (
                    "Project Status",
                    format_project_text(
                        project_row.get(
                            "project_completion_status"
                        )
                    )
                ),
                (
                    "Sanction Date",
                    format_project_date(
                        project_row.get(
                            "admin_sanction_date"
                        )
                    )
                ),
                (
                    "Tender Date",
                    format_project_date(
                        project_row.get(
                            "tender_date"
                        )
                    )
                ),
                (
                    "Contractor Name",
                    format_project_text(
                        project_row.get(
                            "contractor_name"
                        )
                    )
                ),
                (
                    (
                        "Completion Date"
                    ),
                    format_project_date(
                        project_row.get(
                            "current_completion_date"
                        )
                    )
                ),
                (
                    "Physical Progress",
                    format_project_number(
                        project_row.get(
                            "progress_percent_clean"
                        ),
                        decimals=2,
                        suffix="%"
                    )
                ),
                (
                    "Time Spent",
                    format_project_text(
                        project_row.get(
                            "time_spent"
                        )
                    )
                ),
                # (
                #     "Ontime / Delayed",
                #     format_project_text(
                #         project_row.get(
                #             "ontime_delayed"
                #         )
                #     )
                # ),
                (
                    "ULB Engineer Name",
                    format_project_text(
                        project_row.get(
                            "ulb_engineer_name"
                        )
                    )
                ),
                (
                    "PMC Team Member",
                    format_project_text(
                        project_row.get(
                            "pmc_team"
                        )
                    )
                )
            ]

            for label, value in information_fields:
                safe_label = escape(
                    str(label)
                )

                safe_value = escape(
                    str(value)
                ).replace(
                    "\n",
                    "<br>"
                )

                st.markdown(
                    (
                        '<div class="project-detail-row">'
                        f'<span>{safe_label}</span>'
                        f'<strong>{safe_value}</strong>'
                        '</div>'
                    ),
                    unsafe_allow_html=True
                )

    with image_column:
        # ==========================================
        # WORK PLAN AND SITE LAYOUT BUTTONS
        # ==========================================
        work_plan_column, site_layout_column = (
            st.columns(
                2,
                gap="small"
            )
        )

        with work_plan_column:
            if st.button(
                "Work Plan",
                key=(
                    "open_work_plan_"
                    f"{safe_folder_name(ulb)}_"
                    f"{safe_folder_name(capacity)}"
                ),
                width="stretch"
            ):
                show_work_plan_dialog(
                    project_row,
                    allow_upload=False
                )

        with site_layout_column:
            if st.button(
                "Site Layout",
                key=(
                    "open_site_layout_"
                    f"{safe_folder_name(ulb)}_"
                    f"{safe_folder_name(capacity)}"
                ),
                width="stretch"
            ):
                show_site_layout_dialog(
                    project_row,
                    allow_upload=False
                )

        # ==========================================
        # PROJECT PHOTOS
        # ==========================================
        with st.container(
            border=True
        ):
            st.markdown(
                (
                    '<div class="panel-title">'
                    'PROJECT PHOTOS'
                    '</div>'
                ),
                unsafe_allow_html=True
            )

            project_images = get_project_images(
                ulb,
                capacity
            )

            if not project_images:
                extraction_status = pdf_image_extraction_status()
                if extraction_status.get("state") == "running":
                    st.caption(
                        "Project photos are being prepared in the background. "
                        "They will appear after you refresh this project."
                    )
                elif extraction_status.get("state") == "failed":
                    st.caption(
                        "Project photos could not be prepared. "
                        "Please contact an administrator."
                    )

            photo_project_key = (
                safe_folder_name(ulb)
                + "_"
                + safe_folder_name(capacity)
            )

            photo_index_key = (
                f"project_photo_index_"
                f"{photo_project_key}"
            )

            if photo_index_key not in st.session_state:
                st.session_state[
                    photo_index_key
                ] = 0

            if project_images:
                total_photos = len(
                    project_images
                )

                current_photo_index = int(
                    st.session_state[
                        photo_index_key
                    ]
                )

                current_photo_index = min(
                    max(
                        current_photo_index,
                        0
                    ),
                    total_photos - 1
                )

                st.session_state[
                    photo_index_key
                ] = current_photo_index

                current_image_path = (
                    project_images[
                        current_photo_index
                    ]
                )
                
                photo_caption = get_photo_caption(
                    image_path=current_image_path,
                    current_index=current_photo_index,
                    total_photos=total_photos
                )

                try:
                    with Image.open(
                        current_image_path
                    ) as project_image:
                        display_image = (
                            project_image.copy()
                        )

                        original_width = (
                            display_image.width
                        )

                        original_height = (
                            display_image.height
                        )

                    st.image(
                        display_image,
                        width="stretch",
                        caption=photo_caption
                    )

                except (
                    OSError,
                    ValueError
                ):
                    st.error(
                        "The selected project photograph "
                        "could not be displayed."
                    )
                if (
                    current_user_can_edit_project_data()
                    and st.session_state.get(
                        "photo_management_enabled",
                        False
                    )    
                ):
                    photo_management_action = st.radio(
                        "Photo management action",
                        options=(
                            ["Replace Photo", "Delete Photo"]
                            if current_user_is_admin()
                            else ["Replace Photo"]
                        ),
                        horizontal=True,
                        label_visibility="collapsed",
                        key=(
                            "photo_management_action_"
                            f"{photo_project_key}_"
                            f"{current_photo_index}"
                        )
                    )

                    if photo_management_action == "Replace Photo":
                        replacement_image = (
                            st.file_uploader(
                                "Select Replacement Photo",
                                type=[
                                    "png",
                                    "jpg",
                                    "jpeg",
                                    "webp"
                                ],
                                key=(
                                    "replace_project_photo_"
                                    f"{photo_project_key}_"
                                    f"{current_photo_index}"
                                )
                            )
                        )

                        if (
                            replacement_image is not None
                            and st.button(
                                "Replace Current Photo",
                                key=(
                                    "confirm_replace_photo_"
                                    f"{photo_project_key}_"
                                    f"{current_photo_index}"
                                ),
                                type="primary",
                                width="stretch"
                            )
                        ):
                            replacement_extension = (
                                Path(
                                    replacement_image.name
                                )
                                .suffix
                                .lower()
                            )

                            if replacement_extension not in {
                                ".png",
                                ".jpg",
                                ".jpeg",
                                ".webp"
                            }:
                                replacement_extension = ".jpg"

                            replacement_path = (
                                current_image_path.with_suffix(
                                    replacement_extension
                                )
                            )

                            try:
                                replacement_path.write_bytes(
                                    replacement_image.getvalue()
                                )

                                if (
                                    replacement_path
                                    != current_image_path
                                    and current_image_path.exists()
                                ):
                                    current_image_path.unlink()

                            except OSError as error:
                                st.error(
                                    (
                                        "The photograph could not "
                                        f"be replaced: {error}"
                                    )
                                )
                                return

                            st.session_state[
                                "project_admin_message"
                            ] = (
                                "Project photograph replaced."
                            )

                            get_project_images.clear()

                            st.rerun()

                    elif photo_management_action == "Delete Photo":
                        st.warning(
                            (
                                "The currently displayed photograph "
                                "will be permanently deleted."
                            )
                        )

                        confirm_photo_delete = (
                            st.checkbox(
                                "Confirm photograph deletion",
                                key=(
                                    "confirm_photo_delete_"
                                    f"{photo_project_key}_"
                                    f"{current_photo_index}"
                                )
                            )
                        )

                        if st.button(
                            "Delete Current Photo",
                            key=(
                                "delete_current_photo_"
                                f"{photo_project_key}_"
                                f"{current_photo_index}"
                            ),
                            type="primary",
                            disabled=not confirm_photo_delete,
                            width="stretch"
                        ):
                            try:
                                delete_single_project_photo(
                                    project_row,
                                    current_image_path
                                )

                            except (
                                OSError,
                                ValueError
                            ) as error:
                                st.error(
                                    str(error)
                                )
                                return

                            st.session_state[
                                photo_index_key
                            ] = 0

                            st.session_state[
                                "project_admin_message"
                            ] = (
                                "Project photograph deleted."
                            )

                            get_project_images.clear()
                            st.rerun()
                if total_photos > 1:
                    previous_column, counter_column, next_column = (
                        st.columns(
                            [1, 3, 1],
                            vertical_alignment="center"
                        )
                    )

                    with previous_column:
                        if st.button(
                            "‹",
                            key=(
                                f"previous_project_photo_"
                                f"{photo_project_key}"
                            ),
                            width="stretch"
                        ):
                            st.session_state[
                                photo_index_key
                            ] = (
                                current_photo_index - 1
                            ) % total_photos

                            st.rerun()

                    with counter_column:
                        st.markdown(
                            (
                                '<div class="photo-counter">'
                                f'{current_photo_index + 1}'
                                f' / {total_photos}'
                                '</div>'
                            ),
                            unsafe_allow_html=True
                        )

                    with next_column:
                        if st.button(
                            "›",
                            key=(
                                f"next_project_photo_"
                                f"{photo_project_key}"
                            ),
                            width="stretch"
                        ):
                            st.session_state[
                                photo_index_key
                            ] = (
                                current_photo_index + 1
                            ) % total_photos

                            st.rerun()

            else:
                st.info(
                    "No photograph was found "
                    "in the PDF or uploaded."
                )
            
            # photo_upload_enabled = bool(
            #     st.session_state.get(
            #         "photo_upload_enabled",
            #         False
            #     )
            # )

            # if photo_upload_enabled:
            #     project_upload_id = (
            #         safe_folder_name(ulb)
            #         + "_"
            #         + safe_folder_name(capacity)
            #     )
            
            #     project_upload_id = (
            #         safe_folder_name(ulb)
            #         + "_"
            #         + safe_folder_name(capacity)
            #     )

            #     uploader_version_key = (
            #         f"photo_uploader_version_"
            #         f"{project_upload_id}"
            #     )

            #     if uploader_version_key not in st.session_state:
            #         st.session_state[
            #             uploader_version_key
            #         ] = 0

            #     uploader_version = st.session_state[
            #         uploader_version_key
            #     ]

            #     uploaded_image = st.file_uploader(
            #         "Upload New Project Photo",
            #         type=[
            #             "png",
            #             "jpg",
            #             "jpeg",
            #             "webp"
            #         ],
            #         key=(
            #             f"project_image_"
            #             f"{project_upload_id}_"
            #             f"{uploader_version}"
            #         )
            #     )

            #     if uploaded_image is not None:
            #         uploaded_bytes = (
            #             uploaded_image.getvalue()
            #         )

            #         uploaded_hash = hashlib.sha256(
            #             uploaded_bytes
            #         ).hexdigest()

            #         processed_hash_key = (
            #             f"processed_photo_hash_"
            #             f"{project_upload_id}"
            #         )

            #         previously_processed_hash = (
            #             st.session_state.get(
            #                 processed_hash_key
            #             )
            #         )

            #         if (
            #             uploaded_hash
            #             != previously_processed_hash
            #         ):
            #             image_directory = (
            #                 get_project_image_directory(
            #                     ulb,
            #                     capacity
            #                 )
            #             )

            #             extension = (
            #                 Path(uploaded_image.name)
            #                 .suffix
            #                 .lower()
            #             )

            #             if extension not in {
            #                 ".png",
            #                 ".jpg",
            #                 ".jpeg",
            #                 ".webp"
            #             }:
            #                 extension = ".jpg"

            #             existing_duplicate = False

            #             for existing_image in (
            #                 image_directory.iterdir()
            #             ):
            #                 if not existing_image.is_file():
            #                     continue

            #                 if existing_image.suffix.lower() not in {
            #                     ".png",
            #                     ".jpg",
            #                     ".jpeg",
            #                     ".webp"
            #                 }:
            #                     continue

            #                 try:
            #                     existing_hash = hashlib.sha256(
            #                         existing_image.read_bytes()
            #                     ).hexdigest()

            #                     if existing_hash == uploaded_hash:
            #                         existing_duplicate = True
            #                         break

            #                 except OSError:
            #                     continue

            #             if existing_duplicate:
            #                 st.info(
            #                     "This photograph has already "
            #                     "been uploaded."
            #                 )

            #             else:
            #                 timestamp = (
            #                     datetime.now()
            #                     .strftime(
            #                         "%Y%m%d_%H%M%S_%f"
            #                     )
            #                 )

            #                 image_path = (
            #                     image_directory
            #                     / (
            #                         f"user_{timestamp}"
            #                         f"{extension}"
            #                     )
            #                 )

            #                 image_path.write_bytes(
            #                     uploaded_bytes
            #                 )

            #                 get_project_images.clear()

            #                 st.success(
            #                     "Project photograph uploaded "
            #                     "successfully."
            #                 )

            #             st.session_state[
            #                 processed_hash_key
            #             ] = uploaded_hash

            #             st.session_state[
            #                 uploader_version_key
            #             ] += 1

            #             st.session_state[
            #                 "photo_upload_enabled"
            #             ] = False

            #             st.rerun()




        # ==================================
        # WORK STATUS BELOW PHOTO UPLOADER
        # ==================================

        work_status_items = [
            (
                "Library Building",
                get_first_existing_value(
                    project_row,
                    [
                        "library_building",
                        "library_building_status"
                    ]
                )
            ),
            (
                "Boundary Wall",
                get_first_existing_value(
                    project_row,
                    [
                        "boundary_wall",
                        "boundary_wall_status"
                    ]
                )
            ),
            (
                "Shop Cafeteria",
                get_first_existing_value(
                    project_row,
                    [
                        "shop_cafeteria",
                        (
                            "shop_cafeteria_"
                            "kids_library_status"
                        )
                    ]
                )
            ),
            (
                "Other Works",
                get_first_existing_value(
                    project_row,
                    [
                        "other_works",
                        "other_works_status"
                    ]
                )
            )
        ]
            
                
def reset_dashboard_filters():
    st.session_state[
        "division_filter"
    ] = None

    st.session_state[
        "ulb_type_filter"
    ] = None

    st.session_state[
        "ulb_filter"
    ] = None

    st.session_state[
        "capacity_filter"
    ] = None

    st.session_state[
        "project_status_filter"
    ] = None

    st.session_state[
        "tender_status_filter"
    ] = None

    for key in [
        "pending_division_filter",
        "pending_project_status_filter",
        "pending_tender_status_filter",
        "project_return_state",
        "active_project_table_context",
        "reopen_previous_table"
    ]:
        st.session_state.pop(
            key,
            None
        )

    st.session_state[
        "dashboard_graph_version"
    ] = (
        st.session_state.get(
            "dashboard_graph_version",
            0
        )
        + 1
    )

def get_tender_completion_column(df):
    possible_columns = [
        "current_completion_date",
        "actual_completion_date"
    ]

    for column in possible_columns:
        if column in df.columns:
            return column

    return None

def extract_percent_value(value):
    if pd.isna(value):
        return pd.NA

    value_text = (
        str(value)
        .replace("<br>", " ")
        .replace("<br/>", " ")
        .replace("<br />", " ")
        .replace(",", "")
        .strip()
    )

    if value_text.casefold() in {
        "",
        "-",
        "nan",
        "none",
        "not available"
    }:
        return pd.NA

    percent_text = (
        value_text
        .split("%")[0]
        .strip()
    )

    return pd.to_numeric(
        percent_text,
        errors="coerce"
    )
    
PROJECT_INSIGHTS_CONFIG_COLUMNS = [
    "insight_type",
    "division",
    "ulb",
    "seating_capacity_clean",
    "display_order"
]


def load_project_insights_config():
    if not PROJECT_INSIGHTS_CONFIG_FILE.exists():
        return pd.DataFrame(
            columns=(
                PROJECT_INSIGHTS_CONFIG_COLUMNS
            )
        )

    try:
        config_df = pd.read_csv(
            PROJECT_INSIGHTS_CONFIG_FILE
        )
    except (
        OSError,
        pd.errors.EmptyDataError,
        pd.errors.ParserError
    ):
        return pd.DataFrame(
            columns=(
                PROJECT_INSIGHTS_CONFIG_COLUMNS
            )
        )

    for column_name in (
        PROJECT_INSIGHTS_CONFIG_COLUMNS
    ):
        if column_name not in config_df.columns:
            config_df[column_name] = pd.NA

    config_df[
        "seating_capacity_clean"
    ] = pd.to_numeric(
        config_df[
            "seating_capacity_clean"
        ],
        errors="coerce"
    )

    config_df[
        "display_order"
    ] = pd.to_numeric(
        config_df["display_order"],
        errors="coerce"
    )

    return config_df[
        PROJECT_INSIGHTS_CONFIG_COLUMNS
    ].copy()


def save_project_insights_config(
    config_df
):
    PROJECT_INSIGHTS_CONFIG_FILE.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    temporary_file = (
        PROJECT_INSIGHTS_CONFIG_FILE
        .with_suffix(".tmp")
    )

    config_df[
        PROJECT_INSIGHTS_CONFIG_COLUMNS
    ].to_csv(
        temporary_file,
        index=False
    )

    os.replace(
        temporary_file,
        PROJECT_INSIGHTS_CONFIG_FILE
    )

    if postgres_enabled():
        replace_postgres_dataset(
            "project_insights_config",
            config_df,
            PROJECT_INSIGHTS_CONFIG_COLUMNS,
        )
        return

def apply_project_insight_order(
    projects_df,
    insight_type
):
    config_df = (
        load_project_insights_config()
    )

    insight_config = config_df[
        config_df["insight_type"].eq(
            insight_type
        )
    ].copy()

    if insight_config.empty:
        return None

    working_df = projects_df.copy()

    working_df[
        "_insight_division_key"
    ] = (
        working_df["division"]
        .fillna("")
        .astype(str)
        .str.strip()
        .str.casefold()
    )

    working_df[
        "_insight_ulb_key"
    ] = (
        working_df["ulb"]
        .fillna("")
        .astype(str)
        .str.strip()
        .str.casefold()
    )

    working_df[
        "_insight_capacity_key"
    ] = pd.to_numeric(
        working_df[
            "seating_capacity_clean"
        ],
        errors="coerce"
    )

    ordered_rows = []

    insight_config = (
        insight_config.sort_values(
            by="display_order",
            ascending=True
        )
    )

    for _, configured_row in (
        insight_config.iterrows()
    ):
        division_key = str(
            configured_row.get(
                "division",
                ""
            )
        ).strip().casefold()

        ulb_key = str(
            configured_row.get(
                "ulb",
                ""
            )
        ).strip().casefold()

        capacity_key = pd.to_numeric(
            pd.Series(
                [
                    configured_row.get(
                        "seating_capacity_clean"
                    )
                ]
            ),
            errors="coerce"
        ).iloc[0]

        matching_rows = working_df[
            working_df[
                "_insight_division_key"
            ].eq(division_key)
            &
            working_df[
                "_insight_ulb_key"
            ].eq(ulb_key)
            &
            working_df[
                "_insight_capacity_key"
            ].eq(capacity_key)
        ]

        if not matching_rows.empty:
            ordered_rows.append(
                matching_rows.iloc[[0]]
            )

    if not ordered_rows:
        return pd.DataFrame(
            columns=projects_df.columns
        )

    final_df = pd.concat(
        ordered_rows,
        ignore_index=True
    )

    return final_df[
        projects_df.columns
    ].copy()
    
def render_project_insights_admin_manager(
    projects_df
):
    if not current_user_is_admin():
        st.error(
            "Only an Admin can manage Project Insights."
        )
        return

    if (
        projects_df is None
        or not isinstance(
            projects_df,
            pd.DataFrame
        )
        or projects_df.empty
    ):
        st.warning(
            "Project data is not available."
        )
        return

    required_columns = {
        "division",
        "ulb",
        "seating_capacity_clean"
    }

    if not required_columns.issubset(
        projects_df.columns
    ):
        st.error(
            "The required project columns are missing."
        )
        return

    st.subheader(
        "Manage Project Insights"
    )

    st.caption(
        (
            "Select which projects appear in each "
            "Project Insights section and set their "
            "display order."
        )
    )

    selected_insight_type = st.radio(
        "Project Insights section",
        options=[
            "Completion Alerts",
            "Best Performing",
            "Worst Performing"
        ],
        horizontal=True,
        key="account_project_insight_type"
    )

    project_options_df = (
        projects_df
        .drop_duplicates(
            subset=[
                "division",
                "ulb",
                "seating_capacity_clean"
            ]
        )
        .copy()
    )

    project_options_df[
        "seating_capacity_clean"
    ] = pd.to_numeric(
        project_options_df[
            "seating_capacity_clean"
        ],
        errors="coerce"
    )

    project_options_df = project_options_df[
        project_options_df[
            "seating_capacity_clean"
        ].notna()
    ].copy()

    project_options_df[
        "_project_option"
    ] = project_options_df.apply(
        lambda row: (
            f"{display_value(row.get('ulb'))}"
            " - "
            f"{float(row.get('seating_capacity_clean')):g}"
            " Seater"
            " | "
            f"{display_value(row.get('division'))}"
        ),
        axis=1
    )

    project_options_df = (
        project_options_df.sort_values(
            by=[
                "division",
                "ulb",
                "seating_capacity_clean"
            ],
            ascending=True
        )
        .reset_index(drop=True)
    )

    project_options = (
        project_options_df[
            "_project_option"
        ].tolist()
    )

    config_df = (
        load_project_insights_config()
    )

    existing_config = config_df[
        config_df[
            "insight_type"
        ].eq(selected_insight_type)
    ].sort_values(
        by="display_order",
        ascending=True
    )

    existing_options = [""] * 5

    for _, configured_row in (
        existing_config.iterrows()
    ):
        configured_capacity = (
            pd.to_numeric(
                pd.Series(
                    [
                        configured_row.get(
                            "seating_capacity_clean"
                        )
                    ]
                ),
                errors="coerce"
            ).iloc[0]
        )

        if pd.isna(configured_capacity):
            continue

        configured_option = (
            f"{display_value(configured_row.get('ulb'))}"
            " - "
            f"{float(configured_capacity):g}"
            " Seater"
            " | "
            f"{display_value(configured_row.get('division'))}"
        )

        configured_order = pd.to_numeric(
            pd.Series(
                [configured_row.get("display_order")]
            ),
            errors="coerce",
        ).iloc[0]

        if (
            configured_option in project_options
            and pd.notna(configured_order)
            and 1 <= int(configured_order) <= 5
        ):
            existing_options[int(configured_order) - 1] = (
                configured_option
            )

    preference_labels = [
        "1st preference",
        "2nd preference",
        "3rd preference",
        "4th preference",
        "5th preference",
    ]
    reset_preferences_pending = st.session_state.pop(
        "project_insights_reset_preferences_pending",
        None,
    )
    if reset_preferences_pending == selected_insight_type:
        for preference_index in range(1, 6):
            st.session_state.pop(
                "project_insights_preference_"
                f"{safe_folder_name(selected_insight_type)}_"
                f"{preference_index}",
                None,
            )

    preference_values = []

    for preference_index, preference_label in enumerate(
        preference_labels
    ):
        default_option = existing_options[preference_index]
        preference_values.append(
            st.selectbox(
                preference_label,
                options=[""] + project_options,
                index=(
                    [""] + project_options
                ).index(default_option),
                format_func=lambda option: (
                    "Choose a project"
                    if not option
                    else option
                ),
                key=(
                    "project_insights_preference_"
                    f"{safe_folder_name(selected_insight_type)}_"
                    f"{preference_index + 1}"
                ),
            )
        )

    save_column, reset_column = st.columns(
        2,
        gap="small"
    )

    with save_column:
        save_configuration = st.button(
            "Save Project Insights",
            key=(
                "save_project_insights_"
                f"{safe_folder_name(selected_insight_type)}"
            ),
            type="primary",
            width="stretch"
        )

    with reset_column:
        reset_configuration = st.button(
            "Use Automatic List",
            key=(
                "reset_project_insights_"
                f"{safe_folder_name(selected_insight_type)}"
            ),
            width="stretch"
        )

    if save_configuration:
        new_rows = []
        selected_preferences = [
            option
            for option in preference_values
            if option
        ]

        if len(selected_preferences) != len(set(selected_preferences)):
            st.error(
                "Choose a different project for each preference."
            )
        else:
            for display_order, project_option in enumerate(
                preference_values,
                start=1
            ):
                if not project_option:
                    continue

                matching_project = (
                    project_options_df[
                        project_options_df[
                            "_project_option"
                        ].eq(project_option)
                    ]
                )

                if matching_project.empty:
                    continue

                selected_row = matching_project.iloc[0]

                new_rows.append(
                    {
                        "insight_type": selected_insight_type,
                        "division": selected_row.get("division"),
                        "ulb": selected_row.get("ulb"),
                        "seating_capacity_clean": selected_row.get(
                            "seating_capacity_clean"
                        ),
                        "display_order": display_order,
                    }
                )

        if len(selected_preferences) == len(set(selected_preferences)):
            remaining_config = config_df[
                ~config_df["insight_type"].eq(selected_insight_type)
            ].copy()

            updated_config = pd.concat(
                [
                    remaining_config,
                    pd.DataFrame(
                        new_rows,
                        columns=PROJECT_INSIGHTS_CONFIG_COLUMNS,
                    ),
                ],
                ignore_index=True,
            )

            save_project_insights_config(updated_config)

            st.success(
                f"{selected_insight_type} projects updated successfully."
            )

            st.session_state[
                "project_insights_config_version"
            ] = st.session_state.get(
                "project_insights_config_version", 0
            ) + 1

    if reset_configuration:
        updated_config = config_df[
            ~config_df[
                "insight_type"
            ].eq(selected_insight_type)
        ].copy()

        save_project_insights_config(
            updated_config
        )

        st.session_state[
            "project_insights_reset_preferences_pending"
        ] = selected_insight_type

        st.session_state[
            "project_insights_config_version"
        ] = (
            st.session_state.get(
                "project_insights_config_version",
                0
            )
            + 1
        )
        st.rerun()

def render_project_insights_content(
    active_insight_index,
    completion_alerts_df,
    best_performing_df,
    worst_performing_df,
    performance_df,
    tender_completion_column,
    bottom_panel_height
):
    with st.container(
        border=True,
        height=bottom_panel_height,
        key="project_insights_tabs_panel"
    ):
        st.markdown(
            (
                '<div class="panel-title '
                'project-insights-main-title">'
                'PROJECT INSIGHTS'
                '</div>'
            ),
            unsafe_allow_html=True
        )

        
        admin_message = (
            st.session_state.pop(
                "project_insights_admin_message",
                None
            )
        )

        if admin_message:
            st.success(
                admin_message
            )

        # if (
        #     current_user_is_admin()
        #     and active_insight_index == 1
        # ):
        #     if st.button(
        #         "Manage Projects",
        #         key="manage_best_performing_projects",
        #         width="stretch"
        #     ):
        #         show_best_performing_admin_dialog(
        #             performance_df
        #         )

        slide_names = [
            "Completion Alerts",
            "Best Performing",
            "Worst Performing"
        ]

        st.markdown(
            (
                '<div class="'
                'project-insight-current-title">'
                f'{escape(slide_names[active_insight_index])}'
                '</div>'
            ),
            unsafe_allow_html=True
        )

        # ==============================
        # SLIDE 1: COMPLETION ALERTS
        # ==============================

        if active_insight_index == 0:

            if (
                tender_completion_column
                is None
            ):
                st.info(
                    "Project completion date "
                    "is not available."
                )

            elif completion_alerts_df.empty:
                st.info(
                    "No upcoming project "
                    "completion alerts found."
                )

            else:
                for (
                    alert_rank,
                    (
                        _,
                        alert_row
                    )
                ) in enumerate(
                    completion_alerts_df
                    .iterrows(),
                    start=1
                ):
                    alert_project_name = (
                        display_value(
                            alert_row.get(
                                "project_name"
                            )
                        )
                    )
                    
                    if (
                        alert_project_name
                        == "Not Available"
                    ):
                        alert_project_name = (
                            display_value(
                                alert_row.get(
                                    "ulb"
                                )
                            )
                        )

                    alert_date = alert_row[
                        "completion_date_parsed"
                    ]

                    days_remaining = int(
                        alert_row[
                            "days_remaining"
                        ]
                    )

                    formatted_alert_date = (
                        alert_date.strftime(
                            "%d %b %Y"
                        )
                    )

                    if days_remaining == 0:
                        remaining_text = (
                            "Due today"
                        )
                    else:
                        remaining_text = (
                            f"{days_remaining} "
                            "days remaining"
                        )

                    if st.button(
                        (
                            f"**{alert_project_name}**"
                            "\n"
                            f"{formatted_alert_date}"
                            " · "
                            f"{remaining_text}"
                        ),
                        key=(
                            "completion_carousel_"
                            f"{alert_rank}_"
                            + safe_folder_name(
                                alert_row.get(
                                    "division"
                                )
                            )
                            + "_"
                            + safe_folder_name(
                                alert_row.get(
                                    "ulb"
                                )
                            )
                            + "_"
                            + safe_folder_name(
                                alert_row.get(
                                    "seating_capacity_clean"
                                )
                            )
                        ),
                        width="stretch"
                    ):
                        open_project(
                            ulb=alert_row.get(
                                "ulb"
                            ),
                            division=(
                                alert_row.get(
                                    "division"
                                )
                            ),
                            capacity=(
                                alert_row.get(
                                    "seating_capacity_clean"
                                )
                            ),
                            source="graph"
                        )

        # ==============================
        # SLIDE 2: BEST PERFORMING
        # ==============================

        elif active_insight_index == 1:

            if best_performing_df.empty:
                st.info(
                    "Performance data is "
                    "not available."
                )

            else:
                for (
                    project_rank,
                    (
                        _,
                        ranked_row
                    )
                ) in enumerate(
                    best_performing_df
                    .iterrows(),
                    start=1
                ):
                    ranked_ulb = display_value(
                        ranked_row.get("ulb")
                    )

                    ranked_capacity = pd.to_numeric(
                        ranked_row.get("seating_capacity_clean"),
                        errors="coerce"
                    )

                    if pd.notna(ranked_capacity):
                        ranked_name = (
                            f"{ranked_ulb} - "
                            f"{int(ranked_capacity)} Seater"
                        )
                    else:
                        ranked_name = ranked_ulb

                    if st.button(
                        (
                            f"{project_rank}. "
                            f"{ranked_name}"
                        ),
                        key=(
                            "best_carousel_"
                            f"{project_rank}_"
                            + safe_folder_name(
                                ranked_row.get(
                                    "division"
                                )
                            )
                            + "_"
                            + safe_folder_name(
                                ranked_row.get(
                                    "ulb"
                                )
                            )
                            + "_"
                            + safe_folder_name(
                                ranked_row.get(
                                    "seating_capacity_clean"
                                )
                            )
                        ),
                            width="stretch"
                    ):
                        open_project(
                            ulb=ranked_row.get(
                                "ulb"
                            ),
                            division=(
                                ranked_row.get(
                                    "division"
                                )
                            ),
                            capacity=(
                                ranked_row.get(
                                    "seating_capacity_clean"
                                )
                            ),
                            source="graph"
                        )

        # ==============================
        # SLIDE 3: WORST PERFORMING
        # ==============================

        else:

            if worst_performing_df.empty:
                st.info(
                    "Performance data is "
                    "not available."
                )

            else:
                for (
                    project_rank,
                    (
                        _,
                        ranked_row
                    )
                ) in enumerate(
                    worst_performing_df
                    .iterrows(),
                    start=1
                ):
                    ranked_ulb = display_value(
                        ranked_row.get("ulb")
                    )

                    ranked_capacity = pd.to_numeric(
                        ranked_row.get("seating_capacity_clean"),
                        errors="coerce"
                    )

                    if pd.notna(ranked_capacity):
                        ranked_name = (
                            f"{ranked_ulb} - "
                            f"{int(ranked_capacity)} Seater"
                        )
                    else:
                        ranked_name = ranked_ulb

                    if st.button(
                        (
                            f"{project_rank}. "
                            f"{ranked_name}"
                        ),
                        key=(
                            "worst_carousel_"
                            f"{project_rank}_"
                            + safe_folder_name(
                                ranked_row.get(
                                    "division"
                                )
                            )
                            + "_"
                            + safe_folder_name(
                                ranked_row.get(
                                    "ulb"
                                )
                            )
                            + "_"
                            + safe_folder_name(
                                ranked_row.get(
                                    "seating_capacity_clean"
                                )
                            )
                        ),
                        width="stretch"
                    ):
                        open_project(
                            ulb=ranked_row.get(
                                "ulb"
                            ),
                            division=(
                                ranked_row.get(
                                    "division"
                                )
                            ),
                            capacity=(
                                ranked_row.get(
                                    "seating_capacity_clean"
                                )
                            ),
                            source="graph"
                        )
                        
@st.fragment(
    run_every=1
)
def render_project_insights(
    completion_alerts_df,
    best_performing_df,
    worst_performing_df,
    performance_df,
    tender_completion_column,
    bottom_panel_height
):
    slide_index_key = (
        "project_insights_slide_index"
    )

    last_change_key = (
        "project_insights_last_change"
    )

    if slide_index_key not in st.session_state:
        st.session_state[
            slide_index_key
        ] = 0

    if last_change_key not in st.session_state:
        st.session_state[
            last_change_key
        ] = pd.Timestamp.now().timestamp()

    hover_state = (
        project_insights_hover_component(
            default={
                "hovered": False
            },
            on_hovered_change=lambda: None,
            key="project_insights_hover_detector"
        )
    )

    if isinstance(
        hover_state,
        dict
    ):
        project_insights_hovered = bool(
            hover_state.get(
                "hovered",
                False
            )
        )

    else:
        project_insights_hovered = bool(
            getattr(
                hover_state,
                "hovered",
                False
            )
        )

    current_timestamp = (
        pd.Timestamp.now().timestamp()
    )

    last_change_timestamp = float(
        st.session_state[
            last_change_key
        ]
    )

    elapsed_seconds = (
        current_timestamp
        - last_change_timestamp
    )

    # Advance only when the pointer is
    # outside Project Insights.
    if (
        not project_insights_hovered
        and elapsed_seconds >= 6
    ):
        st.session_state[
            slide_index_key
        ] = (
            st.session_state[
                slide_index_key
            ]
            + 1
        ) % 3

        st.session_state[
            last_change_key
        ] = current_timestamp

    # While hovered, reset the countdown.
    # This prevents an immediate slide change
    # when the pointer leaves the panel.
    elif project_insights_hovered:
        st.session_state[
            last_change_key
        ] = current_timestamp

    active_insight_index = int(
        st.session_state[
            slide_index_key
        ]
    )

    render_project_insights_content(
        active_insight_index=(
            active_insight_index
        ),
        completion_alerts_df=(
            completion_alerts_df
        ),
        best_performing_df=(
            best_performing_df
        ),
        worst_performing_df=(
            worst_performing_df
        ),
        performance_df=performance_df,
        tender_completion_column=(
            tender_completion_column
        ),
        bottom_panel_height=(
            bottom_panel_height
        )
    )

def clear_dependent_filters(
    dependent_keys
):
    for dependent_key in dependent_keys:
        st.session_state[
            dependent_key
        ] = None

def apply_dashboard_background():
    background_path = (
        Path(__file__).resolve().parent.parent
        / "assets"
        / "dashboard_background.png"
    )

    if not background_path.exists():
        return

    st.markdown(
        f"""
        <style>
        [data-testid="stAppViewContainer"] {{
            background-image:
                linear-gradient(
                    rgba(244, 248, 252, 0.78),
                    rgba(244, 248, 252, 0.78)
                ),
                url("app/static/dashboard_background.png") !important;

            background-size: stretch !important;
            background-position: center center !important;
            background-repeat: no-repeat !important;
            background-color: #f4f8fc !important;
            background-attachment: fixed !important;
        }}

        [data-testid="stMainBlockContainer"] {{
            background: transparent !important;
        }}

        [data-testid="stAppViewContainer"]
        > .main {{
            background: transparent !important;
        }}
        </style>
        """,
        unsafe_allow_html=True
    )


_PDF_EXTRACTION_LOCK = threading.Lock()
_PDF_EXTRACTION_THREAD = None
_PDF_EXTRACTION_STATUS = {
    "state": "idle",
    "signature": None,
    "message": "",
}


def _run_pdf_image_extraction(project_df, signature):
    global _PDF_EXTRACTION_STATUS

    try:
        result = extract_pdf_images_if_updated(project_df)
        result_state = (
            "failed"
            if result.get("status") == "error"
            else "complete"
        )
        result_message = str(result.get("message", ""))
    except Exception as error:
        result_state = "failed"
        result_message = str(error)
        print(f"Background PDF image extraction failed: {error}")

    # Refresh cached image-directory listings after files are written, including
    # when extraction only partially succeeds.
    try:
        get_project_images.clear()
    except Exception:
        pass

    with _PDF_EXTRACTION_LOCK:
        _PDF_EXTRACTION_STATUS = {
            "state": result_state,
            "signature": signature,
            "message": result_message,
        }


def start_pdf_image_extraction(project_df):
    """Prepare PDF photos off the main Streamlit render path."""
    global _PDF_EXTRACTION_THREAD, _PDF_EXTRACTION_STATUS

    signature = get_file_signature(PDF_SOURCE_FILE)
    if signature is None:
        return

    saved_state = load_extraction_state()
    if saved_state.get("pdf_signature") == signature:
        return

    with _PDF_EXTRACTION_LOCK:
        if (
            _PDF_EXTRACTION_THREAD is not None
            and _PDF_EXTRACTION_THREAD.is_alive()
        ):
            return

        if (
            _PDF_EXTRACTION_STATUS.get("signature") == signature
            and _PDF_EXTRACTION_STATUS.get("state") in {"complete", "failed"}
        ):
            return

        _PDF_EXTRACTION_STATUS = {
            "state": "running",
            "signature": signature,
            "message": "",
        }
        _PDF_EXTRACTION_THREAD = threading.Thread(
            target=_run_pdf_image_extraction,
            args=(project_df.copy(deep=True), signature),
            name="nalanda-pdf-image-extraction",
            daemon=True,
        )
        _PDF_EXTRACTION_THREAD.start()


def pdf_image_extraction_status():
    with _PDF_EXTRACTION_LOCK:
        return dict(_PDF_EXTRACTION_STATUS)

def create_chhattisgarh_folium_map(
    project_df
):
    required_columns = {
        "latitude",
        "longitude",
        "ulb",
        "division",
        "seating_capacity_clean"
    }

    if not required_columns.issubset(
        project_df.columns
    ):
        return None, pd.DataFrame()

    if not CHHATTISGARH_BOUNDARY_FILE.exists():
        return None, pd.DataFrame()

    map_df = project_df.copy()

    map_df["latitude"] = pd.to_numeric(
        map_df["latitude"],
        errors="coerce"
    )

    map_df["longitude"] = pd.to_numeric(
        map_df["longitude"],
        errors="coerce"
    )

    map_df = map_df.dropna(
        subset=[
            "latitude",
            "longitude"
        ]
    ).copy()

    # Remove coordinates outside the approximate
    # Chhattisgarh geographic extent.
    map_df = map_df[
        map_df["latitude"].between(
            17.70,
            24.20,
            inclusive="both"
        )
        &
        map_df["longitude"].between(
            80.10,
            84.50,
            inclusive="both"
        )
    ].copy()

    if map_df.empty:
        return None, map_df

    if "project_name" not in map_df.columns:
        map_df["project_name"] = (
            map_df["ulb"]
        )

    map_df["project_name"] = (
        map_df["project_name"]
        .fillna(map_df["ulb"])
        .astype(str)
    )

    map_df["ulb"] = (
        map_df["ulb"]
        .fillna("Not Available")
        .astype(str)
    )

    map_df["division"] = (
        map_df["division"]
        .fillna("Not Available")
        .astype(str)
    )

    map_df[
        "seating_capacity_display"
    ] = pd.to_numeric(
        map_df[
            "seating_capacity_clean"
        ],
        errors="coerce"
    ).apply(
        lambda value: (
            f"{float(value):.0f}"
            if pd.notna(value)
            else "Not Available"
        )
    )

    try:
        with CHHATTISGARH_BOUNDARY_FILE.open(
            "r",
            encoding="utf-8"
        ) as boundary_file:
            boundary_geojson = json.load(
                boundary_file
            )

    except (
        OSError,
        json.JSONDecodeError
    ) as error:
        st.error(
            (
                "The Chhattisgarh boundary file "
                f"could not be loaded: {error}"
            )
        )

        return None, map_df


    if (
        not isinstance(
            boundary_geojson,
            dict
        )
        or boundary_geojson.get("type")
        != "FeatureCollection"
        or not boundary_geojson.get("features")
    ):
        st.error(
            (
                "The Chhattisgarh boundary file "
                "does not contain a valid GeoJSON "
                "FeatureCollection."
            )
        )

        return None, map_df


    boundary_geometries = [
        shapely_geometry.shape(
            feature["geometry"]
        )
        for feature in boundary_geojson.get(
            "features",
            []
        )
        if feature.get("geometry")
    ]

    if not boundary_geometries:
        return None, map_df

    state_geometry = (
        shapely_ops.unary_union(
            boundary_geometries
        )
    )


    minimum_longitude, minimum_latitude, (
        maximum_longitude
    ), maximum_latitude = state_geometry.bounds

    map_center = [
        (
            minimum_latitude
            + maximum_latitude
        )
        / 2,
        (
            minimum_longitude
            + maximum_longitude
        )
        / 2
    ]

    project_map = folium.Map(
        location=map_center,
        zoom_start=7,
        tiles=None,
        control_scale=True,
        prefer_canvas=True,
        min_zoom=6,
        max_zoom=18,
        max_bounds=True,
        min_lat=minimum_latitude - 0.30,
        max_lat=maximum_latitude + 0.30,
        min_lon=minimum_longitude - 0.30,
        max_lon=maximum_longitude + 0.30
    )

    # Standard street-map layer.
    folium.TileLayer(
        tiles="OpenStreetMap",
        name="Street Map",
        overlay=False,
        control=True,
        show=True
    ).add_to(
        project_map
    )

    # Satellite imagery layer.
    folium.TileLayer(
        tiles=(
            "https://server.arcgisonline.com/"
            "ArcGIS/rest/services/"
            "World_Imagery/MapServer/"
            "tile/{z}/{y}/{x}"
        ),
        attr="Esri World Imagery",
        name="Satellite View",
        overlay=False,
        control=True,
        show=False
    ).add_to(
        project_map
    )

    # Hide the map outside the Chhattisgarh boundary.
    world_geometry = (
        shapely_geometry.box(
            -180,
            -90,
            180,
            90
        )
    )

    outside_geometry = (
        world_geometry.difference(
            state_geometry
        )
    )

    folium.GeoJson(
        data=shapely_geometry.mapping(
            outside_geometry
        ),
        name="Outside Chhattisgarh Mask",
        style_function=lambda feature: {
            "fillColor": "#FFFFFF",
            "fillOpacity": 0.88,
            "color": "#FFFFFF",
            "weight": 0
        },
        control=False,
        interactive=False
    ).add_to(
        project_map
    )

    # State boundary.
    folium.GeoJson(
        data=boundary_geojson,
        name="Chhattisgarh Boundary",
        style_function=lambda feature: {
            "fillColor": "transparent",
            "fillOpacity": 0,
            "color": "#0B4778",
            "weight": 2.5,
            "opacity": 1
        },
        control=False,
        interactive=False
    ).add_to(
        project_map
    )

    project_marker_group = folium.FeatureGroup(
        name="Nalanda Projects",
        overlay=True,
        control=True,
        show=True
    )

    for _, map_row in map_df.iterrows():
        marker_tooltip = (
            "<div style='"
            "font-family:Arial;"
            "font-size:12px;"
            "line-height:1.4;"
            "min-width:190px;"
            "'>"
            "<strong>"
            f"{escape(str(map_row['project_name']))}"
            "</strong><br>"
            "ULB: "
            f"{escape(str(map_row['ulb']))}"
            "<br>"
            "Division: "
            f"{escape(str(map_row['division']))}"
            "<br>"
            "Seating Capacity: "
            f"{escape(str(map_row['seating_capacity_display']))}"
            " Seater"
            "</div>"
        )

        folium.CircleMarker(
            location=[
                float(map_row["latitude"]),
                float(map_row["longitude"])
            ],
            radius=7,
            color="#FFFFFF",
            weight=2,
            fill=True,
            fill_color="#DC2626",
            fill_opacity=0.95,
            tooltip=folium.Tooltip(
                marker_tooltip,
                sticky=True
            )
        ).add_to(
            project_marker_group
        )

    project_marker_group.add_to(
        project_map
    )

    project_map.fit_bounds(
        [
            [
                minimum_latitude,
                minimum_longitude
            ],
            [
                maximum_latitude,
                maximum_longitude
            ]
        ],
        padding=[
            10,
            10
        ]
    )

    folium.LayerControl(
        position="topright",
        collapsed=False
    ).add_to(
        project_map
    )

    return project_map, map_df

@st.dialog(
    " ",
    width="large",
    on_dismiss="rerun"
)
def show_about_nalanda_dialog():
    with st.container(
        key="expanded_about_dialog"
    ):
        map_column, about_column = st.columns(
            [1, 1.6],
            gap="large",
            vertical_alignment="center"
        )

        with map_column:
            popup_map_data = (
                st.session_state.get(
                    "nalanda_map_data",
                    pd.DataFrame()
                )
            )

            # ==========================================
            # PROJECT MAP SEARCH
            # ==========================================

            map_search_text = st.text_input(
                "Search Project",
                key="about_map_project_search",
                placeholder=(
                    "Search by ULB or seating capacity"
                ),
                label_visibility="collapsed"
            )

            filtered_popup_map_data = (
                popup_map_data.copy()
            )

            if (
                map_search_text
                and not filtered_popup_map_data.empty
            ):
                search_value = (
                    map_search_text
                    .strip()
                    .casefold()
                )

                searchable_columns = [
                    column_name
                    for column_name in [
                        "ulb",
                        "seating_capacity_clean"
                    ]
                    if column_name
                    in filtered_popup_map_data.columns
                ]

                if searchable_columns:
                    search_mask = pd.Series(
                        False,
                        index=(
                            filtered_popup_map_data.index
                        )
                    )

                    for column_name in searchable_columns:
                        search_mask = (
                            search_mask
                            |
                            filtered_popup_map_data[
                                column_name
                            ]
                            .fillna("")
                            .astype(str)
                            .str.casefold()
                            .str.contains(
                                search_value,
                                regex=False,
                                na=False
                            )
                        )

                    filtered_popup_map_data = (
                        filtered_popup_map_data[
                            search_mask
                        ].copy()
                    )


            # Search-result message
            if map_search_text:
                if filtered_popup_map_data.empty:
                    st.warning(
                        (
                            "No project was found for "
                            f"“{map_search_text.strip()}”."
                        )
                    )

                else:
                    project_word = (
                        "project"
                        if len(
                            filtered_popup_map_data
                        ) == 1
                        else "projects"
                    )

                    st.caption(
                        (
                            f"Showing "
                            f"{len(filtered_popup_map_data)} "
                            f"{project_word}"
                        )
                    )


            # ==========================================
            # CHHATTISGARH GPS MAP
            # ==========================================

            folium_project_map = None
            folium_map_df = pd.DataFrame()

            if not filtered_popup_map_data.empty:
                (
                    folium_project_map,
                    folium_map_df
                ) = create_chhattisgarh_folium_map(
                    filtered_popup_map_data
                )

            if folium_project_map is not None:
                map_event = st_folium(
                    folium_project_map,
                    key="expanded_chhattisgarh_project_map",
                    height=650,
                    use_container_width=True,
                    returned_objects=[
                        "last_object_clicked"
                    ]
                )

                clicked_location = (
                    map_event.get(
                        "last_object_clicked"
                    )
                    if isinstance(
                        map_event,
                        dict
                    )
                    else None
                )

                if (
                    clicked_location
                    and not folium_map_df.empty
                ):
                    clicked_latitude = pd.to_numeric(
                        pd.Series(
                            [
                                clicked_location.get(
                                    "lat"
                                )
                            ]
                        ),
                        errors="coerce"
                    ).iloc[0]

                    clicked_longitude = pd.to_numeric(
                        pd.Series(
                            [
                                clicked_location.get(
                                    "lng"
                                )
                            ]
                        ),
                        errors="coerce"
                    ).iloc[0]

                    if (
                        pd.notna(clicked_latitude)
                        and pd.notna(clicked_longitude)
                    ):
                        coordinate_distance = (
                            (
                                folium_map_df["latitude"]
                                - float(clicked_latitude)
                            )
                            ** 2
                            +
                            (
                                folium_map_df["longitude"]
                                - float(clicked_longitude)
                            )
                            ** 2
                        )

                        nearest_project_position = int(
                            coordinate_distance
                            .to_numpy()
                            .argmin()
                        )

                        nearest_distance = float(
                            coordinate_distance.iloc[
                                nearest_project_position
                            ]
                        )

                        # Accept only a marker click, not a random
                        # click elsewhere on the map.
                        if nearest_distance <= 0.000001:
                            clicked_project = (
                                folium_map_df.iloc[
                                    nearest_project_position
                                ]
                            )


                            clicked_signature = (
                                f"{float(clicked_latitude):.6f}_"
                                f"{float(clicked_longitude):.6f}"
                            )

                            if (
                                st.session_state.get(
                                    "last_folium_project_click"
                                )
                                != clicked_signature
                            ):
                                st.session_state[
                                    "last_folium_project_click"
                                ] = clicked_signature

                                save_dashboard_return_state(
                                    source="map"
                                )

                                st.session_state[
                                    "selected_project"
                                ] = str(
                                    clicked_project["ulb"]
                                )

                                st.session_state[
                                    "selected_project_division"
                                ] = str(
                                    clicked_project[
                                        "division"
                                    ]
                                )

                                clicked_capacity = (
                                    pd.to_numeric(
                                        pd.Series(
                                            [
                                                clicked_project[
                                                    "seating_capacity_clean"
                                                ]
                                            ]
                                        ),
                                        errors="coerce"
                                    ).iloc[0]
                                )

                                if pd.notna(clicked_capacity):
                                    st.session_state[
                                        "selected_project_capacity"
                                    ] = float(
                                        clicked_capacity
                                    )

                                    st.rerun(
                                        scope="app"
                                    )

            else:
                st.warning(
                    (
                        "No valid project coordinates "
                        "are available for the map."
                    )
                )

                folium_project_map = None
                folium_map_df = pd.DataFrame()

                if not filtered_popup_map_data.empty:
                    (
                        folium_project_map,
                        folium_map_df
                    ) = create_chhattisgarh_folium_map(
                        filtered_popup_map_data
                    )

                if folium_project_map is not None:
                    folium_result = st_folium(
                        folium_project_map,
                        key="expanded_chhattisgarh_project_map",
                        height=650,
                        use_container_width=True,
                        returned_objects=[
                            "last_object_clicked"
                        ]
                    )

                    clicked_location = (
                        folium_result.get(
                            "last_object_clicked"
                        )
                        if isinstance(
                            folium_result,
                            dict
                        )
                        else None
                    )

                    if (
                        clicked_location
                        and not folium_map_df.empty
                    ):
                        clicked_latitude = pd.to_numeric(
                            pd.Series(
                                [
                                    clicked_location.get(
                                        "lat"
                                    )
                                ]
                            ),
                            errors="coerce"
                        ).iloc[0]

                        clicked_longitude = pd.to_numeric(
                            pd.Series(
                                [
                                    clicked_location.get(
                                        "lng"
                                    )
                                ]
                            ),
                            errors="coerce"
                        ).iloc[0]

                        if (
                            pd.notna(clicked_latitude)
                            and pd.notna(clicked_longitude)
                        ):
                            coordinate_distance = (
                                (
                                    folium_map_df["latitude"]
                                    - float(clicked_latitude)
                                )
                                ** 2
                                +
                                (
                                    folium_map_df["longitude"]
                                    - float(clicked_longitude)
                                )
                                ** 2
                            )

                            nearest_project_position = int(
                                coordinate_distance
                                .to_numpy()
                                .argmin()
                            )

                            nearest_distance = float(
                                coordinate_distance.iloc[
                                    nearest_project_position
                                ]
                            )

                            if nearest_distance <= 0.000001:
                                clicked_project = (
                                    folium_map_df.iloc[
                                        nearest_project_position
                                    ]
                                )

                                clicked_signature = (
                                    f"{float(clicked_latitude):.6f}_"
                                    f"{float(clicked_longitude):.6f}"
                                )

                                if (
                                    st.session_state.get(
                                        "last_folium_project_click"
                                    )
                                    != clicked_signature
                                ):
                                    st.session_state[
                                        "last_folium_project_click"
                                    ] = clicked_signature

                                    save_dashboard_return_state(
                                        source="map"
                                    )

                                    st.session_state[
                                        "selected_project"
                                    ] = str(
                                        clicked_project["ulb"]
                                    )

                                    st.session_state[
                                        "selected_project_division"
                                    ] = str(
                                        clicked_project[
                                            "division"
                                        ]
                                    )

                                    clicked_capacity = pd.to_numeric(
                                        pd.Series(
                                            [
                                                clicked_project[
                                                    "seating_capacity_clean"
                                                ]
                                            ]
                                        ),
                                        errors="coerce"
                                    ).iloc[0]

                                    if pd.notna(clicked_capacity):
                                        st.session_state[
                                            "selected_project_capacity"
                                        ] = float(
                                            clicked_capacity
                                        )

                                        st.rerun(
                                            scope="app"
                                        )

                else:
                    st.warning(
                        "No valid project coordinates "
                        "are available for the map."
                    )

        with about_column:
            about_nalanda_html = (
                '<div class="about-nalanda-content">'

                '<h2>'
                'नालंदा परिसर योजना के बारे में'
                '</h2>'

                '<p class="about-nalanda-introduction">'
                'नालंदा परिसर योजना वित्तीय वर्ष 2024-25 में प्रारंभ की गई। ''</p>'
                '<p class="about-nalanda-introduction">'
                'इसका उद्देश्य प्रदेश के नगरीय क्षेत्रों में विद्यार्थियों को '
                'विभिन्न प्रतियोगी परीक्षाओं की तैयारी हेतु सर्वसुविधायुक्त '
                'पुस्तकालय उपलब्ध कराना तथा शिक्षा की गुणवत्ता में सुधार करना है।'
                '</p>'

                '<p class="about-nalanda-introduction">'
                'योजना के अंतर्गत वित्तीय वर्ष 2024-25 से 2026-27 तक '
                'प्रदेश के 38 नगरीय निकायों में विभिन्न क्षमता वाले '
                'नालंदा परिसरों के निर्माण हेतु कुल '
                '<strong>₹273.00 करोड़</strong> की स्वीकृति प्रदान की गई है।'
                '</p>'

                '<div class="about-nalanda-facts">'

                '<div class="about-nalanda-fact-row">'
                '<span class="about-nalanda-fact-label">'
                'कुल स्वीकृत परिसर : '
                '</span>'
                '<span class="about-nalanda-fact-value">'
                '38'
                '</span>'
                '</div>'
                '<div class="about-nalanda-fact-row">'
                '<span class="about-nalanda-fact-label">'
                'कुल स्वीकृत राशि : '
                '</span>'
                '<span class="about-nalanda-fact-value">'
                '₹273.00 करोड़'
                '</span>'
                '</div>'

                '<div class="about-nalanda-fact-row">'
                '<span class="about-nalanda-fact-label">'
                'निर्माण कार्य प्रगतिरत : '
                '</span>'
                '<span class="about-nalanda-fact-value">'
                '31 परिसर'
                '</span>'
                '</div>'

                '<div class="about-nalanda-fact-row">'
                '<span class="about-nalanda-fact-label">'
                'प्रस्तावित बैठक क्षमता : '
                '</span>'
                '<span class="about-nalanda-fact-value">'
                '250, 500, 700 एवं 1,000 सीटें'
                '</span>'
                '</div>'

                '</div>'
                '</div>'
            )

            st.markdown(
                about_nalanda_html,
                unsafe_allow_html=True
            )


def create_interactive_project_map(
    project_df,
    chart_height = 650
):
    required_columns = [
        "latitude",
        "longitude",
        "ulb",
        "seating_capacity_clean"
    ]

    missing_columns = [
        column
        for column in required_columns
        if column not in project_df.columns
    ]

    if missing_columns:
        return None

    map_df = project_df.copy()

    map_df["latitude"] = pd.to_numeric(
        map_df["latitude"],
        errors="coerce"
    )

    map_df["longitude"] = pd.to_numeric(
        map_df["longitude"],
        errors="coerce"
    )

    map_df = map_df.dropna(
        subset=[
            "latitude",
            "longitude"
        ]
    ).copy()

    if map_df.empty:
        return None

    if "project_name" not in map_df.columns:
        map_df["project_name"] = (
            map_df["ulb"]
        )

    if "division" not in map_df.columns:
        map_df["division"] = (
            "Not Available"
        )

    map_df["project_name"] = (
        map_df["project_name"]
        .fillna(map_df["ulb"])
        .astype(str)
    )

    map_df["ulb"] = (
        map_df["ulb"]
        .fillna("Not Available")
        .astype(str)
    )

    map_df["division"] = (
        map_df["division"]
        .fillna("Not Available")
        .astype(str)
    )

    map_df[
        "seating_capacity_display"
    ] = (
        map_df[
            "seating_capacity_clean"
        ]
        .fillna("Not Available")
        .astype(str)
    )

    map_figure = go.Figure()

    map_figure.add_trace(
        go.Scattermap(
            lat=map_df["latitude"],
            lon=map_df["longitude"],
            mode="markers",

            marker=dict(
                size=10,
                color="#DC2626",
                opacity=0.92
            ),

            customdata=map_df[
                [
                    "project_name",
                    "ulb",
                    "division",
                    "seating_capacity_display"
                ]
            ].to_numpy(),

            hovertemplate=(
                "<b>%{customdata[0]}</b><br>"
                "ULB: %{customdata[1]}<br>"
                "Division: %{customdata[2]}<br>"
                "Seating Capacity: "
                "%{customdata[3]} seater"
                "<extra></extra>"
            )
        )
    )

    map_figure.update_layout(
        # height=190,
        height = chart_height,

        margin=dict(
            l=0,
            r=0,
            t=0,
            b=0
        ),

        map=dict(
            style="open-street-map",

            center=dict(
                lat=float(
                    map_df[
                        "latitude"
                    ].mean()
                ),
                lon=float(
                    map_df[
                        "longitude"
                    ].mean()
                )
            ),

            zoom=5.4
        ),

        showlegend=False,

        paper_bgcolor=(
            "rgba(0,0,0,0)"
        ),

        plot_bgcolor=(
            "rgba(0,0,0,0)"
        )
    )

    return map_figure

@st.cache_data(
    max_entries=10,
    show_spinner=False
)
def create_small_map_with_points(
    coordinate_records,
    map_modified_time
):
    """
    Creates the small dashboard map with static
    red points. The points are baked into the
    image and therefore have no hover or click.
    """

    image_path = Path(
        CHHATTISGARH_MAP_IMAGE
    )

    if not image_path.exists():
        return None

    with Image.open(image_path) as source_image:
        map_image = source_image.convert(
            "RGBA"
        )

    image_width = map_image.width
    image_height = map_image.height

    # Use the same positioning boundaries as
    # the large interactive image map.
    map_left = image_width * 0.12
    map_right = image_width * 0.85
    map_top = image_height * 0.05
    map_bottom = image_height * 0.95

    longitude_min = 80.20
    longitude_max = 84.40

    latitude_min = 17.75
    latitude_max = 24.10

    drawing_context = ImageDraw.Draw(
        map_image
    )

    # Control the red-point size here.
    point_radius = max(
        3,
        round(
            min(
                image_width,
                image_height
            )
            * 0.008
        )
    )

    for latitude, longitude in (
        coordinate_records
    ):
        try:
            latitude = float(latitude)
            longitude = float(longitude)
        except (
            TypeError,
            ValueError
        ):
            continue

        if not (
            latitude_min
            <= latitude
            <= latitude_max
        ):
            continue

        if not (
            longitude_min
            <= longitude
            <= longitude_max
        ):
            continue

        point_x = (
            map_left
            +
            (
                (
                    longitude
                    - longitude_min
                )
                /
                (
                    longitude_max
                    - longitude_min
                )
            )
            *
            (
                map_right
                - map_left
            )
        )

        point_y = (
            map_top
            +
            (
                (
                    latitude_max
                    - latitude
                )
                /
                (
                    latitude_max
                    - latitude_min
                )
            )
            *
            (
                map_bottom
                - map_top
            )
        )

        drawing_context.ellipse(
            [
                (
                    point_x
                    - point_radius,
                    point_y
                    - point_radius
                ),
                (
                    point_x
                    + point_radius,
                    point_y
                    + point_radius
                )
            ],
            fill=(
                255,
                31,
                55,
                255
            ),
            outline=(
                255,
                255,
                255,
                255
            ),
            width=1
        )

    output_buffer = BytesIO()

    map_image.save(
        output_buffer,
        format="PNG"
    )

    output_buffer.seek(0)

    return output_buffer.getvalue()

def create_interactive_image_map(
    project_df,
    chart_height=650
):
    image_path = Path(
        CHHATTISGARH_MAP_IMAGE
    )

    if not image_path.exists():
        return None

    required_columns = {
        "latitude",
        "longitude",
        "ulb",
        "division",
        "seating_capacity_clean"
    }

    if not required_columns.issubset(
        project_df.columns
    ):
        return None

    map_df = project_df.copy()

    map_df["latitude"] = pd.to_numeric(
        map_df["latitude"],
        errors="coerce"
    )

    map_df["longitude"] = pd.to_numeric(
        map_df["longitude"],
        errors="coerce"
    )

    map_df = map_df[
        map_df["latitude"].between(
            17,
            25,
            inclusive="both"
        )
        &
        map_df["longitude"].between(
            79,
            85,
            inclusive="both"
        )
    ].copy()

    if map_df.empty:
        return None

    with Image.open(image_path) as map_image:
        background_image = map_image.copy()
        image_width = background_image.width
        image_height = background_image.height

    # Approximate visible Chhattisgarh area inside the PNG.
    # Adjust these four percentages only if markers
    # need minor positional correction.
    map_left = image_width * 0.12
    map_right = image_width * 0.85
    map_top = image_height * 0.05
    map_bottom = image_height * 0.95

    # Geographic bounds used to position points
    # over the Chhattisgarh shape.
    longitude_min = 80.20
    longitude_max = 84.40
    latitude_min = 17.75
    latitude_max = 24.10

    map_df["map_x"] = (
        map_left
        +
        (
            (
                map_df["longitude"]
                - longitude_min
            )
            /
            (
                longitude_max
                - longitude_min
            )
        )
        *
        (
            map_right
            - map_left
        )
    )

    map_df["map_y"] = (
        map_top
        +
        (
            (
                latitude_max
                - map_df["latitude"]
            )
            /
            (
                latitude_max
                - latitude_min
            )
        )
        *
        (
            map_bottom
            - map_top
        )
    )

    if "project_name" not in map_df.columns:
        map_df["project_name"] = map_df["ulb"]

    project_name = (
        map_df["project_name"]
        .fillna("")
        .astype(str)
        .str.strip()
    )

    map_df["project_display"] = project_name.where(
        project_name.ne(""),
        map_df["ulb"].fillna("Not Available")
    )

    map_df["ulb_display"] = (
        map_df["ulb"]
        .fillna("Not Available")
        .astype(str)
    )

    map_df["division_display"] = (
        map_df["division"]
        .fillna("Not Available")
        .astype(str)
    )

    map_df["capacity_display"] = (
        pd.to_numeric(
            map_df["seating_capacity_clean"],
            errors="coerce"
        )
        .apply(
            lambda value: (
                f"{value:g}"
                if pd.notna(value)
                else "Not Available"
            )
        )
    )

    map_figure = go.Figure()

    # Keep the supplied PNG as the background.
    map_figure.add_layout_image(
        dict(
            source=background_image,
            xref="x",
            yref="y",
            x=0,
            y=0,
            sizex=image_width,
            sizey=image_height,
            xanchor="left",
            yanchor="top",
            sizing="stretch",
            opacity=1,
            layer="below"
        )
    )

    # Add interactive markers over the red locations.
    map_figure.add_trace(
        go.Scatter(
            x=map_df["map_x"],
            y=map_df["map_y"],
            mode="markers",

            marker=dict(
                size=11,
                color="#FF1F37",
                opacity=1,
                line=dict(
                    color="#FFFFFF",
                    width=2
                )
            ),

            customdata=map_df[
                [
                    "project_display",
                    "ulb_display",
                    "division_display",
                    "capacity_display",
                    "latitude",
                    "longitude"
                ]
            ].to_numpy(),

            hovertemplate=(
                "<b>%{customdata[0]}</b><br>"
                "ULB: %{customdata[1]}<br>"
                "Division: %{customdata[2]}<br>"
                "Seating Capacity: "
                "%{customdata[3]} Seater<br>"
                # "Latitude: %{customdata[4]:.6f}<br>"
                # "Longitude: %{customdata[5]:.6f}"
                "<extra></extra>"
            )
        )
    )

    map_figure.update_xaxes(
        range=[
            0,
            image_width
        ],
        visible=False,
        fixedrange=True
    )

    map_figure.update_yaxes(
        range=[
            image_height,
            0
        ],
        visible=False,
        fixedrange=True,
        scaleanchor="x",
        scaleratio=1
    )

    map_figure.update_layout(
        height=chart_height,
        clickmode="event+select",
        hovermode="closest",
        margin=dict(
            l=0,
            r=0,
            t=0,
            b=0
        ),

        showlegend=False,

        hoverlabel=dict(
            bgcolor="#FFFFFF",
            bordercolor="#0B4778",
            font=dict(
                color="#2E2E38",
                size=13
            )
        ),

        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)"
    )

    return map_figure

@st.cache_data(
    max_entries=50,
    show_spinner=False
)
def get_file_base64(
    file_path,
    modified_time
):
    path = Path(file_path)

    return base64.b64encode(
        path.read_bytes()
    ).decode("utf-8")

def show_nalanda_ai_assistant():
    apply_dashboard_background()

    header_left, header_right = st.columns(
        [5,1],
        gap = "small",
        vertical_alignment = "center"
    )

    with header_left:
        st.title("Nalanda AI Assistant")

    with header_right:
        if st.button(
            "← Dashboard",
            key="close_nalanda_ai_assistant",
            width = "stretch"
        ):
            st.session_state["show_nalanda_ai_assistant"] = False
            st.rerun()

    st.write(
        "Ask questions about project progress, financial details, "
        "project delays, and recovery plans."
    )

    with st.expander("Example questions"):
        st.markdown(
            """
-What is the physical progress of Janjgir Naila?
-What is the expenditure of Janjgir Naila?
-Why is Janjgir Naila delayed?
-Show all delayed projects
            """
        )

    if "nalanda_chat_history" not in st.session_state:
        st.session_state["nalanda_chat_history"] = []

    for message in st.session_state["nalanda_chat_history"]:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])

    user_question = st.chat_input(
        "Ask a question about Nalanda projects",
        key = "nalanda_agent_chat_input"
    )

    if user_question:
        st.session_state["nalanda_chat_history"].append({
            "role": "user",
            "content": user_question
        })

        with st.chat_message("user"):
            st.markdown(user_question)

        with st.chat_message("assistant"):
            with st.spinner(
                "Searching Nalanda project data..."
            ):
                try:
                    result = run_agent(user_question)
                    answer = format_agent_response(result)

                except Exception as error:
                    answer = (
                        "I could not process the question. "
                        f"Technical details: {error}"
                    )

            st.markdown(answer)

        st.session_state["nalanda_chat_history"].append({
            "role": "assistant",
            "content": answer
        })

    if st.session_state["nalanda_chat_history"]:
        if st.button(
            "Clear conversation",
            key = "clear_nalanda_chat"
        ):
            st.session_state["nalanda_chat_history"] = []
            st.rerun()

def show_dashboard_home():
    dashboard_started_at = time.perf_counter()
    # if st.session_state.get(
    #     "show_nalanda_ai_assistant",
    #     False
    # ):
    #     show_nalanda_ai_assistant()
    #     return
    
    apply_dashboard_background()
    data_file_modified_time = os.path.getmtime(
        DATA_FILE
    )

    raw_df = load_and_merge_data(
        data_file_modified_time
    )
    project_data_loaded_at = time.perf_counter()
    print(
        "[performance] dashboard project data loaded: "
        f"{project_data_loaded_at - dashboard_started_at:.3f}s "
        f"({len(raw_df)} rows)"
    )
    
    st.session_state[
        "nalanda_map_data"
    ] = raw_df.copy()
    
    if (
        "project_table_dialog_open"
        not in st.session_state
    ):
        st.session_state[
            "project_table_dialog_open"
        ] = False

    pdf_data_path = Path(PDF_FILE)
    pdf_modified_time_ns = (
        pdf_data_path.stat().st_mtime_ns
        if pdf_data_path.exists()
        else None
    )
    pdf_df = load_pdf_data(pdf_modified_time_ns)
    pdf_data_loaded_at = time.perf_counter()
    print(
        "[performance] dashboard PDF data loaded: "
        f"{pdf_data_loaded_at - project_data_loaded_at:.3f}s "
        f"({len(pdf_df)} rows)"
    )

    selected_project = st.session_state.get(
        "selected_project"
    )

    filter_defaults = {
        "division_filter": None,
        "ulb_type_filter": None,
        "ulb_filter": None,
        "capacity_filter": None,
        "project_status_filter": None,
        "tender_status_filter": None
    }
    
    for filter_key in filter_defaults:
        if (
            st.session_state.get(
                filter_key
            )
            == "All"
        ):
            st.session_state[
                filter_key
            ] = None

    for key, default_value in (
        filter_defaults.items()
    ):
        if key not in st.session_state:
            st.session_state[
                key
            ] = default_value

    selected_division = st.session_state.get(
        "selected_project_division"
    )

    selected_capacity = st.session_state.get(
        "selected_project_capacity"
    )

    if (
        selected_project is not None
        and selected_division is not None
        and selected_capacity is not None
    ):
        project_capacity = pd.to_numeric(
            raw_df["seating_capacity_clean"],
            errors="coerce"
        )

        project_match = raw_df[
            (
                raw_df["ulb"]
                .fillna("")
                .astype(str)
                .str.strip()
                .str.casefold()
                == str(selected_project)
                .strip()
                .casefold()
            )
            &
            (
                raw_df["division"]
                .fillna("")
                .astype(str)
                .str.strip()
                .str.casefold()
                == str(selected_division)
                .strip()
                .casefold()
            )
            &
            (
                project_capacity
                == float(selected_capacity)
            )
        ].copy()

        if project_match.empty:
            st.error(
                "The selected project was not found."
            )

            if st.button(
                "Return to Dashboard",
                key="missing_project_back"
            ):
                st.session_state[
                    "selected_project"
                ] = None

                st.session_state[
                    "selected_project_division"
                ] = None

                st.session_state[
                    "selected_project_capacity"
                ] = None

                st.rerun()

        else:
            show_project_detail(
                project_match,
                pdf_df
            )

        return

    reopen_previous_table = (
        st.session_state.pop(
            "reopen_previous_table",
            False
        )
    )

    if reopen_previous_table:
        return_state = (
            st.session_state.get(
                "project_return_state",
                {}
            )
            or {}
        )

        table_context = (
            return_state.get(
                "active_project_table_context"
            )
        )

        if table_context is not None:
            return_title = (
                table_context.get(
                    "title"
                )
            )

            return_table_df = (
                table_context.get(
                    "table_df"
                )
            )

            if (
                return_title
                and isinstance(
                    return_table_df,
                    pd.DataFrame
                )
            ):
                show_kpi_table(
                    title=return_title,
                    table_df=return_table_df.copy()
                )

                st.session_state.pop(
                    "project_return_state",
                    None
                )

                return
        
    pending_tender_table = (
        st.session_state.pop(
            "pending_tender_table",
            None
        )
    )

    if pending_tender_table is not None:
        pending_title = (
            pending_tender_table.get(
                "title"
            )
        )

        pending_table_df = (
            pending_tender_table.get(
                "table_df"
            )
        )

        if (
            pending_title
            and isinstance(
                pending_table_df,
                pd.DataFrame
            )
        ):
            show_kpi_table(
                title=pending_title,
                table_df=pending_table_df
            )

    banner_image_url = "app/static/Designer_4.png"

    cg_logo_image_url = "app/static/cg_logo.webp"

    # ==========================================
    # SHARED DASHBOARD COLUMN LAYOUT
    # ==========================================

    LEFT_PANEL_RATIO = 1
    RIGHT_PANEL_RATIO = 6
    DASHBOARD_COLUMN_GAP = "small"

    division_options = sorted(
        raw_df["division"]
        .dropna()
        .astype(str)
        .unique()
        .tolist()
    )

    pending_division = st.session_state.pop(
        "pending_division_filter",
        None
    )

    if pending_division is not None:
        st.session_state["division_filter"] = (
            pending_division
        )
    pending_project_status = (
        st.session_state.pop(
            "pending_project_status_filter",
            None
        )
    )

    if pending_project_status is not None:
        st.session_state[
            "project_status_filter"
        ] = pending_project_status


    pending_tender_status = (
        st.session_state.pop(
            "pending_tender_status_filter",
            None
        )
    )

    if pending_tender_status is not None:
        st.session_state[
            "tender_status_filter"
        ] = pending_tender_status

    selected_division_value = st.session_state.get(
        "division_filter",
        "All"
    )

    division_filtered_df = raw_df.copy()

    if selected_division_value is not None:
        division_filtered_df = division_filtered_df[
            division_filtered_df["division"]
            == selected_division_value
        ]

    ulb_type_options = sorted(
        division_filtered_df["ulb_type"]
        .dropna()
        .astype(str)
        .str.strip()
        .loc[
            lambda values: (
                values.ne("")
                & values.str.casefold().ne(
                    "not mapped"
                )
            )
        ]
        .unique()
        .tolist()
    )

    selected_ulb_type_value = st.session_state.get(
        "ulb_type_filter",
        "All"
    )

    type_filtered_df = division_filtered_df.copy()

    if selected_ulb_type_value not in (None, "All"):
        type_filtered_df = type_filtered_df[
            type_filtered_df["ulb_type"]
            == selected_ulb_type_value
        ]

    ulb_options = sorted(
        type_filtered_df["ulb"]
        .dropna()
        .astype(str)
        .str.strip()
        .unique()
        .tolist()
    )

    capacity_options = sorted(
        type_filtered_df[
            "seating_capacity_clean"
        ]
        .dropna()
        .astype(int)
        .unique()
        .tolist()
    )


    # ==========================================
    # FILTER PANEL AND DASHBOARD PANEL
    # ==========================================

    filter_panel, dashboard_panel = st.columns(
        [
            LEFT_PANEL_RATIO,
            RIGHT_PANEL_RATIO
        ],
        gap=DASHBOARD_COLUMN_GAP,
        vertical_alignment="top"
    )

    # ==========================================
    # FILTER PANEL
    # ==========================================

    with filter_panel:
        with st.container(
            border=True,
            height=862,
            key="dashboard_filter_panel"
        ):
            # KEEP ACCOUNT SEPARATOR OUTSIDE THE FORM


            if st.button(
                "👤",
                key="open_account_center",
                help="My Account",
                width="content"
            ):
                show_account_center(
                    project_insights_manager=(
                        render_project_insights_admin_manager
                    ),
                    projects_df=raw_df.copy()
                )
            st.markdown(
                (
                    '<div class="'
                    'filter-account-separator">'
                    '</div>'
                ),
                unsafe_allow_html=True
            )
            (
                filter_title_column,
                filter_reset_column
            ) = st.columns(
                [1.55, 0.85],
                gap="small",
                vertical_alignment="center"
            )

            with filter_title_column:
                st.markdown(
                    (
                        '<div class="filter-title">'
                        'FILTERS'
                        '</div>'
                    ),
                    unsafe_allow_html=True
                )

            with filter_reset_column:
                st.button(
                    "Reset",
                    key="compact_reset",
                    width="stretch",
                    on_click=reset_dashboard_filters
                )
            

            # ADD THE FORM HERE
            selected_division = st.selectbox(
                "Division",
                options=division_options,
                index=None,
                placeholder="Select Division",
                key="division_filter"
            )

            selected_ulb_type = st.selectbox(
                "ULB Type",
                options=ulb_type_options,
                index=None,
                placeholder="Select ULB Type",
                key="ulb_type_filter"
            )

            selected_ulb = st.selectbox(
                "Project / ULB",
                options=ulb_options,
                index=None,
                placeholder="Select Project / ULB",
                key="ulb_filter"
            )

            selected_capacity = st.selectbox(
                "Seating Capacity",
                options=capacity_options,
                index=None,
                placeholder="Select Capacity",
                key="capacity_filter"
            )

            selected_project_status = st.selectbox(
                "Project Status",
                options=[
                    "Completed",
                    "On Time",
                    "Delayed",
                    "Not Started"
                ],
                index=None,
                placeholder="Select Project Status",
                key="project_status_filter"
            )

            selected_tender_status = st.selectbox(
                "Tender Status",
                options=[
                    "Tender Floated",
                    "Tender Not Floated"
                ],
                index=None,
                placeholder="Select Tender Status",
                key="tender_status_filter"
            )

                # apply_filters = (
                #     st.form_submit_button(
                #         "Apply Filters",
                #         type="primary",
                #         width="stretch"
                #     )
                # )



    # ==========================================
    # APPLY FILTERS
    # ==========================================

    df = raw_df.copy()

    if selected_division is not None:
        df = df[
            df["division"]
            == selected_division
        ]

    if selected_ulb_type is not None:
        df = df[
            df["ulb_type"]
            == selected_ulb_type
        ]

    if selected_ulb is not None:
        df = df[
            df["ulb"]
            == selected_ulb
        ]

    if selected_capacity is not None:
        df = df[
            df["seating_capacity_clean"]
            == int(selected_capacity)
        ]
        
    if selected_project_status is not None:
        df = df[
            df["dashboard_status"]
            == selected_project_status
        ]

    if selected_tender_status is not None:
        df = df[
            df["dashboard_tender_status"]
            == selected_tender_status
        ]
    if df.empty:
        st.warning(
            "No projects match the selected filters. "
            "Use Reset Filters to display all projects."
        )

    # ==========================================
    # KPI CALCULATIONS
    # ==========================================

    progress = df[
        "progress_percent_clean"
    ].fillna(0)

    completed_df = df[
        df["dashboard_status"]
        == "Completed"
    ]

    on_time_df = df[
        df["dashboard_status"]
        == "On Time"
    ]

    delayed_df = df[
        df["dashboard_status"]
        == "Delayed"
    ]

    not_started_df = df[
        df["dashboard_status"]
        == "Not Started"
    ]

    sanctioned_projects = len(df)

    not_started_count = len(
        not_started_df
    )

    in_progress_df = df[
        df["project_completion_status"]
        .fillna("")
        .astype(str)
        .str.strip()
        .str.contains(
            "In Progress",
            case=False,
            na=False,
            regex=False
        )
    ]

    in_progress_count = len(
        in_progress_df
    )

    total_capacity = int(
        df["seating_capacity_clean"]
        .fillna(0)
        .sum()
    )
    
    # ==========================================
    # TENDER STATUS CALCULATIONS
    # ==========================================

    tender_floated_df = df[
        df["dashboard_tender_status"]
        == "Tender Floated"
    ].copy()

    tender_not_floated_df = df[
        df["dashboard_tender_status"]
        == "Tender Not Floated"
    ].copy()

    tender_floated_count = len(
        tender_floated_df
    )

    tender_not_floated_count = len(
        tender_not_floated_df
    )

    tender_total = len(df)

    tender_floated_percent = (
        round(
            tender_floated_count
            / tender_total
            * 100,
            1
        )
        if tender_total > 0
        else 0
    )

    tender_not_floated_percent = (
        round(
            tender_not_floated_count
            / tender_total
            * 100,
            1
        )
        if tender_total > 0
        else 0
    )

    tender_status_df = pd.DataFrame(
        {
            "Tender Status": [
                "Tender Floated",
                "Tender Not Floated"
            ],
            "Projects": [
                tender_floated_count,
                tender_not_floated_count
            ]
        }
    )

    # ==========================================
    # FINANCIAL CALCULATIONS
    # ==========================================

    sanctioned_amount_lakhs = pd.to_numeric(
        df["sanctioned_amount_lakhs"],
        errors="coerce"
    ).fillna(0).sum()

    released_amount_lakhs = pd.to_numeric(
        df["amount_issued_lakhs"],
        errors="coerce"
    ).fillna(0).sum()

    unreleased_amount_lakhs = max(
        sanctioned_amount_lakhs
        - released_amount_lakhs,
        0
    )

    sanctioned_amount_crore = (
        sanctioned_amount_lakhs / 100
    )

    released_amount_crore = (
        released_amount_lakhs / 100
    )
    
    spent_amount_lakhs = pd.to_numeric(
        df["spent_amount_lakhs"],
        errors="coerce"
    ).fillna(0).sum()

    spent_amount_crore = (
        spent_amount_lakhs / 100
    )
    
    released_percentage = (
        (
            released_amount_crore
            / sanctioned_amount_crore
        )
        * 100
        if sanctioned_amount_crore > 0
        else 0.0
    )

    expenditure_percentage = (
        (
            spent_amount_crore
            / sanctioned_amount_crore
        )
        * 100
        if sanctioned_amount_crore > 0
        else 0.0
    )

    unreleased_amount_crore = (
        unreleased_amount_lakhs / 100
    )
    

    # Total card must come after total_projects is calculated

    # with filter_panel:

    #     st.markdown(
    #         f"""
    #         <div class="filter-total-card">
    #             <div>Total Projects</div>
    #             <strong>{total_projects}</strong>
    #         </div>
    #         """,
    #         unsafe_allow_html=True
    #     )

    with dashboard_panel:
        st.markdown(
            (
                '<div class="dashboard-banner-combined">'

                f'<img class="dashboard-banner-picture" '
                f'src="{banner_image_url}" '
                'alt="Nalanda Parisar banner">'

                f'<img class="dashboard-cg-logo" '
                f'src="{cg_logo_image_url}" '
                'alt="Chhattisgarh logo">'

                '<div class="dashboard-banner-government-text">'

                '<div class="dashboard-banner-main-title">'
                'NALANDA PARISAR'
                '</div>'

                '<div class="dashboard-banner-department">'
                '<span>URBAN ADMINISTRATION &amp;</span>'
                '<span>DEVELOPMENT DEPARTMENT</span>'
                '</div>'

                '<div class="dashboard-banner-government">'
                'Government of CHHATTISGARH'
                '</div>'

                '</div>'

                '</div>'
            ),
            unsafe_allow_html=True
        )

        k1, k2, k3, k4, k5 = st.columns(5)

        render_kpi_button(
            k1,
            sanctioned_projects,
            "Sanctioned Projects",
            "kpi_total",
            df
        )

        render_kpi_button(
            k2,
            len(completed_df),
            "Completed",
            "kpi_completed",
            completed_df
        )

        render_kpi_button(
            k3,
            in_progress_count,
            "In Progress",
            "kpi_ongoing",
            in_progress_df
        )

        render_kpi_button(
            k4,
            len(not_started_df),
            "Not Started",
            "kpi_not_started",
            not_started_df
        )

        render_kpi_button(
            k5,
            len(delayed_df),
            "Delayed",
            "kpi_delayed",
            delayed_df
        )
        top_dashboard_panel_height = 250
    
        
        graph_version = st.session_state.get(
            "dashboard_graph_version",
            0
        )
        
        tender_graph_version = int(
            st.session_state.get(
                "tender_graph_version",
                0
            )
        )
        # ==========================================
        # MIDDLE ROW
        # PROJECT LIST + TENDER STATUS
        # ==========================================
        with st.container(
            key="dashboard_middle_row"
        ):
            (
                finance_panel,
                tender_panel,
                map_panel
            ) = st.columns(
                [
                    1.50,
                    1.50,
                    0.72
                ],
                gap="small",
                vertical_alignment="top"
            )

        # ------------------------------------------
        # PROJECT LIST
        # ------------------------------------------

        with finance_panel:
            with st.container(
                border=True,
                height=top_dashboard_panel_height,
                key="financial_progress_panel"
            ):                
                financial_title_column, financial_button_column = (
                    st.columns(
                        [4.2, 1.3],
                        gap="small",
                        vertical_alignment="center"
                    )
                )

                with financial_title_column:
                    st.markdown(
                        (
                            '<div class="panel-title">'
                            'FINANCIAL PROGRESS'
                            '</div>'
                        ),
                        unsafe_allow_html=True
                    )

                with financial_button_column:
                    finance_details = df[
                        [
                            "division",
                            "ulb",
                            "seating_capacity_clean",
                            "financial_year",
                            "sanctioned_amount_lakhs",
                            "amount_issued_lakhs",
                            "spent_amount_lakhs",
                            "unreleased_amount"
                        ]
                    ].copy()

                    if st.button(
                        "View Details",
                        key="view_financial_details",
                        width="stretch"
                    ):
                        show_finance_table(
                            finance_details
                        )

                def format_finance_percentage(
                    percentage_value
                ):
                    percentage_number = float(
                        percentage_value
                    )

                    if percentage_number.is_integer():
                        return f"{percentage_number:.0f}%"

                    return f"{percentage_number:.2f}%"

                finance_chart_df = pd.DataFrame(
                    {
                        "Category": [
                            "Sanctioned",
                            "Released",
                            "Expenditure"
                        ],
                        "Amount": [
                            sanctioned_amount_crore,
                            released_amount_crore,
                            spent_amount_crore
                        ],
                        "Percentage": [
                            100.00,
                            released_percentage,
                            expenditure_percentage
                        ]
                    }
                )
                
                finance_chart_df[
                    "Display Label"
                ] = finance_chart_df.apply(
                    lambda row: (
                        f"₹ {float(row['Amount']):,.2f} Cr "
                        f"({format_finance_percentage(row['Percentage'])})"
                    ),
                    axis=1
                )

                finance_colors = {
                    "Sanctioned": "#FFE600",
                    "Released": "#505054",
                    "Expenditure": "#878383"
                }

                finance_figure = px.bar(
                    finance_chart_df,
                    x="Amount",
                    y="Category",
                    orientation="h",
                    color="Category",
                    color_discrete_map=finance_colors,
                    text="Display Label",
                    custom_data=[
                        "Category",
                        "Amount",
                        "Percentage"
                    ]
                )

                finance_figure.update_traces(
                    texttemplate="%{text}",
                    textposition="outside",
                    cliponaxis=False,
                    marker_line_width=0,
                    textfont=dict(
                        size=13,
                        color="#2E2E38",
                        family="Arial"
                    ),
                    hovertemplate=(
                        "<b>%{customdata[0]}</b><br>"
                        "Amount: ₹ %{customdata[1]:,.2f} Cr<br>"
                        "Percentage of Sanctioned Amount: "
                        "%{customdata.2f}%"
                        "<extra></extra>"
                    )
                )

                maximum_finance_amount = max(
                    sanctioned_amount_crore,
                    released_amount_crore,
                    spent_amount_crore,
                    1
                )

                finance_figure.update_layout(
                    height=150,
                    margin=dict(
                        l=5,
                        r=15,
                        t=0,
                        b=0
                    ),
                    showlegend=False,
                    xaxis=dict(
                        visible=False,
                        range=[
                            0,
                            maximum_finance_amount * 1.60
                        ]
                    ),
                    yaxis=dict(
                        title=None,
                        categoryorder="array",
                        categoryarray=[
                            "Expenditure",
                            "Released",
                            "Sanctioned"
                        ],
                        tickfont=dict(
                            size=14,
                            color="#667085",
                            family="Arial Black"
                        )
                    ),
                    bargap=0.30,
                    plot_bgcolor="rgba(0,0,0,0)",
                    paper_bgcolor="rgba(0,0,0,0)"
                )

                st.plotly_chart(
                    finance_figure,
                    width="stretch",
                    key="financial_progress_chart",
                    config={
                        "displayModeBar": False,
                        "scrollZoom": False,
                        "responsive": True
                    }
                )

        # ------------------------------------------
        # TENDER STATUS
        # ------------------------------------------

        with tender_panel:
            with st.container(
                border=True,
                height=top_dashboard_panel_height,
                key="tender_status_panel"
            ):
                st.markdown(
                    (
                        '<div class="panel-title">'
                        'TENDER STATUS'
                        '</div>'
                    ),
                    unsafe_allow_html=True
                )
                def build_tender_project_list(
                    tender_project_df,
                    number_of_columns=3
                ):
                    if tender_project_df.empty:
                        return "No projects"

                    project_names = (
                        tender_project_df["ulb"]
                        .fillna("")
                        .astype(str)
                        .str.strip()
                    )

                    project_names = list(
                        dict.fromkeys(
                            project_name
                            for project_name in project_names
                            if project_name
                        )
                    )

                    if not project_names:
                        return "No projects"

                    number_of_columns = max(
                        int(number_of_columns),
                        1
                    )

                    rows_per_column = (
                        len(project_names)
                        + number_of_columns
                        - 1
                    ) // number_of_columns

                    project_columns = []

                    for column_index in range(
                        number_of_columns
                    ):
                        column_start = (
                            column_index
                            * rows_per_column
                        )

                        column_end = (
                            column_start
                            + rows_per_column
                        )

                        project_columns.append(
                            project_names[
                                column_start:column_end
                            ]
                        )

                    # Width of each text column.
                    column_width = 18

                    hover_rows = []

                    for row_index in range(
                        rows_per_column
                    ):
                        row_values = []

                        for project_column in project_columns:
                            if row_index < len(
                                project_column
                            ):
                                project_name = (
                                    project_column[
                                        row_index
                                    ]
                                )

                                # Prevent one unusually long name
                                # from breaking the hover layout.
                                if len(project_name) > 16:
                                    project_name = (
                                        project_name[:15]
                                        + "…"
                                    )

                                project_text = (
                                    f"• {project_name}"
                                )

                            else:
                                project_text = ""

                            row_values.append(
                                project_text.ljust(
                                    column_width
                                )
                            )

                        hover_rows.append(
                            "  ".join(row_values)
                        )

                    return "<br>".join(
                        hover_rows
                    )

                tender_floated_project_list = (
                    build_tender_project_list(
                        tender_floated_df,
                        number_of_columns=5
                    )
                )

                tender_not_floated_project_list = (
                    build_tender_project_list(
                        tender_not_floated_df,
                        number_of_columns=1
                    )
                )
                
                tender_floated_hover_text = (
                    "<b>Tender Floated</b><br>"
                    f"Projects: {tender_floated_count}<br><br>"
                    "<b>ULBs / Projects</b><br>"
                    f"{tender_floated_project_list}"
                )

                tender_not_floated_hover_text = (
                    "<b>Tender Not Floated</b><br>"
                    f"Projects: {tender_not_floated_count}<br><br>"
                    "<b>ULBs / Projects</b><br>"
                    f"{tender_not_floated_project_list}"
                )
                
                tender_status_df[
                    "Project List"
                ] = [
                    tender_floated_project_list,
                    tender_not_floated_project_list
                ]
                
                tender_figure = go.Figure()

                tender_figure.add_trace(
                    go.Bar(
                        name="Tender Status",

                        x=[
                            tender_floated_count,
                            tender_not_floated_count
                        ],

                        y=[
                            "Tender Floated",
                            "Tender Not Floated"
                        ],

                        orientation="h",

                        marker=dict(
                            color=[
                                "#FFE600",
                                "#505054"
                            ],
                            line=dict(
                                width=0
                            )
                        ),

                        text=[
                            tender_floated_count,
                            tender_not_floated_count
                        ],

                        textposition="outside",
                        cliponaxis=False,

                        customdata=[
                            ["Tender Floated"],
                            ["Tender Not Floated"]
                        ],

                        hovertext=[
                            tender_floated_hover_text,
                            tender_not_floated_hover_text
                        ],

                        hovertemplate=(
                            "%{hovertext}"
                            "<extra></extra>"
                        )
                    )
                )

                tender_figure.update_traces(
                    # hoverinfo="all",
                    # hoverlabel=dict(
                    #     bgcolor="#FFFFFF",
                    #     bordercolor="#0B4778",
                    #     font=dict(
                    #         color="#747480",
                    #         size=12,
                    #         family="Arial"
                    #     ),
                    #     align="left"
                    # ),
                    textfont=dict(
                        size=13,
                        color="#2E2E38",
                        family="Arial"
                    ),
                    selected=dict(
                        marker=dict(
                            opacity=1.0
                        )
                    ),
                    unselected=dict(
                        marker=dict(
                            opacity=0.72
                        )
                    )
                )
                
                tender_figure.update_layout(
                    height=160,
                    clickmode="event+select",
                    hovermode="closest",
                    hoverlabel=dict(
                        bgcolor="#FFFFFF",
                        bordercolor="#0B4778",
                        font=dict(
                            color="#747480",
                            size=10,
                            family="Courier New"
                        ),
                        align="left",
                        namelength=0
                    ),
                    margin=dict(
                        l=5,
                        r=40,
                        t=5,
                        b=5
                    ),

                    showlegend=False,

                    xaxis=dict(
                        visible=False,
                        fixedrange=True,
                        range=[
                            0,
                            max(
                                tender_total,
                                1
                            ) * 1.15
                        ]
                    ),

                    yaxis=dict(
                        title=None,
                        fixedrange=True,
                        categoryorder="array",
                        categoryarray=[
                            "Tender Not Floated",
                            "Tender Floated"
                        ],
                        tickfont=dict(
                            size=14,
                            color="#667085",
                            family="Arial Black"
                        ),
                        automargin=True
                    ),

                    bargap=0.30,

                    plot_bgcolor="rgba(0,0,0,0)",
                    paper_bgcolor="rgba(0,0,0,0)"
                )
                
                # tender_figure = px.bar(
                #     tender_status_df,
                #     x="Projects",
                #     y="Tender Status",
                #     orientation="h",
                #     color="Tender Status",
                #     color_discrete_map={
                #         "Tender Floated": "#FFE600",
                #         "Tender Not Floated": "#2E2E38"
                #     },
                #     text="Projects",
                #     custom_data=[
                #         "Tender Status",
                #         "Project List"
                #     ]
                # )

                # tender_figure.update_traces(
                #     customdata=[
                #         [
                #             "Tender Floated",
                #             tender_floated_project_list
                #         ]
                #     ],
                #     hovertemplate=(
                #         "<b>%{customdata[0]}</b><br>"
                #         "Projects: %{x}<br><br>"
                #         "<b>ULBs / Projects</b><br>"
                #         "%{customdata[1]}"
                #         "<extra></extra>"
                #     ),
                #     selector=dict(
                #         name="Tender Floated"
                #     )
                # )

                # tender_figure.update_traces(
                #     customdata=[
                #         [
                #             "Tender Not Floated",
                #             tender_not_floated_project_list
                #         ]
                #     ],
                #     hovertemplate=(
                #         "<b>%{customdata[0]}</b><br>"
                #         "Projects: %{x}<br><br>"
                #         "<b>ULBs / Projects</b><br>"
                #         "%{customdata[1]}"
                #         "<extra></extra>"
                #     ),
                #     selector=dict(
                #         name="Tender Not Floated"
                #     )
                # )
                
                # tender_figure.update_traces(
                #     textposition="outside",
                #     cliponaxis=False,
                #     marker_line_width=0,
                #     selected=dict(
                #         marker=dict(
                #             opacity=1.0
                #         )
                #     ),
                #     unselected=dict(
                #         marker=dict(
                #             opacity=0.72
                #         )
                #     ),
                #     textfont=dict(
                #         size=13,
                #         color="#667085",
                #         family="Arial"
                #     )
                # )

                # tender_figure.update_layout(
                #     height=160,
                #     clickmode="event+select",
                #     hovermode="closest",
                #     margin=dict(
                #         l=5,
                #         r=40,
                #         t=5,
                #         b=5
                #     ),
                #     showlegend=False,
                #     xaxis=dict(
                #         visible=False,
                #         fixedrange=True,
                #         range=[
                #             0,
                #             max(
                #                 tender_total,
                #                 1
                #             ) * 1.15
                #         ]
                #     ),
                #     yaxis=dict(
                #         title=None,
                #         fixedrange=True,
                #         tickfont=dict(
                #             size=14,
                #             color="#667085",
                #             family="Arial Black"
                #         ),
                #         automargin=True
                #     ),
                #     plot_bgcolor="rgba(0,0,0,0)",
                #     paper_bgcolor="rgba(0,0,0,0)"
                # )

                tender_chart_event = st.plotly_chart(
                    tender_figure,
                    width="stretch",
                    key=(
                        "tender_status_graph_three_columns_"
                        + str(tender_graph_version)
                    ),
                    on_select="rerun",
                    selection_mode="points",
                    config={
                        "displayModeBar": False,
                        "scrollZoom": False,
                        "responsive": True
                    }
                )


                selected_tender_points = [] 
                if tender_chart_event is not None: 
                    selected_tender_points = list( 
                        tender_chart_event.selection.points
                ) 
                if selected_tender_points: 
                    selected_point = ( 
                        selected_tender_points[0] 
                ) 
                    selected_custom_data = ( 
                        selected_point.get( 
                            "customdata", 
                            []
                        )
                    ) 
                    selected_tender_status = "" 
                    if selected_custom_data: 
                        selected_tender_status = str( 
                            selected_custom_data[0] 
                        ).strip() 
                        
                    if not selected_tender_status: 
                        selected_tender_status = str( 
                            selected_point.get( 
                                "y", 
                                "" 
                            ) 
                        ).strip() 
                    
                    if ( 
                        selected_tender_status 
                        == "Tender Floated" 
                    ): 
                        st.session_state[ 
                            "pending_tender_table" 
                        ] = { 
                            "title": "Tender Floated", 
                            "table_df": ( 
                                tender_floated_df.copy() 
                            ) 
                        } 
                        
                        st.session_state[ 
                            "tender_graph_version" 
                        ] = tender_graph_version + 1 
                        
                        st.rerun() 
                        
                    elif ( 
                        selected_tender_status 
                        == "Tender Not Floated" 
                    ): 
                        st.session_state[ 
                            "pending_tender_table" 
                        ] = { 
                            "title": "Tender Not Floated", 
                            "table_df": ( 
                                tender_not_floated_df.copy() 
                            ) 
                        } 
                        
                        st.session_state[ 
                            "tender_graph_version" 
                        ] = tender_graph_version + 1 
                        
                        st.rerun()
                        
        # ------------------------------------------
        # CHHATTISGARH MAP
        # ------------------------------------------
        small_map_coordinate_df = (
            raw_df[
                [
                    "latitude",
                    "longitude"
                ]
            ]
            .copy()
        )

        small_map_coordinate_df[
            "latitude"
        ] = pd.to_numeric(
            small_map_coordinate_df[
                "latitude"
            ],
            errors="coerce"
        )

        small_map_coordinate_df[
            "longitude"
        ] = pd.to_numeric(
            small_map_coordinate_df[
                "longitude"
            ],
            errors="coerce"
        )

        small_map_coordinate_df = (
            small_map_coordinate_df.dropna(
                subset=[
                    "latitude",
                    "longitude"
                ]
            )
        )

        small_map_coordinate_records = tuple(
            small_map_coordinate_df[
                [
                    "latitude",
                    "longitude"
                ]
            ].itertuples(
                index=False,
                name=None
            )
        )

        small_map_with_points = (
            create_small_map_with_points(
                coordinate_records=(
                    small_map_coordinate_records
                ),
                map_modified_time=(
                    os.path.getmtime(
                        CHHATTISGARH_MAP_IMAGE
                    )
                )
            )
        )

        with map_panel:
            with st.container(
                border=True,
                height=top_dashboard_panel_height,
                key="dashboard_map_panel"
            ):
                if st.button(
                    "About Nalanda Parisar",
                    key="open_about_nalanda_dialog",
                    help=(
                        "Open the large interactive map "
                        "and About section"
                    ),
                    width="stretch"
                ):
                    show_about_nalanda_dialog()

                # Image and transparent clickable button
                # are kept inside the same keyed container.
                with st.container(
                    key="clickable_dashboard_map"
                ):
                    if small_map_with_points is not None:
                        st.image(
                            small_map_with_points,
                            width="stretch"
                        )
                    else:
                        st.image(
                            CHHATTISGARH_MAP_IMAGE,
                            width="stretch"
                        )

                    if st.button(
                        "Open map",
                        key="open_about_from_map",
                        width="stretch"
                    ):
                        show_about_nalanda_dialog()
        # ==========================================
        # BOTTOM ROW
        # STATUS + FINANCE + MONITORING
        # ==========================================
        
        bottom_panel_height = 390
        
        project_graph_panel, alerts_panel = (
            st.columns(
                [2.15, 1],
                gap="small",
                vertical_alignment="top"
            )
        )


        # ------------------------------------------
        # Project PROGRESS
        # ------------------------------------------

        with project_graph_panel:

            with st.container(
                border=True,
                height=bottom_panel_height,
                key="sanctioned_project_status_panel"
            ):
                if selected_division is None:
                    graph_title = (
                        "DIVISION-WISE SANCTIONED PROJECT STATUS"
                    )

                    graph_group_column = "division"
                    graph_x_title = "Division"

                else:
                    graph_title = (
                        f"{selected_division.upper()} "
                        "ULB-WISE SANCTIONED PROJECT STATUS"
                    )

                    graph_group_column = "ulb"
                    graph_x_title = "ULB"

                st.markdown(
                    (
                        '<div class="panel-title">'
                        f'{graph_title}'
                        '</div>'
                    ),
                    unsafe_allow_html=True
                )

                sanctioned_status_df = df[
                    [
                        graph_group_column,
                        "dashboard_status"
                    ]
                ].copy()

                sanctioned_status_df[
                    "Display Status"
                ] = (
                    sanctioned_status_df[
                        "dashboard_status"
                    ]
                    .fillna("Not Started")
                    .replace(
                        {
                            "Status Not Available": (
                                "Not Started"
                            ),
                            "Not Available": (
                                "Not Started"
                            ),
                            "": "Not Started",
                            "-": "Not Started"
                        }
                    )
                )

                status_order = [
                    "Completed",
                    "On Time",
                    "Delayed",
                    "Not Started"
                ]

                status_colors = {
                    "Completed": "#2A9D8F",
                    "On Time": "#F4C95D",
                    "Delayed": "#E07A5F",
                    "Not Started": "#A3ADB9"
                }

                stacked_status_df = (
                    sanctioned_status_df
                    .groupby(
                        [
                            graph_group_column,
                            "Display Status"
                        ],
                        as_index=False
                    )
                    .size()
                    .rename(
                        columns={
                            "size": "Projects"
                        }
                    )
                )

                all_graph_groups = (
                    sanctioned_status_df[
                        graph_group_column
                    ]
                    .dropna()
                    .astype(str)
                    .unique()
                    .tolist()
                )

                complete_status_index = (
                    pd.MultiIndex.from_product(
                        [
                            all_graph_groups,
                            status_order
                        ],
                        names=[
                            graph_group_column,
                            "Display Status"
                        ]
                    )
                )

                stacked_status_df = (
                    stacked_status_df
                    .set_index(
                        [
                            graph_group_column,
                            "Display Status"
                        ]
                    )
                    .reindex(
                        complete_status_index,
                        fill_value=0
                    )
                    .reset_index()
                )

                sanctioned_totals_df = (
                    sanctioned_status_df
                    .groupby(
                        graph_group_column,
                        as_index=False
                    )
                    .size()
                    .rename(
                        columns={
                            "size": "Total Sanctioned"
                        }
                    )
                )

                stacked_status_df = (
                    stacked_status_df.merge(
                        sanctioned_totals_df,
                        on=graph_group_column,
                        how="left"
                    )
                )

                group_order = (
                    sanctioned_totals_df
                    .sort_values(
                        "Total Sanctioned",
                        ascending=False
                    )[
                        graph_group_column
                    ]
                    .astype(str)
                    .tolist()
                )

                sanctioned_figure = px.bar(
                    stacked_status_df,
                    x=graph_group_column,
                    y="Projects",
                    color="Display Status",
                    color_discrete_map=status_colors,
                    category_orders={
                        graph_group_column: group_order,
                        "Display Status": status_order
                    },
                    custom_data=[
                        graph_group_column,
                        "Display Status",
                        "Total Sanctioned"
                    ],
                    text="Projects"
                )

                sanctioned_figure.update_traces(
                    texttemplate="%{y}",
                    textposition="inside",
                    insidetextanchor="middle",
                    textangle=0,
                    textfont=dict(
                        color="#1A1A20",
                        size=12,
                        family="Arial"
                    ),

                    marker_line_color="#FFFFFF",
                    marker_line_width=0,

                    hovertemplate=(
                        f"<b>{graph_x_title}: "
                        "%{customdata[0]}</b><br>"
                        "Status: %{customdata[1]}<br>"
                        "Projects: %{y}<br>"
                        "Total Sanctioned: "
                        "%{customdata[2]}"
                        "<extra></extra>"
                    )
                )

                for _, total_row in (
                    sanctioned_totals_df.iterrows()
                ):
                    sanctioned_figure.add_annotation(
                        x=total_row[
                            graph_group_column
                        ],
                        y=total_row[
                            "Total Sanctioned"
                        ],
                        text=(
                            "Total: "
                            + str(
                                int(
                                    total_row[
                                        "Total Sanctioned"
                                    ]
                                )
                            )
                        ),
                        showarrow=False,
                        yshift=14,
                        font=dict(
                            size=12,
                            color="#0B3C6F",
                            family="Arial"
                        )
                    )

                maximum_total = (
                    sanctioned_totals_df[
                        "Total Sanctioned"
                    ].max()
                    if not sanctioned_totals_df.empty
                    else 1
                )

                sanctioned_figure.update_layout(
                    height=300,
                    margin=dict(
                        l=10,
                        r=10,
                        t=30,
                        b=45
                    ),
                    barmode="stack",
                    clickmode="event+select",
                    legend=dict(
                        title=None,
                        orientation="h",
                        y=1.14,
                        x=0.5,
                        xanchor="center",
                        font=dict(
                            size=12,
                            color="#475467",
                            family="Arial"
                        )
                    ),
                    xaxis=dict(
                        title=None,
                        tickangle=(
                            -20
                            if selected_division is not None
                            else 0
                        ),
                        tickfont=dict(
                            size=12,
                            color="#667085",
                            family="Arial Black"
                        ),
                        automargin=True
                    ),
                    yaxis=dict(
                        title="Number of Projects",
                        title_font=dict(
                            size=13,
                            color="#667085",
                            family="Arial"
                        ),
                        tickfont=dict(
                            size=11,
                            color="#7A8496",
                            family="Arial"
                        ),
                        range=[
                            0,
                            max(
                                maximum_total * 1.28,
                                2
                            )
                        ],
                        dtick=1,
                        gridcolor="#EDF0F4",
                        zeroline=False
                    ),
                    uniformtext=dict(
                        minsize=9,
                        mode="show"
                    ),
                    plot_bgcolor="rgba(0,0,0,0)",
                    paper_bgcolor="rgba(0,0,0,0)"
                )

                sanctioned_event = st.plotly_chart(
                    sanctioned_figure,
                    width="stretch",
                    key=(
                        "sanctioned_status_graph_"
                        + safe_folder_name(
                            selected_division
                        )
                        + "_"
                        + safe_folder_name(
                            selected_project_status
                        )
                        + "_"
                        + str(graph_version)
                    ),
                    on_select="rerun",
                    selection_mode="points",
                    config={
                        "displayModeBar": False,
                        "scrollZoom": False
                    }
                )

                selected_status_points = (
                    sanctioned_event.selection.points
                )

                if selected_status_points:
                    selected_point = (
                        selected_status_points[0]
                    )

                    customdata = selected_point.get(
                        "customdata",
                        []
                    )

                    if len(customdata) >= 2:
                        clicked_group = str(
                            customdata[0]
                        ).strip()

                        clicked_display_status = str(
                            customdata[1]
                        ).strip()

                        actual_status = {
                            "Completed": "Completed",
                            "On Time": "On Time",
                            "Delayed": "Delayed",
                            "Not Started": "Not Started"
                        }.get(
                            clicked_display_status
                        )

                        if selected_division is None:
                            st.session_state[
                                "pending_division_filter"
                            ] = clicked_group

                            if actual_status is not None:
                                st.session_state[
                                    "pending_project_status_filter"
                                ] = actual_status

                            st.rerun()

                        else:
                            project_candidates = df[
                                (
                                    df["ulb"]
                                    .fillna("")
                                    .astype(str)
                                    .str.strip()
                                    .str.casefold()
                                    == clicked_group.casefold()
                                )
                            ].copy()

                            if actual_status is not None:
                                project_candidates = (
                                    project_candidates[
                                        project_candidates[
                                            "dashboard_status"
                                        ]
                                        == actual_status
                                    ]
                                )

                            project_candidates = (
                                project_candidates.drop_duplicates(
                                    subset=[
                                        "division",
                                        "ulb",
                                        "seating_capacity_clean"
                                    ]
                                )
                            )

                            if len(project_candidates) == 1:
                                selected_project_row = (
                                    project_candidates.iloc[0]
                                )

                                open_project(
                                    ulb=selected_project_row[
                                        "ulb"
                                    ],
                                    division=selected_project_row[
                                        "division"
                                    ],
                                    capacity=selected_project_row[
                                        "seating_capacity_clean"
                                    ],
                                    source="graph"
                                )

                            elif len(project_candidates) > 1:
                                st.session_state[
                                    "ulb_filter"
                                ] = clicked_group

                                if actual_status is not None:
                                    st.session_state[
                                        "project_status_filter"
                                    ] = actual_status

                                st.warning(
                                    "This ULB contains multiple "
                                    "projects. Select the required "
                                    "seating capacity from the filter."
                                )

                                st.rerun()

                            else:
                                st.warning(
                                    "No matching project was found "
                                    "for the selected ULB and status."
                                )
                        
    
        # ==========================================
        # PROJECT INSIGHTS CALCULATIONS
        # ==========================================

        tender_completion_column = (
            get_tender_completion_column(
                df
            )
        )

        completion_alerts_df = pd.DataFrame()

        if tender_completion_column is not None:
            completion_alerts_df = df.copy()

            completion_alerts_df[
                "completion_date_parsed"
            ] = pd.to_datetime(
                completion_alerts_df[
                    tender_completion_column
                ],
                errors="coerce",
                dayfirst=True
            )

            today_date = (
                pd.Timestamp.now()
                .normalize()
            )

            completion_alerts_df[
                "days_remaining"
            ] = (
                completion_alerts_df[
                    "completion_date_parsed"
                ]
                - today_date
            ).dt.days

            completion_alerts_df = (
                completion_alerts_df[
                    completion_alerts_df[
                        "completion_date_parsed"
                    ].notna()
                    &
                    completion_alerts_df[
                        "days_remaining"
                    ].ge(0)
                    &
                    completion_alerts_df[
                        "dashboard_status"
                    ].ne("Completed")
                ]
                .sort_values(
                    by=[
                        "days_remaining",
                        "completion_date_parsed"
                    ],
                    ascending=[
                        True,
                        True
                    ]
                )
                .drop_duplicates(
                    subset=[
                        "division",
                        "ulb",
                        "seating_capacity_clean"
                    ]
                )
                .head(5)
                .copy()
            )
            
        

        admin_completion_alerts_df = (
            apply_project_insight_order(
                projects_df=df,
                insight_type="Completion Alerts"
            )
        )

        if admin_completion_alerts_df is not None:
            completion_alerts_df = (
                admin_completion_alerts_df.copy()
            )

            completion_alerts_df[
                "completion_date_parsed"
            ] = pd.to_datetime(
                completion_alerts_df[
                    tender_completion_column
                ],
                errors="coerce",
                dayfirst=True
            )

            today_date = (
                pd.Timestamp.now().normalize()
            )

            completion_alerts_df[
                "days_remaining"
            ] = (
                completion_alerts_df[
                    "completion_date_parsed"
                ]
                - today_date
            ).dt.days

        performance_df = df.copy()

        performance_df[
            "time_spent_percent_value"
        ] = performance_df[
            "time_spent"
        ].apply(
            extract_percent_value
        )

        performance_df[
            "physical_progress_value"
        ] = pd.to_numeric(
            performance_df[
                "progress_percent_clean"
            ],
            errors="coerce"
        )

        performance_df = performance_df[
            performance_df[
                "time_spent_percent_value"
            ].notna()
            &
            performance_df[
                "physical_progress_value"
            ].notna()
        ].copy()

        performance_df[
            "performance_gap"
        ] = (
            performance_df[
                "time_spent_percent_value"
            ]
            - performance_df[
                "physical_progress_value"
            ]
        )

        st.session_state[
            "project_insights_performance_df"
        ] = performance_df.copy()

        performance_df = (
            performance_df
            .drop_duplicates(
                subset=[
                    "division",
                    "ulb",
                    "seating_capacity_clean"
                ]
            )
        )

        automatic_best_performing_df = (
            performance_df
            .sort_values(
                by="performance_gap",
                ascending=True
            )
            .head(5)
            .copy()
        )

        admin_best_performing_df = (
            apply_project_insight_order(
                projects_df=performance_df,
                insight_type="Best Performing"
            )
        )

        if admin_best_performing_df is None:
            best_performing_df = (
                automatic_best_performing_df
            )
        else:
            best_performing_df = (
                admin_best_performing_df
            )

        automatic_worst_performing_df = (
            performance_df
            .sort_values(
                by="performance_gap",
                ascending=False
            )
            .head(5)
            .copy()
        )

        admin_worst_performing_df = (
            apply_project_insight_order(
                projects_df=performance_df,
                insight_type="Worst Performing"
            )
        )

        if admin_worst_performing_df is None:
            worst_performing_df = (
                automatic_worst_performing_df
            )
        else:
            worst_performing_df = (
                admin_worst_performing_df
            )

        with alerts_panel:
            render_project_insights(
                completion_alerts_df=completion_alerts_df,
                best_performing_df=best_performing_df,
                worst_performing_df=worst_performing_df,
                performance_df=performance_df,
                tender_completion_column=(
                    tender_completion_column
                ),
                bottom_panel_height=(
                    bottom_panel_height
                )
            )

    show_floating_nalanda_chatbot()

    # Photo extraction used to block the first dashboard render. Start it only
    # after the dashboard content is ready, and let it run outside Streamlit's
    # script thread.
    start_pdf_image_extraction(raw_df)
    dashboard_finished_at = time.perf_counter()
    print(
        "[performance] dashboard render completed: "
        f"total={dashboard_finished_at - dashboard_started_at:.3f}s, "
        f"after_data_load={dashboard_finished_at - pdf_data_loaded_at:.3f}s"
    )
