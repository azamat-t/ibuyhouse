"""
LangGraph agent for the Korter real-estate assistant.

Graph topology
──────────────
                    ┌─────────────────────────────────┐
          START ──► │            agent                │
                    │  (Claude decides: call tool or  │
                    │   give final answer)             │
                    └────────────┬────────────────────┘
                                 │ route_after_agent()
                    ┌────────────▼────────────────────┐
                    │  tool_calls present?             │
                    │  • contact_developer → human_    │◄─── INTERRUPT HERE
                    │    review (human confirmation)   │     (MemorySaver)
                    │  • other tools → auto_tools      │
                    │  • no tool_calls → END           │
                    └────────────┬────────────────────┘
              ┌──────────────────┤
              │                  │
   ┌──────────▼───────┐ ┌────────▼──────────────┐
   │   auto_tools     │ │    human_review        │
   │ (ToolNode: runs  │ │ (ToolNode: runs        │
   │  immediately)    │ │  contact_developer     │
   └──────────┬───────┘ │  AFTER human approves) │
              │          └────────┬──────────────┘
              └────────┬──────────┘
                       │ (both loop back to agent)
                    ┌──▼──────┐
                    │  agent  │ ◄── loop continues until no tool_calls
                    └─────────┘

Conditional logic:
  • Branch: route to auto_tools vs human_review vs END
  • Loop:   tool execution → agent → tool execution (ReAct pattern)
  • Human confirmation: interrupt_before=["human_review"] pauses the graph;
    caller resumes with graph.invoke(..., config) after user approves.
"""

from dotenv import load_dotenv
from langchain_anthropic import ChatAnthropic
from langchain_core.messages import SystemMessage
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode

from agent.tools import ALL_TOOLS, AUTO_TOOLS, contact_developer

load_dotenv()

SYSTEM_PROMPT = """Ты — умный помощник по недвижимости в Алматы, работающий с базой жилых комплексов с портала korter.kz.

Ты помогаешь пользователям:
- Найти подходящий ЖК по запросу (район, цена, статус строительства)
- Сравнить несколько вариантов
- Узнать подробности о конкретном ЖК
- Отправить заявку застройщику (требует подтверждения пользователя)

Правила работы:
1. Всегда используй инструменты для поиска — не придумывай данные.
2. Для открытых запросов используй semantic_search.
3. Для конкретных фильтров (цена, статус, район) используй filter_listings.
4. Перед отправкой заявки contact_developer ВСЕГДА уточни имя и телефон пользователя.
5. Отвечай структурировано: список ЖК с ценами, адресами и ссылками.
6. Если нашёл несколько вариантов — дай краткое резюме в конце."""


def build_graph(checkpointer=None):
    """Build and compile the LangGraph agent.

    Args:
        checkpointer: LangGraph checkpointer for memory / interrupts.
                      Pass MemorySaver() to enable human confirmation.
    Returns:
        Compiled CompiledStateGraph.
    """
    llm = ChatAnthropic(
        model="claude-sonnet-4-6",
        temperature=0.2,
        max_tokens=2048,
    ).bind_tools(ALL_TOOLS)

    # ── Nodes ────────────────────────────────────────────────────────────────

    def agent_node(state: MessagesState):
        messages = [SystemMessage(content=SYSTEM_PROMPT)] + state["messages"]
        response = llm.invoke(messages)
        return {"messages": [response]}

    auto_tool_node = ToolNode(AUTO_TOOLS)
    human_review_node = ToolNode([contact_developer])

    # ── Routing ──────────────────────────────────────────────────────────────

    def route_after_agent(state: MessagesState):
        """Branch: no tools → END; contact_developer → human_review; else → auto_tools."""
        last = state["messages"][-1]
        if not getattr(last, "tool_calls", None):
            return END
        for tc in last.tool_calls:
            if tc["name"] == "contact_developer":
                return "human_review"
        return "auto_tools"

    # ── Graph ─────────────────────────────────────────────────────────────────

    builder = StateGraph(MessagesState)

    builder.add_node("agent", agent_node)
    builder.add_node("auto_tools", auto_tool_node)
    builder.add_node("human_review", human_review_node)

    builder.add_edge(START, "agent")
    builder.add_conditional_edges(
        "agent",
        route_after_agent,
        {"auto_tools": "auto_tools", "human_review": "human_review", END: END},
    )
    builder.add_edge("auto_tools", "agent")
    builder.add_edge("human_review", "agent")

    return builder.compile(
        checkpointer=checkpointer,
        interrupt_before=["human_review"],  # pause before executing contact_developer
    )


def make_graph():
    """Return a graph instance with in-memory checkpointing."""
    return build_graph(checkpointer=MemorySaver())
