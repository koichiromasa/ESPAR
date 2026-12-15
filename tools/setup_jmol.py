"""Install a pinned, replaceable Jmol runtime and compile the local adapter."""

import subprocess
import sys
from hashlib import sha256
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from espar.jmol import DIGEST, JMOL, RUNTIME, execute  # noqa: E402


def setup():
    RUNTIME.mkdir(parents=True, exist_ok=True)
    for suffix, digest in [
        ("", DIGEST),
        (
            "-sources",
            "7a31e19d844590b82775200f827ce53b27ab3f44b669bc7fdb568fb161fbcc1c",
        ),
    ]:
        file = RUNTIME / f"Jmol{suffix}.jar"
        if not file.exists():
            url = f"https://repo.maven.apache.org/maven2/net/sourceforge/jmol/jmol/{JMOL}/jmol-{JMOL}{suffix}.jar"
            with urlopen(url, timeout=90) as response:
                content = response.read()
            if sha256(content).hexdigest() != digest:
                raise RuntimeError("Jmol download verification failed.")
            file.write_bytes(content)
        if sha256(file.read_bytes()).hexdigest() != digest:
            raise RuntimeError(f"Unexpected SHA-256: {file}")
    subprocess.run(
        [
            "java",
            "-m",
            "jdk.compiler/com.sun.tools.javac.Main",
            "--release",
            "11",
            "-cp",
            str(RUNTIME / "Jmol.jar"),
            "-d",
            str(RUNTIME),
            str(ROOT / "espar/Bridge.java"),
        ],
        check=True,
    )
    assert execute(RUNTIME, "palette")
    print("Jmol", JMOL, RUNTIME)


if __name__ == "__main__":
    setup()
