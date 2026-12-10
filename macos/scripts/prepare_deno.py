"""Fetch the native Deno runtime used by yt-dlp, into the build directory."""
from io import BytesIO
from pathlib import Path
import platform
import zipfile
import requests

VERSION = 'v2.9.8'
root = Path(__file__).resolve().parents[1]
target = root / 'vendor' / 'deno'
if not target.exists():
    architecture = {'arm64': 'aarch64', 'x86_64': 'x86_64'}[platform.machine()]
    url = f'https://dl.deno.land/release/{VERSION}/deno-{architecture}-apple-darwin.zip'
    response = requests.get(url, timeout=120)
    response.raise_for_status()
    with zipfile.ZipFile(BytesIO(response.content)) as archive:
        executable = archive.read('deno')
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(executable)
    target.chmod(0o755)
print(target)
