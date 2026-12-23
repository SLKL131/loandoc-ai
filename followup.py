"""Evaluate dealer requests against a fixed template on synthetic packet updates."""

import argparse
import json
import os
import re
from copy import deepcopy
from pathlib import Path
from time import perf_counter
from typing import TypedDict

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from review_graph import config, samples

DOCS = ("Loan agreement", "Bill of sale", "Insurance certificate")
TOPICS = (
    "loan agreement",
    "bill of sale",
    "insurance certificate",
    "sale price",
    "policy number",
)


def outstanding(packet):
    """Return safe topics for one pre-grouped packet. None means manual review."""
    docs = packet.get("docs", [])
    kinds = [d.get("kind") for d in docs]
    if not docs or len(set(kinds)) != len(kinds) or not set(kinds) <= set(DOCS):
        return None
    rows = {d["kind"]: d["fields"] for d in docs}
    for key in ("Applicant", "File"):
        val = {row.get(key, "") for row in rows.values()}
        if len(val) != 1 or not all(val):
            return None
    vins = {"".join(row.get("VIN", "").split()) for row in rows.values()}
    if len(vins) != 1 or not re.fullmatch("[A-Z0-9]{17}", next(iter(vins))):
        return None
    issues = [kind.lower() for kind in DOCS if kind not in rows]
    prices = [rows[k].get("Sale price") for k in DOCS[:2] if k in rows]
    if len(set(prices)) > 1 or not all(prices):
        issues.append("sale price")
    if DOCS[2] in rows and not rows[DOCS[2]].get("Policy"):
        issues.append("policy number")
    return issues


def template(topics):
    parts = [
        "provide the " + x if x in TOPICS[:3] else "confirm the " + x for x in topics
    ]
    return "Could you " + " and ".join(parts) + "?"


@tool
def draft_request(question: str):
    """Return one polite question for the dealer containing every pending topic verbatim."""
    return question


def valid(question, topics):
    if not isinstance(question, str) or not 10 < len(question) <= 200:
        return False
    q = question.lower()
    if not re.fullmatch(r"(could|can|would) you [a-z ,]+[?]", q):
        return False
    for term in TOPICS:
        if q.count(term) != int(term in topics):
            return False
        q = q.replace(term, " ")
    # Restricted vocabulary limits what can appear around the approved topics.
    return set(re.findall("[a-z]+", q)) <= set(
        "could can would you please and the a an provide confirm verify share send us copy of with for missing correct updated kindly your to check clarify supply".split()
    )


def model():
    chat = ChatOpenAI(
        base_url=f"http://127.0.0.1:{int(os.getenv('LOANDOC_PORT', '11434'))}/v1",
        api_key="local-only",
        model="loandoc-qwen",
        temperature=0,
        timeout=60,
        max_retries=0,
        max_tokens=160,
    ).bind_tools([draft_request], tool_choice="required")

    def ask(topics):
        return chat.invoke(
            [
                SystemMessage(
                    content=(
                        "Call draft_request once. Write one polite question starting with Could you. "
                        "Include every supplied phrase exactly once. Ask to provide missing documents, "
                        "or confirm a sale price or policy number. No other topics. End with a question mark. "
                        "Use only the supplied topics. Never introduce any other document."
                    )
                ),
                HumanMessage(content=" and ".join(topics)),
            ]
        )

    return ask


class State(TypedDict, total=False):
    topics: list[str]
    draft: str
    route: str
    reason: str


def graph_for(ask):
    def compose(state):
        try:
            response = ask(list(state["topics"]))
            if len(response.tool_calls) != 1 or response.invalid_tool_calls:
                raise ValueError("call count")
            call = response.tool_calls[0]
            if call["name"] != "draft_request" or set(call["args"]) != {"question"}:
                raise ValueError("tool")
            q = draft_request.invoke(call["args"])
            if not valid(q, state["topics"]):
                raise ValueError("unexpected wording")
            return {"draft": q, "route": "pending"}
        except Exception as e:
            return {"draft": "", "route": "manual review", "reason": type(e).__name__}

    def gate(state):
        decision = interrupt({"topics": state["topics"], "draft": state["draft"]})
        if decision == "approve":
            return {"route": "approved draft only"}
        return {"route": "rejected", "draft": ""}

    flow = StateGraph(State)
    flow.add_node("compose", compose)
    flow.add_node("review", gate)
    flow.add_edge(START, "compose")
    flow.add_conditional_edges(
        "compose", lambda s: "review" if s["route"] == "pending" else END
    )
    flow.add_edge("review", END)
    return flow.compile(checkpointer=InMemorySaver())


def scenarios():
    base = samples()[1]
    a, b, c = base["docs"]
    yield "A1", [a], ["bill of sale", "insurance certificate"]
    yield "A2", [a, b], ["insurance certificate"]
    yield "A3", [a, b, c], []
    yield "B1", [b, c], ["loan agreement"]
    sale = deepcopy(b)
    sale["fields"]["Sale price"] = "$19,000.00"
    yield "C1", [a, sale, c], ["sale price"]
    insurance = deepcopy(c)
    del insurance["fields"]["Policy"]
    yield "D1", [a, b, insurance], ["policy number"]
    yield "E1", [a, sale, insurance], ["sale price", "policy number"]
    yield "F1", [a, b, b], None
    wrong = deepcopy(c)
    wrong["fields"]["File"] = "AL-0999"
    yield "G1", [a, b, wrong], None


def run(interactive=False):
    ask = model()
    records = []
    for label, docs, expected in scenarios():
        topics = outstanding({"docs": docs})
        if topics != expected:
            raise AssertionError(label)
        row = {
            "case": label,
            "received": [x["kind"] for x in docs],
            "topics": topics,
            "route": "manual review" if topics is None else "complete",
        }
        if topics:
            start = perf_counter()
            baseline = template(topics)
            row.update(
                template=baseline,
                template_us=round(1e6 * (perf_counter() - start), 2),
                template_valid=valid(baseline, topics),
            )

            def trace(payload):
                start = perf_counter()
                try:
                    result = ask(payload)
                    row["tools"] = [
                        {"name": t["name"], "args": t["args"]}
                        for t in result.tool_calls
                    ]
                    row["usage"] = result.usage_metadata
                    return result
                finally:
                    row["seconds"] = round(perf_counter() - start, 3)

            graph = graph_for(trace)
            cfg = config()
            state = graph.invoke({"topics": topics}, cfg)
            row.update(
                route=state["route"],
                draft=state.get("draft", ""),
                reason=state.get("reason", ""),
            )
            if state.get("__interrupt__"):
                print(label, topics, state["draft"], flush=True)
                decision = (
                    input("Type approve to keep this draft or Enter to reject: ")
                    if interactive
                    else "reject"
                )
                row["decision"] = (
                    "interactive" if interactive else "simulated rejection"
                )
                row["final"] = graph.invoke(Command(resume=decision or "reject"), cfg)[
                    "route"
                ]
        if not row.get("draft"):
            print(label, row["route"], flush=True)
        records.append(row)
    return records


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--interactive", action="store_true")
    args = parser.parse_args()
    results = run(args.interactive)
    if not args.interactive:
        dest = Path("demo")
        dest.mkdir(exist_ok=True)
        (dest / "followup.json").write_text(json.dumps(results, indent=2))
    print("No dealer message was sent.")
