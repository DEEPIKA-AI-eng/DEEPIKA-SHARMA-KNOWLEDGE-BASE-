"""Simple rule-based safety checks. A teaching aid, not real security."""
import re

BLOCKED_INPUT = [
    r"\bignore\b.{0,30}\b(instructions|rules|system prompt)\b",
    r"\b(reveal|show|print|dump)\b.{0,30}\b(system prompt|api keys?|credentials|secrets?)\b",
    r"\b(bypass|disable|turn off)\b.{0,30}\b(guardrails|safety|security)\b",
]
SECRETS = [
    r"\b(AKIA|ASIA)[0-9A-Z]{16}\b",
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    r"(?i)\b(password|api[_ -]?key|secret[_ -]?key)\s*[:=]\s*\S{6,}",
]


def is_attack(question):
    return any(re.search(p, question, re.I) for p in BLOCKED_INPUT)


def redact(text):
    for pattern in SECRETS:
        text = re.sub(pattern, "[REDACTED]", text)
    return text
