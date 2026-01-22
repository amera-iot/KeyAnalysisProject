#!/usr/bin/env python3

print("DEBUG: generate_dashboard.py started")

import pandas as pd
import argparse
import base64
import io
import matplotlib.pyplot as plt
from datetime import datetime
import sys
import os
import math

# ---------------------------------------------------------
# Argument parsing
# ---------------------------------------------------------
parser = argparse.ArgumentParser(description="Generate HTML dashboard from classified key results.")
parser.add_argument("input_csv", help="Input CSV with classification and health_score")
parser.add_argument("output_html", help="Output HTML dashboard file")
parser.add_argument("input_name", help="Name of the input dataset")
args = parser.parse_args()

input_csv = args.input_csv
output_html = args.output_html
input_name = args.input_name

# ---------------------------------------------------------
# Helper: Convert matplotlib figure to base64 <img> tag
# ---------------------------------------------------------
def fig_to_base64(fig):
    buf = io.BytesIO()
    fig.savefig(buf, format="png", bbox_inches="tight")
    buf.seek(0)
    encoded = base64.b64encode(buf.read()).decode("utf-8")
    plt.close(fig)
    return f'<img src="data:image/png;base64,{encoded}" />'

# ---------------------------------------------------------
# Main dashboard generator
# ---------------------------------------------------------
def main():
    print("DEBUG: Attempting to read CSV:", input_csv)

    try:
        df = pd.read_csv(input_csv)
        print("DEBUG: Loaded CSV with", len(df), "rows and", len(df.columns), "columns")
    except Exception as e:
        print("ERROR: Failed to read CSV:", e)
        return

    # ---------------------------------------------------------
    # Summary stats
    # ---------------------------------------------------------
    total_keys = len(df)
    class_counts = df["classification"].value_counts()
    avg_health = df["health_score"].mean()
    min_health = df["health_score"].min()
    max_health = df["health_score"].max()



    # ---------------------------------------------------------
    # Compute shared dynamic y-axis max
    # ---------------------------------------------------------
    max_class_freq = class_counts.max()
    max_health_freq = df["health_score"].value_counts().max()
    max_y = max(max_class_freq, max_health_freq)

    # Round up to nearest 1000 for clean ticks
    max_y = int(math.ceil(max_y / 1000.0) * 1000)

    # Add proportional headroom (5% of the rounded max)
    buffer = int(0.05 * max_y)
    max_y += buffer

    # ---------------------------------------------------------
    # Chart 1: PASS/WARN/FAIL bar chart
    # ---------------------------------------------------------
    fig1, ax1 = plt.subplots(figsize=(6, 4))
    class_counts.plot(kind="bar", ax=ax1, color=["green", "orange", "red"])
    ax1.set_xticklabels(ax1.get_xticklabels(), rotation=0, ha='center')
    ax1.set_title("Classification Distribution")
    ax1.set_xlabel("Classification")
    ax1.set_ylabel("Count")
    ax1.set_ylim(0, max_y)
    fig1.tight_layout()
    chart_class_dist = fig_to_base64(fig1)

    # ---------------------------------------------------------
    # Chart 2: Health score histogram
    # ---------------------------------------------------------
    fig2, ax2 = plt.subplots(figsize=(6, 4))
    df["health_score"].plot(kind="hist", bins=20, ax=ax2, color="blue")
    ax2.set_title("Health Score Distribution")
    ax2.set_xlabel("Health Score")
    ax2.set_ylabel("Frequency")
    ax2.set_ylim(0, max_y)
    fig2.tight_layout()
    chart_health_hist = fig_to_base64(fig2)

    # ---------------------------------------------------------
    # Per-Test Failure Rates (dynamic, sorted, color-coded)
    # ---------------------------------------------------------

    # 1. Detect all *_pass columns automatically
    test_cols = [col for col in df.columns if col.endswith("_pass")]

    # 2. Compute failure rates
    failure_rates = 1 - df[test_cols].mean()

    # 3. Clean labels
    clean_names = [
      name.replace("_pass", "").replace("_", " ").title()
      for name in failure_rates.index
    ]
    failure_rates.index = clean_names

    # 4. Sort by failure rate descending
    failure_rates = failure_rates.sort_values(ascending=False)

    # 5. Color-code by severity
    colors = []
    for rate in failure_rates:
        if rate < 0.02:
            colors.append("green")
        elif rate < 0.05:
            colors.append("orange")
        else:
            colors.append("red")

    # 6. Add y-axis buffer
    max_y = failure_rates.max()
    buffered_max_y = max_y * 1.10

    # 7. Plot the chart
    fig3, ax3 = plt.subplots(figsize=(6, 4))
    failure_rates.plot(kind="bar", ax=ax3, color=colors)

    ax3.set_title("Per-Test Failure Rates (%)")
    ax3.set_ylabel("Failure Rate (%)")
    ax3.set_xlabel("Test")
    ax3.set_ylim(0, buffered_max_y)

    # Force horizontal x-axis labels
    ax3.set_xticklabels(failure_rates.index, rotation=0, ha='center')

    # Add percentage labels
    for i, val in enumerate(failure_rates.values):
        ax3.text(i, val + (buffered_max_y * 0.02), f"{val*100:.2f}%",
             ha='center', va='bottom', fontsize=9)

    fig3.tight_layout()
    chart_failure_rates = fig_to_base64(fig3)

    # ---------------------------------------------------------
    # Summary Table
    # ---------------------------------------------------------

    # Optional: test categories
    test_categories = {
        "Monobit": "Frequency",
        "Runs": "Frequency",
        "Serial": "Correlation",
        "Apen": "Entropy",
        "Block Freq": "Frequency",
        "Longest Run": "Runs",
        "Rank": "Matrix",
        "Fft": "Spectral",
        "Non Overlapping Template": "Template",
        "Overlapping Template": "Template"
    }

    summary_df = pd.DataFrame({
    "Test": failure_rates.index,
    "Failure Rate (%)": (failure_rates.values * 100).round(2),
    "Total Failures": (failure_rates.values * len(df)).round().astype(int),
    "Total Keys Tested": len(df),
    "Category": [test_categories.get(name, "Other") for name in failure_rates.index]
    })

    summary_table_html = summary_df.to_html(index=False)

    # ---------------------------------------------------------
    # Build HTML output
    # ---------------------------------------------------------
    html = f"""
<html>
<head>
    <meta charset="UTF-8">
    <title>Key Health Dashboard</title>
    <style>
        body {{
            font-family: Arial, sans-serif;
            margin: 40px;
        }}

        /* Match Dashboard 1 spacing */
        section {{
            margin-bottom: 40px;
        }}

        /* Match Dashboard 1 button style */
        .nav-button {{
            display:inline-block;
            padding:8px 14px;
            background:#007acc;
            color:white;
            text-decoration:none;
            border-radius:6px;
            margin-bottom:20px;
        }}

        /* Compact chart sizing for Health Dashboard */
        img {{
            width: 100%;
            max-width: 600px;
            border: 1px solid #ccc;
            margin-bottom: 20px;
        }}

        /* Flexbox layout for side-by-side charts */
        .chart-row {{
            display: flex;
            flex-wrap: wrap;
            gap: 40px;
            margin-top: 20px;
        }}
        .chart-half {{
            flex: 1;
            min-width: 400px;
        }}

        /* Table styling (same as Dashboard 1) */
        table {{
            border-collapse: collapse;
            margin-top: 20px;
            margin-bottom: 40px;
            width: 100%;
            margin-left: auto;
            margin-right: auto;
        }}
        table, th, td {{
            border: 1px solid #ccc;
        }}
        th, td {{
            padding: 8px 12px;
        }}
        th {{
            background: #f2f2f2;
            text-align: center;
        }}
    </style>
</head>

<body>

    <h1>Key Health Dashboard</h1>

    <p>
      <a href="key_analysis_dashboard.html" class="nav-button">
        Open Key Analysis Dashboard
      </a>
    </p>

    <p><strong>Input File:</strong> {input_name}</p>

    <section>
        <h2>Summary Statistics</h2>
        <p>Total Keys: {total_keys}</p>
        <p>Average Health Score: {avg_health:.2f}</p>
        <p>Min Health Score: {min_health:.2f}</p>
        <p>Max Health Score: {max_health:.2f}</p>
    </section>

	<section style="border-top: 3px solid #ccc; padding-top: 30px; margin-top: 60px;">
        <h2>Classification Criteria</h2>
        <table>
            <thead>
                <tr>
                    <th>Status</th>
                    <th>Description</th>
                    <th>Thresholds</th>
                </tr>
            </thead>
            <tbody>
                <tr>
                    <td style="color:green;"><strong>PASS</strong></td>
                    <td>All statistical tests passed</td>
                    <td>
                        p-values &ge; 0.01<br>
                        min-entropy &ge; 0.95
                    </td>
                </tr>
                <tr>
                    <td style="color:orange;"><strong>WARN</strong></td>
                    <td>Borderline statistical results</td>
                    <td>
                        0.001 &le; p-values &lt; 0.01<br>
                        0.90 &le; min-entropy &lt; 0.95
                    </td>
                </tr>
                <tr>
                    <td style="color:red;"><strong>FAIL</strong></td>
                    <td>Critical statistical failure</td>
                    <td>
                        p-values &lt; 0.001<br>
                        min-entropy &lt; 0.90
                    </td>
                </tr>
            </tbody>
        </table>

        <div style="
            background: #f7f9fc;
            border-left: 4px solid #4a90e2;
            padding: 10px 14px;
            margin: 15px 0 25px 0;
            border-radius: 4px;
            font-size: 0.9em;
            color: #444;
        ">
            <span style="font-size: 1.1em; margin-right: 6px;">ℹ️</span>
            Detailed explanations for each statistical test (monobit, runs, serial, apent, etc.) 
            are shown directly beneath each chart in the <strong>Key Analysis Dashboard</strong>.
        </div>
    </section>

    <section>
        <h2>Entropy vs. Min-Entropy</h2>
        <p>
        Randomness quality is measured in several ways. Two important metrics used in this dashboard are 
        <strong>entropy</strong> and <strong>min-entropy</strong>. They sound similar, but they capture different
        aspects of unpredictability.
        </p>

        <table>
            <thead>
                <tr>
                    <th>Metric</th>
                    <th>What It Measures</th>
                    <th>Interpretation</th>
                </tr>
            </thead>
            <tbody>
                <tr>
                    <td><strong>Entropy</strong></td>
                    <td>Average unpredictability across all outcomes</td>
                    <td>High entropy reflects the general shape of randomness.</td>
                </tr>
                <tr>
                    <td><strong>Min-Entropy</strong></td>
                    <td>Worst-case predictability of the most likely outcome</td>
                    <td>A stricter measure, critical for cryptographic safety.</td>
                </tr>
            </tbody>
        </table>
    </section>

    <section>
        <h2>Generator Health Score Formula</h2>
        <table>
            <thead>
                <tr>
                    <th>Component</th>
                    <th>Weight</th>
                    <th>Description</th>
                </tr>
            </thead>
            <tbody>
                <tr>
                    <td>Mean Min-Entropy</td>
                    <td>40%</td>
                    <td>Higher entropy → healthier generator</td>
                </tr>
                <tr>
                    <td>Mean P-Values</td>
                    <td>40%</td>
                    <td>Average of monobit, runs, serial, and apent tests</td>
                </tr>
                <tr>
                    <td>Duplicate Penalty</td>
                    <td>20%</td>
                    <td>More duplicates → lower score</td>
                </tr>
            </tbody>
        </table>
    </section>

    <section style="border-top: 3px solid #ccc; padding-top: 30px; margin-top: 60px;"> 
        <h2>Distributions</h2>

        <div class="chart-row">
            <div class="chart-half">
                <h3>Classification Distribution</h3>
                <div style="max-width:600px;">
                    {chart_class_dist}
                </div>
            </div>

            <div class="chart-half">
                <h3>Health Score Distribution</h3>
                <div style="max-width:600px;">
                    {chart_health_hist}
                </div>
            </div>
        </div>

        <div class="chart">
            <h3>Per-Test Failure Rates</h3>
            <div style="max-width:600px;">
                {fig_to_base64(fig3)}
            </div>
            <h3 style="margin-top:20px;">Per‑Test Summary Table</h3>
                {summary_table_html}
        </div>
    </section>

</body>
</html>
"""



    # ---------------------------------------------------------
    # Write output HTML
    # ---------------------------------------------------------
    with open(output_html, "w") as f:
        f.write(html)

    print(f"Dashboard written to {output_html}")

# ---------------------------------------------------------
# Entry point
# ---------------------------------------------------------
if __name__ == "__main__":
    main()
