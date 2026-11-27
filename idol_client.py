"""Loopback-only idioms for idol.cpp's image and mesh HTTP API."""
from http.client import HTTPConnection, HTTPException
import json
import os
import re
from uuid import uuid4

MAX_IMAGE = 20 * 1024**2
MAX_RESULT = 80 * 1024**2
RESULT_ID = re.compile(r"[0-9a-f]{32}")
METADATA_PATH = re.compile(r"/v1/reconstructions/([0-9a-f]{32})/metadata")


def _port():
    try:
        port = int(os.environ.get("IDOL_CPP_PORT", "8127"))
    except ValueError:
        raise ValueError("IDOL_CPP_PORT must be a TCP port number") from None
    if not 1 <= port <= 65535:
        raise ValueError("IDOL_CPP_PORT must be a TCP port number")
    return port


def _post(path, body, content_type):
    # No arbitrary URLs, proxies, or redirects: workflow pixels stay on this host.
    conn = HTTPConnection("127.0.0.1", _port(), timeout=600)
    try:
        conn.request("POST", path, body, {
            "Content-Type": content_type, "Accept": "*/*", "Connection": "close",
        })
        with conn.getresponse() as resp:
            if resp.status != 200:
                detail = resp.read(2048).decode("utf-8", "replace")
                try:
                    detail = json.loads(detail).get("detail", detail)
                except (ValueError, AttributeError):
                    pass
                raise RuntimeError(f"idol.cpp returned HTTP {resp.status}: {str(detail)[:300]}")
            data = resp.read(MAX_RESULT + 1)
            if not data or len(data) > MAX_RESULT:
                raise RuntimeError("idol.cpp returned an empty or oversized artifact")
            return data, resp.getheader("X-Idol-Metadata")
    except (OSError, HTTPException) as e:
        raise RuntimeError("Could not complete the local idol.cpp request. Check the server and IDOL_CPP_PORT.") from e
    finally:
        conn.close()


def reconstruct(png, mode, seed, steps, gaussians):
    if not png.startswith(b"\x89PNG\r\n\x1a\n") or len(png) > MAX_IMAGE:
        raise ValueError("Idol requires a valid encoded PNG of at most 20 MiB")
    if mode not in ("real", "synthetic"):
        raise ValueError("Unknown Idol image mode")
    boundary = "idolcpp-" + uuid4().hex
    parts = []
    def field(header, value):
        parts.extend((f"--{boundary}\r\n{header}\r\n\r\n".encode("ascii"), value, b"\r\n"))
    for key, value in {"mode": mode, "seed": int(seed), "steps": int(steps), "gaussians": int(gaussians)}.items():
        field(f'Content-Disposition: form-data; name="{key}"', str(value).encode("ascii"))
    field('Content-Disposition: form-data; name="image"; filename="comfy.png"\r\nContent-Type: image/png', png)
    parts.append(f"--{boundary}--\r\n".encode("ascii"))
    data, header = _post("/v1/reconstructions", b"".join(parts), f"multipart/form-data; boundary={boundary}")
    if not data.startswith((b"ply\n", b"ply\r\n")) or b"end_header" not in data[:65536]:
        raise RuntimeError("idol.cpp did not return a PLY file")
    match = METADATA_PATH.fullmatch(header or "")
    if not match:
        raise RuntimeError("idol.cpp response did not contain a valid reconstruction ID")
    return data, match[1]


def extract_mesh(result_id, **options):
    if not RESULT_ID.fullmatch(result_id):
        raise ValueError("Connect the reconstruction ID output from Idol.cpp Reconstruct")
    data, _ = _post(f"/v1/reconstructions/{result_id}/mesh",
                    json.dumps(options, allow_nan=False).encode("utf-8"), "application/json")
    if not any(line.lstrip().startswith(b"v ") for line in data[:65536].splitlines()):
        raise RuntimeError("idol.cpp did not return a Wavefront OBJ with vertices")
    return data
