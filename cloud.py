"""
cloud.py — Cloudinary upload (signed, no SDK)
==============================================
CLOUDINARY_URL=cloudinary://<api_key>:<api_secret>@<cloud_name>
Used by POST /api/upload and, in Phase 3, by the slide renderer.
"""

import hashlib
import json
import os
import time
import urllib.parse
import urllib.request
import uuid


def _creds():
    u = urllib.parse.urlparse(os.environ["CLOUDINARY_URL"])
    return u.username, u.password, u.hostname


def upload_to_cloudinary(data, filename, folder="backstage"):
    """Upload bytes as an image. Returns the secure https URL."""
    key, secret, cloud = _creds()
    params = {"folder": folder, "public_id": os.path.splitext(filename)[0],
              "timestamp": str(int(time.time()))}
    to_sign = "&".join(f"{k}={params[k]}" for k in sorted(params)) + secret
    params.update(api_key=key, signature=hashlib.sha1(to_sign.encode()).hexdigest())

    boundary = uuid.uuid4().hex
    body = b""
    for k, v in params.items():
        body += (f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n"
                 f"{v}\r\n").encode()
    body += (f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; "
             f"filename=\"{filename}\"\r\nContent-Type: application/octet-stream\r\n\r\n").encode()
    body += data + f"\r\n--{boundary}--\r\n".encode()

    req = urllib.request.Request(
        f"https://api.cloudinary.com/v1_1/{cloud}/image/upload", data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.load(resp)["secure_url"]
