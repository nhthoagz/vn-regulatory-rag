export UV_PROJECT_ENVIRONMENT := $(HOME)/.venvs/vn-rag
export HF_HOME := $(HOME)/.cache/huggingface
export PYTHONUTF8 := 1

UV ?= uv
RUN ?= $(UV) run --frozen
T ?=

.PHONY: dirs setup lint leak parse-stats build rules golden eval eval-dev eval-test fetch-models ablate ablate-test ablate-header oos serve test t check ocr ocr-force ocr-best ocr-metrics deploy-space deploy-render

OCR_JOBS ?= 4
TESSDATA_BEST ?= $(HOME)/.local/share/tessdata_best

dirs:
	mkdir -p data/raw data/processed data/index logs results

setup: dirs
	$(UV) python pin 3.11
	$(UV) sync

lint:
	$(RUN) ruff check .

leak:
	$(RUN) python -m scripts.check_leak

parse-stats:
	$(RUN) python -m scripts.parse_stats

build:
	$(RUN) python -m scripts.build_index

rules:
	$(RUN) python -m scripts.extract_rules

golden:
	$(RUN) python -m scripts.make_golden --nl-file eval/nl_questions.jsonl

# Tune trên dev, chốt một lần trên test (SPEC §11).
eval: eval-dev eval-test

eval-dev:
	$(RUN) python -m scripts.eval --split dev --report results/eval_dev.json

eval-test:
	$(RUN) python -m scripts.eval --split test --report results/eval_test.json

fetch-models:
	$(RUN) python -m scripts.fetch_models

# Quét alpha trên dev để chọn cấu hình; test dùng alpha đã chốt từ dev.
ablate:
	$(RUN) python -m scripts.ablate_retrieval --split dev --report results/retrieval_ablation.json

ablate-test:
	$(RUN) python -m scripts.ablate_retrieval --split test \
		--alpha-from results/retrieval_ablation.json --report results/retrieval_ablation_test.json

ablate-header:
	$(RUN) python -m scripts.ablate_header all

oos:
	$(RUN) python -m scripts.tune_oos --split dev --report results/oos_thresholds.json

serve:
	$(RUN) uvicorn src.api.app:app --host 0.0.0.0 --port 8000

test:
	$(RUN) pytest

t:
	$(RUN) pytest -q $(T)

check: lint leak
	$(RUN) pytest -m "not realdata and not model and not llm"

ocr:
	$(RUN) python -m scripts.ocr --jobs $(OCR_JOBS)

ocr-force:
	$(RUN) python -m scripts.ocr --force --jobs $(OCR_JOBS)

ocr-best:
	$(RUN) python -m scripts.ocr --force --suffix=-best \
		--tessdata-dir $(TESSDATA_BEST) --jobs $(OCR_JOBS)

ocr-metrics:
	$(RUN) python -m scripts.ocr_metrics data/raw/*.txt

deploy-space:
	$(RUN) python -m scripts.deploy_space --private

deploy-render:
	$(RUN) python -m scripts.deploy_render

render-status:
	$(RUN) python -m scripts.deploy_render --status
