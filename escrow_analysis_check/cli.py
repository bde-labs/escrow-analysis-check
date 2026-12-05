"""Command line: python3 -B -m escrow_analysis_check FILE (or - for stdin)."""
import sys
from typing import BinaryIO, Callable, List, TextIO, Tuple

from escrow_analysis_check.rules import InputError, check, parse, render

MAX_BYTES = 1048576


def read_file(path: str) -> bytes:
    with open(path, "rb") as handle:
        return handle.read(MAX_BYTES + 1)


def parse_args(argv: List[str]) -> str:
    if len(argv) != 1 or (argv[0].startswith("-") and argv[0] != "-"):
        raise InputError("expected one FILE argument (or - for stdin)")
    return argv[0]


def decode(data: bytes) -> str:
    if len(data) > MAX_BYTES:
        raise InputError("input is too large")
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        raise InputError("input is not UTF-8")


def check_text(text: str) -> Tuple[str, int]:
    """Check one projection given as text. Returns (stdout, exit code)."""
    try:
        projection = parse(text)
    except InputError:
        return "", 2
    return render(projection, check(projection))


def main(
    argv: List[str],
    stdin: BinaryIO,
    out: TextIO,
    err: TextIO,
    read_bytes: Callable[[str], bytes] = read_file,
) -> int:
    try:
        path = parse_args(argv)
        if path == "-":
            data = stdin.read(MAX_BYTES + 1)
        else:
            try:
                data = read_bytes(path)
            except OSError:
                raise InputError("cannot read input")
        projection = parse(decode(data))
    except InputError as exc:
        err.write("error: %s\n" % exc)
        return 2
    text, code = render(projection, check(projection))
    out.write(text)
    return code


def main_cli() -> int:
    return main(sys.argv[1:], sys.stdin.buffer, sys.stdout, sys.stderr)
