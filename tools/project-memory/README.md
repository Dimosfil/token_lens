# Project Memory

This folder stores concise, implementation-driving project knowledge for AI
agents.

Use Markdown and JSON files here for human-reviewable memory. Use the local
SQLite database only as a generated search index that can be rebuilt from git
tracked files.

## Documentation Versus Summary Versus Project Memory

`README.md`, `docs/`, and runbooks are project documentation: overview,
functionality, stack, commands, operations, troubleshooting, and examples.
`tools/summary/` is compact handoff state for the current or recent chat.
`tools/project-memory/` is long-lived implementation-driving knowledge:
algorithms, business rules, workflow contracts, state machines, invariants,
architecture decisions, and verification guarantees.

Do not store raw work results, generated product outputs, screenshots, photos,
crawled/downloaded files, large logs, model outputs, build artifacts, export
bundles, or run datasets in this folder. Put those files in a project-local
artifact, evidence, output, data, or docs-asset location and keep only compact
summaries, manifests, checksums, or links here when they are needed for a
decision, behavior contract, failure, or verification result.

Likewise, do not put product material in `tools/` by default. `tools/` is for
durable development and agent tooling such as scripts, adapters, bootstrap
commands, deployment helpers, verification helpers, agent-memory tooling, and
redacted examples or manifests. Product runtime/source packages, product plugin
implementations, product tests, full product documentation, product outputs,
and selected-run artifacts need the project's normal source, test,
documentation, output, evidence, data, build, release, or docs-asset locations.

Executable file type does not make a script durable tooling. Keep single-task
research probes, exploratory scripts, ad hoc collectors, and throwaway
diagnostics out of `tools/`, `tools/research/`, `tools/probes/`, and similar
subtrees. Prefer inline execution or the project's documented ignored
scratch/temp location outside `tools/`; remove the temporary script after use
and preserve only required evidence in its normal artifact location.

Write project-memory documents so another agent could rebuild the project on a
different language, framework, platform, or UI stack and preserve the same
behavior. Code is the current implementation; project-memory specifications are
the portable behavioral source of truth.

Recommended specification structure:

```text
tools/project-memory/
  architecture-migrations.md
  specs/
    features/
    business-rules/
    data-model/
    integration-contracts/
      connected-projects.md
```

Split documents by meaning. Keep feature algorithms, business logic,
architecture contracts, and implementation mapping searchable as separate
focused files instead of one giant document.

Keep a short link for each active specification in this README, or point to the
project's canonical spec index. When a spec is added, renamed, moved, or
retired, update that index in the same change and check its relative links.
Label implemented, planned, and historical behavior in specs when they could
be confused. For current-implementation claims, record the last check date and
source or test paths; dates alone do not prove the claim.

Keep specs concise and current. Revise the relevant contract when behavior
changes; do not append a transcript of every task. Link to source, tests, docs,
and evidence rather than copying their full contents here. Generated SQLite or
vector indexes may help retrieval as the project grows, but the reviewable
contracts remain focused Markdown files.

Keep the current technology stack in project documentation. For compatibility,
GI-enabled projects may keep the stack inventory at:

```text
tools/project-memory/specs/technology-stack.md
```

If the project uses another canonical file such as `docs/technology-stack.md`,
link to it instead of maintaining two independent stack descriptions. Record
verified languages, runtimes, frameworks, package managers, build/test tools,
storage, external services, commands, evidence paths, and open gaps. Update it
when stack components are added, removed, upgraded, replaced, or materially
reconfigured.

Keep user-facing functionality, stack, commands, and operations in project
documentation unless a compatibility path is explicitly linked.

Keep a connected-projects register when this project depends on, researches,
vendors, or regularly interacts with external repositories, cloned examples,
service projects, libraries, docs sites, upstream tools, or sibling workspaces:

```text
tools/project-memory/specs/integration-contracts/connected-projects.md
```

For each connected project, record its purpose, business or architectural role,
local folder when applicable, canonical Git/package/docs URLs, service IDs or
runtime endpoints, owner/source of truth, data or API contract, setup/update
commands, privacy and access boundaries, status, caveats, and why this project
needs it. Agents should read the register before touching integrations or
external project folders, and update it when a connected project is added,
removed, moved, replaced, or given a new role.

## SQLite Index

Recommended local database:

```text
tools/project-memory/project_memory.sqlite
```

Rebuild it from git tracked repository content:

```powershell
python .\tools\project-memory\build_project_memory_index.py rebuild
```

When the user reports a recurring agent-rule failure or asks for such bugs to be
logged, add a compact entry to the shared library's
`updates/USER_REPORTED_AGENT_BUG_LOG.md` when available, or to the local
instruction-updates folder as intake when it is not.

Prefer the `updates/` folder in an available checkout/cache of the canonical
shared-instruction source repo when this repository is being maintained:

Check index size:

```powershell
python .\tools\project-memory\build_project_memory_index.py stats
```

Search indexed content:

```powershell
python .\tools\project-memory\build_project_memory_index.py search "gi config"
```

Export semantic-ready chunks for a future embedding adapter:

```powershell
python .\tools\project-memory\build_project_memory_index.py export-chunks
```

Build a local Chroma vector index from the exported chunks:

```powershell
uv run --with chromadb python .\tools\project-memory\build_chroma_index.py rebuild
```

Run semantic search through Chroma:

```powershell
uv run --with chromadb python .\tools\project-memory\build_chroma_index.py query "semantic startup retrieval"
```

Run local RAG health checks and retrieval evals:

```powershell
uv run --with chromadb python .\tools\project-memory\rag_check.py run
```

The check verifies that `rag-system.json` is readable, generated indexes are
ignored, SQLite chunks match the semantic corpus, Chroma records match the
semantic corpus when vector retrieval is enabled, and the reviewable eval cases
in `retrieval-evals.json` return at least one expected source in the configured
top results.

The database is ignored by git. Commit this README, durable Markdown notes,
preference JSON files, and indexing scripts instead.

Use SQLite for deterministic project facts and graphs: paths, symbols, exact
references, generated identifiers, asset links, reverse dependencies, commands,
failures, and evidence-backed notes. In Unity-like projects, this can include
`.meta` GUID mappings, prefab/scene/material/script references, and
assembly-definition dependencies.

Keep logical separation between code memory and specification memory. Code
memory tracks current implementation facts such as files, symbols, commands,
schemas, and errors. Specification memory tracks product behavior, business
rules, feature algorithms, workflow contracts, architecture migrations, and
verification guarantees. Small projects may use one SQLite database with source
metadata. Larger projects should split code and spec indexes into separate
databases, schemas, collections, or source groups.

Use vector retrieval only as a second semantic layer for conceptual questions
over curated notes, summaries, architecture docs, and selected chunks. Do not
replace exact graph queries with embeddings, and always verify current source
files before editing because generated indexes can be stale.

## RAG System Structure

This repository records its expandable RAG configuration in:

```text
tools/project-memory/rag-system.json
```

The current mode is SQLite FTS. Chroma, Qdrant, pgvector, or other vector stores
should be added as retrieval adapters behind the same structure rather than as a
replacement for project memory.

Generated semantic exports such as `tools/project-memory/semantic-corpus.jsonl`
are ignored and should be rebuilt from tracked source files.

The generated Chroma index under `tools/project-memory/vector-index/chroma` is
ignored and can be rebuilt from `semantic-corpus.jsonl`.

## Optional Code Intelligence

Keep project memory authoritative for requirements, workflows, decisions,
business rules, exact project metadata, and durable notes. For deeper symbol,
call/dependency, Git-risk, or code-health evidence, configure the optional
`code_intelligence` section in `rag-system.json` and use:

```powershell
python .\tools\project-memory\code_intelligence.py status
python .\tools\project-memory\code_intelligence.py route "who calls this symbol?"
python .\tools\project-memory\code_intelligence.py invoke context MySymbol
```

Keep the provider disabled until it is separately installed, indexed, and
verified. Only allowlist read-only MCP tools, keep generated indexes ignored,
and verify provider results against current source. Repowise is the first
tested adapter, not a hard dependency. Follow
`patterns/CODE_INTELLIGENCE_ADAPTERS.md`.

## Activation Limits And Diagnostics

Start with Markdown specifications and targeted search. Use generated databases
when size or retrieval failures justify them.

Default SQLite/FTS activation limits:

- tracked text sources exceed 50 files;
- project-memory Markdown/JSON exceeds 25 files or about 200 KB;
- feature specifications exceed 10 files;
- exact retrieval repeatedly misses paths, commands, symbols, or feature specs;
- startup restore needs too many focused file reads.

Default vector activation limits:

- semantic-ready chunks exceed 300;
- curated project-memory specs exceed about 500 KB;
- feature specifications exceed 25 files;
- conceptual retrieval misses relevant memory at least three times;
- multiple agents need conceptual lookup over the same memory.

Use `gi sql` to inspect SQLite/FTS readiness and metrics. The agent should read
`rag-system.json`, run the local stats helper when available, count memory/spec
files, compare them with limits, and report whether SQL indexing is absent,
current, stale, or recommended.

Use `gi vector` to inspect vector readiness and metrics. The agent should read
embedding/vector metadata, check semantic corpus size and chunk count, run the
vector adapter status helper when available, and report collection, record
count, index path, freshness caveats, and readiness.

Use `gi tools rebuild evals` or `gi rag rebuild evals` to run the configured
RAG checks without rebuilding source indexes. A failing eval means retrieval may
still be structurally present but not yet trustworthy for that kind of question.

## Suggested Files

- `pending-tasks.md`: active project-wide plans and multi-step work.
- `STUDY_PLAN.md`: roadmap for understanding the project.
- `git-preferences.json`: commit-message language preferences.
- `system-preferences.json`: agent user-facing working language preferences.
- `verification-preferences.json`: optional final task-result review setting;
  configure with `ги проверка` (On/Off/Cancel). Default: enabled. This controls
  the additional review after execution, not required project checks.
- `rag-system.json`: RAG source, exclusion, retrieval, context-packet, and
  writeback configuration.
- `architecture-migrations.md`: major architecture rewrites, platform moves,
  framework replacements, and storage/service/routing migrations.
- `specs/`: platform-neutral feature, business-rule, data-model, and
  integration-contract specifications.
- `specs/integration-contracts/connected-projects.md`: register of external
  repositories, services, libraries, docs, tools, and sibling workspaces.
- `retrieval-evals.json` or `semantic-retrieval-evals.md`: small eval set for
  keyword, semantic, and hybrid retrieval quality.
- `rag_check.py`: optional health and retrieval eval runner.
- `code_intelligence.py`: optional provider-neutral MCP bridge for symbol,
  dependency, risk, and health evidence.
- `build_chroma_index.py`: optional local Chroma adapter when semantic
  retrieval is enabled.
- `NOTES.md`: reviewable export of durable notes from local agent memory.
- `architecture.md`: verified architecture notes.
- `decisions.md`: durable decisions and rationale.
- `known-issues.md`: recurring bugs, caveats, and workarounds.

Avoid folders such as `evidence/`, `photos/`, `outputs/`, `runs/`, `exports/`,
or `builds/` inside project memory unless the project has explicitly defined
them as small, reviewable manifests rather than raw artifact storage.

## Task Planning

For analysis, refactoring, migration, or multi-step implementation tasks, keep a
concise checklist in `pending-tasks.md` or a dedicated task plan in this folder.

Include:

- goal
- planned changes
- execution order
- risks or dependencies
- verification steps

Update progress as meaningful steps complete. Keep plans task-relevant and avoid
full diffs, large logs, generated outputs, secrets, credentials, or private
production data.

## Rule

If a future agent would waste time rediscovering the same fact, write it down.

## GI Instruction Kit Contracts

- [Accepted instruction-kit updates](specs/instruction-kit-auto-update.md)
- [Scope authorization and verification](specs/authorization-and-verification.md)
- [Build output policy](specs/build-output-policy.md)
- [Git completion](specs/git-finish.md)
- [Optional code intelligence](specs/integration-contracts/code-intelligence.md)
- [OpenCode GI lifecycle](specs/integration-contracts/opencode-gi-lifecycle.md)
- [Unity MCP routing](specs/integration-contracts/unity-mcp-routing.md)
- [Project tester](specs/project-tester.md)
- [Raw log body maintenance](specs/raw-log-maintenance.md)
- [System mechanism and responsibility](specs/system-mechanism-gate.md)
- [Task completion review](specs/task-completion-review.md)
