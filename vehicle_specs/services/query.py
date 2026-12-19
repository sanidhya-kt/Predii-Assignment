"""Normalize everyday wording and check the qualifications in a question."""
import re

ALIASES = {
    r"\b(?:inch[ -]pounds?|in[ -]lbs?|lbs?[ -]in)\b": "lb-in",
    r"\b(?:foot[ -]pounds?|ft[ -]lbs?|lbs?[ -]ft)\b": "lb-ft",
    r"\bnewton[ -]met(?:er|re)s?\b": "Nm",
    r"\bpints?\b": "pt", r"\blit(?:er|re)s?\b": "L",
    r"\brear[ -]wheel[ -]drive\b": "rwd", r"\bfour[ -]wheel[ -]drive\b": "4wd",
}
FILLER = set("""a an the in on to of for what which is are how many much give me tell my
please does do it need required specification specifications torque torques tightening
tighten part number standalone fill capacity units including all variants list both
and excluding the""".split())


def normalize(text):
    for pattern, replacement in ALIASES.items():
        text = re.sub(pattern, replacement, text, flags=re.I)
    return text


def tokens(text):
    return {w.removesuffix("s") for w in re.findall(r"[a-z]+|\d+(?:\.\d+)?", normalize(text).lower())}


def requested_unit(question):
    match = re.search(r"\b(lb-in|lb-ft|nm|pt|ml|l|qt|oz|mm)\b", normalize(question), re.I)
    return match[0].lower() if match else ""


def subjects(question):
    text = normalize(question.lower())
    text = re.sub(r"\b(?:ford|2014|f[ -]?150)\b", " ", text)
    text = re.sub(r"\b(lb-in|lb-ft|nm|pt|ml|l|qt|oz|mm)\b", " ", text, flags=re.I)
    return tokens(text) - {w.removesuffix("s") for w in FILLER}


def kind(question):
    text = normalize(question.lower())
    if "part number" in text:
        return "Part Number"
    if re.search(r"torque|tighten|lb-ft|lb-in|\bnm\b", text, re.I):
        return "Torque"
    if re.search(r"capacity|\bfill\b|\b(pt|qt|ml|l)\b", text, re.I):
        return "Fill Capacity"
    return ""
