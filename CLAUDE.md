# CLAUDE.md

Guidelines for AI assistants working on the **geo-embeddings** repository.

## Project Overview

**geo-embeddings** is a Python project for geographic/geospatial embeddings. It is licensed under MIT (Copyright 2026 Eshan Prashar).

**Current status:** Early-stage — the repository has been initialized with `.gitignore`, `LICENSE`, and a placeholder `README.md`. No source code, configuration, or dependencies exist yet.

## Repository Structure

```
geo-embeddings/
├── .gitignore          # Python-focused gitignore (comprehensive)
├── LICENSE             # MIT License
├── README.md           # Project title only
└── CLAUDE.md           # This file
```

## Language and Tooling

- **Language:** Python (inferred from `.gitignore` patterns)
- **Expected tooling** (based on `.gitignore` entries):
  - Testing: pytest
  - Type checking: mypy
  - Linting/formatting: ruff
  - Virtual environments: venv / `.venv`
  - Package management: poetry, uv, pdm, or pip (not yet decided)
  - Documentation: Sphinx or mkdocs

## Development Conventions

### Project setup (when established)

No `pyproject.toml`, `setup.py`, `requirements.txt`, or similar exists yet. When one is created, follow these conventions:

- Prefer `pyproject.toml` as the single source of project metadata
- Pin dependency versions for reproducibility
- Separate dev dependencies from runtime dependencies

### Code style

- Follow PEP 8
- Use type hints for function signatures
- Use snake_case for functions and variables, PascalCase for classes
- Keep modules focused and small

### Testing

- No tests exist yet
- When added, use `pytest` and place tests in a `tests/` directory
- Mirror the source structure: `src/geo_embeddings/foo.py` → `tests/test_foo.py`

### Git

- Write clear, concise commit messages
- Do not commit `.env` files, credentials, or API keys
- The `.gitignore` is already configured for Python projects
- Always create a feature branch from main
- Use conventional commits (feat:, fix:, refactor:)
- Run tests before committing
- Never push directly to main

## Common Commands

None defined yet. When the project matures, document commands here:

```shell
# Example (update when pyproject.toml / Makefile exists):
# pip install -e ".[dev]"    # Install in editable mode with dev deps
# pytest                     # Run tests
# ruff check .               # Lint
# ruff format .              # Format
# mypy src/                  # Type check
```

## Key Files to Know

| File | Purpose |
|------|---------|
| `CLAUDE.md` | AI assistant guidelines (this file) |
| `README.md` | Project documentation (placeholder) |
| `LICENSE` | MIT License |
| `.gitignore` | Python-specific ignore rules |

## Notes for AI Assistants

- This repo is in its earliest stage. When scaffolding new code, propose a clear directory layout before writing files.
- Prefer a `src/geo_embeddings/` package layout (src layout) for new Python packages.
- Always check for and respect any `pyproject.toml` or config files that may be added later.
- Update this `CLAUDE.md` as the project evolves — add build commands, architecture notes, and conventions as they are established.
