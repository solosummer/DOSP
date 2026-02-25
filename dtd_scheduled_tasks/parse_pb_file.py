import os
import re
from collections import defaultdict
from datetime import datetime, timedelta
from decimal import Decimal

import numpy as np
import pandas as pd

from config.config import SHARE_FOLDER
from utils.database_v2 import SwapSettle
from utils.push_server import email

BOOKING_DB = SwapSettle(schema="booking")
SETTLE_DB = SwapSettle(schema="settle")
HK_DESK_DB = SwapSettle(schema="hk_desk")
READ_PATH = os.path.join(SHARE_FOLDER, 'Electrading', 'ftp_files')
START_DATE = os.environ.get("IMPORT_HK_RECORDS_START_DATE")
BNP_FILENAMES = ["*.73U.IPBPosSumPDB.csv.pgp", "*.73U.IPBPDBTxnDlyActTD.csv.pgp", "*.73U.CorpActOpenPay.csv.pgp", "*.73U.SLIntSum.csv.pgp","*.73U.MrgCompParent.csv.pgp", "*.73U.SLRebMTDDet.csv.pgp"]
HSBC_FILENAMES = ["ActivityCSV_CMSRPT_*.csv", "CombinedPositionCSV_CMSRPT_*.csv", "CashInterestAccrual2CSV_CMSRPT_*.csv", "SummaryMarginCSV_CMSRPT_*.csv", "StockLoanFeeAccrualCSV_CMSRPT_*.csv", "CashBalanceCSV_CMSRPT_*.csv", "SwapTradeDetailCSV_CMSRPT_*.csv"]
MS_FILENAMES = ['BBB02989035-MAC001X-CEOD-Daily-*.csv.pgp', 'BBB02989035-MAC002TDX-*.csv.pgp', "IN106MLNX_ZZCH.*.csv.pgp", "RTM703HKX.*.csv.pgp", "BBB02989035-IN150MSLNX-ZZCL-Daily-*.csv.pgp", "BBB02989035-MS8003-CP-PeriodtoPeriod-*.csv.pgp"]
if START_DATE:
    START_DATE = datetime.strptime(START_DATE, "%Y%m%d").date()


def parse_hk_trade_details(path, trade_date: datetime.date):
    print("parse_hk_trade_details", path)
    df = pd.read_csv(path, dtype=object).replace({np.nan: None})
    trading_records = []
    for _, row in df.iterrows():
        row = {k: str(v).strip() if v else v for k, v in row.items()}
        r = {
            "hedge_account": "swap_hk_607",
            "swap_order_id": row["ref_no"],
            "security_id": row["product_code"].zfill(5),
            "application_code": "STOCK",
            "symbol": row["product_code"].zfill(5),
            "market": "XHKG",
            "side": {"B": 1, "S": -1}[row["bs_type"]],
            "position_effect": {"B": "open", "S": "close"}[row["bs_type"]],
            "quantity": row["total_qty"],
            "price": row["avg_price"],
            "commission": row["commission"],
            "fee": Decimal(row["stamp_fee"]) + Decimal(row["trade_fee"]) + Decimal(row["trade_levy"]) + Decimal(
                row["frc_levy"]) + Decimal(row["clearing_fee"]) + Decimal(row["other_fees"]),
            "trading_desk": "香港D1",
            "trader": "姜越",
            "broker": "招证国际",
            "strategy": "收益互换-跨境互换",
            "security_name": row["product_shortname"],
            "amount": row["gross_amount"],
            "trade_date": row["trade_date"],
            "business_type": {"B": "buy", "S": "sell"}[row["bs_type"]],
            "settle_datetime": row["settle_date"],
            "local_currency": row["trade_ccy"],
            "create_by": "robot",
            "update_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "expiration_date": datetime.strptime("1970-01-01", "%Y-%m-%d").date()
        }
        trading_records.append(r)

    HK_DESK_DB.upsert_many_pg(
        "broker_trading_record", trading_records, [
            "hedge_account", "strategy", "security_id", "position_effect", "trade_date",
            "business_type", "expiration_date", "side", "swap_order_id"]
    )
    return trading_records


def parse_hk_transaction(path, trade_date: datetime.date):
    print("parse_hk_transaction", path)
    df = pd.read_csv(path, dtype=object).replace({np.nan: None})
    data = []
    for _, row in df[df["record_type"] != "Trade"].iterrows():
        row = {k: str(v).strip() if v else v for k, v in row.items()}
        amount = float(row["dr_amount"]) + float(row["cr_amount"])
        commission = 0
        if row["record_type"] == "Cash In/Out":
            security_id = row["ccy"]
            side = {"D": 1, "W": -1}[row["io_type"]]
            application_code = "CASH"
            business_type = {"D": "deposit", "W": "withdraw"}[row["io_type"]]
            if row["remark"].startswith("Cash Dividend"):
                security_id = row["remark"].split("<HKEX ", 1)[1][0:5]
                business_type = "cash dividend"
                commission = -side * amount
            elif row["remark"].startswith("Scrip Charge"):
                security_id = row["remark"].split("<HKEX ", 1)[1][0:5]
                business_type = "Scrip Charge"
                commission = -side * amount

        elif row["record_type"] == "Product In/Out":
            security_id = row["product_code"].zfill(5)
            side = {"D": 1, "W": -1}[row["io_type"]]
            application_code = "STOCK"
            business_type = {"D": "transfer_in", "W": "transfer_out"}[row["io_type"]]
        else:
            print("ignore")
            continue
        r = {
            "hedge_account": "swap_hk_607",
            "swap_order_id": row["ref_no"],
            "security_id": security_id,
            "application_code": application_code,
            "symbol": security_id,
            "market": "XHKG",
            "side": side,
            "position_effect": "other",
            "quantity": abs(float(row["qty"])),
            "price": 0,
            "commission": commission,
            "fee": 0,
            "trading_desk": "香港D1",
            "trader": "姜越",
            "broker": "招证国际",
            "strategy": "收益互换-跨境互换",
            "security_name": row["product_name"],
            "amount": amount,
            "trade_date": row["trade_date"],
            "business_type": business_type,
            "settle_datetime": row["settle_date"],
            "local_currency": row["ccy"],
            "create_by": "robot",
            "expiration_date": datetime.strptime("1970-01-01", "%Y-%m-%d").date(),
            "update_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "comments": row["remark"] + " C1900"
        }
        data.append(r)

    HK_DESK_DB.upsert_many_pg(
        "broker_trading_record", data, [
            "hedge_account", "strategy", "security_id", "position_effect", "trade_date",
            "business_type", "expiration_date", "side", "swap_order_id"]
    )
    return data


def parse_bnp_trade_details(path, trade_date: datetime.date) -> datetime:
    print("parsing trades from bnp file {},{}".format(path, trade_date))
    read_type = 'BNP'
    file_date = trade_date.strftime('%Y-%m-%d')
    HK_DESK_DB.delete('broker_trading_record',
                      dataset_id={"=": f'{file_date}{read_type}'}, hedge_account={"like": "80400615%"})

    print("Earlier bnp records deleted")
    df = pd.read_csv(path, index_col=False, dtype=object).replace({np.nan: None})
    trading_records = []
    for index, row in df.iterrows():
        row = {k: str(v).strip() if v else v for k, v in row.items()}
        commission = format_to_positive_number(row["Commission"]) or 0
        amount = format_to_positive_number(row["Net Amount"])
        quantity = format_to_positive_number(row["Quantity"]) or 0
        if row["Security ID"] is None:
            continue
        if row["Transaction Type"] in ["Cash Dividend", "Cash Dividend Tax", "Cash In Lieu", "Corp Action Tax",
                                       "Manufactured Dividend", "Return Of Capital", "Bond Interest"]:
            security_id = row.get("Underlying Symbol", "").split(' ')[0]
            side = {False: 1, True: -1}["(" in str(row["Net Amount"])]
            application_code = "CASH"
            quantity = 0
            position_effect = "other"
            hedge_account = row["Account"]
            commission = -side * float(amount)
        elif row["Transaction Type"] in ["Client Market Fees", "Client Clearing Fees","Client Execution Fees"]:
            security_id = row["Security ID"].split(" ")[0]
            side = {False: 1, True: -1}["(" in str(row["Net Amount"])]
            application_code = "CASH"
            quantity = 0
            position_effect = "other"
            hedge_account = row["Account"] + "_futures"
            commission = -side * float(amount)
            row["Price"] = ""
        elif row["Transaction Type"] in ["Stock Loan Fees", "Wire", "Margin Interest"]:
            security_id = row["Settle CCY"]
            side = {False: 1, True: -1}["(" in str(row["Net Amount"])]
            application_code = "CASH"
            quantity = 0
            position_effect = "other"
            hedge_account = row["Account"]
        elif row["Transaction Type"] in ["Stock Dividend", "MANUAL_JOURNAL"]:
            security_id = row.get("Underlying Symbol", "")
            side = {False: 1, True: -1}["(" in str(row["Quantity"])]
            quantity = abs(float(quantity))
            application_code = "STOCK"
            position_effect = "other"
            hedge_account = row["Account"]
        elif row["Transaction Type"] in ["Buy", "Sell", "Sell Short", "Cover Short", "Short Sell"]:
            security_id = row.get("Underlying Symbol", "").split(' ')[0]
            side = {"Buy": 1, "Sell": -1, "Sell Short": -1, "Short Sell": -1, "Cover Short": 1}[row["Transaction Type"]]
            application_code = "STOCK"
            quantity = abs(float(quantity))
            position_effect = {"Buy": "open", "Sell": "close", "Sell Short": "open", "Short Sell": "open", "Cover Short": "close"}[
                row["Transaction Type"]]
            hedge_account = row["Account"]
            if row["Asset Sub Class"] == "Equity Index Future":
                application_code = "FUT"
                hedge_account = row["Account"] + "_futures"
                security_id = row["Security ID"].split(" ")[0]
        else:
            continue

        # Fill 0s for HK names
        if row["Settle CCY"] == "HKD":
            if security_id != "HKD" and row["Asset Sub Class"] != "Equity Index Future":
                security_id = security_id.zfill(5)
            market = "XHKG"
        # Find market for US names
        elif row["Settle CCY"] == "USD":
            security_list = SETTLE_DB.select("security", security_id=security_id)
            if len(security_list) == 0:
                market = "XNYS"  # BRK_B.XNYS@CNY
            else:
                market = security_list[0]["market"]
            if row["Asset Sub Class"] == "Equity Index Future":
                market = "XCME"
        else:
            market = "XHKG"
        r = {
            "hedge_account": hedge_account,
            "swap_order_id": row["Client Ref"] or os.path.basename(path) + "@" + str(index),
            # Ensure that within the same file, transaction is not duplicated if being read multiple times
            "security_id": security_id,
            "application_code": application_code,
            "symbol": row.get("Underlying Symbol", ""),
            "sedol": row["Security ID"],
            "isin": row.get("ISIN", ""),
            "market": market,
            "side": side,
            "position_effect": position_effect,
            "quantity": quantity,
            "price": format_to_positive_number(row["Price"]) or 0,
            "commission": commission,
            "fee": format_to_positive_number(row["Fees/ Interest"]) or 0,
            "trading_desk": "香港D1",
            "trader": "姜越",
            "broker": row["Exec Broker"] or "",
            "strategy": "收益互换-跨境互换",
            "security_name": row["Description"],
            "amount": format_to_positive_number(row["Net Amount"]),
            "trade_date": row["Trade Date"],
            "business_type": row["Transaction Type"].lower(),
            "settle_datetime": row["Settle Date"],
            "local_currency": row["Settle CCY"],
            "create_by": "robot",
            "expiration_date": datetime.strptime("1970-01-01", "%Y-%m-%d").date(),
            "comments": row["Transaction Type"] + " (bnp hk) auto recorded",
            "update_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "dataset_id": trade_date.strftime('%Y-%m-%d') + read_type
        }
        trading_records.append(r)

    HK_DESK_DB.upsert_many_pg(
        "broker_trading_record", trading_records, [
            "hedge_account", "security_id", "position_effect", "trade_date",
            "business_type", "strategy", "expiration_date", "side", "swap_order_id"]
    )
    return trade_date

def format_to_positive_number(string):
    if string is None:
        return None
    return string.replace(",", "").replace(")", "").replace("(", "")


def parse_hsbc_trade_details(path, trade_date: datetime.date):
    print("parse_hsbc_hk_trade_details", path)
    df = pd.read_csv(path, dtype=object).replace({np.nan: None})
    trading_records = []
    df=df[(df["TRANSACTION_STATUS"] == "NEW") | (df["TRANSACTION_STATUS"] == "AMENDED") | (df["TRANSACTION_STATUS"].isnull())]
    for index, row in df.iterrows():
        row = {k: str(v).strip() if v else v for k, v in row.items()}
        commission = None
        if row["TRANSACTION_TYPE"] in ["Dividend"]:
            security_id = row['BB_TICKER'].split(" ")[0].zfill(5)
            side = 1 if float(row['SIGNED_NET_AMOUNT']) > 0 else -1
            application_code = "CASH"
            position_effect = "other"
            quantity = 0
            hedge_account = 'swap_hk_hsbc'
            commission = -side * float(row['NET_AMOUNT'])
            swap_order_id = security_id + trade_date.strftime('%Y-%m-%d') + '_CA'
            row["CASH_ACCOUNT_NUMBER"] = ''
        elif row["TRANSACTION_TYPE"] in ["WIRE", " MONEY MARKET"]:
            security_id = row['CASH_ACCOUNT_CURRENCY']
            side = 1 if float(row['SIGNED_NET_AMOUNT']) > 0 else -1
            application_code = "CASH"
            position_effect = "other"
            hedge_account = 'swap_hk_hsbc'
            quantity = 0
            swap_order_id = row["CLIENT_REFERENCE"] if row["CLIENT_REFERENCE"] else row["HSBC_REFERENCE"]
            commission = 0
        elif row["TRANSACTION_TYPE"] in ["SPOT FX", "FORWARD FX", "NDF FX"]:
            security_id = row['BB_TICKER'].split(" ")[0]
            side = 1 if float(row['SIGNED_NET_AMOUNT']) > 0 else -1
            application_code = "FUT"
            position_effect = "other"
            hedge_account = 'swap_hk_hsbc' + "_fx"
            quantity = abs(float(row["QUANTITY"])) or 0
            swap_order_id = row["CLIENT_REFERENCE"] if row["CLIENT_REFERENCE"] else row["HSBC_REFERENCE"]
        elif row["TRANSACTION_TYPE"] in ["TRADE", "SWEEP", "CORPORATE ACTION"]:
            security_id = row['BB_TICKER'].split(" ")[0].zfill(5) if row['BB_TICKER'].split(" ")[1] == 'HK' else row['BB_TICKER'].split(" ")[0]
            side = float(row['SIGNED_QUANTITY']) / abs(float(row['SIGNED_QUANTITY']))
            application_code = "STOCK"
            position_effect = {"Buy": "open", "Sell": "close"}[row["ACTIVITY_TYPE"]]
            quantity = abs(float(row["QUANTITY"])) or 0
            hedge_account = 'swap_hk_hsbc'
            swap_order_id = row["CLIENT_REFERENCE"] + " " + row["HSBC_REFERENCE"]
        else:
            continue

        business_type = {"buy": "buy", "sell": "sell", "pay": "withdraw", "receive": "deposit"}[row['ACTIVITY_TYPE'].lower()]
        local_currency = {"HK": "HKD", "US": "USD", "UW": "USD"}.get(row["BB_TICKER"].split(" ")[1], row['CASH_ACCOUNT_CURRENCY']) if row["BB_TICKER"] else row['CASH_ACCOUNT_CURRENCY']
        if local_currency == "HKD":
            market = 'XHKG'
        elif local_currency == "USD":
            security_list = SETTLE_DB.select("security", security_id=security_id)
            if len(security_list) == 0:
                market = "XNYS"  # BRK_B.XNYS@CNY
            else:
                market = security_list[0]["market"]
        else:
            market = "XHKG"

        r = {
            "hedge_account": hedge_account,
            "swap_order_id": swap_order_id,
            "security_id": security_id,
            "application_code": application_code,
            "isin": row.get("ISIN_CODE", ""),
            "sedol": row.get("SEDOL_CODE", ""),
            "symbol": security_id,
            "market": market,
            "side": side,
            "position_effect": position_effect,
            "quantity": quantity,
            "price": row['PRICE'] if row['PRICE'] else float(row["NET_AMOUNT"])/float(row["QUANTITY"]) if quantity else 0,  # HSBC does not provide price currently row["PRICE"]
            "commission": commission or row["COMMISSION"],
            "fee": Decimal(row["STAMP_TAX"]) + Decimal(row["MISCELLANEOUS_EXPENSE_1"]) + Decimal(
                row["MISCELLANEOUS_EXPENSE_2"]),
            "trading_desk": "香港D1",
            "trader": "姜越",
            "broker": "HSBC",
            "strategy": "收益互换-跨境互换",
            "security_name": row["STOCK_DESCRIPTION"],
            "amount": row["NET_AMOUNT"],
            "trade_date": row["TRADE_DATE"] or row["SETTLEMENT_DATE"],
            "business_type": business_type,
            "settle_datetime": row["SETTLEMENT_DATE"],
            "local_currency": local_currency,
            "create_by": "robot",
            "update_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "expiration_date": datetime.strptime("1970-01-01", "%Y-%m-%d").date(),
            "comments": row['TRANSACTION_TYPE'] + " (HSBC hk) auto recorded"
        }
        trading_records.append(r)

    HK_DESK_DB.upsert_many_pg(
        "broker_trading_record", trading_records, [
            "hedge_account", "strategy", "security_id", "position_effect", "trade_date",
            "business_type", "expiration_date", "side", "swap_order_id"]
    )

def parse_hsbc_swap_trade_details(path, trade_date: datetime.date):
    print("parse_hsbc_swap_trade_details", path)
    df = pd.read_csv(path, dtype=object).replace({np.nan: None})
    trading_records = []
    for _, row in df.iterrows():
        row = {k: str(v).strip() if v else v for k, v in row.items()}
        business_type = {"BL": "buy", "SL": "sell", "BC": "cover short", "SS": "sell short"}[row['ACTIVITY_TYPE']]
        local_currency = row.get('SETTLEMENT_CURRENCY', "")
        application_code = "STOCK"
        hedge_account = 'swap_hk_hsbc'
        swap_order_id = row["SWAP_ID"] + row['UTI']
        security_id = row['BB_TICKER'].split(" ")[0]
        side = {"BL": 1, "SL": -1, "BC": 1, "SS": -1}[row['ACTIVITY_TYPE']]
        position_effect = {"BL": "open", "SL": "close", "BC": "close", "SS": "open"}[row['ACTIVITY_TYPE']]
        market = row['EXCHANGE']
        quantity = abs(float(row["QUANTITY"])) or 0

        r = {
            "hedge_account": hedge_account,
            "swap_order_id": swap_order_id,
            "security_id": security_id,
            "application_code": application_code,
            "isin": row.get("ISIN_CODE", ""),
            "sedol": row.get("SEDOL_CODE", ""),
            "symbol": security_id,
            "market": market,
            "side": side,
            "position_effect": position_effect,
            "quantity": quantity,
            "price": row['GROSS_PRICE_SETTLEMENT_CCY'],
            "commission": np.abs(Decimal(row["COMMISSION_AMOUNT_SETTLEMENT_CCY"])),
            "fee": Decimal(row["MARKET_CHARGES_SETTLEMENT_CCY"]),
            "trading_desk": "香港D1",
            "trader": "姜越",
            "broker": "HSBC",
            "strategy": "收益互换-跨境互换",
            "security_name": row["UNDERLIER"],
            "amount": row["NET_PRICE_SETTLEMENT_CCY"],
            "trade_date": row["TRADE_DATE"],
            "business_type": business_type,
            "settle_datetime": row["EFFECTIVE_DATE"],
            "local_currency": local_currency,
            "create_by": "robot",
            "update_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "expiration_date": datetime.strptime("1970-01-01", "%Y-%m-%d").date(),
            "comments": row['BB_TICKER'] + trade_date.strftime('%Y-%m-%d') + " (HSBC hk) auto recorded"
        }
        trading_records.append(r)

    HK_DESK_DB.upsert_many_pg(
        "broker_trading_record", trading_records, [
            "hedge_account", "strategy", "security_id", "position_effect", "trade_date",
            "business_type", "expiration_date", "side", "swap_order_id"]
    )


def parse_ms_trade_details(path, trade_date: datetime.date):
    # business type可能报错
    print("parse_ms_trade_details", path)
    df = pd.read_csv(path, dtype=object).replace({np.nan: None})
    trading_records = []
    df = df[df["Transaction Category Level 1"].notnull()]
    for index, row in df.iterrows():
        row = {k: str(v).strip() if v else v for k, v in row.items()}
        commission = None
        if row['Activity Category']:
            if row['Activity Category'].split(" ")[0] == 'CANCEL':
                continue
        if not row['Activity Category']:
            continue
        if row["Transaction Category Level 1"] == "Journal" and not row["Bloomberg Ticker"]:
            security_id = row['Settlement CCY']
            side = 1 if float(row['Net Amt Settle']) > 0 else -1
            application_code = "CASH"
            position_effect = "other"
            hedge_account = 'swap_hk_ms'
            quantity = 0
            swap_order_id = row["Client Ref No"] if row["Client Ref No"] else row["MS Transaction Number"]
            business_type = "deposit" if side > 0 else "withdraw"
        elif row["Transaction Category Level 1"] in ["Journal", "Accrual"] and row["Bloomberg Ticker"]:
            if row["Transaction Category Level 2"] in ["Stock Loan", "Allocation"] or ('Cleanup' in row['Transaction Category Level 2']):
                continue
            else:
                security_id = row['Bloomberg Ticker'].split(" ")[0].zfill(5) if \
                    len(row['Bloomberg Ticker'].split(" ")) > 1 and row['Bloomberg Ticker'].split(" ")[1] == 'HK' \
                    else row['Bloomberg Ticker'].split(" ")[0]
                side = np.sign(Decimal(row['Quantity'])) or np.sign(Decimal(row['Net Amt Settle']))
                application_code = "STOCK" if Decimal(row['Quantity']) != 0 else "CASH"
                position_effect = "open" if side > 0 else "close"
                quantity = np.abs(Decimal(row['Quantity']))
                hedge_account = 'swap_hk_ms'
                swap_order_id = row["Client Ref No"] if row["Client Ref No"] else row["MS Transaction Number"]
                business_type_indicator = {("STOCK", 1): "transfer_in",
                                           ("STOCK", -1): "transfer_out",
                                           ("CASH", 1): "deposit",
                                           ("CASH", -1): "withdraw"}
                business_type = business_type_indicator[(application_code,side)]
                commission = -float(row['Net Amt Settle'])
        elif row["Transaction Category Level 1"] in ["Trade"] and row["Bloomberg Ticker"]:
            security_id = row['Bloomberg Ticker'].split(" ")[0].zfill(5) if \
                len(row['Bloomberg Ticker'].split(" ")) > 1 and row['Bloomberg Ticker'].split(" ")[1] == 'HK' \
                else row['Bloomberg Ticker'].split(" ")[0]

            application_code = {'EQTY': 'STOCK', 'FUTURE': 'FUT', 'STOCK': 'SWAP'}[row['Product Type']]
            (side, position_effect) = {"Buy": (1, "open"), "Sell": (-1, "close"), "Buy Long": (1, "open"),
                                       "Sell Long": (-1, "close"), "Sell Short": (-1, "open"), "Buy to Cover": (1, "close")}[
                row["Transaction Category Level 2"]]
            quantity = np.abs(Decimal(row['Quantity']))
            hedge_account = 'swap_hk_ms'
            swap_order_id = row["Client Ref No"] if row["Client Ref No"] else row["MS Transaction Number"]
            business_type = {'Buy': 'buy', "Sell": "sell", 'Buy Long': 'buy', 'Buy to Cover': 'cover short', 'Sell Short': 'sell short', 'Sell Long': 'sell'}[row['Transaction Category Level 3']] or "other"
        else:
            continue

        local_currency = row['Settlement CCY']
        if local_currency == "HKD":
            market = 'XHKG'
        elif local_currency == "USD":
            security_list = SETTLE_DB.select("security", security_id=security_id)
            if len(security_list) == 0:
                market = "XNYS"  # BRK_B.XNYS@CNY
            else:
                market = security_list[0]["market"]
            if row["Transaction Category Level 2"] == "Futures":
                market = "XCME"
        else:
            market = "XHKG"

        # fix n/a swap_order_id
        swap_order_id = row["Client Ref No"] if row["Client Ref No"] \
            else (str(row['Trade Date'])+str(row['SYMBOL'])+str(row['Transaction Category Level 3'])+str(row["MS Transaction Number"])).replace(' ', '_')
        r = {
            "hedge_account": hedge_account,
            "business_type": business_type,
            "swap_order_id": swap_order_id,
            "security_id": security_id,
            "application_code": application_code,
            "isin": row.get("ISIN", ""),
            "sedol": row.get("SEDOL", ""),
            "symbol": security_id,
            "market": market,
            "side": side,
            "position_effect": position_effect,
            "quantity": quantity,
            "price": row['Price Settle'],
            "commission": commission or np.abs(Decimal(row["Commission Settle"])),
            "fee": np.abs(Decimal(row["Sec Fee Settle"])) + np.abs(Decimal(row["Interest Settle"])) +
                np.abs(Decimal(row["Taxes Settle"]))+np.abs(Decimal(row["Option Regulatory Fee Settle"])),
            "trading_desk": "香港D1",
            "trader": "姜越",
            "broker": "MSIP",
            "strategy": "收益互换-跨境互换",
            "security_name": row["Security Description"],
            "amount": np.abs(Decimal(row["Net Amt Settle"])),
            "trade_date": row["Trade Date"],
            "settle_datetime": row["Settle Date"],
            "local_currency": local_currency,
            "create_by": "robot",
            "expiration_date": datetime.strptime("1970-01-01", "%Y-%m-%d").date(),
            "update_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "comments": row['Transaction Category Level 3']+' '+trade_date.strftime('%Y%m%d')+" (MS hk) auto recorded"
        }
        trading_records.append(r)
    HK_DESK_DB.upsert_many_pg(
        "broker_trading_record", trading_records, [
            "hedge_account", "strategy", "security_id", "position_effect", "trade_date",
            "business_type", "expiration_date", "side", "swap_order_id"]
    )


def format_to_number(number):
    if number is None:
        return 0
    if isinstance(number, (int, float, complex)):
        return number
    abs_string = str(number).replace(",", "").replace(")", "").replace("(", "")
    return float(abs_string) if "(" not in number else -float(abs_string)


def parse_hsbc_funding(path, value_date: datetime.date):
    print("parse_hsbc_funding", path, value_date)
    df = pd.read_csv(path, dtype=object).replace({np.nan: None})
    funding_records = []
    for index, row in df.iterrows():
        row = {k: str(v).strip() if v else v for k, v in row.items()}
        r = {
            "value_date": row.get("DATE"),
            "currency": row.get("LOCAL_CURRENCY"),
            "account": "HSBC_PB",
            "debit_balance": format_to_number(row.get("DEBIT_BALANCE")),
            "debit_rate": row.get("DEBIT_RATE_%") or 0,
            "debit_interest": row.get("DEBIT_INTEREST_LOCAL_CCY") or 0,
            "credit_balance": format_to_number(row.get("CREDIT_BALANCE")),
            "credit_rate": row.get("CREDIT_RATE_%") or 0,
            "credit_interest": row.get("CREDIT_INTEREST_LOCAL_CCY") or 0,
            "collateral_balance": format_to_number(row.get("SMV")),
            "collateral_rebate_rate": row.get("SMV_RATE_%") or 0,
            "collateral_rebate": row.get("SMV_INTEREST_LOCAL_CCY") or 0,
            "net_cash_balance": format_to_number(row.get("TOTAL_CASH_BALANCE")),
        }
        funding_records.append(r)
        print(r)
    HK_DESK_DB.upsert_many_pg("daily_interest_summary", funding_records, ["value_date", "currency", "account"])
    return


def parse_bnp_funding(path, value_date: datetime.date):
    print("parse_bnp_funding", path, value_date)
    df = pd.read_csv(path, dtype=object).replace({np.nan: None})
    df = df[df["Account"] == "80400615"]
    funding_records = []
    for index, row in df.iterrows():
        row = {k: str(v).strip() if v else v for k, v in row.items()}
        r = {
            "value_date": row.get("Date"),
            "currency": row.get("Ccy"),
            "account": "BNP_PB",
            "debit_balance": format_to_number(row.get("Debit Balance")),
            "debit_rate": float(row.get("Debit Rate").replace("%", "")),
            "debit_interest": format_to_number(row.get("Debit Charge")),
            "credit_balance": row.get("Credit Balance").replace(",", "") if row.get("Credit Balance") else 0,
            "credit_rate": float(row.get("Credit Rate").replace("%", "")),
            "credit_interest": row.get("Credit Amt").replace(",", "") if row.get("Credit Balance") else 0,
            "collateral_balance": row.get("Short MTM Balance").replace(",", "") if row.get("Short MTM Balance") else 0,
            "collateral_rebate_rate": float(row.get("Short MTM Balance Rate").replace("%", "")),
            "collateral_rebate": row.get("Short MTM Interest").replace(",", "") if row.get("Short MTM Interest") else 0,
            "net_cash_balance": format_to_number(row.get("Net Cash Balance"))
        }
        print(r)
        funding_records.append(r)
    HK_DESK_DB.upsert_many_pg("daily_interest_summary", funding_records, ["value_date", "currency", "account"])
    return


def parse_ms_funding(path, value_date: datetime.date):
    print("parse_ms_funding", path, value_date)
    df = pd.read_csv(path, dtype=object, skiprows=[0]).replace({np.nan: None})
    funding_records = []
    for index, row in df.iterrows():
        row = {k: str(v).strip() if v else v for k, v in row.items()}
        collateral_balance = -float(row.get("Total Domestic Collateral", 0)) - float(row.get("International Collateral", 0))
        r = {
            "value_date": row.get("Value Date"),
            "currency": row.get("Currency"),
            "account": "MS_PB",
            "debit_balance": -float(row.get("Net Debit Balance", 0)),
            "debit_rate": float(row.get("Debit Rate", 0)),
            "debit_interest": -float(row.get("Debit Interest", 0)),
            "credit_balance": -float(row.get("Net Credit Balance", 0)),
            "credit_rate": float(row.get("Credit Rate")),
            "credit_interest": -float(row.get("Credit Interest", 0)),
            "collateral_balance": collateral_balance,
            "collateral_rebate_rate": -float(row.get("Net Domestic Rebate", 0)) - float(row.get("International Net Rebate Rate", 0)),
            "collateral_rebate": -float(row.get("Total Domestic Rebate", 0)) - float(row.get("International Rebate", 0)),
            "net_cash_balance": float(collateral_balance) - float(row.get("Net Debit Balance", 0)) - float(row.get("Net Credit Balance", 0))
        }
        funding_records.append(r)
        print(r)
    HK_DESK_DB.upsert_many_pg("daily_interest_summary", funding_records, ["value_date", "currency", "account"])
    return


def parse_bnp_margin(path,value_date:datetime.date):
    print("parse_bnp_margin", path, value_date)
    cols = ['Front Page'] + [str(i) for i in range(20)]
    df = pd.read_csv(path, names=cols, dtype=object).replace({np.nan: 0})
    df = df.set_index('Front Page').transpose()
    margin_records = []

    row = {k: str(v).strip() if v else v for k, v in df.iloc[0].items()}
    margin_rate = float(row.get("House Requirement", 0)) / (
                    abs(format_to_number(row.get("LONG MARKET VALUE"))) + abs(format_to_number(row.get("SHORT MARKET VALUE")))) if abs(format_to_number(row.get("LONG MARKET VALUE"))) + abs(format_to_number(row.get("SHORT MARKET VALUE"))) != 0 else 0
    r = {
        "long_market_value": float(row.get("LONG MARKET VALUE", 0)),
        "short_market_value": format_to_number(row.get("SHORT MARKET VALUE")),
        "futures_ote": 0,
        "other_equity": format_to_number(row.get("GLOBAL CLIENT EQUITY")) - format_to_number(row.get("LONG MARKET VALUE")) - format_to_number(row.get("SHORT MARKET VALUE")) - format_to_number(row.get("CASH BALANCE CR (DR)")),
        "net_cash": format_to_number(row.get("CASH BALANCE CR (DR)")),
        "total_equity": float(row.get("MARGIN EQUITY", 0)),
        "house_excess": format_to_number(row.get("House Margin Excess/Deficit")),
        "total_requirement": float(row.get("House Requirement", 0)),
        "margin_rate": margin_rate,
        "account": "80400615",
        "value_date": datetime.strptime(df.iloc[0, 1], "%d-%b-%y").date(),
        "currency": "USD",
        "broker": "BNP_PB"
    }
    margin_records.append(r)
    print(r)
    HK_DESK_DB.upsert_many_pg("daily_margin_summary", margin_records, ["value_date", "currency", "account"])
    return

def parse_hsbc_margin(path,value_date: datetime.date):
    print("parse_hsbc_margin", path, value_date)
    df = pd.read_csv(path, dtype=object).replace({np.nan: None})
    margin_records = []
    for index, row in df.iterrows():
        row = {k: str(v).strip() if v else v for k, v in row.items()}
        r = {
            "long_market_value": float(row.get("EQUITIES_BONDS_CASH_LONG_MARKET_VALUE", 0)),
            "short_market_value": float(row.get("EQUITIES_BONDS_CASH _SHORT_MARKET_VALUE", 0)),
            "futures_ote": float(row.get("FUTURES_OPTIONS_EXCESS_OR_DEFICIT", 0)),
            "other_equity": float(row.get("TOTAL_EQUITY_SWAPS_EQUITY_FINANCE_POSITION_VALUE", 0))+float(row.get("FX_MARK_TO_MARKET", 0))+float(row.get("OTC_MARK_TO_MARKET", 0))+float(row.get("REPO_MARK_TO_MARKET", 0)),
            "net_cash": float(row.get("CUSTODY_CASH_BALANCE_CR_DR", 0)),
            "total_equity": float(row.get("MARGINABLE_ACCOUNT_EQUITY", 0)),
            "house_excess": float(row.get("MARGIN_EXCESS_OR_DEFICIT", 0)),
            "total_requirement": float(row.get("MARGIN_REQUIREMENTS", 0)),
            "margin_rate": float(row.get("MARGIN_REQUIREMENTS", 0))/(abs(float(row.get("EQUITIES_BONDS_CASH_LONG_MARKET_VALUE", 0)))+abs(float(row.get("EQUITIES_BONDS_CASH _SHORT_MARKET_VALUE", 0)))),
            "account": row.get("FUND_ID"),
            "value_date": row.get("AS_AT_COB_DATE"),
            "currency": row.get("FUND_BASE_CURRENCY_CODE"),
            "broker": "HSBC_PB"
        }
        margin_records.append(r)
        print(r)
    HK_DESK_DB.upsert_many_pg("daily_margin_summary", margin_records, ["value_date", "currency", "account"])
    return

def parse_ms_margin(path,value_date: datetime.date):
    print("parse_ms_margin", path, value_date)
    df = pd.read_csv(path, dtype=object).replace({np.nan: None})
    margin_records = []
    for index, row in df.iterrows():
        row = {k: str(v).strip() if v else v for k, v in row.items()}
        r = {
            "long_market_value": float(row.get("Securities_LMV_Current", 0)),
            "short_market_value": float(row.get("Securities_SMV_Current", 0)),
            "futures_ote": float(row.get("FuturesOTE_Current", 0)),
            "other_equity": float(row.get("EquityOTC_MTM_Current", 0))+float(row.get("FixedIncomeOTC_MTM_Current", 0))+float(row.get("FXForward_PL_Current", 0))+float(row.get("AccruedInterest_Current", 0)),
            "net_cash": float(row.get("NetCash_Current", 0)),
            "total_equity": float(row.get("AccountEquity_Current", 0)),
            "house_excess": float(row.get("HouseExcess_Current", 0)),
            "total_requirement": float(row.get("TotalRequirement_Current", 0)),
            "margin_rate": float(row.get("TotalRequirement_Current", 0))/(abs(float(row.get("Securities_LMV_Current", 0)))+abs(float(row.get("Securities_SMV_Current", 0)))),
            "account": row.get("AccountNumber"),
            "value_date": row.get("AsOfDate"),
            "currency": row.get("ReportingCcy"),
            "broker": "MS_PB"
        }
        margin_records.append(r)
        print(r)
    HK_DESK_DB.upsert_many_pg("daily_margin_summary", margin_records, ["value_date", "currency", "account"])
    return

def parse_bnp_sbl(path,value_date: datetime.date):
    print("parse_bnp_sbl", path, value_date)
    df = pd.read_csv(path, dtype=object, skiprows = [0]).replace({np.nan: None})
    sbl_records = []
    df["Bloomberg ID"] = df["Bloomberg ID"].str[:-3]
    df.loc[df['Underlying Ccy'] == 'HKD', 'Bloomberg ID'] = df.loc[
        df['Underlying Ccy'] == 'HKD', 'Bloomberg ID'].str.zfill(5)
    df["Fee/Rebate Rate"] = df["Fee/Rebate Rate"].str[1:-2].astype(float)
    df["Shares Borrowed / Reserved"] = df["Shares Borrowed / Reserved"].str.replace(",", "").astype(float)
    df["SMV"] = df["SMV"].str.replace(",", "").astype(float)
    df["Fee/Rebate"] = abs(df["Fee/Rebate"].str[1:-1].str.replace(",", "").astype(float))
    for index, row in df.iloc[:, 0:15].iterrows():
        row = {k: str(v).strip() if v else v for k, v in row.items()}
        r = {
            "value_date": row.get("Date"),
            "security_id": row.get("Bloomberg ID"),
            "currency": row.get("Underlying Ccy"),
            "quantity": float(row.get("Shares Borrowed / Reserved", 0)),
            "price": float(row.get("Price", 0)),
            "short_market_value": float(row.get("SMV", 0)),
            "rate": float(row.get("Fee/Rebate Rate", 0)),
            "costs": float(row.get("Fee/Rebate", 0)),
            "account": row.get("Account"),
            "broker": "BNP_PB"
        }
        sbl_records.append(r)
        print(r)
    HK_DESK_DB.upsert_many_pg("daily_sbl_summary", sbl_records, ["value_date", "currency", "account", "security_id"])
    return

def parse_hsbc_sbl(path,value_date: datetime.date):
    print("parse_hsbc_sbl", path, value_date)
    df = pd.read_csv(path, dtype=object).replace({np.nan: None})
    df["DAILY_ACCRUED_ISSUE_CCY"] = df["DAILY_ACCRUED_ISSUE_CCY"].astype(float)
    df['BB_TICKER'] = df['BB_TICKER'].str[:-3]
    df.loc[df['ISSUE_CURRENCY'] == 'HKD', 'BB_TICKER'] = df.loc[df['ISSUE_CURRENCY'] == 'HKD', 'BB_TICKER'].str.zfill(5)
    sbl_records = []
    for index, row in df.iterrows():
        row = {k: str(v).strip() if v else v for k, v in row.items()}
        day = int(row.get("DAYS"))
        costs = float(row.get("DAILY_ACCRUED_ISSUE_CCY", 0)) / day
        for i in range(0, day):
            r = {
                "value_date": datetime.strptime(row.get("ACCRUAL_PERIOD_START_DATE"), "%Y-%m-%d").date() + timedelta(
                    days=i),
                "security_id": row.get("BB_TICKER"),
                "currency": row.get("ISSUE_CURRENCY"),
                "quantity": float(row.get("QUANTITY", 0)),
                "price": float(row.get("PRICE", 0)),
                "short_market_value": float(row.get("MARKET_VALUE_ISSUE_CCY", 0)),
                "rate": float(row.get("RATE_%", 0)),
                "costs": costs,
                "account": row.get("FUND_ID"),
                "broker": "HSBC_PB",
                "comments": row.get("HSBC_REF")
            }
            sbl_records.append(r)
        print(r)
    HK_DESK_DB.upsert_many_pg("daily_sbl_summary", sbl_records, ["value_date", "currency", "account", "security_id", "comments"])
    return

def parse_ms_sbl(path,value_date: datetime.date):
    print("parse_ms_sbl", path, value_date)
    df = pd.read_csv(path, dtype=object, skiprows = [0]).replace({np.nan: None})
    df['RIC'] = df['RIC'].str.split(".").str[0]
    df.loc[df['Posting Currency'] == 'HKD', 'RIC'] = df.loc[
        df['Posting Currency'] == 'HKD', 'RIC'].str.zfill(5)
    sbl_records = []
    for index, row in df.iterrows():
        row = {k: str(v).strip() if v else v for k, v in row.items()}
        if not row['Shares']:
            break
        r = {
            "value_date": row.get("ValueDate"),
            "security_id": row.get("RIC"),
            "currency": row.get("Posting Currency"),
            "quantity": float(row.get("Shares", 0)),
            "price": float(row.get("Posting Price", 0)),
            "short_market_value": float(row.get("Posting SMV", 0)),
            "rate": float(row.get("Fee", 0)),
            "costs": float(row.get("Borrow Cost", 0)),
            "account": "04F161501",
            "broker": "MS_PB"
        }
        sbl_records.append(r)
        print(r)
    HK_DESK_DB.upsert_many_pg("daily_sbl_summary", sbl_records, ["value_date", "currency", "account", "security_id"])
    return

def parse_hsbc_balance(path,value_date: datetime.date):
    print("broker_cash_balance", path, value_date)
    df = pd.read_csv(path, dtype=object).replace({np.nan: 0})

    balance_records = []
    for index, row in df.iterrows():
        row = {k: str(v).strip() if v else v for k, v in row.items()}
        r = {
            "value_date": row.get("AS_AT_COB_DATE"),
            "broker": "HSBC_PB",
            "currency": row.get("CASH_ACCOUNT_CURRENCY"),
            "trade_date_balance": float(row.get("TD_CLOSING_ACCOUNT_BALANCE")),
            "settle_date_balance": float(row.get("SD_CLOSING_ACCOUNT_BALANCE")),
            "account": row.get("CASH_ACCOUNT_NUMBER"),
        }
        balance_records.append(r)
        print(r)
    HK_DESK_DB.upsert_many_pg("broker_balance", balance_records, ["value_date", "currency", "account", "broker"])
    return

def parse_ms_balance(path,value_date: datetime.date):
    print("broker_cash_balance", path, value_date)
    cols = ['account', 'currency'] + ['amt_' + str(i) for i in range(20)]
    df = pd.read_csv(path, names=cols, dtype=object).replace({np.nan: 0})
    df = df[df['currency'].isin(['CNY', 'HKD', 'USD'])]

    balance_records = []
    for index, row in df.iterrows():
        row = {k: str(v).strip() if v else v for k, v in row.items()}
        r = {
            "value_date": value_date,
            "broker": "MS_PB",
            "currency": row.get("currency"),
            "trade_date_balance": float(row.get("amt_3")),
            "settle_date_balance": float(row.get("amt_6")),
            "account": row.get("account"),
        }
        balance_records.append(r)
        print(r)
    HK_DESK_DB.upsert_many_pg("broker_balance", balance_records, ["value_date", "currency", "account", "broker"])
    return


def distribute(param: dict):
    start_date = START_DATE
    pattern_func = {
        "parse_hk_trade_details": (r"^C0311_Trade_Detail_01818607_(?P<trade_datetime>\d+)\.csv", "%Y%m%d%H%M%S", parse_hk_trade_details, True),
        "parse_bnp_trade_details": (r"^(?P<trade_datetime>\d+\_\d{6})\.73U\.IPBPDBTxnDlyActTD_(?P<sftp_datetime>\d{12})\.csv", "%Y%m%d_%H%M%S", parse_bnp_trade_details, True),
        "parse_hk_transaction": (r"^C1900_Client_Transaction_History_01818607_(?P<trade_datetime>\d+)\.csv", "%Y%m%d%H%M%S", parse_hk_transaction, True),
        "parse_hsbc_trade_details": (r"^ActivityCSV_CMSRPT_(?P<trade_datetime>\d+)\.csv", "%Y%m%d%H%M%S", parse_hsbc_trade_details, True),
        "parse_hsbc_swap_trade_details": (r"^SwapTradeDetailCSV_CMSRPT_(?P<trade_datetime>\d+)\.csv", "%Y%m%d%H%M%S", parse_hsbc_swap_trade_details, True),
        "parse_ms_trade_details": (r"^BBB02989035-MAC002TDX-\b[A-Za-z]{4}\b-Daily-\d{6}\.(?P<trade_datetime>\d{8}.\d{4})_(?P<sftp_datetime>\d{12})\.csv", "%Y%m%d.%H%M", parse_ms_trade_details, True),
        "parse_hsbc_funding": (r"^CashInterestAccrual2CSV_CMSRPT_(?P<trade_datetime>\d+)\.csv", "%Y%m%d%H%M%S", parse_hsbc_funding, False),
        "parse_bnp_funding": (r"^(?P<trade_datetime>\d+)\.73U\.SLIntSum_(?P<sftp_datetime>\d{12})\.csv", "%Y%m%d", parse_bnp_funding, False),
        "parse_ms_funding": (r"^China-IN106MLNXReport.(?P<trade_datetime>\d{8}.\d{4})_(?P<sftp_datetime>\d{12})\.csv", "%Y%m%d.%H%M", parse_ms_funding, False),
        "parse_ms_margin": (r"RTM703HKX.*(?P<trade_datetime>\d{8}.\d{4})_(?P<sftp_datetime>\d{12})\.csv","%Y%m%d.%H%M", parse_ms_margin, False),
        "parse_hsbc_margin": (r"^SummaryMarginCSV_CMSRPT_(?P<trade_datetime>\d+)\.csv","%Y%m%d%H%M%S", parse_hsbc_margin, False),
        "parse_bnp_margin": (r"^(?P<trade_datetime>\d{8})\.73U\.MrgCompParent_(?P<sftp_datetime>\d{12})\.csv", "%Y%m%d", parse_bnp_margin, False),
        "parse_bnp_sbl": (r"^(?P<trade_datetime>\d{8})\.73U\.SLRebMTDDet_(?P<sftp_datetime>\d{12})\.csv", "%Y%m%d", parse_bnp_sbl, False),
        "parse_hsbc_sbl": (r"^StockLoanFeeAccrualCSV_CMSRPT_(?P<trade_datetime>\d+)\.csv", "%Y%m%d%H%M%S", parse_hsbc_sbl, False),
        "parse_ms_sbl": ("^BBB02989035-IN150MSLNX-ZZCL-Daily-\d{6}\.(?P<trade_datetime>\d{8}.\d{4})_(?P<sftp_datetime>\d{12})\.csv","%Y%m%d.%H%M", parse_ms_sbl, False),
        "parse_hsbc_balance": (r"^CashBalanceCSV_CMSRPT_(?P<trade_datetime>\d+)\.csv", "%Y%m%d%H%M%S", parse_hsbc_balance, False),
        "parse_ms_balance": (r"^BBB02989035-MS8003-CP-PeriodtoPeriod-\d{6}\.(?P<trade_datetime>\d{8}.\d{4})_(?P<sftp_datetime>\d{12})\.csv", "%Y%m%d.%H%M", parse_ms_balance, False)
    }
    read_type_map = {
        'BNP': ['parse_bnp_trade_details'],
        'HSBC': ['parse_hsbc_trade_details', 'parse_hsbc_swap_trade_details'],
        'MS': ['parse_ms_trade_details'],
        'CMSHK': ['parse_hk_trade_details', 'parse_hk_transaction'],
        'FUNDING': ['parse_hsbc_funding', 'parse_bnp_funding', 'parse_ms_funding'],
        'MARGIN': ['parse_hsbc_margin', 'parse_bnp_margin', 'parse_ms_margin'],
        'SBL': ['parse_hsbc_sbl', 'parse_bnp_sbl', 'parse_ms_sbl'],
        'BALANCE': ['parse_hsbc_balance', 'parse_ms_balance']
    }
    read_types: list = param["read_types"]
    groups = defaultdict(list)
    files_to_send = []

    for root, _, files in os.walk(READ_PATH):
        files.sort()
        # 根据文件名分组, 组内按日期排序
        for filename in files:
            path = os.path.abspath(os.path.join(root, filename))
            for func_label, (pattern, date_format, func, to_email) in pattern_func.items():
                res = re.search(pattern, filename)
                if res:
                    params = res.groupdict()
                    trade_datetime = datetime.strptime(params["trade_datetime"], date_format)
                    if 'sftp_datetime' in params.keys():
                        sftp_time = params["sftp_datetime"]
                    else:
                        sftp_time = '0'
                    groups[func_label].append((sftp_time, trade_datetime, path, func, to_email))
                    groups[func_label].sort()

    function_labels = []
    for read_type in read_types:
        function_labels.extend(read_type_map[read_type])
    for function_label in function_labels:
        function_attributes = groups[function_label]
        function_attributes = [val for val in function_attributes if start_date == val[1].date()] if start_date else [function_attributes[-1]]  # 未指定start_date时跑最新的文件
        for attribute in function_attributes:
            # attribute: sftp_time, trade_datetime, path, func, to_email
            attribute[3](attribute[2], attribute[1].date())
            print(function_label, attribute)
            if attribute[4]:  # Check email flag
                files_to_send.append(attribute[2])

    if start_date:
        return
    # 给香港同事发送记录文件
    if len(files_to_send) == 0:
        return
    title = f"[DTD] Trading and Position {datetime.today().strftime('%Y-%m-%d')}_{read_types}"
    tl = f'Daily trading and position files from derivatives trading Dept {datetime.today().strftime("%Y-%m-%d")}_{read_types}'
    email.attach("text", tl)
    for file_path in files_to_send:
        email.attach_file(file_path)
    email.recipients = ["derivativestrading@cmschina.com.hk", "controlgroup@cmschina.com.hk", "mriskTeam@cmschina.com.hk", "fin_inv_mgt@cmschina.com.hk"]
    email.send(title=title)


if __name__ == "__main__":
    distribute({'read_types': ['FUNDING', 'MARGIN', 'BALANCE']})
    # parse_bnp_trade_details(r'Y:\Electrading\ftp_files\BNP\daily_trades\20250714_030319.73U.IPBPDBTxnDlyActTD_202507151503.csv', datetime.strptime('2025-07-14', "%Y-%m-%d"))
    #parse_hsbc_swap_trade_details(r'C:\xuem\HSBC\SwapTradeDetailCSV_299534_CMSRPT_20241021083514.csv', datetime.strptime('2024-12-01', "%Y-%m-%d"))
    #parse_hsbc_funding(r'Y:\Electrading\ftp_files\CashInterestAccrual2CSV_CMSRPT_20240101084813.csv', '2024-01-10')
    #parse_bnp_sbl(r'Y:\Electrading\ftp_files\20240322.73U.SLRebMTDDet_202403230612.csv', datetime.strptime('2024-03-01', "%Y-%m-%d"))
    #parse_ms_funding(r'Y:\Electrading\ftp_files\China-IN106MLNXReport.20240826.2154_202408270954.csv', datetime.strptime('2024-08-26', "%Y-%m-%d"))
    #parse_hk_trade_details(r'Y:\Electrading\ftp_files\C0311_01818607.csv', datetime.strptime('2024-11-04', "%Y-%m-%d"))
    #parse_ms_trade_details(r'Y:\Electrading\ftp_files\MS\daily_trades\BBB02989035-MAC002TDX-CAED-Daily-268370.20250710.0617_202507111818.csv', datetime.strptime('2025-07-10', "%Y-%m-%d"))
    #parse_hk_trade_details(r'Y:\DTD_OPS\607_records\C0311_Trade_Detail_01818607_20250110094210.csv', datetime.strptime('2025-01-09', "%Y-%m-%d"))
