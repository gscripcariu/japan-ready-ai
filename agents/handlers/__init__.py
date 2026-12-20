"""v2 task handlers — one module per task kind (docs/v2/CONTRACTS.md §1).

Each module exposes ``handle(ctx: TaskContext, task: Task) -> HandlerResult``. Registration lives in
``agents/registry.py``.
"""
