"""Excel output and email, shared by all POC robots.

Excel: one workbook with a formatted sheet per table (openpyxl, no Excel
needed on the machine).

Email: config.json "email.mode" decides how it goes out:
- file          save a ready-to-send .eml in the output folder (default; safe
                for demos, double-click opens it in Outlook)
- outlook_draft open the email in Outlook on this PC; a person clicks Send
- outlook_send  send through Outlook on this PC (the signed-in mailbox, no password)
- smtp          send through an SMTP server; password from an environment variable
"""

import mimetypes
import os
import smtplib
from email.message import EmailMessage
from html import escape
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter
from robocorp import log

from common import settings


# ---------- Excel ----------


def write_excel(path, sheets):
    """sheets = {"Sheet name": (headers, rows)}; rows are lists in header order."""
    wb = Workbook()
    wb.remove(wb.active)
    bold = Font(bold=True, color="FFFFFF")
    fill = PatternFill("solid", fgColor="1F4E78")
    for name, (headers, rows) in sheets.items():
        ws = wb.create_sheet(name[:31])
        ws.append(headers)
        for cell in ws[1]:
            cell.font, cell.fill = bold, fill
        for row in rows:
            ws.append(list(row))
        for i, header in enumerate(headers, 1):
            longest = max([len(str(header))] + [len(str(r[i - 1])) for r in rows if i <= len(r)])
            ws.column_dimensions[get_column_letter(i)].width = max(10, min(60, longest + 2))
        ws.freeze_panes = "A2"
    wb.save(path)
    log.info(f"Excel saved: {path}")
    return Path(path)


# ---------- Email ----------


def html_table(headers, rows):
    """A small HTML table for the email body."""
    head = "".join(f"<th style='background:#1F4E78;color:#fff;padding:4px 8px'>{escape(str(h))}</th>" for h in headers)
    body = "".join(
        "<tr>" + "".join(f"<td style='border:1px solid #ccc;padding:4px 8px'>{escape(str(c))}</td>" for c in row) + "</tr>"
        for row in rows
    )
    return f"<table style='border-collapse:collapse;font-family:Segoe UI,Arial;font-size:13px'><tr>{head}</tr>{body}</table>"


def send_email(subject, html, attachments, out):
    """Send (or save) the email as config.json says. Returns a short description."""
    cfg = settings()["email"]
    mode = cfg.get("mode", "file")
    to = cfg.get("to", "").strip()
    cc = cfg.get("cc", "").strip()
    attachments = [Path(a) for a in attachments if a and Path(a).exists()]
    body = f"<div style='font-family:Segoe UI,Arial;font-size:14px'>{html}</div>"

    if mode in ("outlook_draft", "outlook_send"):
        result = _outlook(subject, body, to, cc, attachments, send=mode == "outlook_send")
    elif mode == "smtp":
        result = _smtp(subject, body, to, cc, attachments, cfg["smtp"])
    else:
        result = _eml_file(subject, body, to, cc, attachments, out)
    log.info(f"Email '{subject}': {result}")
    return result


def _message(subject, html, to, cc, attachments, sender=""):
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["To"] = to
    if cc:
        msg["Cc"] = cc
    if sender:
        msg["From"] = sender
    msg.set_content("This email needs an HTML viewer.")
    msg.add_alternative(html, subtype="html")
    for path in attachments:
        kind, _ = mimetypes.guess_type(path.name)
        main, sub = (kind or "application/octet-stream").split("/", 1)
        msg.add_attachment(path.read_bytes(), maintype=main, subtype=sub, filename=path.name)
    return msg


def _eml_file(subject, html, to, cc, attachments, out):
    msg = _message(subject, html, to, cc, attachments)
    msg["X-Unsent"] = "1"  # Outlook opens it as a draft with a Send button
    path = Path(out) / "email.eml"
    path.write_bytes(bytes(msg))
    return f"saved to {path} (mode 'file': open it to see the email, nothing was sent)"


def _outlook(subject, html, to, cc, attachments, send):
    import pythoncom
    import win32com.client

    pythoncom.CoInitialize()
    try:
        outlook = win32com.client.Dispatch("Outlook.Application")
        mail = outlook.CreateItem(0)  # 0 = mail item
        mail.To, mail.CC, mail.Subject, mail.HTMLBody = to, cc, subject, html
        for path in attachments:
            mail.Attachments.Add(str(path.resolve()))
        if send:
            mail.Send()
            return f"sent through Outlook to {to}"
        mail.Display()
        return "opened in Outlook as a draft"
    finally:
        pythoncom.CoUninitialize()


def _smtp(subject, html, to, cc, attachments, smtp):
    password = os.environ.get(smtp.get("password_env", "SMTP_PASSWORD"), "")
    if not smtp.get("user") or not password:
        raise RuntimeError("SMTP mode needs smtp.user in config.json and the password in the environment variable")
    msg = _message(subject, html, to, cc, attachments, sender=smtp.get("from") or smtp["user"])
    with smtplib.SMTP(smtp["host"], int(smtp.get("port", 587)), timeout=30) as server:
        server.starttls()
        server.login(smtp["user"], password)
        server.send_message(msg)
    return f"sent through {smtp['host']} to {to}"
