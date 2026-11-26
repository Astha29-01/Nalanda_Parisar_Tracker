import re

from .data_service import get_all_ulbs
from .tools import (
    get_project_details,
    get_physical_progress,
    get_expenditure,
    get_financial_status,
    get_delay_details,
    get_delayed_projects
)


def remove_capacity(ulb):
    """Remove seating capacity from a ULB value."""
    return re.sub(r"\s+\d+\s*$", "", str(ulb)).strip()


def detect_ulb(user_query):
    """Detect ULB name from the user's question."""
    query = user_query.lower().strip()
    ulbs = get_all_ulbs()

    # Check complete value first, such as "Raipur 1000"
    sorted_ulbs = sorted(
        ulbs,
        key=lambda value: len(str(value)),
        reverse=True
    )

    for ulb in sorted_ulbs:
        normalized_ulb = "".join(str(ulb).split()).lower()

        if normalized_ulb in query:
            return str(ulb).strip()

    # Check name without seating capacity
    for ulb in sorted_ulbs:
        name = remove_capacity(ulb)

        if name.lower() in query:
            return name

    return None


def detect_intent(user_query):
    query = " ".join(user_query.lower().strip().split())

    delayed_project_phrases = [
        "delayed projects",
        "delay projects",
        "all delayed",
        "which projects are delayed",
        "what projects are delayed",
        "any project is delayed",
        "any projects are delayed",
        "show delayed",
        "list delayed"
    ]

    financial_summary_phrases = [
        "financial",
        "sanction",
        "sanctioned",
        "amount issued",
        "issued amount",
        "fund issued",
        "released amount",
        "utilization",
        "financial progress"
    ]

    expenditure_phrases = ["expenditure", "amount spent", "spent amount"]

    progress_phrases = [
        "physical progress",
        "progress percentage",
        "work progress",
        "progress",
        "percentage completed",
        "completion percentage"
    ]

    delay_phrases = [
        "delay reason",
        "reason for delay",
        "why delayed",
        "why is",
        "recovery plan",
        "backup plan",
        "completion plan",
        "delay"
    ]

    if any(phrase in query for phrase in delayed_project_phrases):
        return "delayed_projects"

    if any(phrase in query for phrase in financial_summary_phrases):
        return "financial_status"

    if any(phrase in query for phrase in expenditure_phrases):
        return "expenditure"

    if any(phrase in query for phrase in progress_phrases):
        return "physical_progress"

    if any(phrase in query for phrase in delay_phrases):
        return "delay_details"

    return "project_details"


def detect_financial_fields(user_query):
    """Return only financial fields named in the question, if any."""
    query = " ".join(user_query.lower().strip().split())
    requested = []

    if "sanction" in query:
        requested.append("sanction_amount_lakh")
    if any(term in query for term in ["issued", "released", "release"]):
        requested.append("amount_issued_lakh")
    if any(term in query for term in ["expenditure", "amount spent", "spent amount"]):
        requested.append("expenditure_lakh")
    if any(term in query for term in ["utilization", "utilisation"]):
        requested.append("fund_utilization_percent")

    # "financial status/summary" requests all metrics unless a specific
    # subset was explicitly named.
    return requested or None


def get_conversation_response(user_query):
    """Handle greetings and common website-help questions conversationally."""
    query = " ".join(user_query.lower().strip().split())
    simple_query = re.sub(r"[^a-z0-9 ]", "", query).strip()

    if simple_query in {
        "hi", "hello", "hey", "hi there", "hello there", "hey there",
        "good morning", "good afternoon", "good evening",
        "hi nalanda", "hello nalanda", "hey nalanda"
    }:
        return "Hi! I’m the Nalanda Assistant. I can answer project questions or help you find your way around the dashboard. What would you like to do?"

    if any(phrase in simple_query for phrase in ["how are you", "how are things"]):
        return "I’m doing well, thanks for asking! I’m ready to help with Nalanda projects or show you around the dashboard. What can I help you find?"

    if any(phrase in simple_query for phrase in ["thank you", "thanks", "thx"]):
        return "You’re welcome! If you need anything else, just ask."

    if any(phrase in simple_query for phrase in ["who are you", "what are you", "your name"]):
        return "I’m the Nalanda Assistant. I can look up project progress, financial figures, delays, and recovery plans, and help you navigate the website."

    if any(phrase in simple_query for phrase in ["help", "what can you do", "how can you help"]):
        return (
            "I can help you with:\n"
            "• Project progress, expenditure, sanctioned and issued amounts\n"
            "• Delay reasons, recovery plans, and delayed project lists\n"
            "• Finding dashboard sections or opening Dashboard, Admin, and Users pages\n\n"
            "Try: ‘Show the issued amount for Janjgir Naila’ or ‘Where can I find Project Insights?’"
        )

    edit_data_phrases = [
        "edit data", "edit the data", "update data", "update the data",
        "change data", "change the data", "modify data", "modify the data",
        "edit project information", "update project information",
    ]
    if any(phrase in simple_query for phrase in edit_data_phrases):
        return (
            "Only administrators can change project data. To check details, open "
            "the Dashboard, scroll to Project Insights or the project cards, and "
            "use the filters to find a project. Tell me its ULB name if you want "
            "me to look up its details."
        )

    if any(phrase in simple_query for phrase in [
        "check project details", "view project details", "see project details",
        "find project details", "check the project details",
        "particular project details", "specific project details",
        "how to check a particular project", "how to check particular project",
        "how to check a specific project", "how to view a particular project",
        "how to find a specific project",
    ]):
        return (
            "Open the Dashboard and scroll to Project Insights or the project "
            "cards. Use the filters near the project list to narrow the results. "
            "You can also tell me the ULB name and I’ll look up its details."
        )

    if any(phrase in simple_query for phrase in [
        "project insights", "division wise", "division-wise", "charts",
        "filters", "project list", "find a project", "where can i find",
        "how do i use", "how to use", "website", "webpage",
        "navigation", "navigate the dashboard"
    ]):
        return (
            "You can find project charts, division-wise status, filters, and project cards on the Dashboard. "
            "Use the page’s scroll bar to move between sections; use the filters near the project list to narrow results. "
            "Tell me which section or project you’re looking for and I’ll point you to it."
        )

    return None


def run_agent(user_query):
    """Process the user's question and call the relevant tool."""
    if not user_query or not user_query.strip():
        return {
            "success": False,
            "message": "Please enter a question."
        }

    intent = detect_intent(user_query)

    # Keep conversational turns from being mistaken for missing ULB queries.
    if intent == "project_details" and not detect_ulb(user_query):
        reply = get_conversation_response(user_query)
        if reply:
            return {"success": True, "type": "conversation", "response": reply}

        return {
            "success": True,
            "type": "conversation",
            "response": (
                "I can help with Nalanda project data and guide you around the website. "
                "For project details, include a ULB name, such as ‘What is the progress of Janjgir Naila?’"
            )
        }

    # This request doesn't require a specific ULB
    if intent == "delayed_projects":
        return get_delayed_projects()

    detected_ulb = detect_ulb(user_query)

    if not detected_ulb:
        return {
            "success": False,
            "message": (
                "I couldn't identify the ULB. "
                "Please mention the ULB name and, if needed, "
                "its seating capacity."
            )
        }

    if intent == "physical_progress":
        return get_physical_progress(detected_ulb)

    if intent == "expenditure":
        return get_expenditure(detected_ulb)

    if intent == "financial_status":
        return get_financial_status(
            detected_ulb,
            requested_fields=detect_financial_fields(user_query)
        )

    if intent == "delay_details":
        return get_delay_details(detected_ulb)

    return get_project_details(detected_ulb)
