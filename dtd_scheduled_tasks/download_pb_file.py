import fnmatch
import os
import shutil
from datetime import datetime

import gnupg
import paramiko
import socks

from config.config import SHARE_FOLDER

BNP_FILENAME_CATEGORY_MAP = {"*.73U.IPBPosSumPDB.csv.pgp": 'position',
                 "*.73U.IPBPDBTxnDlyActTD.csv.pgp": 'daily_trades',
                 "*.73U.CorpActOpenPay.csv.pgp": 'other',
                 "*.73U.SLIntSum.csv.pgp": 'funding',
                 "*.73U.MrgCompParent.csv.pgp": 'margin',
                 "*.73U.SLRebMTDDet.csv.pgp": 'sbl'}
HSBC_FILENAME_CATEGORY_MAP = {"ActivityCSV_CMSRPT_*.csv": 'daily_trades',
                  "CombinedPositionCSV_CMSRPT_*.csv": 'position',
                  "SwapTradeDetailCSV_CMSRPT_*.csv": 'daily_trades',
                  "CashInterestAccrual2CSV_CMSRPT_*.csv": 'funding',
                  "SummaryMarginCSV_CMSRPT_*.csv": 'margin',
                  "StockLoanFeeAccrualCSV_CMSRPT_*.csv": 'sbl',
                  "CashBalanceCSV_CMSRPT_*.csv": 'cash'}
MS_FILENAME_CATEGORY_MAP = {'BBB02989035-MAC001X-CEOD-Daily-*.csv.pgp': 'position',
                'BBB02989035-MAC002TDX-*.csv.pgp': 'daily_trades',
                "IN106MLNX_ZZCH.*.csv.pgp": 'other',
                "RTM703HKX.*.csv.pgp": 'margin',
                "BBB02989035-IN150MSLNX-ZZCL-Daily-*.csv.pgp": 'sbl',
                "BBB02989035-MS8003-CP-PeriodtoPeriod-*.csv.pgp": 'cash',
                "China-IN106MLNXReport.*.csv.pgp": 'funding'}
CMSHK_FILENAME_CATEGORY_MAP = {'C0311_Trade_Detail_01818607_*.csv': 'daily_trades'}
CMSHK_FOLDER = os.path.join(SHARE_FOLDER, 'DTD_OPS', '607_records')
READ_PATH = os.path.join(SHARE_FOLDER, 'Electrading', 'ftp_files')


def download(param: dict):
    copy_hsbc(READ_PATH)
    decrypt_and_copy_bnp(READ_PATH)
    decrypt_and_copy_ms(READ_PATH)
    copy_cmshkd(READ_PATH)


def copy_cmshkd(output_filepath):
    print('Copy CMSHK files..')
    for cms_file_pattern in CMSHK_FILENAME_CATEGORY_MAP.keys():
        # Loop through files in the source directory
        for source_filename in os.listdir(CMSHK_FOLDER):
            if fnmatch.fnmatch(source_filename, cms_file_pattern):
                # Construct full file paths
                source_file = os.path.join(CMSHK_FOLDER, source_filename)
                destination_file: str = str(os.path.join(output_filepath, 'CMSHK', CMSHK_FILENAME_CATEGORY_MAP[cms_file_pattern], source_filename))

                # Check if the file already exists in the destination
                if not os.path.exists(destination_file):
                    # Copy the file
                    shutil.copy(source_file, destination_file)
                    print(f'Copied: {source_filename}')


def copy_hsbc(output_filepath):
    sock = socks.socksocket()
    sock.set_proxy(
        proxy_type=socks.HTTP,
        addr='proxy1',
        port=8080
    )
    sock.connect(("91.214.5.149", 10022))
    hsbc_sftp = {'HOSTNAME': "91.214.5.149",
                 'PORT': 10022, 'USERNAME': "SFG01377",
                 "key_filename": r"hsbc_key.ppk"}
    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    client.connect(hostname=hsbc_sftp['HOSTNAME'], username=hsbc_sftp['USERNAME'], sock=sock,
                   key_filename=hsbc_sftp['key_filename'], port=hsbc_sftp['PORT'])
    sftp = client.open_sftp()
    for hsbc_file in HSBC_FILENAME_CATEGORY_MAP.keys():
        for source_filename in [name for name in sftp.listdir(path=r"/Inbox/") if fnmatch.fnmatch(name, hsbc_file)]:
            source_filepath = os.path.join(r"/Inbox/", source_filename)
            print(source_filepath, " to be copied.")

            local_path = os.path.join(output_filepath, 'HSBC', HSBC_FILENAME_CATEGORY_MAP[hsbc_file], source_filename)
            if os.path.exists(local_path):
                continue
            sftp.get(remotepath=source_filepath, localpath=local_path)
    sftp.close()


def decrypt_and_copy_bnp(output_filepath):
    sock = socks.socksocket()
    sock.set_proxy(
        proxy_type=socks.HTTP,
        addr='proxy1',
        port=8080
    )
    sock.connect(("170.19.99.37", 22))

    bnp_sftp = {'HOSTNAME': "170.19.99.37", 'PORT': 22, 'USERNAME': "bnp5018", "key_filename": r"hsbc_key.ppk"}
    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    client.connect(hostname=bnp_sftp['HOSTNAME'], username=bnp_sftp['USERNAME'], sock=sock,
                   key_filename=bnp_sftp['key_filename'], port=bnp_sftp['PORT'])
    sftp = client.open_sftp()

    passwd = "Ee123456789"
    # local test example: gpgbinary='C:\\Users\\yinliu\\AppData\\Local\\GnuPG\\bin\\gpg.exe'
    gpg = gnupg.GPG()
    with open(os.path.join(os.path.dirname(os.path.realpath(__file__)), "Bnp_PrivateKey.gpg"), "rb") as private_key:
        gpg.import_keys(private_key.read())
    for bnp_file in BNP_FILENAME_CATEGORY_MAP.keys():
        for source_filename in [name for name in sftp.listdir(path=r"/outgoing/") if fnmatch.fnmatch(name, bnp_file)]:
            local_path = os.path.join(output_filepath, "raw", source_filename)
            if os.path.exists(local_path):
                continue
            source_filepath_ = os.path.join(r"/outgoing/", source_filename)
            print(source_filepath_, " to be copied.")
            sftp_time = datetime.fromtimestamp(sftp.stat(source_filepath_).st_mtime).strftime('%Y%m%d%H%M')
            sftp.get(remotepath=source_filepath_, localpath=local_path)

            with open(local_path, 'rb') as f:
                target_filepath = os.path.join(output_filepath, 'BNP', BNP_FILENAME_CATEGORY_MAP[bnp_file], source_filename[:-4])
                target_filepath = target_filepath[:-4] + "_" + sftp_time + target_filepath[-4:]
                print("Decrypt and copy to ", target_filepath)
                status = gpg.decrypt_file(f, passphrase=passwd, output=target_filepath)
                print("status: ", status.status)
    sftp.close()


def decrypt_and_copy_ms(output_filepath):
    sock = socks.socksocket()
    sock.set_proxy(
        proxy_type=socks.HTTP,
        addr='proxy1',
        port=8080
    )
    sock.connect(("sftp.morganstanley.com", 22))

    ms_sftp = {'HOSTNAME': "sftp.morganstanley.com", 'PORT': 22, 'USERNAME': "eulbumfi", 'PASSWORD': "qpTzIv5bdlX3YCiz"}
    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    client.connect(hostname=ms_sftp['HOSTNAME'], username=ms_sftp['USERNAME'], sock=sock,
                   password=ms_sftp['PASSWORD'], port=ms_sftp['PORT'])
    sftp = client.open_sftp()
    gpg = gnupg.GPG()

    with open(os.path.join(os.path.dirname(os.path.realpath(__file__)), "CMSI_DTD_SECRET.gpg"), "rb") as private_key:
        gpg.import_keys(private_key.read())
    for ms_file in MS_FILENAME_CATEGORY_MAP.keys():
        for source_filename in [name for name in sftp.listdir(path=r"/download/") if fnmatch.fnmatch(name, ms_file)]:
            local_path = os.path.join(output_filepath, "raw", source_filename)
            if os.path.exists(local_path):

                continue
            source_filepath_ = os.path.join(r"/download/", source_filename)
            print(source_filepath_, " to be copied.")
            sftp_time = datetime.fromtimestamp(sftp.stat(source_filepath_).st_mtime).strftime('%Y%m%d%H%M')
            sftp.get(remotepath=source_filepath_, localpath=local_path)

            with open(local_path, 'rb') as f:
                target_filepath = os.path.join(output_filepath, 'MS', MS_FILENAME_CATEGORY_MAP[ms_file], source_filename[:-4])
                target_filepath = target_filepath[:-4] + "_" + sftp_time + target_filepath[-4:]
                print("Decrypt and copy to ", target_filepath)
                status = gpg.decrypt_file(f, output=target_filepath)
                print("status: ", status.status)
    sftp.close()


if __name__ == '__main__':
    download({})
