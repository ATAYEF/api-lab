"""Names of XML elements: the one place that cuts a namespace or a prefix off a name."""

from __future__ import annotations


def local_name(name: object) -> str:
    """The name without its namespace: '{http://x}Foo' -> 'Foo' (as ElementTree writes a tag), 'tns:Foo' -> 'Foo'."""
    return str(name).rsplit("}", 1)[-1].rsplit(":", 1)[-1]
