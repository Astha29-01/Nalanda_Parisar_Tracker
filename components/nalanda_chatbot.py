import streamlit as st
import json
import random

from agents.nalanda_agent import run_agent
from agents.chat_service import explain_ollama_error, generate_chat_reply
from agents.response_formatter import format_agent_response

def apply_chatbot_css():
    st.markdown(
        """
        <style>
        /*
        The chatbot container is fixed to the bottom-right corner.
        The key used in st.container() creates this Streamlit class.
        */
        .st-key-nalanda_floating_chatbot {
            position: fixed !important;
            right: 24px !important;
            bottom: 24px !important;
            z-index: 999999 !important;
            width: 570px !important;
            max-width: calc(100vw - 32px) !important;
            min-width: 0 !important;
            box-sizing: border-box !important;
        }

        .st-key-nalanda_floating_chatbot > div,
        .st-key-nalanda_floating_chatbot [data-testid="stVerticalBlock"],
        .st-key-nalanda_chat_panel {
            width: 100% !important;
            max-width: 570px !important;
            min-width: 0 !important;
            box-sizing: border-box !important;
        }

        /*
        Chatbot panel
        */
        .st-key-nalanda_chat_panel {
            background: #ffffff !important;
            background-image: none !important;
            backdrop-filter: none !important;
            -webkit-backdrop-filter: none !important;
            border: 1px solid rgba(15, 23, 42, 0.12);
            border-radius: 22px;
            box-shadow: 
                0 18px 50px rgba(15, 23, 42, 0.22),
                6px 15px 15px rgba(15, 23, 42, 0.10);
            overflow: hidden;
            height: min(740px, calc(100dvh - 48px));
            max-height: calc(100dvh - 48px);
            padding: 0;
            width: 100%;
            box-sizing: border-box;
            display: flex;
            flex-direction: column;
            isolation: isolate;
        }

        .st-key-nalanda_chat_header,
        .st-key-nalanda_chat_header [data-testid="stVerticalBlock"],
        .st-key-nalanda_chat_header [data-testid="stHorizontalBlock"],
        .st-key-nalanda_chat_header [data-testid="stColumn"] {
            background: #111827 !important;
            border-radius: 20px 20px 0 0;
            gap: 0 !important;
            min-height: 78px;
            flex: 0 0 auto;
        }

        .st-key-nalanda_chat_form [data-testid="stHorizontalBlock"] {
            background: #ffffff !important;
            border-radius: 0 !important;
            min-height: 0 !important;
        }

        /*
        Black chatbot header similar to the screenshot.
        */
        .nalanda-chat-header {
            background: #111827;
            color: #ffffff;
            padding: 16px 18px;
            border-radius: 0;
            display: flex;
            align-items: center;
            justify-content: space-between;
            min-height: 78px;
            box-sizing: border-box;
        }

        .nalanda-chat-header-left {
            display: flex;
            align-items: center;
            gap: 11px;
        }

        .nalanda-chat-header-icon {
            width: 37px;
            height: 37px;
            border-radius: 50%;
            background: #ffffff;
            color: #166534;
            display: flex;
            align-items: center;
            justify-content: center;
            font-size: 20px;
        }

        .nalanda-chat-header-title {
            font-size: 16px;
            font-weight: 700;
            line-height: 1.2;
        }

        .nalanda-chat-header-status {
            color: #bbf7d0;
            font-size: 11px;
            margin-top: 3px;
        }

        /*
        Assistant introductory message
        */
        .nalanda-welcome-message {
            background: #f3f6fc;
            color: #1e293b;
            margin: 14px 24px 8px 76px;
            padding: 18px 22px;
            border-radius: 28px;
            font-size: 16px;
            line-height: 1.55;
        }

        /*
        Conversation area
        */
        .st-key-nalanda_messages {
            background: #ffffff !important;
            backdrop-filter: none !important;
            -webkit-backdrop-filter: none !important;
            padding: 4px 18px 12px 18px;
            max-height: min(460px, calc(100dvh - 330px));
            overflow-y: auto;
            flex: 1 1 auto;
        }

        /*
        Tighten Streamlit chat-message spacing.
        */
        .st-key-nalanda_messages [data-testid="stChatMessage"] {
            background: #ffffff !important;
            backdrop-filter: none !important;
            -webkit-backdrop-filter: none !important;
            padding: 8px 10px;
            margin-bottom: 7px;
            border-radius: 14px;
            font-size: 13px;
        }

        .st-key-nalanda_messages 
        [data-testid="stChatMessageContent"] p {
            font-size: 13px;
            line-height: 1.45;
            margin-bottom: 4px;
        }

        /*
        Form/input section.
        */
        .st-key-nalanda_chat_form {
            background: #ffffff !important;
            backdrop-filter: none !important;
            -webkit-backdrop-filter: none !important;
            border-top: 1px solid #e2e8f0;
            padding: 14px 20px 18px 20px;
            margin-top: auto;
            flex: 0 0 auto;
        }

        .st-key-nalanda_chat_form 
        [data-testid="stTextInput"] input {
            border-radius: 24px;
            min-height: 50px;
            font-size: 15px;
        }

        .st-key-nalanda_chat_form 
        [data-testid="stFormSubmitButton"] button {
            width: 100%;
            min-width: 76px;
            min-height: 50px;
            border-radius: 24px;
            background: #166534;
            border: 1px solid #166534;
            color: white;
            font-weight: 650;
            white-space: nowrap;
        }

        .st-key-nalanda_chat_form 
        [data-testid="stFormSubmitButton"] button:hover {
            background: #14532d;
            border-color: #14532d;
            color: white;
        }

        /*
        Launcher button shown when the panel is closed.
        */
        .st-key-nalanda_chat_launcher {
            display: flex;
            justify-content: flex-end;
            align-items: flex-end;
            position: relative;
        }

        .st-key-nalanda_chat_launcher 
        [data-testid="stButton"] button {
            width: 64px;
            height: 64px;
            min-height: 64px;
            border-radius: 50%;
            padding: 0;
            border: 4px solid #dcfce7;
            background: #15803d;
            color: white;
            font-size: 27px;
            box-shadow: 0 8px 24px rgba(21, 128, 61, 0.35);
        }

        .st-key-nalanda_chat_launcher 
        [data-testid="stButton"] button:hover {
            background: #166534;
            border-color: #bbf7d0;
            color: white;
            transform: translateY(-2px);
        }

        /*
        The small introductory speech bubble beside the launcher.
        */
        .nalanda-launch-message {
            position: absolute;
            right: 74px;
            bottom: 5px;
            transform: translateY(38px);
            width: 215px;
            background: #ffffff;
            color: #1e293b;
            padding: 13px 34px 13px 15px;
            border-radius: 18px 18px 4px 18px;
            box-shadow: 0 8px 30px rgba(15, 23, 42, 0.18);
            font-size: 13px;
            line-height: 1.4;
            border: 1px solid rgba(15, 23, 42, 0.08);
            box-sizing: border-box;
        }

        .nalanda-launch-message::after {
            content: "×";
            position: absolute;
            top: 12px;
            right: -11px;
            width: 24px;
            height: 24px;
            border-radius: 50%;
            background: #343434;
            color: #ffffff;
            display: flex;
            align-items: center;
            justify-content: center;
            font-size: 20px;
            line-height: 1;
            font-weight: 400;
        }

        .nalanda-launch-message strong {
            color: #166534;
        }

        /*
        Close button in panel header.
        */
        .st-key-close_nalanda_chat button {
            border: none;
            background: transparent;
            color: #ffffff;
            font-size: 32px;
            padding: 0;
            min-height: 50px;
            width: 52px;
        }

        .st-key-close_nalanda_chat button:hover {
            background: rgba(255, 255, 255, 0.12);
            color: #ffffff;
        }

        /*
        Clear button.
        */
        .st-key-clear_nalanda_chat button {
            border: none;
            background: transparent;
            color: #64748b;
            font-size: 12px;
            padding: 2px 5px;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )

def initialize_chatbot_state():
    if "nalanda_chat_open" not in st.session_state:
        st.session_state["nalanda_chat_open"] = False

    if "nalanda_chat_history" not in st.session_state:
        st.session_state["nalanda_chat_history"] = []

    if "nalanda_chat_greeting_pending" not in st.session_state:
        st.session_state["nalanda_chat_greeting_pending"] = False


def generate_chat_opening_greeting():
    """Create a fresh welcome message when the user opens the assistant."""
    greeting_prompt = (
        "The user just opened the Nalanda project dashboard assistant. "
        "Write one short, natural, conversational greeting, as if welcoming "
        "a colleague. Keep it warm and lightly casual, not formal or scripted. "
        "Invite the user to ask whatever they need, but do not list dashboard "
        "features or claim to have checked project data. Vary the wording and "
        "opening from earlier greetings; do not copy sample phrases verbatim."
    )
    messages = [
        *st.session_state.get("nalanda_chat_history", [])[-6:],
        {"role": "user", "content": greeting_prompt},
    ]

    try:
        greeting = generate_chat_reply(messages)
    except Exception:
        greeting = ""

    if greeting:
        return greeting

    fallback_greetings = (
        "Hey there! What would you like to take a look at today?",
        "Good to see you! What’s on your mind?",
        "Hi! What can I help you find in the dashboard?",
        "Hello again! Which project are you curious about?",
        "Welcome! Where would you like to start?",
        "Hey! What should we look into together?",
        "Hi there! What brings you by today?",
        "Ready when you are—what would you like to explore?",
        "Hello! Is there something on the dashboard I can help with?",
        "Good day! What would you like to check today?",
        "Hey there! What would make your work easier right now?",
        "Welcome back! What would you like to ask?",
    )
    previous_greetings = {
        str(message.get("content", "")).strip()
        for message in st.session_state.get("nalanda_chat_history", [])
        if message.get("role") == "assistant"
    }
    available_greetings = [
        greeting
        for greeting in fallback_greetings
        if greeting not in previous_greetings
    ]
    return random.choice(available_greetings or fallback_greetings)

def process_chatbot_question(question, on_token=None):
    normalized = " ".join(question.lower().strip().split())
    navigation_phrases = {
        "dashboard": ["go to dashboard", "open dashboard", "show dashboard", "dashboard home", "go home", "take me to dashboard", "navigate to dashboard"],
        "admin": ["go to admin", "open admin", "admin dashboard", "admin page", "take me to admin", "navigate to admin"],
        "users": ["go to users", "open users", "users page", "user management", "take me to users", "navigate to users"]
    }

    for destination, phrases in navigation_phrases.items():
        if any(phrase in normalized for phrase in phrases):
            if destination in {"admin", "users"} and str(
                st.session_state.get("role", "")
            ).strip().casefold() != "admin":
                return (
                    "That page is only available to administrators. "
                    "I can still guide you around the Dashboard."
                ), None

            st.session_state["nalanda_chat_open"] = False
            return f"Opening {destination.title()}…", destination

    try:
        result = run_agent(question)
        if result.get("type") == "conversation":
            curated_response = result.get("response", "")
            if curated_response and "include a ULB name" not in curated_response:
                return curated_response, None

        verified_data = None
        if result.get("success") and result.get("type") != "conversation":
            context = result
            if result.get("type") == "project_details":
                safe_fields = {
                    "ULB with Seating capacity", "Division", "ULB Type",
                    "Administrative Sanction Date", "Sanction Amount\n (in Lakh)",
                    "Tender Date", "Work Order Date",
                    "Work Timeline (Including rainy Season)",
                    "Amount Issued \n(in Lakh)",
                    "Expenditure Amount\n(in Lakh)",
                    "Work status (at present)\nin %", "Time spent so far",
                    "Work status", "Project completion status", "Reason(s)",
                    "Backup Plan / Work Completion Plan", "Lattitude", "Longitude"
                }
                context = {
                    **result,
                    "records": [
                        {key: value for key, value in record.items() if key in safe_fields}
                        for record in result.get("records", [])
                    ]
                }
            verified_data = json.dumps(context, ensure_ascii=False, default=str)

        try:
            answer = generate_chat_reply(
                st.session_state.get("nalanda_chat_history", []),
                verified_data=verified_data,
                on_token=on_token,
            )
        except Exception as error:
            if verified_data:
                return (
                    format_agent_response(result)
                    + "\n\n"
                    + explain_ollama_error(error),
                    None
                )
            return explain_ollama_error(error), None

        if answer:
            return answer, None

        if result.get("type") == "conversation":
            return result.get(
                "response",
                "I can help you find project information or navigate the dashboard."
            ), None

        return format_agent_response(result), None

    except Exception as error:
        return (
            "I could not process that question. "
            f"Technical details: {error}"
        ), None

def show_chat_launcher():
    with st.container(key="nalanda_chat_launcher"):
        st.markdown(
            """
            <div class="nalanda-launch-message">
                Need project information?
                <strong>Ask Nalanda Assistant.</strong>
            </div>
            """,
            unsafe_allow_html=True
        )

        if st.button(
            "🤖",
            key="open_nalanda_chat",
            help="Open Nalanda AI Assistant"
        ):
            st.session_state["nalanda_chat_open"] = True
            st.session_state["nalanda_chat_greeting_pending"] = True
            st.rerun()

def show_chat_panel():
    with st.container(key="nalanda_chat_panel"):
        with st.container(key="nalanda_chat_header"):
            header_text, close_column = st.columns(
                [7, 1],
                vertical_alignment="center"
            )

            with header_text:
                st.markdown(
                    """
                    <div class="nalanda-chat-header">
                        <div class="nalanda-chat-header-left">
                            <div class="nalanda-chat-header-icon">
                                🔴
                            </div>
                            <div>
                                <div class="nalanda-chat-header-title">
                                    Nalanda AI Assistant
                                </div>
                                <div class="nalanda-chat-header-status">
                                    Project data assistant
                                </div>
                            </div>
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True
                )

            with close_column:
                with st.container(key="close_nalanda_chat"):
                    if st.button(
                        "⌄",
                        key="close_nalanda_chat_button",
                        help="Close assistant"
                    ):
                        chat_history = st.session_state.get(
                            "nalanda_chat_history",
                            []
                        )
                        if (
                            chat_history
                            and chat_history[-1].get("kind")
                            == "opening_greeting"
                        ):
                            chat_history.pop()

                        st.session_state["nalanda_chat_open"] = False
                        st.rerun()

        if st.session_state.get("nalanda_chat_greeting_pending", False):
            with st.spinner("Nalanda Assistant is preparing a greeting..."):
                greeting = generate_chat_opening_greeting()
            st.session_state["nalanda_chat_history"].append({
                "role": "assistant",
                "content": greeting,
                "kind": "opening_greeting",
            })
            st.session_state["nalanda_chat_greeting_pending"] = False

        with st.container(key="nalanda_messages"):
            for message in st.session_state["nalanda_chat_history"]:
                avatar = "👤" if message["role"] == "user" else "🏛️"

                with st.chat_message(
                    message["role"],
                    avatar=avatar
                ):
                    st.markdown(message["content"])

        with st.container(key="nalanda_chat_form"):
            with st.form(
                "nalanda_chat_question_form",
                clear_on_submit=True
            ):
                input_column, send_column = st.columns(
                    [4, 1.2],
                    vertical_alignment="bottom"
                )

                with input_column:
                    question = st.text_input(
                        "Question",
                        placeholder="Ask about a Nalanda project...",
                        label_visibility="collapsed"
                    )

                with send_column:
                    submitted = st.form_submit_button(
                        "Send",
                        width="stretch"
                    )

                if submitted:
                    cleaned_question = question.strip()

                    if cleaned_question:
                        st.session_state[
                            "nalanda_chat_history"
                        ].append({
                            "role": "user",
                            "content": cleaned_question
                        })

                        streamed_reply = []
                        response_placeholder = st.empty()

                        def display_reply_token(token):
                            streamed_reply.append(token)
                            response_placeholder.markdown("".join(streamed_reply))

                        with st.spinner("Nalanda Assistant is thinking..."):
                            answer, navigation_target = process_chatbot_question(
                                cleaned_question,
                                on_token=display_reply_token,
                            )

                        st.session_state[
                            "nalanda_chat_history"
                        ].append({
                            "role": "assistant",
                            "content": answer
                        })

                        if navigation_target:
                            st.session_state[
                                "chat_navigation_request"
                            ] = navigation_target

                        st.rerun()

                    else:
                        st.warning("Please enter a question.")

        if st.session_state["nalanda_chat_history"]:
            with st.container(key="clear_nalanda_chat"):
                if st.button(
                    "Clear conversation",
                    key="clear_nalanda_chat_button"
                ):
                    st.session_state["nalanda_chat_history"] = []
                    st.rerun()

def show_floating_nalanda_chatbot():
    apply_chatbot_css()
    initialize_chatbot_state()

    with st.container(key="nalanda_floating_chatbot"):
        if st.session_state["nalanda_chat_open"]:
            show_chat_panel()
        else:
            show_chat_launcher()
