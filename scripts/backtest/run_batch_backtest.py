#!/usr/bin/env python3
"""
Batch Backtest Runner — Tests all MT5 CFD strategies via vectorized engine.
Maps each strategy type to appropriate vectorized implementation.
"""

import json
import sys
from pathlib import Path
from typing import Dict, List, Any
import pandas as pd

sys.path.insert(0, r"c:\Users\motwa\Downloads\Trishul")

from dash.quant_dash.backtester.vectorized_engine import (
    load_data, DataSpec, VectorizedBacktester, BacktestConfig,
    get_cost_model, SizingConfig, run_param_sweep,
    MACrossoverStrategy, DonchianBreakoutStrategy, OpeningRangeBreakoutStrategy,
    MeanReversionStrategy, Rsi2MeanReversionStrategy, KeltnerChannelStrategy,
    SupertrendStrategy, HeikinAshiStrategy, MacdDivergenceStrategy
)


# ──────────────────────────────────────────────────────────────────────
# STRATEGY TYPE MAPPING
# ──────────────────────────────────────────────────────────────────────

# Map strategy_type from hypothesis to vectorized strategy class + default params
STRATEGY_MAP = {
    'trend': {
        'class': MACrossoverStrategy,
        'defaults': {
            'ma_type': 'EMA',
            'sl_pips': 200,
            'tp_pips': 400,
            'risk_pct': 0.5,
            'max_spread_pips': 50.0,
        },
        'param_mapping': {
            'FastPeriod': 'fast_period',
            'SlowPeriod': 'slow_period',
            'AtrPeriod': 'sl_pips',  # Not directly used, but risk_pct scales with ATR
            'AtrMultiplier': 'tp_pips',
        }
    },
    'breakout': {
        'class': DonchianBreakoutStrategy,
        'defaults': {
            'atr_mult_sl': 2.0,
            'atr_mult_tp': 3.0,
            'risk_pct': 0.5,
        },
        'param_mapping': {
            'EntryPeriod': 'entry_period',
            'ExitPeriod': 'exit_period',
            'AtrPeriod': 'atr_period',
            'AtrMultiplier': 'atr_mult_sl',
        }
    },
    'orb': {
        'class': OpeningRangeBreakoutStrategy,
        'defaults': {
            'sl_atr_mult': 1.5,
            'tp_atr_mult': 2.5,
            'risk_pct': 0.5,
        },
        'param_mapping': {
            'OrPeriod': 'or_period_minutes',
            'AtrMultiplier': 'sl_atr_mult',
        }
    },
    'mean_reversion': {
        'class': MeanReversionStrategy,
        'defaults': {
            'bb_period': 20,
            'bb_deviation': 2.0,
            'rsi_period': 14,
            'rsi_ob': 70.0,
            'rsi_os': 30.0,
            'atr_period': 14,
            'atr_mult_sl': 2.0,
            'atr_mult_tp': 3.0,
            'risk_pct': 0.3,
        },
        'param_mapping': {
            'BbPeriod': 'bb_period',
            'BbDeviation': 'bb_deviation',
            'RsiPeriod': 'rsi_period',
            'RsiOB': 'rsi_ob',
            'RsiOS': 'rsi_os',
            'AtrPeriod': 'atr_period',
            'AtrMultiplier': 'atr_mult_sl',
        }
    },
    'rsi2_mean_reversion': {
        'class': Rsi2MeanReversionStrategy,
        'defaults': {
            'rsi_period': 2,
            'rsi_ob': 95.0,
            'rsi_os': 5.0,
            'atr_period': 14,
            'atr_mult_sl': 2.0,
            'atr_mult_tp': 3.0,
            'risk_pct': 0.25,
        },
        'param_mapping': {
            'RsiPeriod': 'rsi_period',
            'RsiOB': 'rsi_ob',
            'RsiOS': 'rsi_os',
            'AtrPeriod': 'atr_period',
            'AtrMultiplier': 'atr_mult_sl',
        }
    },
    'keltner': {
        'class': KeltnerChannelStrategy,
        'defaults': {
            'kc_period': 20,
            'kc_atr_period': 10,
            'kc_mult': 2.0,
            'atr_period': 14,
            'atr_mult_sl': 1.5,
            'atr_mult_tp': 2.5,
            'risk_pct': 0.5,
        },
        'param_mapping': {
            'KcPeriod': 'kc_period',
            'KcAtrPeriod': 'kc_atr_period',
            'KcMultiplier': 'kc_mult',
            'AtrPeriod': 'atr_period',
            'AtrMultiplier': 'atr_mult_sl',
        }
    },
    'supertrend': {
        'class': SupertrendStrategy,
        'defaults': {
            'st_period': 10,
            'st_mult': 3.0,
            'atr_period': 14,
            'risk_pct': 0.5,
        },
        'param_mapping': {
            'StPeriod': 'st_period',
            'StMultiplier': 'st_mult',
            'AtrPeriod': 'atr_period',
        }
    },
    'heikinashi': {
        'class': HeikinAshiStrategy,
        'defaults': {
            'ha_period': 20,
            'atr_period': 14,
            'atr_mult_sl': 2.0,
            'atr_mult_tp': 2.5,
            'risk_pct': 0.5,
        },
        'param_mapping': {
            'HaPeriod': 'ha_period',
            'AtrPeriod': 'atr_period',
            'AtrMultiplier': 'atr_mult_sl',
        }
    },
    'macd': {
        'class': MacdDivergenceStrategy,
        'defaults': {
            'macd_fast': 12,
            'macd_slow': 26,
            'macd_signal': 9,
            'atr_period': 14,
            'atr_mult_sl': 2.0,
            'atr_mult_tp': 2.5,
            'risk_pct': 0.4,
            'lookback': 5,
        },
        'param_mapping': {
            'MacdFast': 'macd_fast',
            'MacdSlow': 'macd_slow',
            'MacdSignal': 'macd_signal',
            'AtrPeriod': 'atr_period',
            'AtrMultiplier': 'atr_mult_sl',
        }
    },
}


# ──────────────────────────────────────────────────────────────────────
# TIMEFRAME NORMALIZATION
# ──────────────────────────────────────────────────────────────────────

TF_MAP = {
    'M1': 'M1', 'M5': 'M5', 'M15': 'M15', 'M30': 'M30',
    'H1': 'H1', 'Hour': 'H1', 'Hour4': 'H4', 'D1': 'D1',
    'Minute1': 'M1', 'Minute5': 'M5', 'Minute15': 'M15', 'Minute30': 'M30',
}


def normalize_timeframe(tf: str) -> str:
    return TF_MAP.get(tf, tf)


# ──────────────────────────────────────────────────────────────────────
# MAIN BACKTEST FUNCTION
# ──────────────────────────────────────────────────────────────────────

def run_strategy_backtest(hypothesis: Dict[str, Any], data: pd.DataFrame) -> Dict[str, Any]:
    """Run backtest for a single strategy hypothesis."""
    strategy_type = hypothesis['strategy_type']

    if strategy_type not in STRATEGY_MAP:
        return {'error': f'Unknown strategy type: {strategy_type}'}

    mapping = STRATEGY_MAP[strategy_type]
    StrategyClass = mapping['class']
    defaults = mapping['defaults'].copy()
    param_mapping = mapping['param_mapping']

    # Apply hypothesis parameters
    hyp_params = hypothesis.get('parameters', {})
    for hyp_key, vec_key in param_mapping.items():
        if hyp_key in hyp_params:
            defaults[vec_key] = hyp_params[hyp_key]

    # Create strategy instance
    strategy = StrategyClass(**defaults)

    # Run backtest
    config = BacktestConfig(initial_balance=100_000)
    bt = VectorizedBacktester(config)
    result = bt.run(strategy, data)

    return {
        'name': hypothesis['name'],
        'symbol': hypothesis['symbol'],
        'timeframe': hypothesis['timeframe'],
        'strategy_type': strategy_type,
        'metrics': result.metrics,
        'params_used': defaults,
    }


def load_all_hypotheses(platform: str = None, asset_class: str = None) -> List[Dict[str, Any]]:
    """Load all hypotheses, optionally filtered by platform and asset_class."""
    hypotheses_dir = Path('generated_strategies/hypotheses')
    hypotheses = []

    for f in hypotheses_dir.glob('*_hypothesis.json'):
        with open(f) as fp:
            data = json.load(fp)
        if platform and data.get('platform') not in [platform, 'both']:
            continue
        if asset_class and data.get('asset_class') != asset_class:
            continue
        hypotheses.append(data)

    return hypotheses


def main():
    import argparse
    parser = argparse.ArgumentParser(description='Batch backtest all strategies')
    parser.add_argument('--symbol', help='Symbol to test (default: all)')
    parser.add_argument('--timeframe', help='Timeframe to test (default: all)')
    parser.add_argument('--strategy-type', help='Strategy type to test (default: all)')
    parser.add_argument('--platform', choices=['mt5', 'nt8', 'both', 'all'], default='mt5', help='Platform filter')
    parser.add_argument('--asset-class', choices=['cfd', 'futures', 'all'], default='cfd', help='Asset class filter')
    parser.add_argument('--start', default='2022-01-01', help='Start date')
    parser.add_argument('--end', default='2023-12-31', help='End date')
    args = parser.parse_args()

    # Load hypotheses
    platform_filter = None if args.platform == 'all' else args.platform
    asset_filter = None if args.asset_class == 'all' else args.asset_class
    hypotheses = load_all_hypotheses(platform=platform_filter, asset_class=asset_filter)

    # Filter by symbol/timeframe/strategy_type if specified
    if args.symbol:
        hypotheses = [h for h in hypotheses if h['symbol'] == args.symbol]
    if args.timeframe:
        hypotheses = [h for h in hypotheses if normalize_timeframe(h['timeframe']) == args.timeframe]
    if args.strategy_type:
        hypotheses = [h for h in hypotheses if h['strategy_type'] == args.strategy_type]

    print(f"Loaded {len(hypotheses)} hypotheses")

    # Group by symbol+timeframe for efficient data loading
    groups = {}
    for h in hypotheses:
        key = (h['symbol'], normalize_timeframe(h['timeframe']))
        if key not in groups:
            groups[key] = []
        groups[key].append(h)

    print(f"Unique symbol/timeframe combinations: {len(groups)}")

    # Results storage
    all_results = []

    # Process each group
    for (symbol, timeframe), group_hypotheses in groups.items():
        print(f"\n{'='*60}")
        print(f"Processing {symbol} {timeframe} — {len(group_hypotheses)} strategies")
        print(f"{'='*60}")

        # Load data once - use specified date range
        try:
            spec = DataSpec(
                symbol=symbol,
                timeframe=timeframe,
                source='parquet',
                start=args.start,
                end=args.end
            )
            data = load_data(spec)
            data.attrs['timeframe'] = timeframe
            data.index.name = symbol
            print(f"  Loaded {len(data)} bars ({data.index[0].date()} to {data.index[-1].date()})")
        except Exception as e:
            print(f"  Failed to load data: {e}")
            for h in group_hypotheses:
                all_results.append({
                    'name': h['name'],
                    'symbol': symbol,
                    'timeframe': timeframe,
                    'strategy_type': h['strategy_type'],
                    'error': f'Data load failed: {e}'
                })
            continue

        # Run each strategy in this group
        for h in group_hypotheses:
            try:
                result = run_strategy_backtest(h, data)
                all_results.append(result)

                if 'error' in result:
                    print(f"  {h['name']}: ERROR - {result['error']}")
                else:
                    m = result['metrics']
                    print(f"  {h['name']}: Trades={m.get('total_trades', 0)}, "
                          f"PF={m.get('profit_factor', 0):.2f}, "
                          f"WR={m.get('win_rate', 0):.1f}%, "
                          f"PnL=${m.get('total_pnl', 0):,.0f}, "
                          f"DD={m.get('max_drawdown_pct', 0):.1f}%")
            except Exception as e:
                print(f"  {h['name']}: EXCEPTION - {e}")
                all_results.append({
                    'name': h['name'],
                    'symbol': symbol,
                    'timeframe': timeframe,
                    'strategy_type': h['strategy_type'],
                    'error': str(e)
                })

    # Save results
    output_path = Path('data/backtests/batch_results_2022.json')
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, 'w') as f:
        json.dump(all_results, f, indent=2, default=str)
    print(f"\nSaved {len(all_results)} results to {output_path}")

    # Summary
    successful = [r for r in all_results if 'error' not in r and r.get('metrics', {}).get('total_trades', 0) > 0]
    profitable = [r for r in successful if r['metrics'].get('profit_factor', 0) > 1.0]

    print(f"\n{'='*60}")
    print(f"SUMMARY")
    print(f"{'='*60}")
    print(f"Total strategies tested: {len(all_results)}")
    print(f"Successful (trades > 0): {len(successful)}")
    print(f"Profitable (PF > 1.0): {len(profitable)}")

    if profitable:
        print(f"\nTop 20 by Profit Factor:")
        profitable_sorted = sorted(profitable, key=lambda x: x['metrics'].get('profit_factor', 0), reverse=True)
        for i, r in enumerate(profitable_sorted[:20]):
            m = r['metrics']
            print(f"  {i+1:2d}. {r['name']}: PF={m.get('profit_factor',0):.2f}, "
                  f"Trades={m.get('total_trades',0)}, WR={m.get('win_rate',0):.1f}%, "
                  f"PnL=${m.get('total_pnl',0):,.0f}, DD={m.get('max_drawdown_pct',0):.1f}%")


if __name__ == '__main__':
    main()