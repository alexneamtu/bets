# Project Instructions

## ⚠️ VERY IMPORTANT: Always Run All Checks Before Pushing

**NEVER push to the repository without running ALL checks first.** This has caused CI failures multiple times. The all-in-one command MUST be run before every push:

```bash
cd backend && black app/ tests/ && ruff check app/ tests/ --fix && mypy app/ --ignore-missing-imports && pytest tests/ -q
```

If ANY check fails, fix the issue and re-run ALL checks before pushing.

---

## Pre-Commit Checklist

**CRITICAL:** Before committing ANY changes, ALWAYS run these checks. CI will fail if you skip them.

### Backend Checks (from `/backend` directory)

Run this all-in-one command:

```bash
cd backend && black app/ tests/ && ruff check app/ --fix && ruff format app/ && mypy app/ --ignore-missing-imports
```

Or run individually:

1. **Format with black (CI uses this):**
   ```bash
   black app/ tests/
   ```

2. **Lint with ruff:**
   ```bash
   ruff check app/ --fix
   ```

3. **Format with ruff:**
   ```bash
   ruff format app/
   ```

4. **Type checking with mypy:**
   ```bash
   mypy app/ --ignore-missing-imports
   ```

5. **Run tests (optional but recommended):**
   ```bash
   pytest tests/ -v
   ```

### Quick All-in-One Command

```bash
cd backend && black app/ tests/ && ruff check app/ --fix && ruff format app/ && mypy app/ --ignore-missing-imports
```

## Common Issues

- **Mypy tuple unpacking errors**: When using `asyncio.gather(return_exceptions=True)`, results can be exceptions. Always check `isinstance(result, BaseException)` AND `isinstance(result, tuple)` before unpacking.

- **Black vs Ruff conflicts**: Black is the primary formatter for CI. Always run `black` first, then `ruff format`.

- **Unused imports**: Ruff will catch these with `--fix`. Always run `ruff check --fix` before committing.

- **Variable naming**: Use lowercase for variables inside functions, even for "constants".

## CI/CD Pipeline

GitHub Actions runs these checks on every push:
1. `black --check app/ tests/` - Formatting check
2. `ruff check app/ tests/` - Linting
3. `mypy app/` - Type checking
4. `pytest tests/` - Tests

**Always verify locally first to avoid failed builds.**

## Deployment

- Coolify auto-deploys on push to `main`
- Check container status: `ssh user@your-server "docker ps | grep backend"`
- Manual job trigger: `docker exec -e PYTHONPATH=/app <container_id> python -c "import asyncio; from app.jobs.daily_value_bets_job import run_daily_value_bets_job; asyncio.run(run_daily_value_bets_job())"`
