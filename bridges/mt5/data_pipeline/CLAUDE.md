# CLAUDE.md — MT5 Data Pipeline (Dukascopy Downloader)

> **Location**: `bridges/mt5/data_pipeline/`
> **Purpose**: Download tick data from Dukascopy and convert to MT5 .fxt/.hst format

---

## 🎯 MODULE OVERVIEW

Provides high-quality tick data for MT5 backtesting. Dukascopy offers free tick data from 2003+ for major forex pairs and some CFDs.

---

## 🔧 KEY FILES

| File | Purpose |
|------|---------|
| `dukascopy_downloader.py` | Main downloader + MT5 format converter |
| `__init__.py` | Package init |

---

## 🏗️ ARCHITECTURE

```
Dukascopy (HTTP)
        │
        ▼
┌───────────────────────┐
│  DukascopyDownloader  │  Download .csv.gz (tick data)
│  dukascopy_downloader │
└───────────┬───────────┘
            │
            ▼
┌───────────────────────┐
│  MT5FormatConverter   │  Convert to .fxt (ticks) + .hst (bars)
│  (same file)          │
└───────────┬───────────┘
            │
            ▼
      MT5 Data Folder
      /history/<broker>/<symbol>.fxt
      /history/<broker>/<symbol>.hst
```

---

## 🚀 USAGE

### Command Line
```bash
cd bridges/mt5/data_pipeline

# Download single symbol
python -m dukascopy_downloader \
    --symbol EURUSD \
    --start 2020-01-01 \
    --end 2024-12-31 \
    --output data/tick/dukascopy

# Download multiple symbols
python -m dukascopy_downloader \
    --symbols EURUSD,GBPUSD,XAUUSD,BTCUSD \
    --start 2022-01-01 \
    --end 2024-12-31

# Convert existing CSV to MT5 format
python -m dukascopy_downloader \
    --convert \
    --input data/tick/dukascopy/EURUSD_2024.csv \
    --symbol EURUSD \
    --mt5-path "~/AppData/Roaming/MetaQuotes/Terminal/<TerminalID>/history/ICMarkets-Demo"
```

### Python API
```python
from dukascopy_downloader import DukascopyDownloader, MT5FormatConverter

downloader = DukascopyDownloader(output_dir="data/tick/dukascopy")

# Download
files = downloader.download_range(
    symbol="EURUSD",
    start_date="2020-01-01",
    end_date="2024-12-31"
)

# Convert to MT5 format
converter = MT5FormatConverter()
for f in files:
    converter.csv_to_mt5(
        csv_path=f,
        symbol="EURUSD",
        mt5_history_path=r"C:\Users\<user>\AppData\Roaming\MetaQuotes\Terminal\<TerminalID>\history\ICMarkets-Demo"
    )
```

---

## 📊 SUPPORTED SYMBOLS

### Forex Majors (Full History from 2003)
- EURUSD, GBPUSD, USDJPY, USDCHF, AUDUSD, NZDUSD, USDCAD

### Forex Minors
- EURGBP, EURJPY, GBPJPY, CHFJPY, EURCHF, EURAUD, GBPAUD, etc.

### Metals
- XAUUSD (Gold), XAGUSD (Silver)

### Indices (CFD)
- US30 (DJI), US100 (NAS100), US500 (SPX500), GER40, UK100, JPN225

### Crypto
- BTCUSD, ETHUSD, LTCUSD, XRPUSD

### Not Available
- Futures (NQ, ES, GC, CL, etc.) — Use NT8/CME data instead
- Individual stocks

---

## 📁 OUTPUT FORMATS

### Dukascopy CSV (Raw)
```
GMT,Open,High,Low,Close,Volume
2024.01.01 00:00:00.000,1.09500,1.09505,1.09495,1.09502,12.5
2024.01.01 00:00:00.100,1.09502,1.09507,1.09500,1.09505,8.3
...
```

### MT5 .fxt (Tick Data)
Binary format: header + tick records
- Each tick: time (datetime), bid, ask, last, volume, flags

### MT5 .hst (Bar Data)
Binary format: header + bar records
- Each bar: time, open, high, low, close, tick_volume, spread, real_volume

---

## ⚙️ CONFIGURATION

### MT5 History Path
Default: Auto-detect from `MT5_TERMINAL_ID` env var:
```
~/AppData/Roaming/MetaQuotes/Terminal/<TerminalID>/history/<Broker>/
```

Override with `--mt5-path` or `MT5_HISTORY_PATH` env var.

### Broker Mapping
| Broker | Folder Name |
|--------|-------------|
| IC Markets | `ICMarkets-Demo` / `ICMarkets-Live` |
| Pepperstone | `Pepperstone-Demo` / `Pepperstone-Live` |
| Darwinex | `Darwinex-Demo` / `Darwinex-Live` |

---

## 🐛 TROUBLESHOOTING

| Issue | Solution |
|-------|----------|
| 404 Not Found | Symbol not available on Dukascopy, check spelling |
| Download timeout | Increase timeout, check network, try smaller date range |
| MT5 doesn't see data | Wrong history path, wrong broker folder, MT5 restart needed |
| .fxt corrupt | Re-download, verify CSV integrity, check converter version |
| Gaps in data | Weekends/holidays — normal for forex |

---

## 🔗 INTEGRATION

- **MT5 Backtest**: Uses .fxt/.hst files in Strategy Tester
- **MCP Server**: `run_backtest` requires data to exist
- **Quant Dash**: Backtest results depend on data quality

---

## 📝 STATUS

**IMPLEMENTED & VERIFIED** — Imports successfully, downloads and converts data.

Files verified:
- `dukascopy_downloader.py` — ✅ Imports OK, downloads CSV, converts to .fxt/.hst