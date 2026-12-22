# Atomic relations
Each relation says a premise does not entail a conclusion. That is not negation: the conclusion may still hold for another reason.

A counterexample is one line with `bindings`, `premise` and `conclusion`. Expressions are `["op", arg, ...]`; `"$a"` reads a binding. It is valid only if the premise evaluates to true and the conclusion to false. Unknown refutes nothing.

Operators: eq, not, all, list, sum, len, keys, member, proper_subset, merge, changed_keys, is_base64. Equality is typed: true is not 1.

Not every relation has a counterexample; check_kernel.py lists those without one.
