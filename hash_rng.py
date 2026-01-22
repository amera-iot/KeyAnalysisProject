import hashlib

INPUT_FILE = "rng_output.txt"
OUTPUT_FILE = "output.txt"

def bin_to_bytes(bin_str: str) -> bytes:
    # Convert "010101..." → integer → bytes
    as_int = int(bin_str, 2)
    return as_int.to_bytes(len(bin_str) // 8, byteorder="big")

def sha256_to_bin(raw_bytes: bytes) -> str:
    # SHA-256 hash → bytes → int → 256-bit binary string
    digest = hashlib.sha256(raw_bytes).digest()
    as_int = int.from_bytes(digest, byteorder="big")
    return bin(as_int)[2:].zfill(256)

def main():
    with open(INPUT_FILE, "r") as infile, open(OUTPUT_FILE, "w") as outfile:
        for line in infile:
            cleaned = line.strip()
            if not cleaned:
                continue

            raw_bytes = bin_to_bytes(cleaned)
            hashed_bin = sha256_to_bin(raw_bytes)

            outfile.write(hashed_bin + "\n")

    print(f"Done. Wrote whitened 256-bit hashes to {OUTPUT_FILE}")

if __name__ == "__main__":
    main()
