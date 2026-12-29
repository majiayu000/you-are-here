"""Rank dependency graph columns using earlier listed predecessors."""


def rank_columns(nodes, edges):
    ranks, columns = {}, {}
    # Index incoming edges once; still consider only predecessors already
    # assigned a rank, preserving the input-order layout.
    incoming = {}
    for edge in edges:
        try:
            incoming.setdefault(edge.get("to"), []).append(edge)
        except TypeError:
            # Validation requires string node IDs. A malformed unhashable
            # destination cannot match one; keep drawing behavior unchanged.
            continue
    for n in nodes:
        rank = max((ranks[e["from"]] + 1 for e in incoming.get(n["id"], ())
                    if e.get("from") in ranks), default=0)
        ranks[n["id"]] = rank
        columns.setdefault(rank, []).append(n)
    return ranks, columns
