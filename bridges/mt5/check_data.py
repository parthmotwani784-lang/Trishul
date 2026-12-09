import polars as pl
df = pl.read_parquet('data/history/Bars/EURUSD/M15/year=2024/month=1/00000000.parquet')
print(df.schema)
print(df.head(5))
print(f'Rows: {len(df)}')
print(f'Date range: {df["time"].min()} to {df["time"].max()}')