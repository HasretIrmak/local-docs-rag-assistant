"""Conversation memory helpers."""
from typing import Any, Dict, List, Tuple

from config import GENERAL_KNOWLEDGE_TRIGGERS

Turn = Tuple[str, str]
PRONOUNS = {
    "bu", "bunu", "bunun", "bunlar", "bunları", "o", "onu", "onun", "onlar", "onları", "şunu", "şunlar",
    "it", "its", "this", "that", "they", "them", "these", "those", "he", "she", "him", "her",
}


def pair_turns(messages: List[Dict[str, Any]]) -> List[Turn]:
    """Group messages into (question, answer); unanswered questions are skipped."""
    return [
        (message["content"], reply["content"])
        for message, reply in zip(messages, messages[1:])
        if message["role"] == "user" and reply["role"] == "assistant"
    ]


def format_history(turns: List[Turn], max_turns: int = 3) -> str:
    lines = []
    for question, answer in turns[-max_turns:]:
        lines.append(f"User: {question[:250]}")
        lines.append(f"Assistant: {answer[:250]}{'...' if len(answer) > 250 else ''}")
    return "\n".join(lines)


def contextualize_question(question: str, turns: List[Turn]) -> str:
    """Prepend the previous question when the new one refers back to it."""
    if turns and PRONOUNS.intersection(question.lower().replace("?", " ").split()):
        return f"{turns[-1][0]} {question}"
    return question


def is_general_knowledge_request(question: str) -> bool:
    text = question.lower()
    return any(trigger in text for trigger in GENERAL_KNOWLEDGE_TRIGGERS)
