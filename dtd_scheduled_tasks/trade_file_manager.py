import os
from datetime import datetime as dt
import pandas as pd
from config.config import SHARE_FOLDER

from utils.database_v2 import SwapSettle

BAT = SwapSettle(schema="bat")
HK_DESK_DB = SwapSettle(schema="hk_desk")

def calculate_trading_cost(fee_type, trading_broker, costs, quantity, price, security_id, local_currency,business_type):

    costs = costs[(costs['cost_type'] == fee_type) & (costs['local_currency'] == local_currency) & (costs['broker'] == trading_broker)
                  & costs['business_types'].apply(lambda val: business_type in val)]
    if costs[costs['security_id'] == security_id].shape[0] > 0:
        cost = costs[costs['security_id'] == security_id]
    else:
        cost = costs[costs['security_id'] == '*']

    if cost.shape[0] != 1:
        raise Exception(f"Error when finding calculating method for {security_id}")

    multiplier = cost.iloc[0]['multiplier']
    method = cost.iloc[0]['calculating_method']
    cal_type = method['type']
    amount_cost = method['cost_by_amount']
    quantity_cost = method['cost_by_quantity']

    amount = float(price) * quantity * multiplier
    if cal_type == 'by_amount':
        return [round(amount_cost * amount, 4), amount]
    elif cal_type == 'by_quantity':
        return [round(quantity_cost * float(quantity), 4), amount]
    elif cal_type == 'mixed_min':
        return [round(min(quantity_cost * float(quantity), amount_cost * amount), 4), amount]

# trade_file
def create_trade_files_to_upload(param: dict):

    trade_date = param.get('trade_date', None) or dt.today().date().strftime("%Y-%m-%d")

    # Execute
    for market in ('HK', 'US'):
        create_trade_file_from_bat('MS', trade_date, market)
        create_trade_file_from_bat('BNP', trade_date, market)

# from ms or BNP
def create_trade_file_from_bat(broker: str, trade_date="", market=""):
    trade_date = trade_date or dt.today().date().strftime("%Y-%m-%d")
    # 默认HK，可以是HK,US,SP
    market = market or "HK"

    bat_trades = f"""
    select security_id, symbol, sedol,quantity,price, local_currency,business_type,trade_date,settle_date,side,trading_broker,broker,application_code,market
    from bat.swap_hedge_trading_record shtr where broker = '{broker}' and application_code = 'STOCK' and trading_broker != 'EFIX'
    and trade_date = '{trade_date}' and market = '{market}'
    """
    bat_records = pd.DataFrame(pd.DataFrame(BAT.query(bat_trades)))
    if bat_records.shape[0] == 0:
        print(f"No trades to {broker} on {trade_date} {market}")
        return

    broker_code = {
        ("JPM", "BNP"): {"code": "JPGA", "trading_broker": "JPM", "settle_broker": "BNP"},
        ("MS", "MS"): {"code": "MOST", "trading_broker": "MS", "settle_broker": "MS"},
        # ("CLSA", "BNP"): {"code": "CLSS", "trading_broker": "CLSA", "settle_broker": "BNP"},
        ("BNP", "MS"): {"code": "BNPX", "trading_broker": "BNP", "settle_broker": "MS"}
    }

    bat_records['trading_code'] = bat_records.apply(lambda x: broker_code.get((x['trading_broker'], broker), {"code": None}).get('code'), axis=1)
    bat_records = bat_records[bat_records['trading_code'].notnull()]
    if bat_records.shape[0] == 0:
        raise ValueError(f"Missing executing broker for: {broker}")

    # fee, comm, net， business type and so on
    pb_cost_query = f"select * from hk_desk.broker_trading_cost where application_code = 'STOCK' and start_date <= '{trade_date}' and end_date > '{trade_date}'"
    pb_cost_result = pd.DataFrame(HK_DESK_DB.query(pb_cost_query), dtype=object)

    bat_records[['commission', 'amount']] = bat_records.apply(lambda x: calculate_trading_cost('commission', x['trading_broker'], pb_cost_result, x['quantity'], x['price'], x['security_id'], x['local_currency'], x['business_type']), axis=1, result_type='expand')
    bat_records['fee'] = bat_records.apply(lambda x: calculate_trading_cost('fee', x['trading_broker'], pb_cost_result, x['quantity'], x['price'], x['security_id'], x['local_currency'], x['business_type'])[0], axis=1)
    bat_records['net_consideration'] = bat_records.apply(lambda x: (
        x['amount'] + x['fee'] + x['commission'] if x['side'] == 1
        else x['amount'] - x['fee'] - x['commission']
    ), axis=1)
    bat_records['price'] = bat_records['price'].round(4)
    bat_records['net_consideration'] = bat_records['net_consideration'].round(4)
    bat_records['settle_date'] = bat_records['trade_date'].apply(lambda x: pd.date_range(start=dt.strptime(trade_date, '%Y-%m-%d').date(), periods=3, freq='B')[2].date())

    bnp_transaction_code = {"BUY": "BY",
                        "SELL": "SL",
                        "SHRT": "SS",
                        "COVR": "CS"}
    ms_transaction_code = {"BUY": "BL",
                            "SELL": "SL",
                            "SHRT": "SS",
                            "COVR": "BC"}
    bat_records['BNP_transaction_code'] = bat_records['business_type'].apply(lambda x: bnp_transaction_code.get(x, None))
    bat_records['MS_transaction_code'] = bat_records['business_type'].apply(
        lambda x: ms_transaction_code.get(x, None))
    bat_records['trade_date'] = bat_records['trade_date'].apply(lambda x: x.strftime("%m/%d/%Y"))
    bat_records['settle_date'] = bat_records['settle_date'].apply(lambda x: x.strftime("%m/%d/%Y"))

    if bat_records['BNP_transaction_code'].isna().any() or bat_records['MS_transaction_code'].isna().any():
        raise Exception('Error business type')
    if bat_records['sedol'].isna().any():
        raise Exception('No Sedol from product')

    # 3, create csv
    to_upload = []
    if broker == 'BNP':
        for _, row in bat_records.iterrows():
            row = {k: str(v).strip() if v else v for k, v in row.items()}
            r = {
                "TRADE_ID": "",
                "TRADE_STATUS": 'NEW',
                "ACCOUNT": '80400615',
                "PRODUCT": row['sedol'],
                "TRANSACTION_CODE": row['BNP_transaction_code'],
                "QTY": row["quantity"],
                "PRICE": row["price"],
                "EXECUTING_BROKER": row['trading_code'],
                "TRADE_DATE": row['trade_date'],
                "SETTLEMENT_DATE": "",
                "PRODUCT_CURRENCY": row["local_currency"],
                "SETTLEMENT_CURRENCY": row["local_currency"],
                "SETTLEMENT_CONSIDERATION": row["net_consideration"],
                "SETTLEMENT_LOCATION": "",
                "PRODUCT_ID_ISSUE_COUNTRY": "",
                "INTEREST": "",
                "OTHER_FEE": row["fee"],
                "COMMISSION": row["commission"],
                "CANCEL_BOND_INTEREST": "",
                "EXCHANGE_RATE": "",
                "DEAL_TYPE": ""
            }
            to_upload.append(r)
            print(r)
        result = pd.DataFrame(to_upload)

        value_date = trade_date.split("-")[0] + trade_date.split("-")[1] + trade_date.split("-")[2]
        file_name = rf"73U {value_date} tradefile - {market}.csv"
        file_path = os.path.join(SHARE_FOLDER, 'Electrading', 'generated_trade_files', 'BNP', file_name)
        result.to_csv(file_path, index=False)

    if broker == 'MS':
        ms_trade_date = trade_date.replace("-", "")
        seq = 1
        for _, row in bat_records.iterrows():
            row = {k: str(v).strip() if v else v for k, v in row.items()}
            r = {
                "Transaction Type": "TR001",
                "Transaction Status": 'NEW',
                "Buy Sell Indicator": "",
                "Long Short Indicator": "",
                "Position Type": row['MS_transaction_code'],
                "Transaction Level": "S",
                "Client Trade Ref No.": ms_trade_date + f"{seq:02d}" + market,
                "Associated Trade Id": "",
                "Execution Account": "",
                "Account Id": '04F161501',
                "Broker/Counterparty": row['trading_code'],
                "Security Identifier Type": "S",
                "Security Identifier": row['sedol'],
                "Security Description": row['security_id'],
                "Trade Date": row['trade_date'],
                "Settlement Date": "",
                "Settlement CCY ": row['local_currency'],
                "Exchange Code": "",
                "Quantity": row['quantity'],
                "PriceAmount": row['price'],
                "Price Indicator": 'G',
                "Principal": row['amount'],
                "Commission Amount": row['commission'],
                "Commission Indicator": 'F',
                "Tax or fees": row['fee'],
                "Tax 2": "",
                "Tax or fees indicator": "F",
                "Interest": "",
                "Interest indicator": "",
                "Net Amount": row['net_consideration'],
                "Hearsay Ind": "",
                "Custodian": "",
                "Money Manager": "",
                "Book id": "",
                "Deal Id": "",
                "TaxLot Id": "",
                "Original taxlot transaction date": "",
                "Original Taxlot transaction price": "",
                "TaxLot Closeout Method": "",
                "Exchange Rate": "",
                "Acquisition Date": "",
                "Comments": "",
                "FX Order Indicator": "",
                "Deal Time": "",
                "limit Type": "",
                "intermediaryBroker": "",
                "intermediaryBrokerFee": ""
            }
            to_upload.append(r)
            seq += 1
            print(r)
        result = pd.DataFrame(to_upload)

        market_time = {"HK": "0430", "US": "1630"}[market]
        file_name = rf"chinamerchants_{ms_trade_date}{market_time}00.csv"
        file_path = os.path.join(SHARE_FOLDER, 'Electrading', 'generated_trade_files', 'MS', file_name)
        result.to_csv(file_path, index=False)


if __name__ == "__main__":
    # trade_files_to_upload({})
    create_trade_file_from_bat('MS', dt.today().date().strftime("%Y-%m-%d"), 'US')
    # create_trade_file_from_bat('BNP', '2025-06-05', 'HK')
    # create_trade_file_from_bat("MS", 'MS', '2025-06-03', 'US')
    # create_trade_file_from_bat("CLSA", 'BNP', '2025-06-03', 'SP')

