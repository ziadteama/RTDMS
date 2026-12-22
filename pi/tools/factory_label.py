"""Print setup credentials only on a trusted factory printer."""

import sys

from rtdms_pi.pairing import main as pair


def main(argv: list[str] | None = None) -> int:
    return pair(["--force", *(sys.argv[1:] if argv is None else argv)])


if __name__ == "__main__":
    sys.exit(main())
