# === PART 1 START ===
#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
analyze_keys_dashboard.py
Updated for:
  - C1: Compute PASS/WARN/FAIL + health score internally but hide in HTML
  - B1: Drop status column from CSV output
  - H1: Keep health score HTML but comment it out
  - L2: Label commented HTML sections
"""

import os
import sys
import csv
import math
import json
import hashlib
import statistics
from collections import Counter, defaultdict

import numpy as np
import pandas as pd
import seaborn as sns
import matplotlib.pyplot as plt

import argparse

parser = argparse.ArgumentParser(description="Generate analysis dashboard")
parser.add_argument("input_csv")
parser.add_argument("output_html")
parser.add_argument("input_name")   # NEW
args = parser.parse_args()

input_csv = args.input_csv
output_html = args.output_html
input_name = args.input_name


sns.set(style="whitegrid")

# -----------------------------
# CONFIGURATION
# -----------------------------
INPUT_CSV = "key_results.csv"
OUTPUT_CSV = "key_results_with_score.csv"
OUTPUT_HTML = "key_analysis_dashboard.html"
BITSTRING_DIR = "chunks"
PLOTS_DIR = "plots"

os.makedirs(PLOTS_DIR, exist_ok=True)

# -----------------------------
# LOGGING UTILITY
# -----------------------------
def log(msg):
    print(f"[+] {msg}")

# -----------------------------
# COLUMN MAP (aligned to your CSV)
# -----------------------------
COLUMN_MAP = {
    "filename": "chunk",
    "ones": "ones",
    "zeros": "zeros",
    "monobit_p": "monobit_p",
    "runs_p": "runs_p",
    "serial_p": "serial_p",
    "approx_entropy": "apent",   # FIXED
    "chi2_bytes": "chi2_bytes",
    "hamming_prev": "hamming_prev",
}

# -----------------------------
# LOAD CSV
# -----------------------------
def load_key_results(csv_path):
    if not os.path.exists(csv_path):
        raise FileNotFoundError(f"CSV not found: {csv_path}")

    df = pd.read_csv(csv_path)
    total_keys = len(df)

    return df, total_keys



    # Validate required columns
    missing = [v for v in COLUMN_MAP.values() if v not in df.columns]
    if missing:
        raise ValueError(
            f"Expected columns missing from CSV: {missing}\n"
            f"Found columns: {list(df.columns)}"
        )

    return df

# -----------------------------
# LOAD BITSTRING
# -----------------------------
def load_bitstring(chunk_name):
    """
    Loads a bitstring file from BITSTRING_DIR.
    Reads the file as text (ASCII '0'/'1'), not raw bytes.
    Returns the 256-bit string exactly as written.
    """
    # Normalize: ensure the filename ends with .bits
    if not chunk_name.endswith(".bits"):
        chunk_name = f"{chunk_name}.bits"

    path = os.path.join(BITSTRING_DIR, chunk_name)

    if not os.path.exists(path):
        raise FileNotFoundError(f"Bitstring file not found: {path}")

    # Read as text, not binary
    with open(path, "r") as f:
        bits = f.read().strip()

    # Validate length
    if len(bits) != 256:
        raise ValueError(f"Bitstring {chunk_name} has length {len(bits)}, expected 256")

    # Validate characters
    if any(c not in "01" for c in bits):
        raise ValueError(f"Bitstring {chunk_name} contains non-binary characters")

    return bits

# -----------------------------
# MIN-ENTROPY
# -----------------------------
def compute_min_entropy(bitstring):
    """
    Computes min-entropy = -log2(max probability of any symbol).
    For binary data, symbol = '0' or '1'.
    """
    if len(bitstring) == 0:
        return 0.0

    count0 = bitstring.count("0")
    count1 = bitstring.count("1")
    p0 = count0 / len(bitstring)
    p1 = count1 / len(bitstring)
    pmax = max(p0, p1)

    if pmax <= 0:
        return 0.0

    return -math.log2(pmax)

# --------------------------------
# WORST-CASE PREDICTABILITY (Pmax)
# --------------------------------
def compute_worst_case_predictability(min_entropy_values):
    """
    Convert a list of min-entropy values (Hmin) into worst-case
    predictability values Pmax = 2^-Hmin.
    Returns a list of Pmax values for dashboard visualization.
    """
    pmax_values = []
    for h in min_entropy_values:
        # Guard against invalid or zero entropy
        if h <= 0:
            pmax_values.append(1.0)  # fully predictable
        else:
            pmax_values.append(2 ** (-h))
    return pmax_values

# -----------------------------
# DUPLICATE DETECTION
# -----------------------------
def detect_duplicates(df):
    """
    Detect duplicate bitstrings by hashing.
    Returns a dict: hash -> list of chunk names.
    """
    hash_map = defaultdict(list)

    for idx, row in df.iterrows():
        chunk = row[COLUMN_MAP["filename"]]
        bits = load_bitstring(chunk)
        h = hashlib.sha256(bits.encode()).hexdigest()
        hash_map[h].append(chunk)

    duplicates = {h: v for h, v in hash_map.items() if len(v) > 1}
    return duplicates
# === PART 1 END ===

# === PART 2 START ===

# -----------------------------
# PASS / WARN / FAIL STATUS LOGIC
# (Computed internally but hidden in HTML and dropped from CSV)
# -----------------------------

P_FAIL = 0.001
P_WARN = 0.01
MIN_ENT_FAIL = 0.90
MIN_ENT_WARN = 0.95
Z_FAIL = 4.0
Z_WARN = 3.0

def compute_z_from_p(p):
    """Convert p-value to Z-score magnitude."""
    if p <= 0 or p >= 1:
        return 0.0
    return abs(math.erfcinv(p * 2) * math.sqrt(2))

def determine_status(row):
    """
    Determine PASS/WARN/FAIL based on:
      - monobit_p
      - runs_p
      - serial_p
      - apent
      - min_entropy
    """
    pvals = [
    row["monobit_p"],
    row["runs_p"],
    row["serial_p"],
    row["apent"],   # FIXED
]

    # Check p-values
    if any(p < P_FAIL for p in pvals):
        return "FAIL"
    if any(p < P_WARN for p in pvals):
        return "WARN"

    # Check min-entropy
    if row["min_entropy"] < MIN_ENT_FAIL:
        return "FAIL"
    if row["min_entropy"] < MIN_ENT_WARN:
        return "WARN"

    return "PASS"

def apply_status_labels(df):
    df["status"] = df.apply(determine_status, axis=1)
    return df

# -----------------------------
# GENERATOR HEALTH SCORE
# (Computed internally but hidden in HTML)
# -----------------------------
def compute_generator_health_score(df):
    """
    Compute a generator-level health score (0–100).
    Weighted combination of:
      - mean min-entropy
      - mean p-values
      - duplicate penalty
    """
    mean_minent = df["min_entropy"].mean()
    mean_p = df[["monobit_p", "runs_p", "serial_p", "apent"]].mean().mean()

    # Duplicate penalty
    duplicates = df["duplicate_group"].notna().sum()
    dup_penalty = max(0, 1 - duplicates / max(1, len(df)))

    score = (
        (mean_minent / 1.0) * 40 +
        (mean_p * 40) +
        (dup_penalty * 20)
    )

    return round(score, 2)

# -----------------------------
# BIT-POSITION FREQUENCY ANALYSIS
# -----------------------------
def compute_bit_position_bias(bitstrings):
    """
    Given a list of bitstrings (all same length),
    compute frequency of '1' at each bit position.
    """
    if not bitstrings:
        return []

    length = len(bitstrings[0])
    counts = np.zeros(length, dtype=int)

    for bits in bitstrings:
        arr = np.array(list(bits), dtype=int)
        counts += arr

    freqs = counts / len(bitstrings)
    return freqs

# -----------------------------
# AUTOCORRELATION
# -----------------------------
def compute_autocorrelation(bitstring, max_lag=32):
    arr = np.array(list(bitstring), dtype=int)
    arr = 2*arr - 1   # map {0,1} → {-1,+1}
    n = len(arr)
    results = []

    for lag in range(1, max_lag + 1):
        if lag >= n:
            results.append(0.0)
            continue
        x = arr[:-lag]
        y = arr[lag:]
        corr = np.mean(x * y)
        results.append(corr)

    return results
# -----------------------------
# AUTOCORRELATION HEALTH TAG
# -----------------------------
def autocorr_health_tag(ac_values, threshold=0.1):
    max_corr = max(abs(v) for v in ac_values)
    if max_corr > threshold:
        return "WARN"
    else:
        return "PASS"


# -----------------------------
# HAMMING DISTANCE
# -----------------------------
def compute_hamming_distance(a, b):
    """Compute Hamming distance between two bitstrings."""
    if len(a) != len(b):
        return None
    return sum(x != y for x, y in zip(a, b))

# === PART 2 END ===

# === PART 3 START ===

# -----------------------------
# PLOTTING FUNCTIONS
# -----------------------------
"""
def plot_bit_position_frequency(freqs, outpath):
    plt.figure(figsize=(12, 4))
    bit_positions = np.arange(len(freqs))
    plt.plot(bit_positions, freqs, marker='o', linestyle='-', color='blue')
    plt.xticks(range(0, len(freqs), 16))  # optional: cleaner ticks
    plt.axhline(0.5, color='red', linestyle='--')
    plt.title("Bit Position Frequency of '1'")
    plt.xlabel("Bit Position")
    plt.ylabel("% of 1-bits")
    plt.tight_layout()
    plt.savefig(outpath)
    plt.close()
    return outpath
"""
def plot_bit_position_frequency_fullscale(freqs, outpath):
    plt.figure(figsize=(12, 4))
    bit_positions = np.arange(len(freqs))
    plt.plot(bit_positions, freqs, marker='o', linestyle='-', color='blue')
    plt.xticks(range(0, len(freqs), 16))
    plt.ylim(0.0, 1.0)  # full scale from 0 to 1

    # Reference line at 0.5 (ideal)
    plt.axhline(0.5, color='red', linestyle='--', linewidth=1)

    plt.title("Bit Position Frequency of '1' (Full Scale)")
    plt.xlabel("Bit Position")
    plt.ylabel("Proportion of 1-bits (0.0-1.0)")
    plt.tight_layout()
    plt.savefig(outpath)
    plt.close()
    return outpath


def plot_bit_position_frequency_zoomed(freqs, outpath):
    plt.figure(figsize=(12, 4))
    bit_positions = np.arange(len(freqs))
    plt.plot(bit_positions, freqs, marker='o', linestyle='-', color='blue')
    plt.xticks(range(0, len(freqs), 16))

    # Adaptive Y-axis: center around 0.5, expand based on actual deviation
    max_dev = np.max(np.abs(freqs - 0.5))
    margin = max(0.001, round(max_dev * 1.5, 4))  # 50% headroom, minimum 0.001
    plt.ylim(0.5 - margin, 0.5 + margin)

    # Reference line at 0.5
    plt.axhline(0.5, color='red', linestyle='--', linewidth=1)

    plt.title("Bit Position Frequency of '1' (Zoomed Scale)")
    plt.xlabel("Bit Position")
    plt.ylabel("Proportion of 1-bits (0.0-1.0)")
    plt.tight_layout()
    plt.savefig(outpath)
    plt.close()
    return outpath

def plot_bit_position_deviation(freqs, outpath):
    deviations = np.abs(freqs - 0.5)
    plt.figure(figsize=(12, 4))
    bit_positions = np.arange(len(deviations))
    plt.plot(bit_positions, deviations, marker='o', linestyle='-', color='purple')
    plt.xticks(range(0, len(deviations), 16))

    # Auto-scale Y-axis based on actual deviation range
    max_dev = np.max(deviations)
    margin = max(0.001, round(max_dev * 1.5, 4))  # 50% headroom, minimum 0.001
    plt.ylim(0.0, margin)

    plt.title("Bit Position Deviation from 0.5 (Zoomed Scale)")
    plt.xlabel("Bit Position")
    plt.ylabel("Deviation from 50%")
    plt.tight_layout()
    plt.savefig(outpath)
    plt.close()
    return outpath


def plot_bit_position_deviation_fullscale(freqs, outpath):
    deviations = np.abs(freqs - 0.5)
    plt.figure(figsize=(12, 4))
    bit_positions = np.arange(len(deviations))
    plt.plot(bit_positions, deviations, marker='o', linestyle='-', color='purple')
    plt.xticks(range(0, len(deviations), 16))
    plt.ylim(0.0, 0.5)  # full scale from 0 to 0.5
    plt.title("Bit Position Deviation from 0.5 (Full Scale)")
    plt.xlabel("Bit Position")
    plt.ylabel("Deviation from 50%")
    plt.tight_layout()
    plt.savefig(outpath)
    plt.close()
    return outpath



def plot_autocorrelation(corr, outpath):
    plt.figure(figsize=(10, 4))
    plt.bar(range(1, len(corr) + 1), corr, color='green')
    plt.xlabel("Lag")
    plt.ylabel("Autocorrelation (%)")
    plt.title("Autocorrelation (lags 1-32)")   # plain hyphen, encoding-safe
    plt.tight_layout()
    plt.savefig(outpath)
    plt.close()
    return outpath


def plot_histogram(series, title, xlabel, outpath, bins=50):
    plt.figure(figsize=(8, 4))
    sns.histplot(series, bins=bins, kde=False, color='blue')
    plt.title(title)
    plt.xlabel(xlabel)
    plt.ylabel("Count")
    plt.tight_layout()
    plt.savefig(outpath)
    plt.close()
    return outpath


# -----------------------------
# HTML DASHBOARD GENERATION
# -----------------------------

def generate_html_dashboard(
    df,
    duplicates,
    #bitfreq_path,
    bitfreq_full_path,
    bitfreq_zoom_path,
    bitdev_path,
    bitdev_full_path,
    autocorr_path,
    autocorr_tag,          # NEW
    minent_hist_path,
    pmax_hist_path,
    monobit_hist_path,
    hamming_hist_path,
    health_score,
    total_keys
):
    """
    Generates the HTML dashboard.
    Status + health score sections are COMMENTED OUT (C1 + H1 + L2).
    """

    duplicate_html = ""
    if duplicates:
        duplicate_html += "<h3>Duplicate Keys Detected</h3><ul>"
        for h, chunks in duplicates.items():
            duplicate_html += f"<li><b>{h}</b>: {', '.join(chunks)}</li>"
        duplicate_html += "</ul>"
    else:
        duplicate_html = "<p>No duplicates detected.</p>"

    # Worst keys sorted by min-entropy only
    df_sorted = df.sort_values(by="min_entropy", ascending=True).head(20)
    worst_keys_html = df_sorted.to_html(index=False)

    html = f"""
<!DOCTYPE html>
<html>
<head>
<title>Key Analysis Dashboard</title>
<style>
  body {{
      font-family: Arial, sans-serif;
      margin: 20px;
  }}
  img {{
      width: 100%;
      max-width: 1200px;
      border: 1px solid #ccc;
      margin-bottom: 20px;
  }}
  section {{
      margin-bottom: 40px;
  }}
  .legend-block {{
      margin-top: 10px;
      padding: 10px;
      background: #f7f7f7;
      border-radius: 6px;
      border: 1px solid #ddd;
  }}
  .legend-block h3 {{
      margin-top: 0;
  }}
  details {{
      margin-top: 10px;
  }}
</style>

</head>
<body>

<h1>Key Analysis Dashboard</h1>

<p>
  <a href="key_health_dashboard.html" style="
      display:inline-block;
      padding:8px 14px;
      background:#007acc;
      color:white;
      text-decoration:none;
      border-radius:6px;
      margin-bottom:20px;
  ">
    Open Health Dashboard
  </a>
</p>

<p><strong>Input File:</strong> {input_name}</p>
<p><strong>Total Keys:</strong> {total_keys}</p>

<section>
  <h2>Duplicate Key Analysis</h2>
  {duplicate_html}
</section>

<section>
  <h2>Bit Position Frequency</h2>

  <img src="{bitfreq_full_path}" alt="Bit Position Frequency (Full Scale)">

  <details>
    <summary style="cursor:pointer; font-weight:bold;">
      View zoomed chart (fine scale)
    </summary>
    <img src="{bitfreq_zoom_path}" alt="Bit Position Frequency (Zoomed Scale)">
  </details>

  <div class="legend-block">
    <h3>Legend: Bit-Position Frequency</h3>
    <ul>
      <li>Shows how often each bit position is a '1' across all keys</li>
      <li>Ideal randomness: <strong>50%</strong></li>
      <li>Deviations indicate positional bias</li>
    </ul>
  </div>
</section>

<section>
  <h2>Bit Position Deviation</h2>

  <img src="{bitdev_full_path}" alt="Bit Position Deviation (Full Scale)">

  <details>
    <summary style="cursor:pointer; font-weight:bold;">
      View zoomed chart (fine scale)
    </summary>
    <img src="{bitdev_path}" alt="Bit Position Deviation (Zoomed Scale)">
  </details>

  <div class="legend-block">
    <h3>Legend: Bit-Position Deviation</h3>
    <ul>
      <li>Absolute deviation from ideal 50% bit frequency</li>
      <li>Highlights positional bias even when small</li>
      <li>Zoomed view reveals subtle deviations</li>
    </ul>
  </div>
</section>

<section>
  <h2>Autocorrelation (lags 1-32)</h2>

  <img src="{autocorr_path}" alt="Autocorrelation">

  <div class="legend-block">
    <h3>Legend: Autocorrelation</h3>
    <ul>
      <li>Measures correlation between bits separated by lags 1-32</li>
      <li>Ideal randomness: <strong>coefficient near 0</strong></li>
      <li>Positive or negative values indicate structure or predictability</li>
    </ul>
  </div>
</section>

<section>
  <h2>Min-Entropy Distribution</h2>

  <img src="{minent_hist_path}" alt="Min-Entropy Histogram">

  <div class="legend-block">
    <h3>Legend: Min-Entropy Distribution</h3>
    <ul>
      <li>Shows how often each key falls into a given min-entropy range</li>
      <li>Min-entropy measures unpredictability of the most likely bit pattern</li>
      <li>Higher values indicate stronger randomness</li>
      <li>Distribution shape reveals overall entropy health across the dataset</li>
    </ul>
  </div>
</section>

<section>
  <h2>Worst-Case Predictability Distribution</h2>

  <img src="{pmax_hist_path}" alt="Worst-Case Predictability Histogram">

  <div class="legend-block">
    <h3>Legend: Worst-Case Predictability</h3>
    <ul>
      <li>Pmax = 2^-Hmin</li>
      <li>Represents attacker's best possible guess success rate</li>
      <li>Ideal randomness: values cluster near 0.50</li>
      <li>Higher values indicate more predictable bits</li>
    </ul>
  </div>
</section>

<section>
  <h2>Monobit p-value Distribution</h2>

  <img src="{monobit_hist_path}" alt="Monobit Histogram">

  <div class="legend-block">
    <h3>Legend: Mono-bit Test</h3>
    <ul>
      <li>Counts the total number of '1' bits in each key</li>
      <li>Ideal randomness: <strong>50% of bits are '1'</strong></li>
      <li>Too few or too many '1's indicate bias</li>
      <li>Distribution shape reveals balance across the dataset</li>
    </ul>
  </div>
</section>

<section>
  <h2>Hamming Distance Distribution</h2>

  <img src="{hamming_hist_path}" alt="Hamming Histogram">

  <div class="legend-block">
    <h3>Legend: Hamming Weight Distribution</h3>
    <ul>
      <li>Shows how many '1' bits each key contains</li>
      <li>Ideal randomness: <strong>weights cluster around half the key length</strong></li>
      <li>Skewed or narrow distributions suggest structural bias</li>
      <li>Used to detect imbalance in bit composition</li>
    </ul>
  </div>
</section>

<section>
  <h2>Worst Keys (by Min-Entropy)</h2>
  {worst_keys_html}
</section>

</body>
</html>
"""

    with open(OUTPUT_HTML, "w") as f:
        f.write(html)

    return OUTPUT_HTML

# === PART 3 END ===


# === PART 4 START ===

def main():
    log("Loading key results CSV ...")
    # Load dataframe AND total_keys from the helper function 
    df, total_keys = load_key_results(INPUT_CSV)
    

    # -----------------------------------
    # Load bitstrings + compute min-entropy
    # -----------------------------------
    log("Loading bitstrings and computing min-entropy ...")

    bitstrings = []
    minents = []
    
    for idx, row in df.iterrows():
        chunk = row[COLUMN_MAP["filename"]]
        bits = load_bitstring(chunk)
        bitstrings.append(bits)
        minents.append(compute_min_entropy(bits))

    df["min_entropy"] = minents
    print("DEBUG first bitstring:", bitstrings[0])
    
	# -----------------------------------
    # Compute worst-case predictability (Pmax)
    # -----------------------------------
    log("Computing worst-case predictability ...")
    pmax_values = compute_worst_case_predictability(minents)
    pmax_hist_path = os.path.join(PLOTS_DIR, "predictability_hist.png")
    plot_histogram(pmax_values, "Worst-Case Predictability Distribution", "Pmax", pmax_hist_path)

    # -----------------------------------
    # Compute Hamming distances
    # -----------------------------------
    log("Computing Hamming distances ...")
    hamming_distances = []
    for i in range(1, len(bitstrings)):
        hd = compute_hamming_distance(bitstrings[i - 1], bitstrings[i])
        hamming_distances.append(hd)

    df["hamming_prev"] = [None] + hamming_distances

    # -----------------------------------
    # Compute status (PASS/WARN/FAIL)
    # (Internally computed but hidden in HTML and dropped from CSV)
    # -----------------------------------
    log("Computing PASS/WARN/FAIL status (internal only) ...")
    df = apply_status_labels(df)

    # -----------------------------------
    # Duplicate detection
    # -----------------------------------
    log("Detecting duplicate keys ...")
    duplicates = detect_duplicates(df)

    # Mark duplicate groups in df
    dup_group_map = {}
    group_id = 1
    for h, chunks in duplicates.items():
        for c in chunks:
            dup_group_map[c] = group_id
        group_id += 1

    df["duplicate_group"] = df[COLUMN_MAP["filename"]].map(dup_group_map)

    # -----------------------------------
    # Compute generator health score
    # (Internally computed but hidden in HTML)
    # -----------------------------------
    log("Computing generator health score (internal only) ...")
    health_score = compute_generator_health_score(df)

    # -----------------------------------
    # Compute bit-position frequency + deviation
    # -----------------------------------
    log("Computing bit-position frequency ...")
    freqs = compute_bit_position_bias(bitstrings)

    #bitfreq_path = os.path.join(PLOTS_DIR, "bit_position_frequency.png")
    bitfreq_full_path = os.path.join(PLOTS_DIR, "bit_position_frequency_full.png")
    bitfreq_zoom_path = os.path.join(PLOTS_DIR, "bit_position_frequency_zoom.png")
   
    bitdev_path = os.path.join(PLOTS_DIR, "bit_position_deviation.png")
    bitdev_full_path = os.path.join(PLOTS_DIR, "bit_position_deviation_full.png")
    autocorr_path = os.path.join(PLOTS_DIR, "autocorrelation.png")
    minent_hist_path = os.path.join(PLOTS_DIR, "min_entropy_hist.png")
    monobit_hist_path = os.path.join(PLOTS_DIR, "monobit_hist.png")
    hamming_hist_path = os.path.join(PLOTS_DIR, "hamming_hist.png")

    log("Generating bit-position frequency plot ...")
    # plot_bit_position_frequency(freqs, bitfreq_path)
    plot_bit_position_frequency_fullscale(freqs, bitfreq_full_path)
    plot_bit_position_frequency_zoomed(freqs, bitfreq_zoom_path)


    log("Generating bit-position deviation plot ...")
    plot_bit_position_deviation(freqs, bitdev_path)
    plot_bit_position_deviation_fullscale(freqs, bitdev_full_path)


    # -----------------------------------
    # Autocorrelation (use first bitstring)
    # -----------------------------------
    log("Computing autocorrelation ...")
    autocorr = compute_autocorrelation(bitstrings[0], max_lag=32)

    # NEW: Autocorrelation health tag
    ac_tag = autocorr_health_tag(autocorr)
    log(f"Autocorrelation health: {ac_tag} (max = {max(abs(v) for v in autocorr):.3f})")

    plot_autocorrelation(autocorr, autocorr_path)

    # -----------------------------------
    # Histograms
    # -----------------------------------
    log("Generating histograms ...")
    plot_histogram(df["min_entropy"], "Min-Entropy Distribution", "Min-Entropy", minent_hist_path)
    plot_histogram(df["monobit_p"], "Monobit p-value Distribution", "p-value", monobit_hist_path)
    plot_histogram(df["hamming_prev"].dropna(), "Hamming Distance Distribution", "Hamming Distance", hamming_hist_path)

    # -----------------------------------
    # Drop status column before saving CSV (B1)
    # -----------------------------------
    log("Dropping status column before saving CSV ...")
    df_out = df.drop(columns=["status"])

    log(f"Saving updated CSV to {OUTPUT_CSV} ...")
    df_out.to_csv(OUTPUT_CSV, index=False)

    # -----------------------------------
    # Generate HTML dashboard
    # -----------------------------------
    log("Generating HTML dashboard ...")
    """
	generate_html_dashboard(
        df=df,
        duplicates=duplicates,
        bitfreq_path=bitfreq_path,
        bitdev_path=bitdev_path,
        autocorr_path=autocorr_path,
        autocorr_tag=ac_tag, # NEW
        minent_hist_path=minent_hist_path,
        monobit_hist_path=monobit_hist_path,
        hamming_hist_path=hamming_hist_path,
        health_score=health_score,
        total_keys=total_keys

    )
	"""
    generate_html_dashboard(
    df=df,
    duplicates=duplicates,
    bitfreq_full_path=bitfreq_full_path,
    bitfreq_zoom_path=bitfreq_zoom_path,
    bitdev_path=bitdev_path,
    bitdev_full_path=bitdev_full_path,
    autocorr_path=autocorr_path,
    autocorr_tag=ac_tag,
    minent_hist_path=minent_hist_path,
    monobit_hist_path=monobit_hist_path,
    hamming_hist_path=hamming_hist_path,
    pmax_hist_path=pmax_hist_path,
    health_score=health_score,
    total_keys=total_keys
)

    log("Dashboard generation complete.")
    log(f"Output written to: {OUTPUT_HTML}")


# -----------------------------------
# ENTRY POINT
# -----------------------------------
if __name__ == "__main__":
    main()

# === PART 4 END ===
