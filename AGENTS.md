# Agent Rules

## Python (UV)
- Deps: `uv sync`, `uv add/rm <pkg>`
- Run: `uv run python <script>`

## Shell
- Use **PowerShell**
- Note: `&&` and `||` operators require PowerShell 7+ (PS 5.1: use `;` for sequential execution or `if ($?) { cmd }` for conditional execution)

## Commits
- Format: `<type>(<scope>): <subject>`
- Types: feat, fix, docs, style, refactor, perf, test, chore, ci, revert
- Example: `feat(auth): add login endpoint`