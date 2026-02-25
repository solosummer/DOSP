import io
import os
from os.path import join

import datetime as dt

from pandas.tseries.offsets import BDay

from utils.database_v2 import SwapSettle
import pandas as pd
from config.config import SHARE_FOLDER
from utils.push_server import email

ProjectPath = os.path.abspath(os.path.curdir)
SqlPath = join(ProjectPath, 'sql_scripts')


def execute(param: dict):
    as_of = param["as_of"] if "as_of" in param else (dt.date.today() - BDay()).strftime("%Y%m%d")
    generate_and_send_repo_report(as_of)


CPTY_LIMIT = {
    ('REPO_Hsbc', 'HKD'): 782260000,
    ('REPO_Nomura', 'USD'): 50000000,
    ('REPO_Santander', 'USD'): 25566947,
}


def generate_and_send_repo_report(as_of):
    db = SwapSettle(schema="hk_desk")
    sum_query = f'''
    with repo as (select * from hk_desk.repo_trade_record where '{as_of}' < end_date and '{as_of}' >= settle_date),
     flow as (select order_id, max(settle_date) as settle_date_f, application_code, security_id, sum (side*quantity) as quantity from hk_desk.repo_flow where '{as_of}' < end_date and '{as_of}' >= settle_date group by security_id, application_code, order_id)
        select repo.order_id
         , repo.broker
         , repo.currency
         , sum(hp.close_price*flow.quantity) as market_value
         , sum(case when flow.application_code = 'CASH' then quantity else 0 end) as cash
         from repo
        left join flow on repo.order_id = flow.order_id
        left join (select
        distinct security_id,trade_date,close_price
        from hk_desk.hedging_pricevolume) hp on
        hp.security_id = flow.security_id and
        hp.trade_date = '{as_of}'
        group by repo.broker, repo.order_id, repo.currency
        order by repo.order_id;
    '''
    detail_query = f'''
    with repo as (select * from hk_desk.repo_trade_record where '{as_of}' < end_date and '{as_of}' >= settle_date),
     flow as (select order_id, max(settle_date) as settle_date_f, application_code, security_id, sum (side*quantity) as quantity from hk_desk.repo_flow where '{as_of}' < end_date and '{as_of}' >= settle_date group by security_id, application_code, order_id)
    select 
       repo.order_id
     , '{as_of}' as date
     , repo.broker
     , repo.currency
     , flow.application_code
     , flow.security_id
     , flow.quantity
     , hp.close_price
     , hp.close_price*flow.quantity as market_value
     from repo
    left join flow on repo.order_id = flow.order_id
    left join (select
    distinct security_id,trade_date,close_price
    from hk_desk.hedging_pricevolume) hp on
    hp.security_id = flow.security_id and
    hp.trade_date = '{as_of}'
    where flow.quantity <> 0 and flow.application_code <> 'CASH'
    order by repo.order_id;
    '''

    df = pd.DataFrame(db.query(sum_query))
    df = df.rename(columns={'broker': 'CPTY Name', 'market_value': 'Market Value', 'cash': 'Repo Received Money'})
    df['CPTY LIMIT'] = df.apply(lambda row: CPTY_LIMIT.get((row['CPTY Name'], row['currency'])), axis=1)
    df['Margin Call Cash'] = 0
    df['CPTY LIMIT usage'] = df['Market Value'] - df['Repo Received Money']
    df['Diff'] = df['CPTY LIMIT'] - df['CPTY LIMIT usage']

    repo_limit_path = os.path.join(SHARE_FOLDER, 'Repo', 'risk_limit_files', f"repo_risk_limit_{as_of}.xlsx")
    with pd.ExcelWriter(repo_limit_path, engine='xlsxwriter',
                        engine_kwargs={'options': {'strings_to_numbers': True}}) as writer:
        df.to_excel(writer)
    print(f"{repo_limit_path} generated")

    buffer = io.StringIO()
    df.to_csv(buffer, index=False, encoding='utf-8', lineterminator='\n')
    # empty line
    pd.DataFrame().to_csv(buffer, index=False, encoding='utf-8', lineterminator='\n')
    df_detail = pd.DataFrame(db.query(detail_query))
    df_detail.to_csv(buffer, index=False, encoding='utf-8', lineterminator='\n')
    repo_limit_detail_path = os.path.join(SHARE_FOLDER, 'Repo', 'risk_limit_files', f"repo_risk_limit_{as_of}.csv")
    with open(repo_limit_detail_path, mode='w') as f:
        print(buffer.getvalue(), file=f)
    print(f"{repo_limit_detail_path} generated")

    index_swap_file_path = os.path.join(SHARE_FOLDER, 'Index_swap', 'margin_monitor', f"equity_swap_margin_monitor_{as_of}.xlsx")

    title = f"[DTD] Equity Repo Credit Risk Limit Report {as_of}"
    email.attach_file(repo_limit_path)
    email.attach_file(repo_limit_detail_path)
    if os.path.exists(index_swap_file_path):
        email.attach_file(index_swap_file_path)
    email.recipients = ["derivativestrading@cmschina.com.hk", "credit_equitiesTeam@cmschina.com.hk", "mriskTeam@cmschina.com.hk"]
    email.send(title=title)


if __name__ == '__main__':
    execute({})
