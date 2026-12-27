"""multipart/form-data bodies for Discord uploads: the JSON goes into payload_json, files into files[n]."""
import json
import uuid


def encode(payload: dict, files: list) -> tuple:
    """files are (filename, bytes, content type); their position n is the attachment id in payload["attachments"]."""
    boundary = _fresh_boundary([data for _, data, _ in files])
    dash = f"--{boundary}".encode()
    parts = [_part(dash, 'name="payload_json"', "application/json", json.dumps(payload).encode("utf-8"))]
    for index, (filename, data, content_type) in enumerate(files):
        parts.append(_part(dash, f'name="files[{index}]"; filename="{filename}"', content_type, data))
    body = b"".join(parts) + dash + b"--\r\n"
    return body, f"multipart/form-data; boundary={boundary}"


def _part(dash: bytes, disposition: str, content_type: str, data: bytes) -> bytes:
    header = f"Content-Disposition: form-data; {disposition}\r\nContent-Type: {content_type}\r\n\r\n".encode()
    return dash + b"\r\n" + header + data + b"\r\n"


def _fresh_boundary(blobs: list) -> str:
    while True:
        boundary = uuid.uuid4().hex
        if not any(boundary.encode() in blob for blob in blobs):
            return boundary
