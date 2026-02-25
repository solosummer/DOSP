import os
from os.path import join
from utils.database_v2 import SwapSettle
import pandas as pd
from config.config import SHARE_FOLDER

ProjectPath = os.path.abspath(os.path.curdir)
SqlPath = join(ProjectPath, 'sql_scripts')


def generate(param: dict = None):
    # valuation_date = (dt.date.today() - BDay(1)).strftime("%Y%m%d")
    # valuation_date = '20230802'
    out_path = os.path.join(SHARE_FOLDER, 'Index_swap', 'margin_monitor')
    swap_margin_monitor(out_path)


def swap_valuation():
    # For fixed amount calculation
    day_count_fraction = {
        'JPM': 365,
        'BNP': 365,
        'GS': 360
    }

    # T+N for effective date
    evaluation_date = {
        'JPM': 2,
        'BNP': 0,
        'GS': 3  # T+3 for effective and termination
    }


def swap_margin_monitor(out_path):
    db = SwapSettle('settle')

    sql_query_active = f'''
with LATEST_FX as (
	select avg(fx_rate) as fx_rate from settle.settle_fx_rate sfr 
	where currency_id = 'USD' and opposite_currency_id = 'CNY'
		and trade_date = (select max(trade_date) from settle.settle_fx_rate sfr)
)	
select settle_date as valuation_date, initial_date, effect_date, opposite_account_name, posi_side, match_qty, current_qty, initial_settle_price, last_settle_price, intrate, pair_id, intrfee, contract_id, market_value,
-- Valuation part, CNY and USD quoted	
	quote_currency_id as contract_currency,
	close_pnl as close_pnl,
    float_settle_pnl as float_pnl,
    intrfee as fixed_amount,
    float_settle_pnl + intrfee as vm,
    CASE 
        WHEN quote_currency_id = 'CNY' THEN (select * from LATEST_FX)
        ELSE 1
    END AS fx,
	nominal_amt,
	self_init_margin_rate as margin_rate,
	-nominal_amt * self_init_margin_rate AS im
from settle.tradingbook_contract tc
where opposite_investor_id in ('OTC9000408', 'OTC9001662', 'OTC9001665', 'OTC9003507')
    and self_investor_id in ('3127', 'OTC9000406')
	and posi_side = 'long'
	and posi_status = '0'
order by initial_date 
    '''

    df_active = pd.DataFrame(db.query(sql_query_active))
    df_active['im_base'] = df_active['im'] / df_active['fx']
    df_active['vm_base'] = df_active['vm'] / df_active['fx']
    df_active['CMS_to_pay'] = df_active['im_base'] + df_active['vm_base']

    # Group by cpty
    df_tot = pd.concat([df_active])
    df_tot.index = range(df_tot.shape[0])
    valuation_date = df_active.valuation_date.unique()[0]

    filename = os.path.join(out_path, f"equity_swap_margin_monitor_{valuation_date}.xlsx")
    with pd.ExcelWriter(filename, engine='xlsxwriter',
                        engine_kwargs={'options': {'strings_to_numbers': True}}) as writer:
        df_tot.to_excel(writer, sheet_name='details')

    print(f"Valuation of Margin Monitor as of {valuation_date} done")


if __name__ == '__main__':
    generate()
