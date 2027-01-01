build: 
	source .venv/bin/activate && python -m py_compile kagami/main.py
run:
	source .venv/bin/activate && cd kagami && python -u main.py

