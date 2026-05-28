"""
Interactive CLI for the Korter LangGraph agent.

Usage:
    python -m agent.run                         # interactive REPL
    python -m agent.run "ЖК до 30 млн сданные" # single question

Features:
  - Persistent conversation memory (MemorySaver) within a session
  - Human confirmation prompt when agent wants to call contact_developer
  - Ctrl-C / 'exit' to quit
"""

import sys
import uuid

from dotenv import load_dotenv
from langchain_core.messages import HumanMessage

load_dotenv()


def stream_response(graph, config: dict, user_input: str) -> None:
    """Send a message and stream the agent's response, handling interrupts."""
    for event in graph.stream(
        {"messages": [HumanMessage(content=user_input)]},
        config=config,
        stream_mode="values",
    ):
        last = event["messages"][-1]
        # Print only final AI text responses (not tool calls / tool results)
        if last.__class__.__name__ == "AIMessage" and last.content and not getattr(last, "tool_calls", None):
            print(f"\nАссистент: {last.content}\n")

    _handle_interrupt(graph, config)


def _handle_interrupt(graph, config: dict) -> None:
    """Check for a pending interrupt (contact_developer confirmation) and handle it."""
    snapshot = graph.get_state(config)
    if not snapshot.next:
        return  # graph finished normally

    # There is a pending node — it must be human_review
    pending_node = snapshot.next[0]
    if pending_node != "human_review":
        return

    # Find the contact_developer tool call arguments
    last_ai = snapshot.values["messages"][-1]
    contact_call = next(
        (tc for tc in getattr(last_ai, "tool_calls", []) if tc["name"] == "contact_developer"),
        None,
    )
    if contact_call:
        args = contact_call["args"]
        print(
            f"\n⚠️  Агент хочет отправить заявку застройщику:\n"
            f"   ЖК ID: {args.get('building_id')}\n"
            f"   Имя: {args.get('user_name')}\n"
            f"   Телефон: {args.get('user_phone')}\n"
        )
        confirm = input("Подтвердить отправку заявки? (да / нет): ").strip().lower()
        if confirm not in ("да", "yes", "y", "д"):
            print("Заявка отменена.\n")
            # Resume with an empty input to skip the tool and let the agent know
            for event in graph.stream(None, config=config, stream_mode="values"):
                last = event["messages"][-1]
                if last.__class__.__name__ == "AIMessage" and last.content and not getattr(last, "tool_calls", None):
                    print(f"\nАссистент: {last.content}\n")
            return

    # User approved — resume the graph (execute contact_developer)
    for event in graph.stream(None, config=config, stream_mode="values"):
        last = event["messages"][-1]
        if last.__class__.__name__ == "AIMessage" and last.content and not getattr(last, "tool_calls", None):
            print(f"\nАссистент: {last.content}\n")


def run_single(question: str) -> None:
    from agent.graph import make_graph

    graph = make_graph()
    config = {"configurable": {"thread_id": str(uuid.uuid4())}}
    stream_response(graph, config, question)


def run_repl() -> None:
    from agent.graph import make_graph

    graph = make_graph()
    thread_id = str(uuid.uuid4())
    config = {"configurable": {"thread_id": thread_id}}

    print("Korter Agent — помощник по недвижимости Алматы")
    print("Введите вопрос или 'exit' для выхода.\n")

    while True:
        try:
            user_input = input("Вы: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not user_input or user_input.lower() in ("exit", "quit", "выход"):
            break
        stream_response(graph, config, user_input)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        run_single(" ".join(sys.argv[1:]))
    else:
        run_repl()
