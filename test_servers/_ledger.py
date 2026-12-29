"""Execution ledger shared by the synthetic lab servers.

Every tool body calls :func:`record` first. When ``LAB_LEDGER`` points to a file, one JSON line is
appended per real execution. Tests and benchmarks read that file to prove whether a call reached
the protected layer, rather than trusting what the gateway reports about itself.
"""

from __future__ import annotations

import json
import os
import time
from typing import Any


def record(server: str, tool: str, arguments: dict[str, Any]) -> None:
    path = os.environ.get("LAB_LEDGER")
    if not path:
        return
    line = json.dumps({"ts": time.time(), "server": server, "tool": tool, "arguments": arguments})
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(line + "\n")
