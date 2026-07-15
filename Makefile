PYTHON ?= python3
MANIFEST_OUT ?= ../AutobcjFind-MANIFEST.sha256
ARCHIVE_OUT ?= ../AutobcjFind-github.tar.gz

.PHONY: install install-research configure doctor demo test preflight check manifest archive verify-archive release

install:
	$(PYTHON) -m pip install -e ".[test]"

install-research:
	$(PYTHON) -m pip install -e ".[all]"

configure:
	PYTHONDONTWRITEBYTECODE=1 $(PYTHON) scripts/configure_local_performance.py --root .

doctor:
	PYTHONDONTWRITEBYTECODE=1 $(PYTHON) -m autobcjfind doctor

demo:
	PYTHONDONTWRITEBYTECODE=1 $(PYTHON) -m autobcjfind demo all

test:
	PYTHONDONTWRITEBYTECODE=1 $(PYTHON) -m pytest

preflight:
	PYTHONDONTWRITEBYTECODE=1 $(PYTHON) scripts/release_preflight.py --root .

check: test preflight

manifest:
	PYTHONDONTWRITEBYTECODE=1 $(PYTHON) scripts/generate_release_manifest.py --root . --output $(MANIFEST_OUT)

archive:
	PYTHONDONTWRITEBYTECODE=1 $(PYTHON) scripts/build_release_archive.py --root . --output $(ARCHIVE_OUT)

verify-archive:
	PYTHONDONTWRITEBYTECODE=1 $(PYTHON) scripts/verify_release_manifest.py --archive $(ARCHIVE_OUT) --expected-prefix AutobcjFind

release: check archive verify-archive
