.PHONY: check

check:
	@python3 -I .claude/skills/plan-fact/pf.py --selftest
	@python3 -m json.tool .claude/settings.json >/dev/null
	@test -L AGENTS.md && test "$$(readlink AGENTS.md)" = "CLAUDE.md" && test -e AGENTS.md || { echo "AGENTS.md: симлинк на CLAUDE.md отсутствует или битый" >&2; exit 1; }
	@links=$$(find .agents -type l) && test -n "$$links" && for l in $$links; do test -e "$$l" || { echo "битый симлинк: $$l" >&2; exit 1; }; done
	@for s in .claude/skills/*; do name=$$(basename "$$s"); test -L ".agents/skills/$$name" && test -e ".agents/skills/$$name" || { echo ".agents/skills/$$name: отсутствует симлинк скилла" >&2; exit 1; }; done
	@test -s .template/version && grep -Eq '^v[0-9]+\.[0-9]+\.[0-9]+$$' .template/version || { echo ".template/version: пуст или не vX.Y.Z" >&2; exit 1; }
	@echo "OK: harness-template $$(cat .template/version)"
