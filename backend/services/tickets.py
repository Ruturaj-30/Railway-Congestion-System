"""
tickets.py
----------
Builds the e-ticket (an HTML page) and emails it.

Email is OPTIONAL. It only works when these settings are added to .env / Render:
    SMTP_HOST=smtp.gmail.com
    SMTP_PORT=587
    SMTP_USER=your.address@gmail.com
    SMTP_PASSWORD=your 16-letter Gmail "App password"
    SMTP_FROM=your.address@gmail.com
If they are missing, the ticket can still be downloaded from the website.
"""
import html
import os
import smtplib
from datetime import datetime
from email.message import EmailMessage

from dotenv import load_dotenv

load_dotenv()


def _time(value, fmt):
    return datetime.fromisoformat(str(value)).strftime(fmt)


def ticket_html(booking):
    """Return the e-ticket as a small, printable HTML page."""
    b = {k: html.escape(str(v)) if v is not None else "" for k, v in booking.items()}
    status_color = "#0aac23" if booking["status"] == "CONFIRMED" else "#dc3c3d"
    platform = f"Platform {booking['platform_id']}" if booking.get("platform_id") else "To be announced"
    return f"""<!doctype html>
<html><head><meta charset="utf-8"><title>E-ticket {b['booking_ref']}</title></head>
<body style="margin:0;background:#f4f6fa;font-family:Segoe UI,Arial,sans-serif;color:#191919;">
<div style="max-width:620px;margin:24px auto;background:#fff;border-radius:14px;overflow:hidden;
            border:1px solid #e3e8ef;">
  <div style="background:#0e3d7e;color:#fff;padding:20px 26px;">
    <div style="font-size:20px;font-weight:700;">Vande Bharat · E-ticket</div>
    <div style="opacity:.85;font-size:13px;">DEVL Central station</div>
  </div>
  <div style="padding:22px 26px;">
    <div style="display:flex;justify-content:space-between;align-items:center;">
      <div><div style="color:#666;font-size:12px;">BOOKING REFERENCE</div>
           <div style="font-size:26px;font-weight:700;letter-spacing:1px;">{b['booking_ref']}</div></div>
      <div style="background:{status_color};color:#fff;border-radius:999px;padding:4px 14px;font-size:13px;">
           {b['status']}</div>
    </div>
    <hr style="border:none;border-top:1px dashed #c2c2c2;margin:18px 0;">
    <table style="width:100%;font-size:14px;border-collapse:collapse;">
      <tr><td style="color:#666;padding:5px 0;">Train</td><td><b>{b['train_id']} · {b['train_name']}</b> ({b['train_type']})</td></tr>
      <tr><td style="color:#666;padding:5px 0;">Date</td><td><b>{_time(booking['service_date'], '%A, %d %B %Y')}</b></td></tr>
      <tr><td style="color:#666;padding:5px 0;">Departure</td><td><b>{_time(booking['departure_time'], '%H:%M')}</b> from {platform}</td></tr>
      <tr><td style="color:#666;padding:5px 0;">Passenger</td><td>{b['passenger_name']}</td></tr>
      <tr><td style="color:#666;padding:5px 0;">Seats / class</td><td>{b['seats']} × {b['travel_class']}</td></tr>
      <tr><td style="color:#666;padding:5px 0;">Total fare</td><td><b>₹ {float(booking['fare']):,.2f}</b></td></tr>
    </table>
    <p style="color:#666;font-size:12px;margin-top:18px;">Please arrive at the platform 10 minutes before
       departure. Platform may change; check station displays.</p>
  </div>
</div></body></html>"""


def email_configured():
    return all(os.getenv(name) for name in ["SMTP_HOST", "SMTP_USER", "SMTP_PASSWORD"])


def send_ticket_email(booking):
    """Send the e-ticket. Returns (sent: bool, message: str)."""
    if not email_configured():
        return False, "Email is not set up on the server. Download the ticket instead."
    message = EmailMessage()
    message["Subject"] = f"Your Vande Bharat e-ticket {booking['booking_ref']}"
    message["From"] = os.getenv("SMTP_FROM") or os.getenv("SMTP_USER")
    message["To"] = booking["passenger_email"]
    message.set_content(f"Your booking {booking['booking_ref']} is {booking['status']}. "
                        "Open this email in an HTML-capable app to see your ticket.")
    message.add_alternative(ticket_html(booking), subtype="html")
    try:
        with smtplib.SMTP(os.getenv("SMTP_HOST"), int(os.getenv("SMTP_PORT", "587")), timeout=20) as server:
            server.starttls()
            server.login(os.getenv("SMTP_USER"), os.getenv("SMTP_PASSWORD"))
            server.send_message(message)
        return True, f"Ticket emailed to {booking['passenger_email']}."
    except Exception as error:
        return False, f"Email could not be sent ({type(error).__name__}). Download the ticket instead."
