from __future__ import annotations

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph

from app.agent import nodes
from app.agent.state import AgentState

checkpointer = MemorySaver()


def build_graph():
    builder = StateGraph(AgentState)
    builder.add_node("ingest", nodes.ingest)
    builder.add_node("parse_evidence", nodes.parse_evidence)
    builder.add_node("clarify", nodes.clarify)
    builder.add_node("parse_jd", nodes.parse_jd)
    builder.add_node("diagnose", nodes.diagnose)
    builder.add_node("rewrite", nodes.rewrite)
    builder.add_node("score", nodes.score)
    builder.add_node("export", nodes.export)

    builder.add_edge(START, "ingest")
    builder.add_edge("ingest", "clarify")
    builder.add_edge("clarify", "parse_evidence")
    builder.add_edge("parse_evidence", "parse_jd")
    builder.add_edge("parse_jd", "diagnose")
    builder.add_edge("diagnose", "rewrite")
    builder.add_edge("rewrite", "score")
    builder.add_conditional_edges("score", nodes.decide, {"export": "export", "rewrite": "rewrite"})
    builder.add_edge("export", END)

    return builder.compile(checkpointer=checkpointer)


agent_graph = build_graph()