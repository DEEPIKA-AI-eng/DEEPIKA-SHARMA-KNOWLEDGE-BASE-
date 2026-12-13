"""The RAG workflow as a LangGraph: guard -> retrieve -> generate or refuse."""
import json
import re
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

import config
import guardrails
import models
import store

NO_EVIDENCE = "I could not find that in the uploaded documents."


class State(TypedDict, total=False):
    question: str
    history: list
    passages: list
    answer: str
    status: str


def guard(state):
    if guardrails.is_attack(state["question"]):
        store.audit("input_blocked")
        return {"status": "blocked", "answer": "That request was blocked by the safety rules."}
    return {"status": "ok"}


def retrieve(state):
    query = state["question"]
    earlier = [m["content"] for m in state["history"] if m["role"] == "user"]
    # Follow-ups ("and for interns?", "explain that") borrow the previous question.
    if earlier and re.search(r"^(and|also|what about|how about)\b|\b(it|that|this|they|those)\b",
                             query.strip(), re.I):
        query = f"{earlier[-1]} {query}"
    rows = store.query("SELECT c.text, c.page, c.embedding, d.title FROM chunks c "
                       "JOIN documents d ON d.id = c.document_id")
    if config.MODE == "bedrock":
        vector = models.embed(query)
        scores = [models.cosine(vector, json.loads(r["embedding"]) or []) for r in rows]
    else:
        scores = models.tfidf_scores(query, [r["text"] for r in rows])
    ranked = sorted(zip(scores, rows), key=lambda pair: pair[0], reverse=True)[:config.TOP_K]
    return {"passages": [{"title": r["title"], "page": r["page"], "text": r["text"],
                          "score": round(s, 3)}
                         for s, r in ranked if s >= config.MIN_SCORE[config.MODE]]}


def generate(state):
    answer = models.write_answer(state["question"], state["passages"], state["history"])
    return {"answer": guardrails.redact(answer), "status": "answered"}


def refuse(state):
    return {"answer": NO_EVIDENCE, "status": "no_evidence"}


def build():
    graph = StateGraph(State)
    for node in (guard, retrieve, generate, refuse):
        graph.add_node(node.__name__, node)
    graph.add_edge(START, "guard")
    graph.add_conditional_edges("guard", lambda s: END if s["status"] == "blocked" else "retrieve")
    graph.add_conditional_edges("retrieve", lambda s: "generate" if s["passages"] else "refuse")
    graph.add_edge("generate", END)
    graph.add_edge("refuse", END)
    return graph.compile()


GRAPH = build()


def ask(question, conversation_id):
    result = GRAPH.invoke({"question": question, "history": store.history(conversation_id),
                           "passages": []})
    if result["status"] != "blocked":
        store.save_turn(conversation_id, question, result["answer"])
    sources = [{**p, "text": guardrails.redact(p["text"])} for p in result["passages"]]
    return {"answer": result["answer"], "status": result["status"], "sources": sources}
