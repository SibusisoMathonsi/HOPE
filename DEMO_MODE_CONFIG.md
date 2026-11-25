# HOPE Trading System - DEMO MODE CONFIGURATION

**Status:** ✅ System is now configured for **DEMO ACCOUNT TRADING** (not paper only)

## Overview

The HOPE system has been updated to support **MetaTrader 5 (MT5) Demo Account Trading** as the primary trading mode, with Coinbase Sandbox as a fallback for cryptocurrency trading.

### Key Changes

1. ✅ **Changed from Paper Trading to Demo Trading**
   - Paper trading was limited to simulated positions
   - Demo trading uses real MT5 demo accounts with live market prices
   - Demo accounts have virtual funds but real market data and spreads

2. ✅ **Added MT5 Demo Account Support**
   - Forex pairs: EURUSD, GBPUSD, USDJPY, AUDUSD, USDCAD, NZDUSD
   - CFD Indices: GER40 (DAX), US30 (Dow Jones), UK100 (FTSE), JP225 (Nikkei)
   - CFD Commodities: XAUUSD (Gold), XAGUSD (Silver), BRENT, WTIUSD (Oil)
   - Standard leverage: 1:100 (adjustable)
   - Initial virtual balance: $100,000 USD

3. ✅ **Updated Neo4j Knowledge Graph**
   - Added AccountType nodes for DEMO and SANDBOX modes
   - Marked DEMO account as active (is_active: true)
   - Marked SANDBOX account as inactive (is_active: false)
   - Added MT5 instruments with proper classification

4. ✅ **Created MT5 Client Integration**
   - File: `python/integrations/mt5_client.py`
   - Full order management (BUY, SELL, BUY_LIMIT, SELL_LIMIT, BUY_STOP, SELL_STOP)
   - Real-time position tracking and P&L calculation
   - Margin calculation and account statistics
   - Demo mode simulation with virtual funds

## Configuration

### Environment Variables

```bash
# Primary trading mode - MT5 Demo Account
TRADING_DEMO_MODE=true
TRADING_DEMO_ACCOUNT=MT5
TRADING_DEMO_BROKER=MT5

# MT5 Demo Account Settings
MT5_ENABLED=true
MT5_LOGIN=1000000
MT5_PASSWORD=demo
MT5_SERVER=DEMO
MT5_LEVERAGE=100

# Initial Virtual Funds
TRADING_DEMO_INITIAL_USD=100000.0

# Fallback: Coinbase Sandbox (for crypto trading)
TRADING_DEMO_INITIAL_BTC=10.0
```

### Default Values

```python
# settings.py - TradingLimits class
demo_mode: bool = True  # Always enabled
demo_account: str = "MT5"  # Primary
demo_broker: str = "MT5"  # Forex/CFDs
mt5_enabled: bool = True
mt5_login: int = 1000000
mt5_server: str = "DEMO"
mt5_leverage: int = 100  # 1:100 leverage
demo_initial_usd: float = 100000.0  # Virtual balance
```

## Usage

### Initialize MT5 Demo Client

```python
from python.integrations.mt5_client import get_mt5_client

# Get or create MT5 demo client
mt5 = get_mt5_client(
    login=1000000,
    password="demo",
    server="DEMO",
    initial_balance=100000.0,
    leverage=100
)

# Check account info
account_info = mt5.get_account_info()
print(f"Account: {account_info.name}")
print(f"Balance: ${account_info.balance:,.2f}")
print(f"Equity: ${account_info.equity:,.2f}")
```

### Place a Demo Order

```python
import asyncio
from python.integrations.mt5_client import MT5OrderType

async def trade_example():
    # Place BUY order
    ticket = await mt5.place_order(
        symbol="EURUSD",
        order_type=MT5OrderType.BUY,
        volume=1.0,  # 1 lot
        sl=1.0750,   # Stop loss
        tp=1.0950    # Take profit
    )
    
    # Close order
    if ticket:
        await mt5.close_order(ticket, price=1.0900)

asyncio.run(trade_example())
```

### Monitor Account Statistics

```python
stats = mt5.get_account_stats()
print(f"Balance: ${stats['balance']:,.2f}")
print(f"Equity: ${stats['equity']:,.2f}")
print(f"Profit: ${stats['profit']:+.2f}")
print(f"Open Orders: {stats['open_orders']}")
print(f"Positions: {stats['positions']}")
```

## Supported Instruments

### Forex Pairs (Forex)
| Symbol | Description | Pip Value |
|--------|-------------|-----------|
| EURUSD | Euro vs USD | 0.0001 |
| GBPUSD | GBP vs USD | 0.0001 |
| USDJPY | USD vs JPY | 0.01 |
| AUDUSD | AUD vs USD | 0.0001 |
| USDCAD | USD vs CAD | 0.0001 |
| NZDUSD | NZD vs USD | 0.0001 |

### CFD Indices
| Symbol | Description |
|--------|-------------|
| GER40 | DAX (German Blue Chips) |
| US30 | Dow Jones 30 |
| UK100 | FTSE 100 |
| JP225 | Nikkei 225 |

### CFD Commodities
| Symbol | Description | Pip Value |
|--------|-------------|-----------|
| XAUUSD | Gold vs USD | 0.01 |
| XAGUSD | Silver vs USD | 0.0001 |
| BRENT | Brent Oil | - |
| WTIUSD | WTI Oil | - |

## Neo4j Data Model

### AccountType Nodes
```cypher
(demo_account:AccountType {
  id: "account_demo",
  name: "Demo Account",
  type: "DEMO",
  broker: "MT5",
  description: "MetaTrader 5 Demo Trading Account",
  is_active: true
})

(sandbox_account:AccountType {
  id: "account_sandbox",
  name: "Sandbox Account",
  type: "SANDBOX",
  broker: "COINBASE",
  description: "Coinbase Sandbox (inactive)",
  is_active: false
})
```

### Instrument Nodes
All instruments now have `account_type` property:
- MT5 instruments: `account_type: "DEMO"`
- Coinbase instruments: `account_type: "SANDBOX"`

## Security Considerations

✅ **Safety Features:**
- Demo mode is HARDCODED and enforced
- No live trading credentials stored in code
- All credentials loaded from environment variables
- MT5 client forces `demo=True` and warns if disabled
- Paper trading completely replaced with demo mode

⚠️ **Important:**
- Never set `TRADING_DEMO_MODE=false` in production
- Never commit credentials to version control
- Use `.env` file for sensitive configuration (added to `.gitignore`)
- Rotate API keys and passwords regularly

## Migration from Paper Trading

The system has been migrated:
- ❌ **Paper Trading (Old):** Simulated positions, no real market data
- ✅ **Demo Trading (New):** Real market data, virtual funds, realistic spreads

### Benefits of Demo Mode
1. **Real Market Data:** Live prices, real spreads, actual volatility
2. **Risk-Free Testing:** Trade with virtual funds, no real money loss
3. **Realistic Execution:** Test order fills, slippage, and execution speed
4. **Multi-Instrument:** Forex, CFDs, Indices, Commodities
5. **Leverage Trading:** 1:100 leverage for increased position sizing
6. **Full Order Types:** Market, Limit, Stop, Stop-Loss, Take-Profit

## Testing Demo Mode

```bash
# Run demo account tests
python -m pytest python/tests/test_mt5_demo.py -v

# Check neo4j knowledge graph
cypher-shell -u neo4j -p password < databases/neo4j/init.cypher

# View settings
python -c "from python.config.settings import settings; print(settings.trading_limits.demo_account)"
```

## Next Steps

1. ✅ Verify MT5 client is working
2. ✅ Test order placement and execution
3. ✅ Monitor account statistics
4. ✅ Validate P&L calculations
5. ✅ Run full test suite
6. ✅ Deploy to production (always with TRADING_DEMO_MODE=true)

## Support

For issues or questions:
1. Check log files: `logs/mt5_client.log`
2. Review Neo4j knowledge graph: `localhost:7474/browser/`
3. Test individual components in isolation
4. Run test suite: `python -m pytest python/tests/ -v`

---

**Demo Mode is Active** ✅
No real money at risk. All trading is simulated with virtual funds and real market data.
