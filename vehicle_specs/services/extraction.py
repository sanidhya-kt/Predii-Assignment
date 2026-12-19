"""Ask the local model to extract facts, then check them against its sources."""

import json
import re
from urllib.error import URLError
from urllib.request import Request, urlopen

from vehicle_specs.models import Answer, Specification
from vehicle_specs.services.query import kind, normalize, requested_unit, subjects, tokens

FIELDS = ("component", "spec_type", "value", "unit", "evidence")
SCHEMA = {
    "type": "object",
    "properties": {"results": {"type": "array", "items": {
        "type": "object",
        "properties": {**{k: {"type": "string"} for k in FIELDS},
                       "source": {"type": "integer", "minimum": 1, "maximum": 5}},
        "required": [*FIELDS, "source"],
    }}},
    "required": ["results"],
}
INSTRUCTIONS = """Extract only specifications that answer the exact question using the numbered
manual excerpts. Return an empty results array if unsupported. Match the vehicle, component,
fastener and requested specification type. Prefer a specification table. Prefer metric units
unless another unit is requested. Use one answer per applicable variant and retain the variant
in the component name. Exclude other variants when the user names one. For a part number
use an empty string for unit. Copy value and unit verbatim. For evidence copy the entire
applicable table row, or an exact sentence that contains the answer. Use the excerpt's source
number. Never infer a value from missing fields or from a reference to another procedure."""


def verified_results(payload, passages):
    results = []
    if not isinstance(payload, dict) or not isinstance(payload.get("results"), list):
        raise ValueError("Ollama returned an invalid results object.")
    for item in payload["results"]:
        if not isinstance(item, dict) or not all(isinstance(item.get(k), str) for k in FIELDS):
            continue
        source = item.get("source")
        if type(source) is not int or not 1 <= source <= len(passages):
            continue
        passage = passages[source - 1]
        component, kind, value, unit, evidence = (item[k].strip() for k in FIELDS)
        evidence = " ".join(evidence.split())
        if not all((component, kind, value, evidence)) or evidence not in " ".join(passage.text.split()):
            continue
        # Match a whole value so "8" cannot be accepted as evidence for "80".
        if not re.search(r"(?<![\w.])" + re.escape(value) + r"(?![\d.])", evidence):
            continue
        if unit and unit not in evidence:
            continue
        if passage.text.startswith("Torque |") and f"{unit}: {value}" not in passage.text.split(" | "):
            continue
        result = Specification(component, kind, value, unit, passage.page, passage.section, evidence)
        if result not in results:
            results.append(result)
    return results


def chat(instructions, question, sources, schema):
    body = {
        "model": "llama3.2", "stream": False, "format": schema,
        "options": {"temperature": 0, "num_ctx": 4096},
        "messages": [{"role": "system", "content": instructions},
                     {"role": "user", "content": json.dumps({"question": question, "sources": sources})}],
    }
    request = Request("http://127.0.0.1:11434/api/chat", data=json.dumps(body).encode(),
                      headers={"Content-Type": "application/json"})
    try:
        with urlopen(request, timeout=180) as response:
            reply = json.load(response)
        return json.loads(reply["message"]["content"])
    except (URLError, TimeoutError) as exc:
        raise ValueError(f"Ollama request failed ({exc}). Check ollama serve and ollama pull llama3.2.") from exc


def table_options(passage, question):
    question = normalize(question)
    fields = dict(part.split(": ", 1) for part in passage.text.split(" | ")[1:] if ": " in part)
    name = fields.get("Description") or fields.get("Item")
    if not name:
        return []
    options = []
    if passage.text.startswith("Torque |"):
        requested = next((u for u in ("lb-ft", "lb-in") if u in question.lower()), "Nm")
        if requested in fields:
            options.append(("Torque", fields[requested], requested))
    if "Part Number" in fields:
        options.append(("Part Number", fields["Part Number"], ""))
    if "Fill Capacity" in fields:
        for value, unit in re.findall(r"(\d[\d,]*(?:\.\d+)?(?:\s*[-–]\s*\d+(?:\.\d+)?)?)\s*(mL|L|pt|qt|oz)\b",
                                     fields["Fill Capacity"], re.I):
            if not options or re.search(r"\b" + unit + r"\b", question, re.I):
                options = [("Fill Capacity", value, unit)]
    return [Specification(name, kind, value, unit, passage.page, passage.section, passage.text)
            for kind, value, unit in options]


def insufficient():
    return Answer("insufficient_evidence",
                  "I don’t have a verified answer for that question in the 2014 Ford F-150 manual.", [])


def extract(question, passages):
    required = subjects(question)
    spec_type = kind(question)
    unit = requested_unit(question)
    if not required:
        return Answer("needs_clarification", "Which component and specification do you need?", [])
    options = []
    for passage in passages:
        for option in table_options(passage, question):
            if spec_type and option.spec_type != spec_type:
                continue
            if unit and option.unit.lower() != unit:
                continue
            if required <= tokens(option.component + " " + option.section):
                options.append(option)
    if options:
        choices = list(dict.fromkeys(options))
        alternatives = {(o.component, o.value, o.unit) for o in choices}
        multiple_requested = re.search(r"\b(all|both|list)\b", question, re.I)
        if len(alternatives) > 1 and not multiple_requested:
            labels = sorted({f"{o.component} ({o.section.split(': ')[-1]})" for o in choices})
            return Answer("needs_clarification", "Which specification do you mean? " + " or ".join(labels), [])
        # The applicability checks establish which rows answer the question.
        # Let the model read the selected column, then compare with its source.
        rows = choices if multiple_requested else choices[:1]
        for row in rows:
            schema = {"type": "object", "properties": {"value": {"type": "string"}},
                      "required": ["value"]}
            readback = chat("Read the requested field from the supplied row. Copy only the "
                            "value as a string without its unit. If absent return an empty string.",
                            f"What is the {row.spec_type} in {row.unit}?" if row.unit else row.spec_type,
                            [row.evidence], schema)
            value = str(readback.get("value", "")).strip()
            accepted = {row.value, row.value + row.unit, f"{row.value} {row.unit}"}
            if value not in accepted:
                return insufficient()
        return Answer("answered", "Verified against the cited manual passage.", rows)

    # A missing table cell is never evidence for its neighbour. For prose,
    # require the subject and the measurement to occur in the quoted evidence.
    prose = [p for p in passages if " | " not in p.text and required <= tokens(p.section + " " + p.text)]
    if not prose or spec_type == "Part Number":
        return insufficient()
    sources = [{"source": i, "section": p.section, "excerpt": p.text} for i, p in enumerate(prose, 1)]
    verified = verified_results(chat(INSTRUCTIONS, question, sources, SCHEMA), prose)
    rows = [r for r in verified if required <= tokens(r.section + " " + r.evidence)
            and (not spec_type or r.spec_type.lower() == spec_type.lower())
            and (not unit or r.unit.lower() == unit)
            and r.unit and re.search(re.escape(r.value) + r"\s*" + re.escape(r.unit) + r"\b", r.evidence)
            and subjects(r.component) <= tokens(r.evidence + " " + r.section)]
    if len(rows) == 1:
        return Answer("answered", "Verified against the cited manual passage.", rows)
    if rows:
        return Answer("needs_clarification", "Which component or vehicle configuration do you mean?", [])
    return insufficient()
