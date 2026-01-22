import os
import math
import csv
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from tqdm import tqdm

# ------------------------------------------------------------
# Per‑chunk statistical analysis
# ------------------------------------------------------------

def process_chunk(args):
    f, chunks_dir = args
    path = os.path.join(chunks_dir, f)

    with open(path, "r") as fh:
        bits = fh.read().strip()

    n = len(bits)

    # --------------------------------------------------------
    # Precompute counts
    # --------------------------------------------------------
    ones = bits.count("1")
    zeros = n - ones

    # --------------------------------------------------------
    # Monobit test
    # --------------------------------------------------------
    s = abs(ones - zeros)
    monobit_p = math.erfc(s / (math.sqrt(n) * math.sqrt(2)))

    # --------------------------------------------------------
    # Runs test
    # --------------------------------------------------------
    pi = ones / n
    if abs(pi - 0.5) > (2 / math.sqrt(n)):
        runs_val, runs_p = None, None
    else:
        transitions = sum(b1 != b2 for b1, b2 in zip(bits, bits[1:]))
        v = 1 + transitions
        runs_val = v
        runs_p = math.erfc(abs(v - 2*n*pi*(1-pi)) /
                           (2*math.sqrt(2*n)*pi*(1-pi)))

    # --------------------------------------------------------
    # Longest run of 1s
    # --------------------------------------------------------
    longest = 0
    cur = 0
    for b in bits:
        if b == "1":
            cur += 1
            if cur > longest:
                longest = cur
        else:
            cur = 0

    # --------------------------------------------------------
    # Serial test (pairs)
    # --------------------------------------------------------
    pairs = Counter(zip(bits, bits[1:]))
    expected = (n - 1) / 4
    serial_chi2 = sum(
        (pairs.get((a, b), 0) - expected)**2 / expected
        for a, b in [("0", "0"), ("0", "1"), ("1", "0"), ("1", "1")]
    )
    serial_p = math.exp(-serial_chi2 / 2)

    # --------------------------------------------------------
    # Approximate entropy (m=2)
    # --------------------------------------------------------
    def phi(m):
        counts = Counter(bits[i:i+m] for i in range(n - m + 1))
        total = n - m + 1
        return sum((c / total) * math.log(c / total) for c in counts.values())

    apent = math.exp(phi(2) - phi(3))

    # --------------------------------------------------------
    # Chi-square on bytes
    # --------------------------------------------------------
    bytes_list = [int(bits[i:i+8], 2) for i in range(0, 256, 8)]
    counts = Counter(bytes_list)
    expected = len(bytes_list) / 256
    chi2_b = sum((counts[b] - expected)**2 / expected for b in range(256))
    chi2_p = math.exp(-chi2_b / 2)

    # --------------------------------------------------------
    # Shannon entropy
    # --------------------------------------------------------
    p1 = ones / n
    if p1 in (0, 1):
        entropy = 0
    else:
        entropy = -(p1 * math.log2(p1) + (1 - p1) * math.log2(1 - p1))

    # Return bits so we can compute Hamming distances in order
    return [
        f, ones, zeros, monobit_p,
        runs_val, runs_p, longest,
        serial_chi2, serial_p,
        apent, chi2_b, chi2_p,
        entropy,
        bits
    ]

# ------------------------------------------------------------
# Main pipeline
# ------------------------------------------------------------

def main():
    chunks_dir = "chunks"
    out_csv = "key_results.csv"

    files = sorted(f for f in os.listdir(chunks_dir) if f.endswith(".bits"))

    # Parallel processing
    results = []
    args = [(f, chunks_dir) for f in files]

    with ProcessPoolExecutor() as exe:
        for row in tqdm(
            exe.map(process_chunk, args),
            total=len(args),
            desc="Processing keys",
            unit="key",
            unit_scale=True,
            smoothing=0.1
        ):
            results.append(row)

    # --------------------------------------------------------
    # Compute Hamming distances in sorted order
    # --------------------------------------------------------
    results.sort(key=lambda r: r[0])  # sort by filename

    prev_bits = None
    for row in results:
        bits = row[-1]
        if prev_bits is None:
            hd = None
        else:
            hd = sum(a != b for a, b in zip(bits, prev_bits))
        row.append(hd)
        prev_bits = bits

    # --------------------------------------------------------
    # Write CSV
    # --------------------------------------------------------
    with open(out_csv, "w", newline="") as csvfile:
        writer = csv.writer(csvfile)
        writer.writerow([
            "chunk", "ones", "zeros", "monobit_p",
            "runs", "runs_p", "longest_run",
            "serial_chi2", "serial_p",
            "apent", "chi2_bytes", "chi2_p",
            "entropy", "hamming_prev"
        ])

        for row in results:
            writer.writerow(row[:-1])  # drop raw bits

    print("Done. Results written to key_results.csv")

# ------------------------------------------------------------

if __name__ == "__main__":
    main()
