import sys

import pandas as pd

from utils.bbg_sdk import BbgHedging

sys.path.append('../')

from utils.database_v2 import SwapSettle

HK_DESK_DB = SwapSettle(schema="hk_desk")
CURRENCY_LIST = [
    "USDCNH Curncy",
    "HKDCNH Curncy",
    "JPYCNH Curncy",
    "KRWCNH Curncy",
    "SGDCNH Curncy",
    "GBPCNH Curncy",
    "EURCNH Curncy",
    "CHFCNH Curncy",
    "AUDCNH Curncy",
    "CADCNH Curncy",
    "USDHKD Curncy",
    "USDGBP Curncy",
    "USDEUR Curncy",
    "USDCHF Curncy",
    "USDAUD Curncy",
    "USDCAD Curncy",
    "USDJPY Curncy",
    "USDSGD Curncy",
    "USDKRW Curncy"
]
INDEX_LIST = [
    "SOFRRATE Index",
    "HIHD01M Index",
    "HIHD03M INDEX",
    "HIHDO/N INDEX",
    "OBFR01 INDEX",
    "CB HSPBCNHC Index",
    "CB HSPBCNHD Index",
    "DYENCALM Index",
    "ESTRON Index",
    "SSARON Index",
    "SONIO/N Index",
    "CAONREPO Index"
]

def get_and_save_ref_data(request_date: str, day_count: int, trade_df, bbg=None):
    print(f"Request date is {request_date}")
    scope_query = \
        f"""select symbol from (
            select '#Hedging' as book, symbol, sum(side*quantity) as sod
            from bat.swap_hedge_trading_record
            where trade_date <= '{request_date}' and trade_date >= '20221107' group by symbol , broker
            union all
            select book, symbol, quantity as sod  from bat.swap_hedge_sod shss
            where trade_date = '20221107') g
            where book = '#Hedging' 
            group by book, symbol having sum(sod) <> 0;
        """
    position_scope = pd.DataFrame(HK_DESK_DB.query(scope_query))['symbol'].to_list()
    trade_scope = trade_df['symbol'].to_list()
    scope = list(set(position_scope + trade_scope + CURRENCY_LIST + INDEX_LIST))

    while not bbg.event_handler.data_service_is_opened:
        pass

    ref_df = pd.DataFrame(bbg.batch_request_bdp(scope))

    request_date_pd = pd.to_datetime(request_date, format='%Y%m%d')
    for i in range(0, day_count):

        price_df = pd.DataFrame(bbg.batch_request_bdh(scope, (request_date_pd - pd.offsets.BDay(i)).strftime('%Y%m%d')))

        merged_df = pd.merge(price_df, ref_df, on='bbg_ticker')
        merged_df.drop("status", axis=1, inplace=True)
        result = merged_df.to_dict('records')

        HK_DESK_DB.upsert_many_pg(
         "ref_close_price", result, ["bbg_ticker", "value_date"]
        )
    return ref_df


if __name__ == "__main__":
    get_and_save_ref_data('20250428', 3, trade_df=[], bbg=BbgHedging([]))
    # daily_update({"td": '20240207'})
    # 连续读入多天
    # for i in compute_multipy_days(td='20230101',deadline='20230828'):
    #     df=input_position(i)
    #     read_to_db(df)
    #     print(i)


