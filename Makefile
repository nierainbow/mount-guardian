.PHONY: test install

test:
	python3 tests/test_guardian.py

install:
	bash scripts/install-local.sh
