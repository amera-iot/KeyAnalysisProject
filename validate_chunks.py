#!/usr/bin/env python3
"""
Independent validator for 256-bit chunk files.

- Scans a directory (default: ./chunks) for files named 'chunk_*.bits'
- Validates:
    * exact bit length (default: 256)
    * only '0' and '1' characters
- Reports:
    * total files scanned
    * total valid files
    * per-file errors
- Exits with code 0 if all valid, 1 if any errors.
"""

import argparse
import os
import re
import sys
from pathlib import Path
from typing import List, Tuple


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Validate fixed-length binary chunk files."
    )
    parser.add_argument(
        "-d", "--dir",
        default="chunks",
        help="Directory containing chunk_*.bits files (default: ./chunks)",
    )
    parser.add_argument(
        "-b", "--bits",
        type=int,
        default=256,
        help="Expected bit length for each file (default: 256)",
    )
    parser.add_argument(
        "--strict-name",
        action="store_true",
        help="Require filenames to match the pattern 'chunk_XXXXXX.bits' exactly.",
    )
    return parser.parse_args()


def find_chunk_files(directory: Path, strict_name: bool) -> List[Path]:
    if not directory.is_dir():
        raise FileNotFoundError(f"Directory does not exist: {directory}")

    if strict_name:
        # Strict pattern: chunk_000001.bits, chunk_123456.bits, etc.
        pattern = re.compile(r"^chunk_[0-9]{6}\.bits$")
        files = [
            p for p in directory.iterdir()
            if p.is_file() and pattern.match(p.name)
        ]
    else:
        # Any file matching glob chunk_*.bits
        files = sorted(directory.glob("chunk_*.bits"))

    return sorted(files)


def read_bits(path: Path) -> str:
    """
    Read file contents as text, strip whitespace, return combined string.
    """
    data = path.read_text(encoding="utf-8", errors="strict")
    # Remove all whitespace characters
    return "".join(data.split())


def validate_bits(bits: str, expected_len: int) -> List[str]:
    """
    Validate the bit string against length and character constraints.
    Returns a list of error messages (empty if valid).
    """
    errors: List[str] = []

    # Length check
    actual_len = len(bits)
    if actual_len != expected_len:
        errors.append(f"length {actual_len}, expected {expected_len}")

    # Character check (only '0' and '1')
    if not all(c in ("0", "1") for c in bits):
        errors.append("contains non-binary characters")

    return errors


def validate_file(path: Path, expected_len: int) -> Tuple[bool, List[str]]:
    """
    Validate a single file. Returns (is_valid, errors).
    """
    try:
        bits = read_bits(path)
    except UnicodeDecodeError as e:
        return False, [f"invalid encoding: {e}"]
    except OSError as e:
        return False, [f"I/O error: {e}"]

    errors = validate_bits(bits, expected_len)
    return (len(errors) == 0), errors


def main() -> int:
    args = parse_args()

    directory = Path(args.dir).resolve()
    expected_len = args.bits

    print(f"Validating chunk files")
    print(f"  Directory:     {directory}")
    print(f"  Expected bits: {expected_len}")
    print(f"  Strict names:  {'yes' if args.strict_name else 'no'}")
    print()

    try:
        files = find_chunk_files(directory, args.strict_name)
    except FileNotFoundError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1

    if not files:
        print("No chunk_*.bits files found.")
        return 1

    total = len(files)
    valid_count = 0
    error_records: List[str] = []

    for idx, path in enumerate(files, start=1):
        is_valid, errors = validate_file(path, expected_len)
        if is_valid:
            valid_count += 1
        else:
            # Aggregate a single descriptive string per file
            error_str = "; ".join(errors)
            error_records.append(f"{path.name}: {error_str}")

        # Optional lightweight progress
        if idx % 500 == 0 or idx == total:
            print(f"Processed {idx} / {total} files")

    print()
    if error_records:
        print("Validation completed with errors:")
        for rec in error_records:
            print(f"  ERROR: {rec}")
        print()
        print(f"Summary: {valid_count} / {total} files are valid.")
        return 1
    else:
        print(f"Validation complete: {valid_count} / {total} files are valid.")
        return 0


if __name__ == "__main__":
    sys.exit(main())
