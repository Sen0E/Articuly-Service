import smtplib
from email.message import EmailMessage

from . import config


def send_verification_code(to_email: str, code: str) -> None:
    username = config.SMTP_USERNAME
    password = config.SMTP_PASSWORD
    if not username or not password:
        raise RuntimeError("SMTP_USERNAME / SMTP_PASSWORD 未配置")

    message = EmailMessage()
    message["Subject"] = "注册验证码"
    message["From"] = f"{config.SMTP_FROM_NAME} <{username}>"
    message["To"] = to_email
    message.set_content(
        f"您的注册验证码是：{code}，"
        f"{config.VERIFICATION_CODE_TTL_MINUTES} 分钟内有效。请勿泄露给他人。"
    )

    with smtplib.SMTP_SSL(config.SMTP_HOST, config.SMTP_PORT, timeout=15) as smtp:
        smtp.login(username, password)
        smtp.send_message(message)
