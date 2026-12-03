"""Source registry. Order is the collection order; each name is the SourceReport label."""

from . import conversation, documents, memory, policy, tool_results

SOURCES = (
    ("policy", policy.fetch),
    ("conversation", conversation.fetch),
    ("documents", documents.fetch),
    ("tool_results", tool_results.fetch),
    ("memory", memory.fetch),
)
