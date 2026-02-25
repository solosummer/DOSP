import sys
import pandas as pd
sys.path.append('../')
from utils.database_v2 import SwapSettle
import os
import toml
import utils.ref_price_interface as ref_price

HK_DESK = SwapSettle(schema="hk_desk")
BOOKING = SwapSettle(schema="booking")
BAT = SwapSettle(schema="bat")
SETTLE_DB = SwapSettle(schema="settle")

CONFIG_PATH = os.path.abspath(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "utils.toml"))
if os.path.exists(CONFIG_PATH):
    CONFIG = toml.load(CONFIG_PATH)

# 3, Get close price
def insert_position(param: dict):

    price_ref = ref_price.PriceRef()
    value_date = (pd.Timestamp.today() - pd.offsets.BDay(1)).strftime('%Y%m%d')

    td = value_date if param.get("trade_date", 0) == 0 else param.get("trade_date")
    df_position = pd.DataFrame(BAT.query(f"{CONFIG['sql_query']['position_bat'].format(value_date=td)}"))
    df_position['broker'] = df_position['broker'].fillna('#Hedging')
    df_close = price_ref.get_prices_df_by_vd(td)

    # check nan and null
    if df_close.shape[0] == 0:
        raise Exception("Failed to get close price")
    num_nan = df_close.shape[0] - df_close['close_price'].count()
    price_nan = df_close[df_close['close_price'].isna()].groupby('currency').size().reset_index(name='price_null')
    print(f"vd: {td}")
    print(f"收盘价缺失个数 {num_nan}")
    print(price_nan)

    df_position = pd.merge(df_position, df_close, on='bbg_ticker', how='left')
    df_position[['td_quantity', 'multiplier']] = df_position[['td_quantity', 'multiplier']].astype(int)
    df_position[['close_price']] = df_position[['close_price']].round(4)
    df_position['market_value'] = df_position['td_quantity'] * df_position['close_price'] * df_position['multiplier'].round(2)

    # calculate mv in USD
    df_position['fx'] = df_position['currency'].apply(lambda x: 'USD'+str(x)+' Curncy')
    df_position = pd.merge(df_position, df_close[['bbg_ticker', 'close_price']].rename(columns={'bbg_ticker': 'fx', 'close_price': 'fx_value'}), on='fx', how='left')
    df_position['fx_value'] = df_position.apply(lambda x: 1 if x['fx'] == "USDUSD Curncy" else x['fx_value'], axis=1).apply(float)
    df_position['market_value_adjusted'] = df_position['market_value'].apply(float) / df_position['fx_value'].round(2)

    df_position = df_position[['book', 'security_id', 'broker', 'td_quantity', 'trade_date', 'market_value', 'bbg_ticker', 'close_price', 'currency', 'multiplier', 'market_value_adjusted']]
    # insert
    daily_position = []
    for index, row in df_position.iterrows():
        row = {k: str(v).strip() if v else v for k, v in row.items()}
        daily_position.append(row)
    HK_DESK.upsert_many_pg("hedging_pricevolume", daily_position, ['security_id', 'book', 'broker', 'trade_date'])

if __name__ == "__main__":
    insert_position({})
    # insert_position({'trade_date': '20250910'})