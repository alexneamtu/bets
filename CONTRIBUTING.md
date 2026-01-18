# Contributing to Sports Betting Optimizer

Thank you for your interest in contributing! This guide will help you get started.

## Development Setup

### Backend Setup
```bash
cd backend
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
# Edit .env with your configuration
```

### Frontend Setup
```bash
cd frontend
npm install
cp .env.example .env
# Edit .env with your configuration
```

## Running Tests

### Backend Tests
```bash
cd backend
source venv/bin/activate
pytest --cov=app
```

### Frontend Tests
```bash
cd frontend
npm test
```

## Code Quality

Before submitting a PR, ensure:

1. **All tests pass**
   ```bash
   # Backend
   pytest

   # Frontend
   npm test
   ```

2. **Code is formatted**
   ```bash
   # Backend
   black app/ tests/
   ruff check app/ tests/

   # Frontend
   npm run lint
   npm run format
   ```

3. **Type hints are added** (Python)
   ```bash
   mypy app/
   ```

4. **No security vulnerabilities**
   ```bash
   # Backend
   pip install safety
   safety check

   # Frontend
   npm audit
   ```

## Commit Messages

Use conventional commits:
- `feat: Add Dixon-Coles model integration`
- `fix: Correct EV calculation for draw outcomes`
- `docs: Update API documentation`
- `test: Add tests for Poisson adapter`
- `refactor: Extract configuration to separate file`

## Pull Request Process

1. Fork the repository
2. Create a feature branch (`git checkout -b feat/amazing-feature`)
3. Make your changes
4. Add tests for new functionality
5. Ensure all tests pass
6. Update documentation
7. Commit your changes
8. Push to your fork
9. Open a Pull Request

## Code of Conduct

- Be respectful and inclusive
- Provide constructive feedback
- Focus on the code, not the person
- Help others learn and grow

## Questions?

Open an issue or discussion on GitHub.
