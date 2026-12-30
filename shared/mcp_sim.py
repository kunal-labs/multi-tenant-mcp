"""Minimal MCP-style JSON-RPC message helpers for local experiments."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Optional

from shared.context import CapabilityToken


@dataclass(frozen=True)
class McpCallEnvelope:
    """Out-of-band transport envelope carrying verified identity outside tool arguments."""

    request_id: str
    method: str
    params: Dict[str, Any]
    capability: Optional[CapabilityToken] = None
