import sys
sys.path.insert(0, r"c:\Users\motwa\Downloads\Trishul")
from dash.quant_dash.backtester.vectorized_engine import load_data, DataSpec, VectorizedBacktester, BacktestConfig, MeanReversionStrategy

spec = DataSpec(symbol='EURUSD', timeframe='H1', source='parquet', start='2018-01-01', end='2018-01-31')
data = load_data(spec)
data.attrs['timeframe'] = 'H1'
data.index.name = 'EURUSD'
print(f"Loaded {len(data)} bars")

strategy = MeanReversionStrategy(bb_period=20, bb_deviation=2.0, rsi_period=14, rsi_ob=70, rsi_os=30, atr_period=14, atr_mult_sl=2.0, atr_mult_tp=3.0, risk_pct=0.5)
bt = VectorizedBacktester(BacktestConfig(initial_balance=100_000))
result = bt.run(strategy, data)
print(f"Trades: {result.metrics.get('total_trades', 0)}")
print(f"PF: {result.metrics.get('profit_factor', 0)}")
print(f"DD: {result.metrics.get('max_drawdown_pct', 0)}")