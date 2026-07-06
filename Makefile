.PHONY: check test syntax lint

check: syntax lint test

test:
	python3 -m unittest discover -s tests -v

syntax:
	bash -n cli/childguard cli/_install.sh agent/remote-install.sh scripts/setup-controller.sh
	python3 -c 'compile(open("agent/sbin/childguard-agent", encoding="utf-8").read(), "agent/sbin/childguard-agent", "exec")'
	python3 -c 'import json; json.load(open("agent/profile.default.json"))'

lint:
	shellcheck --severity=error -x cli/childguard cli/_install.sh agent/remote-install.sh scripts/setup-controller.sh
