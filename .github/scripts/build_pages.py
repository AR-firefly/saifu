"""Build the Pages artifact in a fresh directory and validate its entry points."""
import re
import shutil
import subprocess
import sys
from pathlib import Path

source = Path(__file__).resolve().parents[2] / "saifu"
output = Path(sys.argv[1]).resolve()
output.mkdir(parents=True, exist_ok=False)
shutil.copy2(source / "index.html", output)
for name in ("js", "css", "images", "logo"):
    shutil.copytree(source / name, output / name)

for file in (output / "js").rglob("*.js"):
    subprocess.run(["node", "--input-type=module", "--check"], input=file.read_bytes(), check=True)
    for dep in re.findall(r"""(?:from|import)\s*['"](\.[^'"]+)['"]""", file.read_text(encoding="utf8")):
        if not (file.parent / dep).is_file():
            sys.exit(f"Missing module {dep} in {file}")

for dep in re.findall(r"""(?:href|src)=["']([^"'#:]+)["']""", (output / "index.html").read_text(encoding="utf8")):
    if not (output / dep).is_file():
        sys.exit(f"Missing entry asset {dep}")

admin = (source / "backend/admin.html").read_text(encoding="utf8")
for script in re.findall(r"<script[^>]*>(.*?)</script>", admin, re.S):
    subprocess.run(["node", "--check"], input=script.encode(), check=True)
