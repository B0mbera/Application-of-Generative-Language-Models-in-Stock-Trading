"""Verification aid: every number quoted in a decision rationale is looked up in the inputs the model actually saw
(documents, extracted facts, indicator/price snapshot, technical read). Numbers that are not found are listed for
manual review (they are either derived figures, e.g. "~16% sequential", or unsupported claims).

Also re-checks every logged extraction fact: quote verbatim in the cited document (the run-time validator already
enforced this; this is an independent re-check from the log)."""
import json
import re
import sys
from collections import defaultdict

LOG = "outputs/llm_log.jsonl"
variant = sys.argv[1] if len(sys.argv) > 1 else "llm_full"
NUM = re.compile(r"(?<![\w.])\$?\d+(?:[.,]\d+)?")

def norm_num(s):
    return s.replace("$", "").replace(",", "")

calls = [json.loads(l) for l in open(LOG, encoding="utf-8")]
by_date = defaultdict(dict)
for r in calls:
    if r["variant"] == variant and r.get("valid"):
        by_date[r["decision_date"]][r["stage"]] = r
# identical requests are served from the cache: llm_full's technical stage has the same prompt as llm_no_text's
for r in calls:
    if r["variant"] == "llm_no_text" and r.get("valid") and r["stage"] == "technical" and variant == "llm_full":
        by_date[r["decision_date"]].setdefault("technical", r)

def doc_texts(user_prompt):
    """Split the DOCUMENTS block into {id: text}; every document starts with "[ID] source=" on its own line."""
    marks = list(re.finditer(r"^\[([A-Z0-9-]+)\] source=", user_prompt, re.M))
    return {m.group(1): user_prompt[m.start(): (marks[k + 1].start() if k + 1 < len(marks) else len(user_prompt))]
            for k, m in enumerate(marks)}


def as_float(tok):
    try:
        return float(norm_num(tok))
    except ValueError:
        return None


def found(tok, seen_vals):
    """True if the number appears in the inputs, exactly or as a rounding of an input number."""
    x = as_float(tok)
    if x is None:
        return True
    dec = len(norm_num(tok).split(".")[1]) if "." in tok else 0
    return any(abs(round(y, dec) - x) < 1e-9 for y in seen_vals)


from pipeline.schemas import _norm as norm_txt   # same normalisation as the run-time validator

rows, quote_ok, quote_bad = [], 0, []
for d, st in sorted(by_date.items()):
    if "decision" not in st:
        continue
    seen = "\n".join(st[k]["system"] + "\n" + st[k]["user"] for k in st) + \
        "\n".join(st[k]["response_content"] for k in st if k != "decision")
    seen_vals = {v for v in (as_float(x) for x in NUM.findall(seen)) if v is not None}
    dec = json.loads(st["decision"]["response_content"])
    nums = [n for n in NUM.findall(dec["rationale"]) if len(norm_num(n)) > 1]
    missing = sorted({n for n in nums if not found(n, seen_vals)})
    rows.append((d, dec["action"], len(nums), missing))
    if "extraction" in st:
        docs = doc_texts(st["extraction"]["user"])
        for f in json.loads(st["extraction"]["response_content"])["facts"]:
            if norm_txt(f["quote"]) in norm_txt(docs.get(f["evidence_id"], "")):
                quote_ok += 1
            else:
                quote_bad.append((d, f["evidence_id"], f["quote"][:80]))

print(f"variant={variant}  decisions={len(rows)}")
print(f"extraction quotes verbatim in cited document: {quote_ok} ok, {len(quote_bad)} not found")
for b in quote_bad:
    print("  QUOTE?", b)
tot = sum(r[2] for r in rows); miss = sum(len(r[3]) for r in rows)
print(f"numbers in rationales: {tot}; not literally present in the model's inputs: {miss}")
for d, a, n, m in rows:
    if m:
        print(f"  {d} {a}: {m}")
json.dump({"variant": variant, "quotes_ok": quote_ok, "quotes_not_found": quote_bad, "numbers_total": tot,
           "numbers_not_in_inputs": {d: m for d, a, n, m in rows if m}},
          open(f"outputs/rationale_check_{variant}.json", "w"), indent=1)
