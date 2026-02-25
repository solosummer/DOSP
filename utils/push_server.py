import os
import smtplib
from email.mime.application import MIMEApplication
from email.mime.image import MIMEImage
from email.mime.multipart import MIMEMultipart
from email.mime.nonmultipart import MIMENonMultipart
from email.mime.text import MIMEText
from functools import partial
from typing import List


class Email(object):
    def __init__(self, smtp_server: str, smtp_port: int, smtp_account: str, smtp_password: str,
                 sender: str, recipients: list):
        self.smtp_server = smtp_server
        self.smtp_port = smtp_port
        self.smtp_account = smtp_account
        self.smtp_password = smtp_password
        self.sender = sender
        self.recipients = recipients
        self.content_list: List[MIMENonMultipart] = []  # [(MIMETYPE,content)....]
        self.mime_map = {
            "text": partial(MIMEText, _subtype="plain"),
            "html": partial(MIMEText, _subtype="html"),
            "app": MIMEApplication,
            "image": MIMEImage
        }

    def attach(self, mime="text", *args, **kwargs):
        app = self.mime_map[mime](*args, **kwargs)
        if isinstance(app, MIMEApplication):
            app.add_header("Content-Disposition", "attachment", filename=kwargs.get("Name", "未命名附件"))
        if isinstance(app, MIMEImage):
            content_id = kwargs.pop("content_id")
            app.add_header("Content-Type", "image/png")
            app.add_header("Content-ID", content_id)

        self.content_list.append(app)

    def attach_file(self, filepath: str, filename: str = None):
        if not os.path.exists(filepath):
            raise FileNotFoundError(filepath)
        if not os.path.isfile(filepath):
            raise TypeError(f"不是合法的文件类型{filepath}")
        if not filename:
            filename = os.path.split(filepath)[-1]
        with open(filepath, "rb") as f:
            data = f.read()
        filetype = filename.split(".")[-1] if "." in filename else "mixed"
        return self.attach("app", data, Name=filename, _subtype=filetype)

    def attach_clear(self):
        self.content_list = []

    def send(self, title, from_addrs=None, to_addrs=None):
        if not self.content_list:
            raise ValueError("缺少内容")
        msg = MIMEMultipart("related")
        for content in self.content_list:
            msg.attach(content)
        self.attach_clear()
        msg["Subject"] = title
        msg["From"] = from_addrs or self.sender
        msg["To"] = to_addrs or ", ".join(self.recipients)

        with smtplib.SMTP(self.smtp_server, self.smtp_port) as smtp:
            smtp.ehlo()
            if self.smtp_account != "":
                smtp.login(self.smtp_account, self.smtp_password)
            smtp.send_message(msg, from_addr=self.sender, to_addrs=self.recipients)


email = Email(
    "10.233.101.50",
    25,
    "",
    "",
    "derivativestrading@cmschina.com.hk",
    ["yinliu@cmschina.com.hk"]
)

if __name__ == "__main__":
    email.attach("text", "text test")
    email.send("Hello", "Hidsg dsagfdaijf9d0asjcxzbvjad-sgjdapll")
