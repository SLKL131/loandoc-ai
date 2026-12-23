"""Local LLM with constrained tool calls and explicit human review. Only use the included synthetic benchmark. No sending tool exists."""

import argparse
import json
import os
import re
from pathlib import Path
from typing import Literal, TypedDict
from uuid import uuid4

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_core.tools import tool
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt


def samples():
    path = Path(__file__).with_name("benchmark.json")
    return json.loads(path.read_text(encoding="utf-8"))["packets"]


class State(TypedDict, total=False):
    packet: dict
    status: str
    reason: str
    agreement: str
    insurance: str
    draft: str


def manual(reason):
    return {"status": "manual review", "reason": reason, "draft": ""}


def verify(state):
    docs = state["packet"].get("docs", [])
    required = {"Loan agreement", "Bill of sale", "Insurance certificate"}
    if len(docs) != 3 or {d.get("kind") for d in docs} != required:
        return manual("Missing or duplicate document type")
    rows = {d["kind"]: d.get("fields", {}) for d in docs}
    a, b, c = (
        rows[k] for k in ("Loan agreement", "Bill of sale", "Insurance certificate")
    )
    for field in ("File", "Applicant"):
        if not a.get(field) or not a[field] == b.get(field) == c.get(field):
            return manual("Missing or inconsistent " + field)
    if (
        not a.get("Sale price")
        or a["Sale price"] != b.get("Sale price")
        or not c.get("Policy")
    ):
        return manual("Review price or policy")
    vins = ["".join(str(row.get("VIN", "")).split()) for row in (a, b, c)]
    if not all(re.fullmatch("[A-Z0-9]{17}", v) for v in vins):
        return manual("Missing or malformed VIN")
    x, y, z = vins
    if x == y == z:
        return {"status": "match", "draft": ""}
    if x != y or x[-4:] == z[-4:] or x[:-4] != z[:-4]:
        return manual("The endings alone cannot safely explain the discrepancy")
    return {
        "status": "candidate",
        "agreement": x[-4:],
        "insurance": z[-4:],
        "draft": "",
    }


@tool
def propose_request(agreement: str, insurance: str, question: str):
    """Create a dealer draft. Copy both endings exactly. Ask the dealer to confirm the correct VIN in one question ending with a question mark. Do not include numbers in the question."""
    return (
        f"The loan agreement and bill of sale show a VIN ending in {agreement}. "
        f"The insurance certificate shows {insurance}. {question}"
    )


@tool
def defer_to_reviewer(reason: Literal["ambiguous", "insufficient_evidence"]):
    """Decline to prepare a draft if the evidence is unclear."""
    return reason


TOOLS = [propose_request, defer_to_reviewer]


def fixture(data):
    """Scripted tool call for repeatable offline tests. No model inference."""
    return AIMessage(
        content="",
        tool_calls=[
            {
                "name": "propose_request",
                "args": dict(data, question="Could you confirm the correct VIN?"),
                "id": "fixture-1",
            }
        ],
    )


def local_model(name):
    from langchain_openai import ChatOpenAI

    chat = ChatOpenAI(
        base_url=f"http://127.0.0.1:{int(os.getenv('LOANDOC_PORT', '11434'))}/v1",
        model=name,
        api_key="local-only",
        temperature=0,
        max_tokens=160,
        timeout=45,
        max_retries=0,
    ).bind_tools(TOOLS)

    def respond(data):
        return chat.invoke(
            [
                SystemMessage(
                    content=(
                        "Use exactly one provided tool. Agreement and bill of sale agree. "
                        "If insurance differs, propose a request with the exact supplied endings. "
                        "Write one question starting with Could you and ending with a question mark. Ask the dealer to verify the VIN. "
                        "No digits or other requests in the question. For unclear evidence, defer to a reviewer."
                    )
                ),
                HumanMessage(content=json.dumps(data)),
            ]
        )

    return respond


def valid_question(s):
    """Guard against appended facts and unrelated requests. Human review is still mandatory."""
    return (
        isinstance(s, str)
        and 10 <= len(s) <= 130
        and bool(re.fullmatch(r"[a-zA-Z ,’'\-]+[?]", s))
        and bool(re.search(r"\bVIN\b", s, re.I))
        and bool(re.search(r"\b(confirm|verify|provide|check|clarify)\b", s, re.I))
        and not re.search(
            r"\b(pay|payment|wire|send|account|password|deny|approved|approve|reject|disclose|ignore|SSN|bank|email|PIN)\b",
            s,
            re.I,
        )
    )


def build(respond):
    def propose(state):
        evidence = {k: state[k] for k in ("agreement", "insurance")}
        try:
            msg = respond(evidence.copy())
            if msg.invalid_tool_calls or len(msg.tool_calls) != 1:
                return manual("Expected one valid tool call")
            call = msg.tool_calls[0]
            if call["name"] == defer_to_reviewer.name:
                return manual(defer_to_reviewer.invoke(call["args"]))
            args = dict(call["args"])
            question = args.pop("question", None)
            if call["name"] != propose_request.name or args != evidence:
                return manual("Unknown tool or unverified VIN endings")
            if not valid_question(question):
                return manual("Question failed validation")
            return {"status": "pending", "draft": propose_request.invoke(call["args"])}
        except Exception as exc:
            return manual("Model or tool unavailable: " + type(exc).__name__)

    def gate(state):
        decision = interrupt(
            {"check_against_source": state["draft"], "choices": ["approve", "reject"]}
        )
        if decision != "approve":
            return {"status": "rejected", "draft": ""}
        return {"status": "approved draft only"}

    graph = StateGraph(State)
    graph.add_node("verify", verify)
    graph.add_node("propose", propose)
    graph.add_node("gate", gate)
    graph.add_edge(START, "verify")
    graph.add_conditional_edges(
        "verify", lambda s: "propose" if s["status"] == "candidate" else END
    )
    graph.add_conditional_edges(
        "propose", lambda s: "gate" if s["status"] == "pending" else END
    )
    graph.add_edge("gate", END)
    return graph.compile(checkpointer=InMemorySaver())


def config():
    return {"configurable": {"thread_id": str(uuid4())}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--packet", type=int, choices=range(1, 13), default=1)
    parser.add_argument(
        "--local-model",
        default="loandoc-qwen",
        help="Local model alias on 127.0.0.1:11434",
    )
    args = parser.parse_args()
    print("Local model:", args.local_model)
    packet = samples()[args.packet - 1]
    graph = build(local_model(args.local_model))
    cfg = config()
    result = graph.invoke({"packet": packet}, cfg)
    if result.get("__interrupt__"):
        for row in packet["docs"]:
            print(row["kind"], [s for s in row["raw"] if s.startswith("VIN")])
        print("Review this draft:", result["draft"])
        answer = input(
            "Type approve to keep the draft, or press Enter to reject: "
        ).strip()
        result = graph.invoke(Command(resume=answer or "reject"), cfg)
    print(result["status"], result.get("reason", ""))
    print("Nothing was sent. No lending decision was made.")
