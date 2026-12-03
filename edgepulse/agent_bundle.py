"""Build the single-file, standard-library-only Linux agent."""

import argparse
import io
import shutil
import zipapp
from pathlib import Path
from tempfile import TemporaryDirectory

MODULES = ("__init__.py", "agent.py", "agent_sample.py", "delivery.py")


def build_bundle(output: Path) -> None:
    source = Path(__file__).resolve().parent
    with TemporaryDirectory(prefix="edgepulse-agent-") as directory:
        root = Path(directory)
        pkg = root / "edgepulse"
        pkg.mkdir()
        for module in MODULES:
            shutil.copyfile(source / module, pkg / module)
        # Keep the actual agent's exit codes, including rejected ingestion and bounded failures.
        (root / "__main__.py").write_text(
            "from edgepulse.agent import main\n\nraise SystemExit(main())\n", encoding="utf-8"
        )
        archive = io.BytesIO()
        zipapp.create_archive(root, archive, compressed=True)
    with output.open("xb") as file:
        file.write(archive.getvalue())


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("edgepulse-agent.pyz"))
    args = parser.parse_args(argv)
    try:
        build_bundle(args.output)
    except OSError as exc:
        parser.exit(2, f"{parser.prog}: {exc}\n")
    print(f"Built {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
