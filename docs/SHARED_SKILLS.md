# Shared skills

The canonical project copies are checked in once at `.agents/skills/`, using the portable skills' original complete folders and resources from [kfirs/portable-skill-factory](https://github.com/kfirs/portable-skill-factory/tree/145bad5e7816c2a2117d78fedcf56d8dc5cc9408). Source revision: `145bad5e7816c2a2117d78fedcf56d8dc5cc9408` (verified against current main copies at adoption).

| File in portable factory | Git blob SHA |
|---|---|
| skills/okf-capabilities/SKILL.md | cb54649f5fb28fdc97646d0a38b9134ee9d7510a |
| skills/okf-capabilities/templates/card.md | 9a9da1e7281c5988b091df0fecb93a49befcc65f |
| skills/performance-journey-validation/SKILL.md | f99743cc25a1b8c88af7b4996f587c5485976e7d |
| skills/performance-journey-validation/references/benchmark-receipt.md | c4cadf5e2bada924ce6edb20decb9972c130820f |
| templates/pull_request_template.md | cb0405b2754ce761401b4b10cb2378a5d248513e |

The MIT license notice is preserved in `.agents/skills/LICENSE-portable-skill-factory`. The project's `AGENTS.md` adapts upstream starter guidance to actual boundaries and validation. Agent PR attribution and the template follow upstream. No unneeded full generated repository index or unrelated project skills are imported; the capability index is the lean navigation layer for this small codebase.

## Client selection

- **Codex:** project-level `.agents/skills/<name>/SKILL.md`, invoke `$okf-capabilities` or `$performance-journey-validation`.
- **Cursor:** project-level `.cursor/skills/<name>/SKILL.md` delegates to the same source; ask the agent to use the named skill.
- **Claude Code:** project-level `.claude/skills/<name>/SKILL.md` delegates to the same source; invoke `/okf-capabilities` or `/performance-journey-validation`. Root `CLAUDE.md` imports `AGENTS.md`.
- Clients which do not load skill entries automatically can read the canonical file directly, as instructed in `AGENTS.md`.
- Do not update per-client copies of the method. To update a skill, verify upstream revision, replace the full canonical resource folder, preserve its license, update the receipt above and validate paths.

Automatic activation in each native client has not yet been tested for this repository. Delegating entries are intentionally thin, with canonical file paths resolved from the repository root.
