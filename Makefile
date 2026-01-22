# ------------------------------------------------------------
# Random Key Analysis Pipeline — Final Makefile (fixed + portable)
# ------------------------------------------------------------

PROJECT_ROOT := "$(dir $(abspath $(lastword $(MAKEFILE_LIST))))"
PYTHON := python3

print-root:
	@echo "$(PROJECT_ROOT)"

INPUT_FILES := $(wildcard inputs/*.txt)
BASENAMES := $(basename $(notdir $(INPUT_FILES)))

CLEANUP ?= 1

# ------------------------------------------------------------
# Parallelism configuration
# ------------------------------------------------------------

NUM_CORES := $(shell getconf _NPROCESSORS_ONLN 2>/dev/null || nproc 2>/dev/null || sysctl -n hw.ncpu 2>/dev/null || echo 4)

fast:
	@echo "Running batch with $(NUM_CORES) parallel jobs"
	$(MAKE) -j $(NUM_CORES) batch

cores:
	@echo "Detected CPU cores: $(NUM_CORES)"

slow:
	@echo "Running batch in single-threaded mode"
	$(MAKE) -j 1 batch

help:
	@echo ""
	@echo "Available Make targets:"
	@echo "  batch        - Run full pipeline for all inputs"
	@echo "  fast         - Run batch using all CPU cores ($(NUM_CORES))"
	@echo "  slow         - Run batch single-threaded"
	@echo "  cores        - Print detected CPU core count"
	@echo "  reset        - Delete all results/"
	@echo "  clean_one    - Delete results for a single input (NAME=...)"
	@echo "  CLEANUP=0    - Preserve the chunks/ directory"
	@echo "  help         - Show this help message"
	@echo ""
# ------------------------------------------------------------
# Preflight target - environment, inputs, scripts, structure
# ------------------------------------------------------------

preflight:
	@echo "=== Preflight: Starting environment validation ==="

	@echo "[1/8] Checking Python interpreter..."
	@command -v $(PYTHON) >/dev/null 2>&1 || \
        (echo "ERROR: python3 not found in PATH" && exit 1)
	@$(PYTHON) -c "import sys; sys.exit(0 if sys.version_info >= (3,8) else 1)" || \
        (echo "ERROR: Python >= 3.8 required" && exit 1)
	@echo "    OK: Python found and version is acceptable."

	@echo "[2/8] Checking virtual environment (keyenv/)..."
	@test -d keyenv || \
        (echo "ERROR: keyenv/ virtual environment missing" && exit 1)
	@test -f keyenv/bin/activate || \
        (echo "ERROR: keyenv/bin/activate missing — venv incomplete" && exit 1)
	@echo "    OK: keyenv/ exists."

	@echo "[3/8] Checking required Python scripts..."
	@for f in parse_chunks.py validate_chunks.py test_keys.py \
              analyze_keys_dashboard.py classify_keys.py generate_dashboard.py; do \
        test -f "$$f" || (echo "ERROR: Missing script: $$f" && exit 1); \
    done
	@echo "    OK: All required scripts present."

	@echo "[4/8] Checking inputs/ directory..."
	@test -d inputs || \
        (echo "ERROR: inputs/ directory missing" && exit 1)
	@test -n "$(INPUT_FILES)" || \
        (echo "ERROR: No .txt files found in inputs/" && exit 1)
	@echo "    OK: inputs/ directory and input files detected."

	@echo "[5/8] Checking directory structure..."
	@test -d Documentation || \
        (echo "ERROR: Documentation/ directory missing" && exit 1)
	@test -f Documentation/AmeraKey_Statistical_Test_Suite.pdf || \
        (echo "ERROR: Missing required PDF in Documentation/" && exit 1)
	@echo "    OK: Documentation structure valid."

	@echo "[6/8] Checking write permissions..."
	@touch .preflight_write_test 2>/dev/null || \
        (echo "ERROR: Cannot write to project root" && exit 1)
	@rm -f .preflight_write_test
	@echo "    OK: Write permissions confirmed."

	@echo "[7/8] Checking requirements.txt consistency..."
	@if test -f requirements.txt; then \
        . keyenv/bin/activate && pip freeze > .preflight_req_tmp; \
        diff -q requirements.txt .preflight_req_tmp >/dev/null || \
            echo "WARNING: requirements.txt does not match current environment"; \
        rm -f .preflight_req_tmp; \
    else \
        echo "NOTE: requirements.txt not found - skipping consistency check"; \
    fi
	@echo "    OK: requirements.txt check complete."

	@echo "[8/8] Checking Makefile variables..."
	@test -n "$(PROJECT_ROOT)" || \
        (echo "ERROR: PROJECT_ROOT failed to resolve" && exit 1)
	@test -n "$(NUM_CORES)" || \
        (echo "ERROR: NUM_CORES detection failed" && exit 1)
	@echo "    OK: Makefile variables valid."

	@echo "=== Preflight: All checks passed successfully ==="

# ------------------------------------------------------------
# Top-level target
# ------------------------------------------------------------

batch: $(addprefix results/, $(addsuffix /DONE, $(BASENAMES)))
	@echo "Batch pipeline complete for inputs: $(BASENAMES)"

all: batch

# ------------------------------------------------------------
# Per-input pipeline
# ------------------------------------------------------------

results/%/DONE: inputs/%.txt
	@echo "=== Processing input $< -> results/$* ==="
	@mkdir -p "results/$*/chunks"
	@mkdir -p "results/$*/logs"

	@echo "[results/$*] Stage 1: parse_chunks.py"
	@cd "results/$*" && \
	    $(PYTHON) "$(PROJECT_ROOT)/parse_chunks.py" \
	        -i "$(PROJECT_ROOT)/$<" \
	        -o chunks --bits 256 \
	        > "logs/parse_$$(date +\"%Y-%m-%d_%H-%M-%S\").log" 2>&1

	@echo "[results/$*] Stage 2: validate_chunks.py"
	@cd "results/$*" && \
	    $(PYTHON) "$(PROJECT_ROOT)/validate_chunks.py" \
	        --dir chunks --bits 256 --strict-name \
	        > "logs/validate_$$(date +\"%Y-%m-%d_%H-%M-%S\").log" 2>&1

	@echo "[results/$*] Stage 3: test_keys.py"
	@cd "results/$*" && \
	    $(PYTHON) "$(PROJECT_ROOT)/test_keys.py" \
	        > "logs/perkey_$$(date +\"%Y-%m-%d_%H-%M-%S\").log" 2>&1

	@echo "[results/$*] Stage 4: analyze_keys_dashboard.py"
	@cd "results/$*" && \
	    $(PYTHON) "$(PROJECT_ROOT)/analyze_keys_dashboard.py" \
	        key_results.csv \
	        key_analysis_dashboard.html \
	        "$*" \
	        > "logs/analyze_$$(date +\"%Y-%m-%d_%H-%M-%S\").log" 2>&1

	@echo "[results/$*] Stage 5: classify_keys.py"
	@cd "results/$*" && \
	    $(PYTHON) "$(PROJECT_ROOT)/classify_keys.py" \
	        key_results_with_score.csv \
	        key_results_with_classification.csv \
	        > "logs/classify_$$(date +\"%Y-%m-%d_%H-%M-%S\").log" 2>&1

	@echo "[results/$*] Stage 6: generate_dashboard.py"
	@cd "results/$*" && \
	    $(PYTHON) "$(PROJECT_ROOT)/generate_dashboard.py" \
	        key_results_with_classification.csv \
	        key_health_dashboard.html \
	        "$*" \
	        > "logs/dashboard_$$(date +\"%Y-%m-%d_%H-%M-%S\").log" 2>&1

ifeq ($(CLEANUP),1)
	@echo "[results/$*] Cleanup: removing chunks directory..."
	@rm -rf "results/$*/chunks"
	@echo "[results/$*] Cleanup complete."
endif

	@echo "=== Finished input $< -> results/$* ==="
	@touch $@

# ------------------------------------------------------------
# Utility targets
# ------------------------------------------------------------

reset:
	rm -rf results/
	@echo "All results reset."

clean_one:
ifdef NAME
	rm -rf "results/$(NAME)/"
	@echo "Results reset for input: $(NAME)"
else
	@echo "ERROR: specify NAME, e.g. 'make clean_one NAME=run1'"
	@false
endif

# ------------------------------------------------------------
# Requirements.txt target
# ------------------------------------------------------------

requirements.txt:
	@echo "Generating requirements.txt..."
	@. keyenv/bin/activate && pip freeze > requirements.txt


# ------------------------------------------------------------
# Distribution target
# ------------------------------------------------------------

dist:
	@echo "Creating clean distribution archive..."
	@rm -rf dist_tmp
	@mkdir dist_tmp

	@cp analyze_keys_dashboard.py dist_tmp/
	@cp classify_keys.py dist_tmp/
	@cp generate_dashboard.py dist_tmp/
	@cp hash_rng.py dist_tmp/
	@cp parse_chunks.py dist_tmp/
	@cp test_keys.py dist_tmp/
	@cp validate_chunks.py dist_tmp/
	@cp Makefile dist_tmp/
	@cp requirements.txt dist_tmp/

	@mkdir -p dist_tmp/Documentation
	@cp Documentation/AmeraKey_Statistical_Test_Suite.pdf dist_tmp/Documentation/

	@mkdir -p dist_tmp/Inputs
	@mkdir -p dist_tmp/results

	@cd dist_tmp && zip -r ../KeyAnalysisProject.zip .
	@rm -rf dist_tmp
	@echo "Distribution archive created: KeyAnalysisProject.zip"

.PHONY: all batch reset clean_one fast slow cores help dist

