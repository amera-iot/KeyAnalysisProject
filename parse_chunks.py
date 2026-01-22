#!/usr/bin/env python3
"""
Parallel parser for fixed-length binary keys.

- Reads an input file (default: output.txt)
- For each line:
    * strips whitespace
    * validates length (default: 256 bits)
    * validates characters (only '0' and '1')
    * writes chunks/chunk_XXXXXX.bits for valid lines
- Runs in parallel across CPU cores (like xargs -P).
- Produces a summary of errors and progress.

This is designed to be a cross-platform replacement for the Bash parser.
"""

import argparse
import os
from pathlib import Path
from multiprocessing import Pool, Value, Lock, cpu_count
from typing import List, Optional, Tuple

# Shared state for progress reporting (managed via initializer)
_progress_counter = None  # type: Optional[Value]
_progress_lock = None     # type: Optional[Lock]
_total_lines = None       # type: Optional[int]


def init_worker(counter: Value, lock: Lock, total: int) -> None:
    """
    Initializer for worker processes: sets up shared progress state.
    """
    global _progress_counter, _progress_lock, _total_lines
    _progress_counter = counter
    _progress_lock = lock
    _total_lines = total


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Parse and validate fixed-length binary keys in parallel."
    )
    parser.add_argument(
        "-i", "--input",
        default="output.txt",
        help="Input file containing one binary key per line (default: output.txt)",
    )
    parser.add_argument(
        "-o", "--outdir",
        default="chunks",
        help="Output directory for chunk_XXXXXX.bits files (default: chunks)",
    )
    parser.add_argument(
        "-b", "--bits",
        type=int,
        default=256,
        help="Expected bit length of each key (default: 256)",
    )
    parser.add_argument(
        "-n", "--workers",
        type=int,
        default=0,
        help="Number of parallel workers (default: auto-detect cores)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate only; do not write any output files.",
    )
    parser.add_argument(
        "--progress-interval",
        type=int,
        default=500,
        help="Print progress every N lines (default: 500)",
    )
    return parser.parse_args()


def normalize_bits(line: str) -> str:
    """
    Strip all ASCII whitespace from the line and return the combined bit string.
    Equivalent intent to the shell's ${2//[[:space:]]/}.
    """
    return "".join(line.split())


def validate_bits(bits: str, expected_len: int) -> List[str]:
    """
    Validate length and character set of the bit string.
    Returns a list of error messages (empty if valid).
    """
    errors: List[str] = []

    if len(bits) != expected_len:
        errors.append(f"length {len(bits)}, expected {expected_len}")

    if not all(c in ("0", "1") for c in bits):
        errors.append("contains non-binary characters")

    return errors


def worker_task(
    task: Tuple[int, str, str, int, bool, int]
) -> Optional[str]:
    """
    Worker function run in parallel.

    Parameters (packed into `task`):
        idx          - 1-based line number
        line         - raw line content
        outdir       - output directory path as string
        expected_len - expected bit length
        dry_run      - bool, if True, don't write files
        prog_interval- progress interval

    Returns:
        None if success, or an error string "Line XXXX: <reason>".
    """
    global _progress_counter, _progress_lock, _total_lines

    idx, line, outdir, expected_len, dry_run, prog_interval = task

    # Normalize and validate
    bits = normalize_bits(line)
    errors = validate_bits(bits, expected_len)

    if errors:
        reason = "; ".join(errors)
        return f"Line {idx:06d}: {reason}"

    # Write output file if not dry-run
    if not dry_run:
        # e.g., chunk_000001.bits
        filename = f"chunk_{idx:06d}.bits"
        outpath = Path(outdir) / filename
        try:
            outpath.write_text(bits, encoding="utf-8")
        except OSError as e:
            return f"Line {idx:06d}: I/O error writing file: {e}"

    # Progress update
    if _progress_counter is not None and _progress_lock is not None and _total_lines:
        with _progress_lock:
            _progress_counter.value += 1
            current = _progress_counter.value
            if current % prog_interval == 0 or current == _total_lines:
                print(f"Processed {current} / {_total_lines} lines", flush=True)

    return None  # success


def main() -> int:
    args = parse_args()

    infile = Path(args.input).resolve()
    outdir = Path(args.outdir).resolve()
    expected_len = args.bits

    if not infile.is_file():
        print(f"ERROR: Input file does not exist: {infile}")
        return 1

    outdir.mkdir(parents=True, exist_ok=True)

    # Read all lines into memory.
    # If files get huge, we can switch to chunked reading later.
    lines = infile.read_text(encoding="utf-8", errors="strict").splitlines()
    total_lines = len(lines)
    if total_lines == 0:
        print(f"ERROR: Input file is empty: {infile}")
        return 1

    print(f"Parsing binary keys")
    print(f"  Input file:     {infile}")
    print(f"  Output dir:     {outdir}")
    print(f"  Expected bits:  {expected_len}")
    print(f"  Total lines:    {total_lines}")

    if args.workers > 0:
        workers = args.workers
    else:
        workers = cpu_count()

    print(f"  Workers:        {workers}")
    print(f"  Dry run:        {'yes' if args.dry_run else 'no'}")
    print()

    # Prepare tasks: (idx, line, outdir, expected_len, dry_run, progress_interval)
    tasks: List[Tuple[int, str, str, int, bool, int]] = [
        (idx, line, str(outdir), expected_len, args.dry_run, args.progress_interval)
        for idx, line in enumerate(lines, start=1)
    ]

    # Shared progress state
    counter = Value("i", 0)
    lock = Lock()

    errors: List[str] = []

    # Run in parallel
    with Pool(
        processes=workers,
        initializer=init_worker,
        initargs=(counter, lock, total_lines),
    ) as pool:
        for result in pool.imap_unordered(worker_task, tasks, chunksize=100):
            if result is not None:
                errors.append(result)

    print()
    if errors:
        print("Parsing completed with errors:")
        for err in errors:
            print(f"  ERROR: {err}")
        print()
        print(f"Summary: {total_lines - len(errors)} / {total_lines} lines valid.")
        return 1
    else:
        print(f"Parsing complete: {total_lines} / {total_lines} lines valid.")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
