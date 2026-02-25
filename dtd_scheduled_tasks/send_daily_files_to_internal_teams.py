import os.path
from datetime import datetime as dt
import pandas as pd
import pandas_market_calendars as mcal
import sys
from config.config import SHARE_FOLDER
from utils.push_server import email

sys.path.append('../')
from utils.database_v2 import SwapSettle

# import win32com.client as win32

BAT = SwapSettle(schema="bat")
HK_DESK_DB = SwapSettle(schema="hk_desk")

def calculate_amount(row, multiplier_result):
    if row['application_code'] in ['STOCK', 'SWAP']:
        multiplier = 1
    elif row['application_code'] == 'FUT':
        fut_pattern = row['security_id'].split(' ')[0][:-2] + '*'
        # Filter the multiplier_result DataFrame
        multiplier_match = multiplier_result[multiplier_result['security_id'] == fut_pattern]
        if multiplier_match.shape[0] < 1:
            raise Exception(f"Error when finding calculating method for {row['symbol']}")
        multiplier = multiplier_match.iloc[0]['multiplier']
    else:
        multiplier = 1  # Default multiplier if needed

    return abs(row['quantity']) * row['price'] * multiplier


def get_trades(date_from: str, date_to: str):
    yest_trades = f"""
        select max(bbg_order_id) as order_id, trade_date, symbol as security_id, sum(quantity) as quantity, sum(quantity*price)/sum(quantity) as price, side, business_type,application_code,book,local_currency, currency, 
        broker,trading_broker,"comments" 
        from bat.swap_hedge_trading_record where trade_date >= '{date_from}' and trade_date <= '{date_to}'
        group by trade_date, symbol, side, business_type, application_code, book, local_currency, currency, broker,trading_broker,"comments" 
    """
    df = pd.DataFrame(BAT.query(yest_trades))

    multiplier_query = f"select security_id, application_code, multiplier from hk_desk.broker_trading_cost where start_date <= '{date_to}' and end_date > '{date_to}'"
    multiplier_result = pd.DataFrame(HK_DESK_DB.query(multiplier_query), dtype=object)
    df['amount'] = df.apply(calculate_amount, axis=1, multiplier_result=multiplier_result)


    if df.shape[0] != 0:
        if df[df['local_currency'].isnull()].shape[0] != 0 or df[df['local_currency'] == ''].shape[0] != 0:
            raise Exception("Currency needs to be filled in bat")
        else:
            df['security_id'] = df['security_id'].astype(str)
            return df
    else:
        raise Exception("Failed to read BAT trades")


def get_position(trade_date: str):
    get_positions = f"""
        select security_id,sum(quantity) AS quantity, book, local_currency,'{trade_date}' as eod_date from
           (select security_id,sum(side * quantity) AS quantity, book, coalesce(nullif(local_currency,''), 'HKD') as local_currency
           from bat.swap_hedge_trading_record shtr 
           where trade_date >='20240101' and trade_date <= '{trade_date}' 
           group by security_id,book,local_currency
           UNION ALL
           select security_id, side * quantity as quantity, hedge_account as book,coalesce(nullif(local_currency,''), 'HKD') as local_currency
           from booking.swap_hedge_position 
           where comments = '20231229 by book Raul' and trade_date = '20231231') posi
        group by security_id, book, local_currency having sum(quantity) <> 0
    """
    df = pd.DataFrame(BAT.query(get_positions))

    if df.shape[0] != 0:
        df['security_id'] = df['security_id'].astype(str)
        return df
    else:
        raise Exception("Failed to read BAT position")


def get_position_broker(trade_d: str):
    get_positions_broker = f"""
        select book, security_id, broker, sum(sod) as eod_qty, '{trade_d}' as end_of_date from (
        select '#Hedging' as book, security_id, broker as broker, sum(side*quantity) as sod
        from bat.swap_hedge_trading_record
        where trade_date <= '{trade_d}' and trade_date >= '20221107'
        group by security_id , broker
        union all
        select book, security_id, broker, quantity as sod from bat.swap_hedge_sod shss
        where trade_date = '20221107') g
        where book = '#Hedging'
        group by book, security_id, broker having sum(sod) <> 0;
    """
    df = pd.DataFrame(BAT.query(get_positions_broker))

    if df.shape[0] != 0:
        df['security_id'] = df['security_id'].astype(str)
        return df
    else:
        raise Exception("Failed to read BAT position by broker")


def send_daily_files_to_internal_teams(param: dict):

    # 1，确定日期
    date_to_persist = (pd.Timestamp.today() - pd.offsets.BDay(1)).strftime('%Y%m%d')
    if 'value_date' in param:
        date_to_persist = param['value_date']
    print(f"Date to persist is {date_to_persist}")

    files_to_send = []
    # 判断是否月末发邮件
    date_4 = pd.to_datetime(date_to_persist, format='%Y%m%d') + pd.offsets.BDay(3)
    date_4 = date_4.strftime('%Y%m%d')
    if date_4[4:6] != date_to_persist[4:6]:
        start_date = (pd.to_datetime(date_to_persist, format='%Y%m%d') - pd.DateOffset(months=1)).replace(day=20).strftime('%Y%m%d')
        df_monthly_trades = get_trades(start_date, date_to_persist)
        monthly_trades_path = os.path.join(SHARE_FOLDER, "Xuem", "risk_team", "daily_trades",
                                  f"{date_to_persist[:6]}_monthly_trades.csv")
        df_monthly_trades.to_csv(monthly_trades_path, index=False)
        files_to_send.append(monthly_trades_path)

    # 2，生成文件
    df_trades = get_trades(date_to_persist, date_to_persist)
    df_posi_book = get_position(date_to_persist)
    df_posi_broker = get_position_broker(date_to_persist)

    trade_path = os.path.join(SHARE_FOLDER, "DTD_OPS", "daily_reports_sent_by_FMI",
                              f"{date_to_persist}_trades.csv")
    posi_path = os.path.join(SHARE_FOLDER, 'DTD_OPS', 'daily_reports_sent_by_FMI',
                             f"eod_{date_to_persist}_position_book.csv")
    posi_broker_path = os.path.join(SHARE_FOLDER, 'DTD_OPS', 'daily_reports_sent_by_FMI',
                                f"eod_{date_to_persist}_by_broker.csv")

    try:
        df_trades.to_csv(trade_path, index=False)
        df_posi_book.to_csv(posi_path, index=False)
        df_posi_broker.to_csv(posi_broker_path, index=False)
    except PermissionError:
        print(f"Permission denied, adjusting permissions...")
        # Adjusting the permissions to make it writable
        os.chmod(trade_path, 0o666)
        os.chmod(posi_path, 0o666)
        os.chmod(posi_broker_path, 0o666) # Read and write for owner, group, and others
        # Try saving again
        df_trades.to_csv(trade_path, index=False)
        df_posi_book.to_csv(posi_path, index=False)
        df_posi_broker.to_csv(posi_broker_path, index=False)

    os.chmod(trade_path, 0o444)
    os.chmod(posi_path, 0o444)
    os.chmod(posi_broker_path, 0o444)

    # 3，发邮件
    if param['skip_email']:
        return
    files_to_send.extend([trade_path, posi_path, posi_broker_path])
    title = f"南下跨境交易持仓记录 (by book) - {dt.today().date().today().strftime('%Y-%m-%d')}"
    for file_path in files_to_send:
        email.attach_file(file_path)
    email.recipients = ["mriskTeam@cmschina.com.hk", "fin_inv_mgt@cmschina.com.hk"
                        , "otc_operations@cmschina.com.hk", "derivativestrading@cmschina.com.hk"
                        , "yanyuyan@cmschina.com.cn"]
    email.send(title=title)


if __name__ == "__main__":
    send_daily_files_to_internal_teams({"skip_email": True, "value_date": "20250210"})