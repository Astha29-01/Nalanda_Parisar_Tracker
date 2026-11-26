import pandas as pd
from .data_service import load_projects


ULB_COLUMN = "ULB with Seating capacity"
PROGRESS_COLUMN = "Work status (at present)\nin %"
STATUS_COLUMN = "Project completion status"
SANCTION_COLUMN = "Sanction Amount\n (in Lakh)"
ISSUED_COLUMN = "Amount Issued \n(in Lakh)"
EXPENDITURE_COLUMN = "Expenditure Amount\n(in Lakh)"
REASON_COLUMN = "Reason(s)"
BACKUP_PLAN_COLUMN = "Backup Plan / Work Completion Plan"
DELAY_REASON_COLUMN = "Lattitude"
RECOVERY_PLAN_COLUMN = "Longitude"

def clean_values(value):
    """Convert empty Excel values into readable text."""

    if pd.isna(value):
        return "Not available"

    value = str(value).strip()

    if value in {"", "-","nan", "None"}:
        return "Not available"

    return value

def get_project_details(ulb_name):
    """Return all matching records for a ULB."""

    df = load_projects()

    results = df[
        df[ULB_COLUMN]
        .astype(str)
        .str.contains(
            str(ulb_name).strip(),
            case = False,
            na = False,
            regex=False
        )
    ]

    if results.empty:
        return{
            "success": False,
            "message": f"No ULB found matching'{ulb_name}'."
        }

    return{
        "success": True,
        "records": results.to_dict(orient="records")
    }


def get_physical_progress(ulb_name):
    """Return only physical progress for matching ULBs."""

    result = get_project_details(ulb_name)

    if not result["success"]:
        return result

    answers = []

    for record in result["records"]:
        progress = record.get(PROGRESS_COLUMN)

        if isinstance(progress, (int, float)) and not pd.isna(progress):
            progress = f"{progress * 100:.2f}%"
        else:
            progress = clean_values(progress)

        answers.append({"physical_progress": progress})

    return {
        "success": True,
        "type": "physical_progress",
        "records": answers
    }



def get_expenditure(ulb_name):
    """Return only expenditure for matching ULBs."""
    result = get_project_details(ulb_name)

    if not result["success"]:
        return result

    return {
        "success": True,
        "type": "expenditure",
        "records": [
            {"expenditure_lakh": clean_values(record.get(EXPENDITURE_COLUMN))}
            for record in result["records"]
        ]
    }


def get_financial_status(ulb_name, requested_fields=None):
    """Return requested financial fields, or the full summary by default."""

    result = get_project_details(ulb_name)

    if not result["success"]:
        return result

    answers = []

    for record in result["records"]:
        sanctioned = record.get(SANCTION_COLUMN)
        issued = record.get(ISSUED_COLUMN)
        expenditure = record.get(EXPENDITURE_COLUMN)

        utilization = None

        try:
            issued_number = float(issued)
            expenditure_number = float(expenditure)

            if issued_number > 0:
                utilization = round(
                    expenditure_number / issued_number * 100,
                    2
                )

        except (TypeError, ValueError):
            utilization = None

        fields = {
            "sanction_amount_lakh": clean_values(sanctioned),
            "amount_issued_lakh": clean_values(issued),
            "expenditure_lakh": clean_values(expenditure),
            "fund_utilization_percent": (
                f"{utilization}%" if utilization is not None else "Not Available"
            )
        }
        if requested_fields is not None:
            fields = {key: value for key, value in fields.items() if key in requested_fields}
        answers.append(fields)

    return {
        "success": True,
        "type": "financial_status",
        "records": answers
    }


def get_delay_details(ulb_name):
    """Return delay status, reasons and recovery plan."""

    result = get_project_details(ulb_name)

    if not result["success"]:
        return result

    answers = []

    for record in result["records"]:
        answers.append({
            "ulb": clean_values(record.get(ULB_COLUMN)),
            "project_status": clean_values(record.get(STATUS_COLUMN)),
            "delay_reason": clean_values(
                record.get(DELAY_REASON_COLUMN)
            ),
            "recovery_plan": clean_values(
                record.get(RECOVERY_PLAN_COLUMN)
            ),
            "expected_completion": clean_values(
                record.get(REASON_COLUMN)
            )
        })

    return {
        "success": True,
        "type": "delay_details",
        "records": answers
    }


def get_delayed_projects():
    """Return names of projects whose work plan marks them delayed."""

    df = load_projects()

    delayed= df[
        df[BACKUP_PLAN_COLUMN]
        .astype(str)
        .str.contains(
            "Delayed",
            case=False,
            na=False,
            regex=False
        )
    ]

    if delayed.empty:
        return{
            "success": True,
            "type": "delayed_projects",
            "count": 0,
            "projects": [],
            "message": "No delayed projects were found."
        }

    project_names = (
        delayed[ULB_COLUMN]
        .dropna()
        .astype(str)
        .str.strip()
        .drop_duplicates()
        .tolist()
    )

    return {
        "success": True,
        "type": "delayed_projects",
        "count": len(project_names),
        "projects": project_names,
        "message": f"Found {len(project_names)} delayed projects."
    }
