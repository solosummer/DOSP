import pandas as pd
from utils.database_v2 import SwapSettle

class PriceRef(object):
    """
    1. get_prices_by_vd(date) --> {ticker1:{'':'','':''...}, ticker2:{'':'','':''...},}
    2. get_price('ticker1') --> {vd: , price: }
    3. get_price_vd('ticker1','vd') --> num
    4. get_fx_vd() --> {(base, target): rate1, (base, target): rate2, ...}
    """

    def __init__(self):
        self.hkdesk = SwapSettle(schema="hk_desk")

    def get_ticker_multiplier(self, ticker):
        ref_dict = self.hkdesk.query(f"select multiplier from hk_desk.ref_close_price where bbg_ticker='{ticker}' order by value_date desc limit 1")
        for record in ref_dict:
            return record['multiplier']

    def get_prices_df_by_vd(self, value_date: str) -> pd.DataFrame:
        """
        :param value_date:
        :return: ['bbg_ticker', 'value_date', 'close_price', 'currency', 'multiplier']
        """

        df = pd.DataFrame(self.hkdesk.select('ref_close_price', value_date=value_date))
        if df.shape[0] == 0:
            return pd.DataFrame()
        df = df[['bbg_ticker', 'value_date', 'close_price', 'currency', 'multiplier']]
        return df


    def get_price_vd(self, ticker: str, value_date: str) -> float:

        price_list = self.hkdesk.select('ref_close_price', value_date=value_date, bbg_ticker=ticker)

        return price_list[0]['close_price']


    def get_price_list_vd(self, ticker: str, value_date: str) -> list:

        price_list = self.hkdesk.select('ref_close_price', value_date=value_date, bbg_ticker=ticker)

        return price_list


    def get_fx_dict_by_vd(self, value_date: str) -> dict:
        # Example: Get USDCNH: fx_dict[('USD', 'CNH')] = 7.2
        fx_sql = f"""
            select bbg_ticker, value_date, close_price 
            from hk_desk.ref_close_price where value_date='{value_date}'
            and bbg_ticker like '%Curncy%'  
        """
        ref_dict = self.hkdesk.query(fx_sql)

        fx_records = dict()
        for record in ref_dict:
            fx_record = dict()
            fx_reversed_record = dict()

            fx_record['base'] = str(record['bbg_ticker'])[:3]
            fx_record['target'] = str(record['bbg_ticker'])[3:6]
            fx_record['close_price'] = record['close_price']

            fx_reversed_record['base'] = str(record['bbg_ticker'])[3:6]
            fx_reversed_record['target'] = str(record['bbg_ticker'])[:3]
            fx_reversed_record['close_price'] = round(1 / float(record['close_price']), 4)

            fx_records[(fx_record['base'], fx_record['target'])] = fx_record['close_price']
            fx_records[(fx_reversed_record['base'], fx_reversed_record['target'])] = fx_reversed_record['close_price']

        return fx_records


    def get_price_by_vd_with_fallback(self, ticker: str, value_date: str, max_retries: int = 10) -> dict:
        """
        Retrieve the closing price for a given ticker and date, with fallback to the last available price.

        Args:
            ticker (str): The stock ticker symbol.
            value_date (str): The date for which to retrieve the price in 'YYYYMMDD' format.
            max_retries (int): The maximum number of fallback attempts.

        Returns:
            dict: A dictionary containing the price and the fallback date, or an error message.
        """
        price_list = self.get_price_list_vd(ticker, value_date)
        retries = 0

        while (len(price_list) == 0 or pd.isna(price_list[0]['close_price'])) and retries < max_retries:
            value_date = (pd.to_datetime(value_date, format='%Y%m%d') - pd.offsets.BDay(1)).strftime('%Y%m%d')
            price_list = self.get_price_list_vd(ticker, value_date)
            retries += 1

        if len(price_list) == 0 or pd.isna(price_list[0]['close_price']):
            return {"error": "No valid price found for the given ticker."}

        return {
            "price": float(price_list[0]['close_price']),
            "fallback_date": price_list[0]['value_date']
        }

if __name__ == "__main__":
    price_ref = PriceRef()
    print(price_ref.get_price_by_vd_with_fallback("SOFRRATE Index", "20250505"))

