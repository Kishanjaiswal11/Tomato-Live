"""A small multinomial Naive Bayes model for the two supported tool calls."""

import math
import re
from collections import Counter
from enum import StrEnum


class Tool(StrEnum):
    STATUS = "get_order_status"
    DELAY = "explain_delay"


TRAINING = {
    Tool.STATUS: [
        "where is my order",
        "where is my rider",
        "what is the current order status",
        "track my food",
        "when will it arrive",
        "show delivery time and eta",
        "has it been delivered",
        "is my order ready",
        "where is the courier now",
        "did payment succeed",
        "where is my delivery",
        "give me a location update",
    ],
    Tool.DELAY: [
        "why is it late",
        "why is my order late",
        "what is causing the delay",
        "why has it been delayed",
        "taking too long",
        "why is the rider not here yet",
        "still waiting for my order",
        "where is the hold up",
        "why is delivery slow",
        "explain the delay",
        "why is my food taking so long",
        "it is overdue",
    ],
}


def words(text: str) -> list[str]:
    return re.findall(r"[a-z]+", text.lower())


def train() -> dict[Tool, dict[str, float]]:
    counts = {tool: Counter(words(" ".join(samples))) for tool, samples in TRAINING.items()}
    vocabulary = set().union(*counts.values())
    return {
        tool: {
            word: math.log((freq[word] + 1) / (freq.total() + len(vocabulary)))
            for word in vocabulary
        }
        for tool, freq in counts.items()
    }


MODEL = train()


def predict(question: str) -> Tool | None:
    tokens = words(question)
    scores = {tool: sum(weights.get(t, 0) for t in tokens) for tool, weights in MODEL.items()}
    if abs(scores[Tool.STATUS] - scores[Tool.DELAY]) < 0.1:
        return None
    return max(scores, key=scores.get)
