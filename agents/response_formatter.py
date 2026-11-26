def format_agent_response(result):
    if not result.get("success"):
        return result.get("message", "Unable to find the requested information.")

    result_type = result.get("type")

    if result_type == "conversation":
        return result.get("response", "How can I help you?")

    if result_type == "delayed_projects":
        projects = result.get("projects", [])

        if not projects:
            return "No delayed projects were found."

        lines = [
            f"Found {len(projects)} delayed project(s):"
        ]

        for index, project in enumerate(projects, start=1):
            lines.append(f"{index}. {project}")

        return "\n".join(lines)

    if result_type == "physical_progress":
        return "\n".join(
            record.get("physical_progress", "Not available")
            for record in result.get("records", [])
        ) or "Physical progress is not available."

    if result_type == "expenditure":
        return "\n".join(
            f"Expenditure: ₹{record.get('expenditure_lakh', 'Not available')} lakh"
            for record in result.get("records", [])
        ) or "Expenditure is not available."

    if result_type == "financial_status":
        field_labels = {
            "sanction_amount_lakh": "Sanctioned amount",
            "amount_issued_lakh": "Amount issued",
            "expenditure_lakh": "Expenditure",
            "fund_utilization_percent": "Fund utilization"
        }
        lines = []
        for record in result.get("records", []):
            for field, label in field_labels.items():
                if field in record:
                    suffix = " lakh" if field.endswith("_lakh") else ""
                    lines.append(f"{label}: {record[field]}{suffix}")
        return "\n".join(lines) or "Financial details are not available."

    if result_type == "delay_details":
        lines = []

        for record in result.get("records", []):
            lines.append(
                f"{record['ulb']}\n"
                f"Status: {record['project_status']}\n"
                f"Delay reason: {record['delay_reason']}\n"
                f"Recovery plan: {record['recovery_plan']}"
            )

        return "\n\n".join(lines)

    records = result.get("records", [])

    if not records:
        return "No matching project was found."

    lines = [] 
    for record in records:
        project_lines = []

        for field, value in record.items():
            if value is not None and str(value).strip() not in ["", "nan"]:
                project_lines.append(f"{field}: {value}")

        lines.append("\n".join(project_lines))

    return "\n\n".join(lines)

    
