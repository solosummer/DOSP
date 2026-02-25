import warnings
from datetime import datetime as dt
import pandas as pd
from utils.database_v2 import SwapSettle
import xlsxwriter
from openpyxl import load_workbook
from openpyxl.styles import PatternFill
import os.path
from config.config import SHARE_FOLDER

warnings.filterwarnings("ignore")
SETTLE = SwapSettle(schema="settle")
file_path = os.path.join(SHARE_FOLDER, 'Xuem', '薛茗休假', 'weishun_statements', '为顺持仓全景_')

sql_basket = f"""
WITH opencosts AS
  (SELECT security_id,
          posi_side,
          variety_id,
          market,
          SUM(initial_nominal_amt / initial_settle_fx_rate) AS total_open_cost,
          SUM(match_qty) AS total_open_qty,
          SUM(current_qty) AS remaining_qty
   FROM settle.settle_cust_contract
   WHERE party_b_investor_id = 'OTC9001641' GROUP  BY security_id,
                                                      market,
                                                      posi_side,
                                                      variety_id),
     closecosts AS
  (SELECT security_id,
          posi_side,
          market,
          SUM(repay_original_price * repay_qty) AS total_close_cost,
          SUM(repay_qty) AS total_close_qty
   FROM settle.settle_repay_detail
   WHERE party_b_investor_id = 'OTC9001641' GROUP  BY security_id,
                                                      posi_side,
                                                      market),
     portview AS
  (SELECT security_id 证券代码,
          max(symbol) 证券名称,
          SUM(current_qty) 存续数量,
          posi_side 持仓方向,
          appl_id 产品类别,
          variety_id 业务类型,
          SUM(initial_original_price * current_qty) / SUM(current_qty) AS "当前平均成本(原币)",
          SUM(market_value) AS "持仓市值(CNY)",
          SUM(nominal_amt) AS "持仓名本(CNY)",
          SUM(float_settle_pnl) AS "浮动盈亏(CNY)" --, sum(party_b_calculate_amt) 占用保证金
   FROM settle.settle_cust_contract c
   WHERE c.party_b_investor_id = 'OTC9001641'
     AND c.current_qty != 0 GROUP  BY security_id,
                                      appl_id,
                                      posi_side,
                                      variety_id)
SELECT A.证券代码,
       A.证券名称,
       A.存续数量,
       A.持仓方向,
       A.产品类别,
       B.variety_name AS 业务类型,
       A."当前平均成本(原币)",
       A."持仓市值(CNY)",
       A."持仓名本(CNY)",
       A."浮动盈亏(CNY)",
       A."历史摊薄成本(原币)",
       A."预估历史盈亏（CNY）"
FROM
  (SELECT portview.*,
          a.average_remaining_cost "历史摊薄成本(原币)",
          CASE
              WHEN portview.持仓方向 = 'long' THEN portview."持仓市值(CNY)" - portview."持仓名本(CNY)" / portview."当前平均成本(原币)" * a.average_remaining_cost
              WHEN portview.持仓方向 = 'short' THEN portview."持仓名本(CNY)" / portview."当前平均成本(原币)" * a.average_remaining_cost - portview."持仓市值(CNY)"
          END "预估历史盈亏（CNY）"
   FROM portview
   LEFT JOIN
     (SELECT opencosts.security_id,
             opencosts.posi_side,
             opencosts.variety_id,
             (opencosts.total_open_cost - Coalesce(closecosts.total_close_cost, 0 :: NUMERIC)) / opencosts.remaining_qty AS average_remaining_cost,
             opencosts.remaining_qty AS remaining_qty
      FROM opencosts
      LEFT JOIN closecosts ON opencosts.security_id = closecosts.security_id
      AND opencosts.posi_side = closecosts.posi_side
      AND opencosts.market = closecosts.market
      WHERE opencosts.remaining_qty != 0) a ON a.security_id = portview.证券代码
   AND a.posi_side = portview.持仓方向
   AND a.variety_id = portview.业务类型) A
LEFT JOIN
  (SELECT variety_id,
          variety_name
   FROM settle.variety) B ON A.业务类型 = B.variety_id
ORDER  BY 证券代码;
"""

sql_financing = f"""
select sum(nominal_amt)-sum(nominal_amt*party_b_init_margin_rate) as financing_amount 
from settle.settle_cust_contract a where party_b_investor_id = 'OTC9001641' and current_qty != 0;
"""

sql_pnl = f"""
select '为顺' as client_name
,min(last_clearing_time) as last_clearing_time
,sum(init_margin) as init_margin  
,(sum(long_market_value)+sum(short_market_value))/(sum(settle_amt)+sum(float_clearing_effect)) as "市值杠杆率"
,(sum(long_nominal_amt)+sum(short_nominal_amt))/sum(settle_amt) as "名本杠杆率"
,(sum(settle_amt)+sum(total_float_pnl))/(sum(long_market_value)+sum(short_market_value)) as "保证金率"
,sum(margin_available) as "可用资金"
,sum(net_transfer_in) as "初始本金（净转入）"
--,sum(long_nominal_amt)+sum(short_nominal_amt) as total_nominal_amt
,sum(long_market_value) long_market_value
,sum(short_market_value) short_market_value
,sum(net_value) "净资产（总）"
,sum(settle_amt) "结算备付金(账户总保证金)"
,sum(net_value) - sum(net_transfer_in) as "总盈亏"
from settle.settle_asset_debt 
where investor_id  = 'OTC9001641';
"""

sql_trade_date = """
select trade_date 
from settle.trd_date where
is_business_day = '1' and trade_date < '{trade_d}' and 
market IN ('XHKG','XNAS')
order by trade_date desc limit 1
"""

def Weishun_statement():

    today = dt.today().date().strftime('%Y%m%d')
    Trade_date = pd.DataFrame(SETTLE.query(f"{sql_trade_date.format(trade_d=today)}")).iloc[0, 0]
    print(f"文件生成的最后交易日是：{Trade_date}")

    df1 = pd.DataFrame(SETTLE.query(sql_basket))
    print(f"sql_basket")
    df2 = pd.DataFrame(SETTLE.query(sql_financing))
    print(f"sql_financing")
    df3 = pd.DataFrame(SETTLE.query(sql_pnl))
    print(f"sql_pnl")
    final_path = file_path + f'{Trade_date}.xlsx'
    print(final_path)

    with xlsxwriter.Workbook(final_path) as workbook:
        sheet1 = workbook.add_worksheet('Sheet1')

        sheet1.write('A1', '最后交易日')
        sheet1.write('B1', Trade_date)

        # 将第一个 DataFrame 写入工作表
        sheet1.write_row(1, 0, list(df1.columns))
        for i in range(len(df1)):
            sheet1.write_row(i+2, 0, df1.iloc[i])

        # 部分持仓指标 sum
        row_sum = ["汇总", "", "", "", "", "", "",
                   df1['持仓市值(CNY)'].sum(), df1['持仓名本(CNY)'].sum(), df1["浮动盈亏(CNY)"].sum()]
        sheet1.write_row(len(df1) + 2, 0, row_sum)

        start_row = len(df1) + 4
        # 逐行输入指标
        sheet1.write_row(start_row, 0, ["市值杠杆率", df3['市值杠杆率'].iloc[0]])
        sheet1.write_row(start_row + 1, 0, ["名本杠杆率", df3['名本杠杆率'].iloc[0]])
        sheet1.write_row(start_row + 2, 0, ["保证金率", df3['保证金率'].iloc[0]])
        sheet1.write_row(start_row + 3, 0, ["融资金额（约）", df2['financing_amount'].iloc[0]])
        sheet1.write_row(start_row + 4, 0, ["可用资金（约）", df3['可用资金'].iloc[0]])
        sheet1.write_row(start_row + 5, 0, ["初始本金（净转入）", df3['初始本金（净转入）'].iloc[0]])
        sheet1.write_row(start_row + 6, 0, ["持仓名本", df1['持仓名本(CNY)'].sum()])
        sheet1.write_row(start_row + 7, 0, ["净资产(当前市值-融资)", df1['持仓市值(CNY)'].sum() - df2['financing_amount'].iloc[0]])
        sheet1.write_row(start_row + 8, 0, ["净资产（总）", df3['净资产（总）'].iloc[0]])
        sheet1.write_row(start_row + 9, 0, ["结算备付金(账户总保证金)", df3['结算备付金(账户总保证金)'].iloc[0]])
        sheet1.write_row(start_row + 10, 0, ["总盈亏（净资产-净转入）", df3['总盈亏'].iloc[0]])
        workbook.close()
    return final_path, start_row-1

def Set_excel_style(file_path: str,yellowrow: int):

    book = load_workbook(file_path)
    sheet = book['Sheet1']

    # G 到 L 列， 千分位，小数点两位
    for row in range(3, sheet.max_row + 1):  # 从第三行开始
        sheet[f'G{row}'].number_format = '#,##0.00'
        sheet[f'H{row}'].number_format = '#,##0.00'
        sheet[f'I{row}'].number_format = '#,##0.00'
        sheet[f'J{row}'].number_format = '#,##0.00'
        sheet[f'K{row}'].number_format = '#,##0.00'
        sheet[f'L{row}'].number_format = '#,##0.00'

    # C列保留整数
    for row in range(3, sheet.max_row + 1):  # 5 到 10 行
        sheet[f'C{row}'].number_format = '#,##0'

    # 设置第 20 行 1 到 10 列为黄色
    yellow_fill = PatternFill(start_color='FFFF00', end_color='FFFF00', fill_type='solid')
    for col in range(1, 12):  # 1 到 10 列
        sheet.cell(row=yellowrow, column=col).fill = yellow_fill

    # 设置指标格式
    for row in range(yellowrow+2, yellowrow+14):
        sheet[f'B{row}'].number_format = '#,##0.00'

    book.save(file_path)

def Run_weishun(param: dict):

    path, row_index = Weishun_statement()
    Set_excel_style(path, row_index)

if __name__ == '__main__':
    Run_weishun({})
