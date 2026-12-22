"""Competing claims are review candidates, never proof of falsehood."""

from collections import defaultdict


def annotate(rows):
    groups = defaultdict(list)
    annotated = []
    for r in rows:
        row = dict(r, conflicts=[])
        annotated.append(row)
        if row["status"] != "active" or not all(
            row[k] for k in ("subject", "predicate", "object")
        ):
            continue
        key = (row["project_id"], row["subject"].casefold(), row["predicate"].upper())
        for other in groups[key]:
            if row["object"].casefold() == other["object"].casefold():
                continue
            if (row["valid_until"] and row["valid_until"] <= other["valid_from"]) or (
                other["valid_until"] and other["valid_until"] <= row["valid_from"]
            ):
                continue
            row["conflicts"].append(other["id"])
            other["conflicts"].append(row["id"])
        groups[key].append(row)
    return annotated
