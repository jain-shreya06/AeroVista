import ipaddress
import os
from urllib.parse import urlsplit

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import router as v1_router
from app.api.v1.endpoints.health import router as health_router
from app.shared.exceptions import register_exception_handlers


def _parse_cors_allowed_origins(value: str | None) -> list[str]:
    if value is None:
        return ["http://localhost:5173"]
    if not value.strip():
        raise ValueError("CORS_ALLOWED_ORIGINS must contain at least one origin")

    origins = []
    for configured_origin in value.split(","):
        origin = configured_origin.strip()
        if not origin:
            raise ValueError("CORS_ALLOWED_ORIGINS contains an empty origin")
        if "*" in origin:
            raise ValueError("CORS_ALLOWED_ORIGINS must not contain wildcard origins")
        if any(character.isspace() for character in origin) or "\\" in origin:
            raise ValueError(f"Invalid CORS origin: {origin!r}")

        try:
            parsed_origin = urlsplit(origin)
            hostname = parsed_origin.hostname
            port = parsed_origin.port
        except ValueError as error:
            raise ValueError(f"Invalid CORS origin: {origin!r}") from error

        if (
            parsed_origin.scheme.lower() not in {"http", "https"}
            or not parsed_origin.netloc
            or hostname is None
            or parsed_origin.username is not None
            or parsed_origin.password is not None
            or parsed_origin.path
            or parsed_origin.query
            or parsed_origin.fragment
            or "?" in origin
            or "#" in origin
            or parsed_origin.netloc.endswith(":")
            or (port is not None and not 0 <= port <= 65535)
        ):
            raise ValueError(f"Invalid CORS origin: {origin!r}")

        try:
            ipaddress.ip_address(hostname)
        except ValueError:
            try:
                dns_hostname = hostname.encode("idna").decode("ascii")
            except UnicodeError as error:
                raise ValueError(f"Invalid CORS origin: {origin!r}") from error

            if dns_hostname.endswith("."):
                dns_hostname = dns_hostname[:-1]
            labels = dns_hostname.split(".")
            if (
                len(dns_hostname) > 253
                or any(
                    not label
                    or len(label) > 63
                    or not label[0].isalnum()
                    or not label[-1].isalnum()
                    or any(not (character.isalnum() or character == "-") for character in label)
                    for label in labels
                )
            ):
                raise ValueError(f"Invalid CORS origin: {origin!r}")

        origins.append(origin)

    return origins


allowed_origins = _parse_cors_allowed_origins(os.environ.get("CORS_ALLOWED_ORIGINS"))

app = FastAPI(
    title="AeroVista API",
    description=(
        "AeroVista API v1 currently provides read-only metadata for the India fare "
        "dataset and aggregate US carrier-airport-month delay dataset. API version "
        "1.0.0 is independent of the backend package version 0.1.0."
    ),
    version="1.0.0",
)

register_exception_handlers(app)
app.include_router(v1_router, prefix="/api/v1")
app.include_router(health_router)
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=False,
    allow_methods=["GET"],
    allow_headers=["Content-Type"],
)
