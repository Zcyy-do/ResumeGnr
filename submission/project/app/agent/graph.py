from __future__ import annotations

import asyncio

import aiosqlite
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.graph import END, START, StateGraph

from app.agent import nodes
from app.agent.state import AgentState
from app.config import settings

_CHECKPOINT_DB = settings.data_dir / "checkpoints.db"
_agent_graph = None
_graph_lock = asyncio.Lock()


def build_graph(checkpointer):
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


async def get_agent_graph():
    global _agent_graph
    if _agent_graph is None:
        async with _graph_lock:
            if _agent_graph is None:
                conn = aiosqlite.connect(str(_CHECKPOINT_DB))
                await conn.__aenter__()
                await conn.execute("PRAGMA journal_mode=WAL")
                checkpointer = AsyncSqliteSaver(conn)
                await checkpointer.setup()
                _agent_graph = build_graph(checkpointer)
    return _agent_graph