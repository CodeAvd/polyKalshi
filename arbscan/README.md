# Arbitrage Scanner & Executor

A quantitative arbitrage scanner for delta-neutral spreads on prediction markets.

## Overview

This system detects and (eventually) executes cross-platform arbitrage opportunities on prediction markets like Polymarket, Kalshi, and others. The core strategy is to find mispriced identical events across platforms where you can:

1. **Buy** outcome X on platform A at price P_A
2. **Sell** outcome X on platform B at price P_B (where P_B > P_A)
3. Lock in a **fixed profit** regardless of the actual outcome

The system accounts for all real-world costs:
- Trading fees (maker/taker)
- Slippage (order book depth analysis)
- Minimum tick sizes and rounding

## Status: MVP (v0.1) - Scanner Only

Current capabilities:
- ✅ Mock adapters for testing pipeline
- ✅ Manual event matching across platforms
- ✅ Fee and slippage calculation
- ✅ Opportunity detection with net edge calculation
- ✅ SQLite storage for opportunities
- ✅ Structured logging
- ✅ CLI for scanning and history

Not yet implemented:
- ❌ Real platform integrations (Polymarket, Kalshi)
- ❌ Auto-execution
- ❌ WebSocket support for live data
- ❌ Fuzzy matching for events
- ❌ Web UI dashboard

## Quick Start

### Installation

1. **Clone the repository:**

```bash
git clone <your-repo>
cd arbscan
```

2. **Install dependencies:**

Using pip:
```bash
pip install -e ".[dev]"
```

Or using uv (recommended):
```bash
uv pip install -e ".[dev]"
```

3. **Set up configuration:**

```bash
cp .env.example .env
cp config.yaml.example config.yaml
```

Edit these files to configure:
- Minimum edge threshold
- Position sizes
- Fee structures
- Event mappings

### Usage

**Scan for opportunities:**

```bash
arbscan scan
```

**Scan with custom config:**

```bash
arbscan scan --config config.yaml --output opportunities.json
```

**View historical opportunities:**

```bash
arbscan history --limit 10
```

**Help:**

```bash
arbscan --help
arbscan scan --help
```

## Project Structure

```
arbscan/
├── arbscan/
│   ├── __init__.py
│   ├── cli.py                 # Command-line interface
│   ├── config.py              # Configuration management
│   ├── domain/                # Core domain models
│   │   ├── models.py          # Market, Opportunity, Position, etc.
│   │   └── money.py           # Money and Percentage types
│   ├── adapters/              # Platform adapters
│   │   ├── base.py            # Abstract adapter interface
│   │   └── mock.py            # Mock adapter for testing
│   ├── matching/              # Cross-platform matching
│   │   └── manual_map.py      # Manual event mapping
│   ├── engine/                # Core arbitrage logic
│   │   ├── costs.py           # Fee calculation
│   │   ├── slippage.py        # Slippage estimation
│   │   └── opportunities.py   # Opportunity detection
│   ├── storage/               # Data persistence
│   │   └── db.py              # SQLite database
│   └── observability/         # Logging and monitoring
│       └── log.py             # Structured logging
├── tests/                     # Test suite
├── config.yaml.example        # Example configuration
├── .env.example               # Example environment variables
└── pyproject.toml             # Project dependencies and tooling
```

## Architecture

### Data Flow

```
1. Fetch Markets
   ├─ MockAdapter (for testing)
   └─ [Future: Polymarket, Kalshi adapters]

2. Match Events
   └─ ManualMatcher (config-based mapping)

3. Fetch Order Books
   └─ Get depth for each market

4. Find Opportunities
   ├─ Calculate gross edge (price difference)
   ├─ Subtract fees (platform-specific)
   ├─ Subtract slippage (depth-based)
   └─ Check if net edge > minimum threshold

5. Output Results
   ├─ Console output
   ├─ SQLite database
   └─ JSON file (optional)
```

### Core Components

**Domain Models** (`arbscan/domain/`)
- `Money`: Precise decimal arithmetic for financial calculations
- `Market`: Represents a prediction market on a platform
- `OrderBook`: Bid/ask levels with liquidity depth
- `Opportunity`: A profitable arbitrage spread
- `Position`: One leg of a two-leg arbitrage

**Adapters** (`arbscan/adapters/`)
- Abstract `PlatformAdapter` interface
- `MockAdapter`: Generates fake market data for testing
- Future: `PolymarketAdapter`, `KalshiAdapter`

**Matching** (`arbscan/matching/`)
- `ManualMatcher`: Maps events across platforms using config file
- Future: Fuzzy matching with string similarity + manual overrides

**Engine** (`arbscan/engine/`)
- `CostCalculator`: Platform-specific fee calculation
- `SlippageEstimator`: Order book depth analysis
- `OpportunityFinder`: Core arbitrage detection logic

**Storage** (`arbscan/storage/`)
- SQLite database for opportunities
- Queryable history with filters

**Observability** (`arbscan/observability/`)
- Structured logging with `structlog`
- JSON output mode for production
- Human-readable mode for development

## Configuration

### Environment Variables (`.env`)

```bash
# Logging
LOG_LEVEL=INFO
JSON_LOGS=false

# Database
DB_PATH=data/arbscan.db

# Scanning
MIN_EDGE_PCT=0.01      # 1% minimum net edge
POSITION_SIZE=1000.0   # $1000 per leg
SCAN_INTERVAL=60       # Seconds between scans
```

### Config File (`config.yaml`)

```yaml
# Enabled platforms
platforms:
  - mock_a
  - mock_b

# Fee configuration
fees:
  mock_a:
    maker: 0.001  # 0.1%
    taker: 0.002  # 0.2%
  mock_b:
    maker: 0.0015
    taker: 0.0025

# Manual event mapping
event_mapping:
  event_0:
    - mock_a_market_0
    - mock_b_market_0
  event_1:
    - mock_a_market_2
    - mock_b_market_2
```

## Development

### Running Tests

```bash
pytest
```

With coverage:
```bash
pytest --cov=arbscan --cov-report=html
```

### Linting

```bash
ruff check .
```

Auto-fix issues:
```bash
ruff check --fix .
```

### Type Checking

```bash
mypy arbscan
```

### Code Style

This project uses:
- **ruff** for linting and formatting
- **mypy** for type checking
- **pytest** for testing

All tools are configured in `pyproject.toml`.

## How It Works

### The Arbitrage Strategy

Prediction markets price binary outcomes (YES/NO) between $0 and $1. The sum of YES and NO prices should equal $1 (minus fees and spreads).

**Example:**

Platform A:
- YES price: $0.42
- NO price: $0.58

Platform B:
- YES price: $0.60
- NO price: $0.40

**Arbitrage:**
1. Buy YES on Platform A for $0.42
2. Sell YES on Platform B for $0.60 (or equivalently, buy NO for $0.40)

**Payoff:**
- If YES wins: +$1 from A, -$1 to B = $0 + spread
- If NO wins: $0 from A, +$1 from B = $1 - spread
- Net: You paid $0.42 + $0.40 = $0.82, receive $1 → **$0.18 gross profit**

After fees (~0.5%) and slippage (~$0.01), net profit might be **$0.15** on $0.82 invested = **18% return**.

### Edge Calculation

```python
# Gross edge
gross_edge = (sell_price - buy_price) * shares

# Costs
total_fees = fee_a + fee_b
total_slippage = slippage_a + slippage_b

# Net edge
net_edge = gross_edge - total_fees - total_slippage

# Return on capital
net_edge_pct = net_edge / capital_required
```

### Slippage Estimation

The system walks the order book to estimate realistic execution:

```python
def estimate_execution(order_book, target_notional, side):
    """Walk order book to find average fill price."""
    remaining = target_notional
    total_cost = 0
    total_shares = 0
    
    for level in order_book.levels:
        if remaining <= 0:
            break
        
        take_amount = min(level.size, remaining)
        shares = take_amount / level.price
        
        total_cost += take_amount
        total_shares += shares
        remaining -= take_amount
    
    avg_price = total_cost / total_shares
    slippage = abs(avg_price - best_price) * total_shares
    
    return avg_price, slippage
```

## Next Steps (Post-MVP)

### Phase 2: Real Platform Integration
- [ ] Polymarket adapter (REST + WebSocket)
- [ ] Kalshi adapter
- [ ] Rate limit handling and retry logic
- [ ] Authentication and API key management

### Phase 3: Execution
- [ ] Order placement logic
- [ ] Fill monitoring
- [ ] Partial fill handling
- [ ] One-leg-filled kill switch
- [ ] Position reconciliation

### Phase 4: Advanced Matching
- [ ] Fuzzy string matching for event names
- [ ] Time-window matching (same start time ±5 min)
- [ ] Manual override system
- [ ] UI for reviewing and confirming matches

### Phase 5: Risk Controls
- [ ] Max exposure per event/platform
- [ ] Time-to-expiry filters
- [ ] Settlement rule verification
- [ ] Capital allocation limits

### Phase 6: UI Dashboard
- [ ] Web interface for opportunities
- [ ] Position tracking
- [ ] PnL dashboard
- [ ] Configuration management
- [ ] Event matching review tool

## Testing

The project includes comprehensive tests for all core logic:

- `test_money.py`: Money and Percentage arithmetic
- `test_costs.py`: Fee calculation
- `test_slippage.py`: Slippage estimation from order books
- `test_opportunities.py`: End-to-end opportunity detection

Run tests with:
```bash
pytest -v
```

## FAQ

**Q: Why mock adapters first?**

A: Building with mocks lets us validate the full pipeline (matching → pricing → edge → output) without getting stuck on API quirks, rate limits, or authentication. Once the core logic works, adding real adapters is straightforward.

**Q: How accurate is slippage estimation?**

A: Our depth-based estimation is conservative. Real execution may be better (if you use limit orders) or worse (if liquidity disappears). For MVP, we assume immediate market orders.

**Q: What about withdrawal/deposit delays?**

A: Not yet modeled. In a real system, you'd need capital on both platforms simultaneously, and factor in opportunity cost of locked capital.

**Q: Why SQLite instead of PostgreSQL?**

A: Simplicity for MVP. SQLite is file-based, zero-config, and fast enough for thousands of opportunities per day. Upgrade to Postgres later if needed.

**Q: What about gas fees for on-chain markets?**

A: Polymarket is on Polygon (cheap gas), but yes, gas should be factored in. The `CostCalculator` can be extended to include per-transaction fixed costs.

## License

MIT (or your preferred license)

## Contributing

Contributions welcome! Areas that need work:

1. Real platform adapters (Polymarket, Kalshi, Manifold, etc.)
2. Fuzzy matching improvements
3. WebSocket support for live data
4. Web UI dashboard
5. Better test coverage
6. Documentation improvements

Please open an issue before starting major work.

## Contact

[Your contact info or Discord/Telegram]

---

**Disclaimer:** This software is for educational and research purposes. Trading prediction markets involves financial risk. Always test thoroughly with small amounts before scaling up. Ensure compliance with relevant regulations in your jurisdiction.
