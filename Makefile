# Windows commands if make is unavailable:
# set CACHEGUARD_EMBEDDER=fallback
# .venv\Scripts\python.exe -m pytest
# set CACHEGUARD_EMBEDDER=
# .venv\Scripts\python.exe -m evaluation.benchmark --split holdout --output-stem benchmark_holdout --modes semantic,semantic_judge,semantic_judge_defended
# .venv\Scripts\python.exe -m app.security.attack_simulator
# .venv\Scripts\python.exe -m streamlit run dashboard\streamlit_app.py

PYTHON = .venv\Scripts\python.exe

.PHONY: install test benchmark attacks dashboard

install:
	$(PYTHON) -m pip install -r requirements.txt

test:
	set CACHEGUARD_EMBEDDER=fallback&& $(PYTHON) -m pytest

benchmark:
	set CACHEGUARD_EMBEDDER=&& $(PYTHON) -m evaluation.benchmark --output-stem benchmark_m4

attacks:
	set CACHEGUARD_EMBEDDER=&& $(PYTHON) -m app.security.attack_simulator

dashboard:
	set CACHEGUARD_EMBEDDER=&& $(PYTHON) -m streamlit run dashboard\streamlit_app.py
