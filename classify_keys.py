#!/usr/bin/env python3
import pandas as pd
import argparse
import sys

def classify_key(num_failed_tests):
    if num_failed_tests <= 1:
        return "PASS"
    elif num_failed_tests == 2:
        return "WARN"
    else:
        return "FAIL"

def compute_health_score(num_failed_tests, total_tests):
    passed = total_tests - num_failed_tests
    return round((passed / total_tests) * 100, 2)

def main():
    parser = argparse.ArgumentParser(description="Classify keys and compute health metrics.")
    parser.add_argument("input_csv", help="Input CSV file")
    parser.add_argument("output_csv", help="Output CSV file with classification added")
    args = parser.parse_args()

    try:
        df = pd.read_csv(args.input_csv)
    except Exception as e:
        print(f"Error reading input CSV: {e}")
        sys.exit(1)

    pvalue_cols = [c for c in df.columns if c.endswith("_p")]

    excluded = {"chi2_p", "serial_chi2"}
    pvalue_cols = [c for c in pvalue_cols if c not in excluded]

    print(f"Using p-value columns for scoring: {pvalue_cols}")
    print(f"Excluded (invalid for 256-bit keys): {excluded}")

    for col in pvalue_cols:
        df[col.replace("_p", "_pass")] = df[col] >= 0.01

    df["failed_tests"] = (df[pvalue_cols] < 0.01).sum(axis=1)

    df["classification"] = df["failed_tests"].apply(classify_key)

    total_tests = len(pvalue_cols)
    df["health_score"] = df["failed_tests"].apply(
        lambda x: compute_health_score(x, total_tests)
    )

    try:
        df.to_csv(args.output_csv, index=False)
    except Exception as e:
        print(f"Error writing output CSV: {e}")
        sys.exit(1)

    print("\n=== Classification Summary ===")
    summary = df["classification"].value_counts().to_frame("count")
    summary["percentage"] = (summary["count"] / len(df) * 100).round(2)
    print(summary)

    print("\n=== Health Score Distribution ===")
    print(df["health_score"].describe())

    print(f"\nOutput written to: {args.output_csv}")

if __name__ == "__main__":
    main()
