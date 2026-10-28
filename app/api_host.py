"""Turn what the user types in the "Servidor" field into the word-api base URL.

The word-api runs on another machine of the internal network, so the user
types its IP — optionally with a port — and this module owns the one rule for
reading it. Same shape as subrim's parse_host, so both apps accept the same
input.
"""
from typing import Optional

DEFAULT_PORT = 7998
DEFAULT_HOST = "localhost"


def parse_host(text: str, default_port: int = DEFAULT_PORT) -> Optional[str]:
    """"192.168.0.10" / "192.168.0.10:7998" / "http://host/" → base URL, or
    None when the text is not an address."""
    text = (text or "").strip()
    if not text:
        return None
    if "://" in text:
        text = text.split("://", 1)[1]
    text = text.strip("/")
    host, _, port = text.partition(":")
    if not host or " " in host or "/" in host or (port and not port.isdigit()):
        return None
    return f"http://{host}:{port or default_port}"
