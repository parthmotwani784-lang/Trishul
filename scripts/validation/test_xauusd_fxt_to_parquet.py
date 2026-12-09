import sys
sys.path.insert(0, r"c:\Users\motwa\Downloads\Trishul")

from dash.quant_dash.backtester.mt5_data_converter import read_fxt_ticks, resample_ticks_to_bars
import pandas as pd

# Read the new FXT file
print("Reading FXT...")
ticks = read_fxt_ticks(r"C:\Users\motwa\Downloads\Trishul\data\tick\mt5_bases\Custom\XAUUSD\XAUUSD.fxt")
print(f"Loaded {len(ticks)} ticks")
print(f"First 5:\n{ticks.head()}")
print(f"Last 5:\n{ticks.tail()}")

# Check price range
print(f"\nPrice stats:")
print(f"  Bid: {ticks['bid'].min():.2f} - {ticks['bid'].max():.2f}")
print(f"  Ask: {ticks['ask'].min():.2f} - {ticks['ask'].max():.2f}")
print(f"  Spread mean: {ticks['spread'].mean():.5f}")

# Resample to M15
print("\nResampling to M15...")
bars = resample_ticks_to_bars(ticks, 'M15')
print(f"M15 bars: {len(bars)}")
print(f"First 5:\n{bars.head()}")
print(f"Last 5:\n{bars.tail()}")

# Save to parquet
output_path = r"C:\Users\motwa\Downloads\Trishul\data\tick\parquet\XAUUSD_M15.parquet"
bars.to_parquet(output_path)
print(f"\nSaved to {output_path}")

# Also H1
bars_h1 = resample_ticks_to_bars(ticks, 'H1')
output_path_h1 = r"C:\Users\motwa\Downloads\Trishul\data\tick\parquet\XAUUSD_H1.parquet"
bars_h1.to_parquet(output_path_h1)
print(f"H1 bars: {len(bars_h1)} saved to {output_path_h1}")