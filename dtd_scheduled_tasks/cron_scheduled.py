import streamlit as st
from apscheduler.schedulers.background import BackgroundScheduler, BlockingScheduler
from datetime import datetime as dt

Back_Scheduler = BackgroundScheduler()
Block_Scheduler = BlockingScheduler()


# @Block_Scheduler.scheduled_job('interval', id='my_job_id', seconds=3)
def print_time():
    print(f"Hello {dt.now().time()}")
    # st.write("Test")
    # st.write(dt.now().strftime("%Y%m%d %H%M%S"))
    # return dt.now().strftime("%Y%m%d %H%M%S")
    # return dt.now().strftime("%Y%m%d %H%M%S")


def cron_tasks():
    return
    # 执行函数
    # if st.button('Activate schedule', key='schedule_button'):
    #     if Back_Scheduler.running:
    #         print('Scheduler is now running')
    #     else:
    #         Back_Scheduler.remove_all_jobs()
    #         Back_Scheduler.add_job(print_time, "interval", seconds=3)
    #         Back_Scheduler.start()
