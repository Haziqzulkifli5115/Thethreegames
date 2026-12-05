import smtplib
import ssl
from email.message import EmailMessage

import config
from arcade import setting


def reset_enabled():
    return bool(setting("SMTP_HOST", ""))


def reset_link(token):
    return f"{config.SITE_URL}/reset-password#token={token}"


def send_reset(email, token):
    if not reset_enabled():
        return False
    message = EmailMessage()
    message["Subject"] = "Reset your AI Arcade password"
    message["From"] = setting("MAIL_FROM", "arcade@localhost")
    message["To"] = email
    message.set_content(
        "Someone asked to reset the password for your AI Arcade account.\n\n"
        f"Open this link to choose a new password:\n{reset_link(token)}\n\n"
        f"The link works once and expires in {config.RESET_MINUTES} minutes.\n"
        "If you did not ask for this, ignore this email. Your password has not changed."
    )
    try:
        with connect() as server:
            server.send_message(message)
        return True
    except (OSError, smtplib.SMTPException):
        return False


def connect():
    """Plain SMTP for the local test mailbox (Mailpit). With SMTP_USER and SMTP_PASSWORD (for example
    a Gmail app password in the Player build) it signs in over TLS: port 465 uses SSL, others STARTTLS."""
    host, port = setting("SMTP_HOST"), int(setting("SMTP_PORT", "1025"))
    user, password = setting("SMTP_USER", ""), setting("SMTP_PASSWORD", "")
    if not user:
        return smtplib.SMTP(host, port, timeout=10)
    context = ssl.create_default_context()
    if port == 465:
        server = smtplib.SMTP_SSL(host, port, timeout=10, context=context)
    else:
        server = smtplib.SMTP(host, port, timeout=10)
        server.starttls(context=context)
    server.login(user, password)
    return server
