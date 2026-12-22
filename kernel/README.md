# Kernel
Rules that programs read. If no program reads a file, it does not belong here; `scripts/check_kernel.py` rejects it.

| File | Used for |
|---|---|
| atomic/truth-tables.json | gate.py combines requirement results with it |
| atomic/transitions.json | gate.py reads the next step from it |
| schema/contract.schema.json | gate.py rejects contracts that contain anything but conditions |
| models.json | worked examples; check_kernel.py recomputes each answer |
| atomic/relations.json, counterexamples.jsonl | check_kernel.py evaluates each counterexample |

null means unknown, not false. Hard axes are never averaged with quality.
