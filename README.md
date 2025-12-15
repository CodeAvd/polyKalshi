# polyKalshi - Arbitrage Scanner & Executor

A quantitative arbitrage scanner for delta-neutral spreads on prediction markets (Polymarket, Kalshi, and more).

## Status: MVP v0.1 - Scanner Only ✅

The **complete Day 1 foundation** has been built and tested:

✅ **Core Infrastructure**
- Python package with proper tooling (ruff, mypy, pytest)
- Structured logging with configurable output
- SQLite database for opportunities
- Configuration management (YAML + env vars)

✅ **Domain Models**
- `Money` and `Percentage` types with precise decimal arithmetic
- `Market`, `OrderBook`, `Opportunity`, `Position` models
- Clean separation of concerns

✅ **Adapters**
- Abstract `PlatformAdapter` interface
- `MockAdapter` for testing and development
- Ready for real platform integrations

✅ **Engine**
- `CostCalculator`: Platform-specific fee calculation
- `SlippageEstimator`: Order book depth analysis
- `OpportunityFinder`: Delta-neutral arbitrage detection

✅ **CLI**
- `arbscan scan`: Find opportunities
- `arbscan history`: View historical data
- Structured logging and JSON output

✅ **Testing**
- 17 passing tests covering all core logic
- 37% code coverage (focused on business logic)
- All linters and type checkers pass

## Quick Start

```bash
cd arbscan

# Install dependencies
pip install -e ".[dev]"

# Run a scan
arbscan scan

# View historical opportunities
arbscan history --limit 10

# Run tests
pytest -v

# Lint and type check
ruff check .
mypy arbscan
```

## Project Structure

```
arbscan/                    # Main Python package
  ├── domain/               # Core business models
  ├── adapters/             # Platform integrations
  ├── matching/             # Cross-market matching
  ├── engine/               # Arbitrage detection
  ├── storage/              # SQLite database
  ├── observability/        # Structured logging
  └── cli.py                # Command-line interface

tests/                      # Test suite
config.yaml.example         # Configuration template
.env.example                # Environment variables template
README.md                   # Comprehensive documentation
```

## What's Next?

See `arbscan/README.md` for:
- Detailed architecture documentation
- Configuration guide
- How arbitrage detection works
- Roadmap for Phase 2 (real platform integration)
- Roadmap for Phase 3 (execution engine)

## Definition of Done ✅

All Step 0 requirements completed:

- ✅ `python -m arbscan --help` works
- ✅ `pytest` runs and passes (17/17 tests)
- ✅ `ruff check .` passes (0 errors)
- ✅ `mypy arbscan` passes (strict mode, no errors)
- ✅ Full end-to-end pipeline works (adapters → matching → pricing → edge calculation → output)
- ✅ Comprehensive README with setup instructions
- ✅ Config examples and proper .gitignore

## Development

```bash
# Install
pip install -e ".[dev]"

# Test
pytest -v --cov=arbscan

# Lint
ruff check .
ruff format .

# Type check
mypy arbscan

# Run scan with config
arbscan scan --config config.yaml --output opportunities.json
```

## Architecture Highlights

**Money Type**: All financial calculations use `Decimal` arithmetic to avoid floating-point errors.

**Slippage Estimation**: Walks the order book to calculate realistic execution prices and slippage costs.

**Fee Modeling**: Platform-specific maker/taker fees with configurable rates.

**Edge Calculation**: `net_edge = gross_edge - fees - slippage`

**Mock Adapters**: Full pipeline testing without real API dependencies.

## License

MIT

---

**Day 1 Foundation Complete** - Ready for Phase 2: Real Platform Integration
