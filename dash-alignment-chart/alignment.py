"""FASTA parsing and summary statistics for the alignment dashboard."""

from collections import Counter

NUCLEOTIDES = set("ACGTUN")
GAP = "-"


def parse_fasta(text):
    """Return [(id, sequence), ...] from FASTA text. Raises ValueError if none found."""
    records, name, chunks = [], None, []
    for line in (text or "").splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith(">"):
            if name is not None:
                records.append((name, "".join(chunks).upper()))
            header = line[1:].split()
            name = header[0] if header else f"seq{len(records) + 1}"
            chunks = []
        elif name is not None:
            chunks.append(line.replace(" ", ""))
    if name is not None:
        records.append((name, "".join(chunks).upper()))
    if not records:
        raise ValueError("No FASTA records found (headers start with '>').")
    return records


def summarize(records):
    seqs = [s for _, s in records]
    lengths = {len(s) for s in seqs}
    width = max(lengths)
    aligned = len(lengths) == 1
    residues = set("".join(seqs)) - {GAP, "."}
    kind = "DNA / RNA" if residues and residues <= NUCLEOTIDES else "Protein"

    total = sum(len(s) for s in seqs)
    gaps = sum(s.count(GAP) for s in seqs)

    identical = None
    if aligned:
        identical = sum(
            1 for i in range(width)
            if len({s[i] for s in seqs}) == 1 and seqs[0][i] != GAP
        )

    return {
        "count": len(seqs),
        "width": width,
        "min_len": min(lengths),
        "aligned": aligned,
        "kind": kind,
        "gap_pct": 100 * gaps / total if total else 0,
        "identical": identical,
    }


def column(records, x):
    """Residue counts at 0-based column x (short sequences count as gaps)."""
    return Counter(s[x] if x < len(s) else GAP for _, s in records)
