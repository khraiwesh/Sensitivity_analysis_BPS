"""
External service integrations (HTTP clients for SIMOD, Scylla, etc.).

This package provides HTTP clients for connecting to external services:
- SimodHttpClient: Process mining discovery service
- ScyllaHttpClient: Process simulation service (future)

Usage:
    from src.integrations.simod_http_client import SimodHttpClient
    client = SimodHttpClient("http://localhost:8880")
    json_path, bpmn_path = client.discover_from_log("event_log.xes")
"""

from .simod_http_client import SimodHttpClient

__all__ = [
    "SimodHttpClient",
]
