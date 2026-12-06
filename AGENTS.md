# AGENTS.md: rules for every AI agent working in this repository

Roles: **Claude** is the primary developer. **ChatGPT** does independent product and technical review (comments on PRs).
**Codex** does complementary implementation in its own `codex/*` branches.

1. Never push to `main`. Work in `feat/*`, `fix/*`, `codex/*` or `review/*` branches and open a PR.
2. Never rewrite or force-push another agent's branch. Build on top of it, or open a new PR.
3. Never commit secrets, `.env`, manuscripts, client data or real researcher information. Use synthetic or public test data.
4. Never use an LLM as a source of journal facts. Never invent metadata, benchmark results or expert validation.
5. Every journal fact must carry provenance (`ProvField`). Missing means `unavailable`, not a guess.
6. `pytest -q` must pass before a PR. Add tests with every feature.
7. Update `DEVELOPMENT_STATUS.md` and `CHANGELOG.md` in the same PR.
8. Do not purchase services or contact external parties (emails, submissions) without written authorization from RAI.
