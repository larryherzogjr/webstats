"""Compile supported nginx and Apache-style log formats into regex patterns."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Dict, Pattern


COMBINED = (
    '$remote_addr - $remote_user [$time_local] "$request" $status '
    '$body_bytes_sent "$http_referer" "$http_user_agent"'
)
COMBINED_HOST = "$host " + COMBINED

FIELD_PATTERNS: Dict[str, str] = {
    "host": r"(?P<host>[^\s]+)",
    "remote_addr": r"(?P<remote_addr>[^\s]+)",
    "remote_user": r"(?P<remote_user>[^\s]+)",
    "time_local": r"(?P<time_local>[^\]]+)",
    "request": r"(?P<request>[^\"]*)",
    "request_method": r"(?P<request_method>[^\s\"]+)",
    "request_uri": r"(?P<request_uri>[^\s\"]+)",
    "server_protocol": r"(?P<server_protocol>[^\s\"]+)",
    "status": r"(?P<status>\d{3})",
    "body_bytes_sent": r"(?P<body_bytes_sent>\d+|-)",
    "bytes_sent": r"(?P<bytes_sent>\d+|-)",
    "http_referer": r"(?P<http_referer>[^\"]*)",
    "http_user_agent": r"(?P<http_user_agent>[^\"]*)",
    "sent_http_content_type": r'(?P<sent_http_content_type>[^"]*)',
    "request_time": r"(?P<request_time>[\d.]+)",
}


class LogFormatError(ValueError):
    pass


@dataclass(frozen=True)
class CompiledLogFormat:
    source: str
    pattern: Pattern[str]

    @property
    def has_host(self) -> bool:
        return "host" in self.pattern.groupindex


def expand_format(value: str) -> str:
    normalized = value.strip()
    if normalized == "combined":
        return COMBINED
    if normalized in {"combined_host", "host_combined", "combined with $host prefix"}:
        return COMBINED_HOST
    return normalized


def compile_log_format(value: str) -> CompiledLogFormat:
    normalized = value.strip()
    source = expand_format(value)
    optional_request_time = normalized in {
        "combined", "combined_host", "host_combined", "combined with $host prefix",
    }
    # Both deployed formats may coexist in a live or rotated log.
    type_suffix = ' "$sent_http_content_type"'
    optional_content_type = (
        optional_request_time or source.endswith(type_suffix) or source.endswith(" $request_time")
    )
    if source.endswith(type_suffix):
        source = source[:-len(type_suffix)]
    pieces = []
    position = 0
    seen = set()
    token_re = re.compile(r"\$\{?([A-Za-z0-9_]+)\}?")
    for match in token_re.finditer(source):
        name = match.group(1)
        if name in seen:
            raise LogFormatError(f"Log variable ${name} appears more than once")
        field_pattern = FIELD_PATTERNS.get(name)
        literal = source[position : match.start()]
        optional_trailing_time = (
            name == "request_time"
            and match.end() == len(source)
            and literal.endswith(" ")
        )
        if optional_trailing_time:
            pieces.append(re.escape(literal[:-1]))
            pieces.append(r"(?: (?P<request_time>[\d.]+))?")
            seen.add(name)
        elif field_pattern is None:
            pieces.append(re.escape(literal))
            pieces.append(r"[^\s\"]+" if not _inside_quotes(source, match.start()) else r"[^\"]*")
        else:
            pieces.append(re.escape(literal))
            pieces.append(field_pattern)
            seen.add(name)
        position = match.end()
    pieces.append(re.escape(source[position:]))
    if optional_request_time and "request_time" not in seen:
        # Production appends nginx's request time to the shared host-prefixed
        # format. Keeping the suffix optional lets the same parser consume old
        # rotated logs during and after the rollout.
        pieces.append(r"(?: (?P<request_time>[\d.]+))?")
    if optional_content_type and "sent_http_content_type" not in seen:
        pieces.append(r'(?: "(?P<sent_http_content_type>[^"]*)")?')
    required = {"remote_addr", "time_local", "status", "http_user_agent"}
    if not required.issubset(seen):
        missing = ", ".join(f"${name}" for name in sorted(required - seen))
        raise LogFormatError(f"Log format is missing required fields: {missing}")
    if "request" not in seen and not {"request_method", "request_uri"}.issubset(seen):
        raise LogFormatError("Log format needs $request or method and URI fields")
    return CompiledLogFormat(source=expand_format(value), pattern=re.compile("^" + "".join(pieces) + "$"))


def _inside_quotes(source: str, position: int) -> bool:
    return source[:position].count('"') % 2 == 1
