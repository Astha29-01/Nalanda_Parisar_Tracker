from pprint import pprint
from agents.nalanda_agent import detect_intent, run_agent
from agents.response_formatter import format_agent_response

questions = [
    "What is the physical progress of Janjgir Naila",
    "What is the expenditure of Janjgir Naila",
    "Why is Janjgir Naila delayed?",
    "Show all delayed projects"
]

for question in questions:
    result = run_agent(question)
    answer = format_agent_response(result)

    print("\n" + "=" * 70)
    print("QUESTION: ", question)
    print("-" * 70)
    print(answer)



# from pprint import pprint
# from agents.nalanda_agent import run_agent

# result = run_agent("Show all delayed projects")

# pprint(result)
