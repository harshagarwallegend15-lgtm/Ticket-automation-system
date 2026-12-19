"""
SMTP email helper for sending support ticket solutions and next steps.

Configure these variables in your .env file:
    SMTP_HOST=smtp.gmail.com
    SMTP_PORT=587
    SMTP_USER=your_email@gmail.com
    SMTP_PASSWORD=your_16_char_app_password
    SMTP_FROM_NAME=AI Support Team
    SMTP_FROM_EMAIL=your_email@gmail.com  (optional; defaults to SMTP_USER)
"""

from __future__ import annotations

import html
import logging
import os
import smtplib
from email.message import EmailMessage
from email.utils import formataddr

logger = logging.getLogger("support_ticket_email")


def _build_plain_text(
    *,
    customer_name: str,
    ticket_id: str,
    category: str,
    priority: str,
    resolution_type: str,
    recommended_action: str,
    requires_human: bool,
    drafted_solution: str,
) -> str:
    follow_up_note = (
        "A human support specialist has also been flagged to review your case."
        if requires_human
        else "No additional escalation is currently required."
    )
    return (
        f"Hello {customer_name},\n\n"
        f"Thank you for contacting support. Here is the response and next steps "
        f"for your ticket ({ticket_id}).\n\n"
        f"--- TICKET SUMMARY ---\n"
        f"Ticket ID: {ticket_id}\n"
        f"Category: {category}\n"
        f"Priority: {priority.upper()}\n"
        f"Resolution Type: {resolution_type}\n\n"
        f"--- SOLUTION ---\n"
        f"{drafted_solution}\n\n"
        f"--- RECOMMENDED NEXT STEPS ---\n"
        f"{recommended_action}\n"
        f"{follow_up_note}\n\n"
        f"If you have any questions, simply reply to this email and quote {ticket_id}.\n\n"
        f"Best regards,\n"
        f"{os.getenv('SMTP_FROM_NAME', 'AI Support Team')}\n"
    )


def _build_html(
    *,
    customer_name: str,
    ticket_id: str,
    category: str,
    priority: str,
    resolution_type: str,
    recommended_action: str,
    requires_human: bool,
    drafted_solution: str,
) -> str:
    safe_name = html.escape(customer_name)
    safe_ticket_id = html.escape(ticket_id)
    safe_category = html.escape(category.replace("_", " ").title())
    safe_priority = html.escape(priority.upper())
    safe_res_type = html.escape(resolution_type.replace("_", " ").title())
    safe_action = html.escape(recommended_action).replace("\n", "<br>")
    safe_solution = html.escape(drafted_solution).replace("\n", "<br>")
    safe_sender = html.escape(os.getenv("SMTP_FROM_NAME", "AI Support Team"))

    follow_up_html = (
        "<p style='margin:8px 0 0;color:#9a3412;font-size:13px;'>"
        "<strong>Note:</strong> A human support specialist has been notified to follow up on this case.</p>"
        if requires_human
        else ""
    )

    priority_colors = {
        "CRITICAL": ("#fee2e2", "#991b1b"),
        "HIGH": ("#ffedd5", "#9a3412"),
        "MEDIUM": ("#fef3c7", "#92400e"),
        "LOW": ("#dcfce7", "#166534"),
    }
    p_bg, p_fg = priority_colors.get(priority.upper(), ("#e2e8f0", "#334155"))

    return f"""\
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <title>Support Ticket {safe_ticket_id}</title>
</head>
<body style="margin:0;padding:24px;background:#f8fafc;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;color:#0f172a;">
  <div style="max-width:600px;margin:0 auto;background:#ffffff;border:1px solid #e2e8f0;border-radius:12px;overflow:hidden;">
    <div style="background:#0f172a;color:#ffffff;padding:20px 24px;">
      <p style="margin:0;font-size:12px;letter-spacing:0.06em;text-transform:uppercase;color:#94a3b8;">Support Update</p>
      <h1 style="margin:6px 0 0;font-size:20px;font-weight:600;">Ticket {safe_ticket_id}</h1>
    </div>

    <div style="padding:24px;">
      <p style="margin:0 0 16px;font-size:15px;line-height:1.5;">Hi {safe_name},</p>

      <div style="margin:0 0 20px;">
        <span style="display:inline-block;padding:4px 10px;border-radius:999px;background:#e2e8f0;color:#1e293b;font-size:12px;font-weight:600;margin-right:6px;">
          {safe_category}
        </span>
        <span style="display:inline-block;padding:4px 10px;border-radius:999px;background:{p_bg};color:{p_fg};font-size:12px;font-weight:600;margin-right:6px;">
          {safe_priority}
        </span>
        <span style="display:inline-block;padding:4px 10px;border-radius:999px;background:#dbeafe;color:#1e40af;font-size:12px;font-weight:600;">
          {safe_res_type}
        </span>
      </div>

      <h2 style="margin:0 0 8px;font-size:14px;text-transform:uppercase;letter-spacing:0.04em;color:#475569;">Proposed Solution</h2>
      <div style="background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;padding:16px;font-size:15px;line-height:1.6;color:#0f172a;margin-bottom:20px;">
        {safe_solution}
      </div>

      <h2 style="margin:0 0 8px;font-size:14px;text-transform:uppercase;letter-spacing:0.04em;color:#475569;">Recommended Next Steps</h2>
      <div style="background:#eff6ff;border-left:4px solid #2563eb;border-radius:4px;padding:14px 16px;font-size:14px;line-height:1.5;color:#1e3a8a;">
        {safe_action}
        {follow_up_html}
      </div>

      <p style="margin:24px 0 0;font-size:13px;line-height:1.5;color:#64748b;">
        If you need further help, reply to this email and reference <strong>{safe_ticket_id}</strong>.
      </p>
      <p style="margin:12px 0 0;font-size:14px;color:#0f172a;">
        Best regards,<br><strong>{safe_sender}</strong>
      </p>
    </div>
  </div>
</body>
</html>
"""


def send_ticket_solution_email(
    *,
    to_email: str,
    customer_name: str,
    ticket_id: str,
    category: str,
    priority: str,
    resolution_type: str,
    recommended_action: str,
    requires_human: bool,
    drafted_solution: str,
) -> dict[str, object]:
    """Send the drafted solution and next steps email via SMTP."""
    smtp_host = os.getenv("SMTP_HOST", "smtp.gmail.com").strip()
    smtp_port = int(os.getenv("SMTP_PORT", "587").strip())
    smtp_user = os.getenv("SMTP_USER", "").strip()
    smtp_password = os.getenv("SMTP_PASSWORD", "").strip()
    from_email = os.getenv("SMTP_FROM_EMAIL", smtp_user).strip()
    from_name = os.getenv("SMTP_FROM_NAME", "AI Support Team").strip()

    if not smtp_user or not smtp_password:
        return {
            "sent": False,
            "status": "skipped",
            "recipient": to_email,
            "message": "SMTP_USER or SMTP_PASSWORD is missing in .env. Solution displayed on screen only.",
        }

    msg = EmailMessage()
    msg["Subject"] = f"[{ticket_id}] Update on your support request ({category.replace('_', ' ').title()})"
    msg["From"] = formataddr((from_name, from_email))
    msg["To"] = to_email

    plain_body = _build_plain_text(
        customer_name=customer_name,
        ticket_id=ticket_id,
        category=category,
        priority=priority,
        resolution_type=resolution_type,
        recommended_action=recommended_action,
        requires_human=requires_human,
        drafted_solution=drafted_solution,
    )
    html_body = _build_html(
        customer_name=customer_name,
        ticket_id=ticket_id,
        category=category,
        priority=priority,
        resolution_type=resolution_type,
        recommended_action=recommended_action,
        requires_human=requires_human,
        drafted_solution=drafted_solution,
    )

    msg.set_content(plain_body)
    msg.add_alternative(html_body, subtype="html")

    try:
        if smtp_port == 465:
            with smtplib.SMTP_SSL(smtp_host, smtp_port, timeout=20) as server:
                server.login(smtp_user, smtp_password)
                server.send_message(msg)
        else:
            with smtplib.SMTP(smtp_host, smtp_port, timeout=20) as server:
                server.ehlo()
                server.starttls()
                server.ehlo()
                server.login(smtp_user, smtp_password)
                server.send_message(msg)

        logger.info("Sent ticket solution email for %s to %s", ticket_id, to_email)
        return {
            "sent": True,
            "status": "sent",
            "recipient": to_email,
            "message": f"Drafted solution and next steps sent to {to_email}.",
        }
    except Exception as exc:
        logger.exception("Failed to send email for %s to %s: %s", ticket_id, to_email, exc)
        return {
            "sent": False,
            "status": "failed",
            "recipient": to_email,
            "message": f"Could not send email: {exc}",
        }
