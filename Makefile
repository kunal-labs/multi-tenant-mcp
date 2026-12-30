.PHONY: build test run clean help

build:
	@./scripts/build.sh

test:
	@./scripts/test.sh

run:
	@./scripts/run.sh

clean:
	@./scripts/clean.sh

help:
	@./scripts/help.sh
