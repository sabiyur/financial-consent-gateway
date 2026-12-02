"""Financial Data Consent Gateway (MCP server) for the prototype.

The gateway sits between Sandbox Bank (an FDX-style data provider) and AI agent
clients. It retrieves permitted records, computes results inside the gateway,
and releases only what the user's consent allows. See docs/gateway.md.

All data handled by this prototype is synthetic and FICTIONAL.
"""

__version__ = "0.1.0"
