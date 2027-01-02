from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import formataddr
from pathlib import Path
from urllib.parse import urlsplit
import html
import smtplib
from typing import Dict, List, Tuple


def _safe_http_url(value: object) -> str:
    """Reject unsafe or malformed destinations before placing links in emails."""
    candidate = str(value or "").strip()
    try:
        parsed = urlsplit(candidate)
        # Accessing .port validates malformed and out-of-range port values.
        parsed.port
    except ValueError:
        return "#"
    if (
        parsed.scheme.lower() not in {"http", "https"}
        or not parsed.netloc
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or any(char.isspace() for char in parsed.hostname)
    ):
        return "#"
    return html.escape(candidate, quote=True)


def build_html_report(jobs: List[Dict], title: str = "İş Bulucu Radarı Raporu") -> str:
    jobs = [job for job in jobs if job.get("listing_type", "job") == "job"]
    defense = [j for j in jobs if j.get("category") == "savunma"]
    others = [j for j in jobs if j.get("category") != "savunma"]

    def render_rows(items: List[Dict]) -> str:
        if not items:
            return "<tr><td colspan='4' style='padding:12px;color:#64748b;'>Yeni ilan bulunamadı.</td></tr>"
        rows = []
        for j in items:
            score = j.get("score", 0)
            badge_bg = "#166534" if score >= 60 else ("#1d4ed8" if score >= 35 else "#475569")
            safe_url = _safe_http_url(j.get("url"))
            rows.append(
                f"""
                <tr>
                    <td style="padding:10px;border-bottom:1px solid #e2e8f0;">
                        <strong>{html.escape(str(j.get('title','')))}</strong><br>
                        <span style="color:#475569;font-size:12px;">{html.escape(str(j.get('company','')))} · {html.escape(str(j.get('location','')))}</span>
                    </td>
                    <td style="padding:10px;border-bottom:1px solid #e2e8f0;font-size:13px;">{html.escape(str(j.get('source','')))}</td>
                    <td style="padding:10px;border-bottom:1px solid #e2e8f0;text-align:center;">
                        <span style="background:{badge_bg};color:#fff;padding:3px 8px;border-radius:12px;font-size:12px;font-weight:bold;">{score}</span>
                    </td>
                    <td style="padding:10px;border-bottom:1px solid #e2e8f0;text-align:right;">
                        <a href="{safe_url}" target="_blank" rel="noopener noreferrer" style="background:#0f172a;color:#fff;text-decoration:none;padding:6px 12px;border-radius:6px;font-size:12px;">Başvur</a>
                    </td>
                </tr>
                """
            )
        return "".join(rows)

    return f"""<!DOCTYPE html>
<html lang="tr">
<head><meta charset="utf-8"><title>{html.escape(title)}</title></head>
<body style="font-family:Segoe UI,Arial,sans-serif;background:#f1f5f9;margin:0;padding:24px;color:#0f172a;">
  <div style="max-width:780px;margin:0 auto;background:#ffffff;border-radius:12px;overflow:hidden;border:1px solid #e2e8f0;">
    <div style="background:#0f172a;color:#ffffff;padding:20px 24px;">
      <h1 style="margin:0;font-size:20px;">{html.escape(title)}</h1>
      <p style="margin:6px 0 0;color:#cbd5e1;font-size:13px;">Toplam {len(jobs)} ilan listelendi · Savunma & Büyük Şirketler: {len(defense)}</p>
    </div>
    <div style="padding:20px 24px;">
      <h2 style="font-size:16px;margin:0 0 10px;color:#0f172a;">Savunma Sanayi & Öncelikli Şirketler</h2>
      <table style="width:100%;border-collapse:collapse;margin-bottom:24px;">
        <thead>
          <tr style="background:#f8fafc;text-align:left;font-size:12px;color:#475569;">
            <th style="padding:8px 10px;">Pozisyon / Şirket</th>
            <th style="padding:8px 10px;">Kaynak</th>
            <th style="padding:8px 10px;text-align:center;">Skor</th>
            <th style="padding:8px 10px;text-align:right;">İşlem</th>
          </tr>
        </thead>
        <tbody>{render_rows(defense)}</tbody>
      </table>

      <h2 style="font-size:16px;margin:0 0 10px;color:#0f172a;">Platform Aramaları & Remote İlanlar</h2>
      <table style="width:100%;border-collapse:collapse;">
        <thead>
          <tr style="background:#f8fafc;text-align:left;font-size:12px;color:#475569;">
            <th style="padding:8px 10px;">Pozisyon / Platform</th>
            <th style="padding:8px 10px;">Kaynak</th>
            <th style="padding:8px 10px;text-align:center;">Skor</th>
            <th style="padding:8px 10px;text-align:right;">İşlem</th>
          </tr>
        </thead>
        <tbody>{render_rows(others)}</tbody>
      </table>
    </div>
  </div>
</body>
</html>"""


def save_html_report(html_content: str, output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(html_content, encoding="utf-8")


def send_email_digest(
    subject: str,
    html_body: str,
    env: Dict,
) -> Tuple[bool, str]:
    user = env.get("smtp_user")
    password = env.get("smtp_password")
    recipient = env.get("email_to")
    if not (user and password and recipient):
        return False, "SMTP_USER, SMTP_PASSWORD veya EMAIL_TO tanımlı değil; e-posta atlandı."

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = formataddr((env.get("email_from_name", "İş Bulucu Radarı"), user))
    msg["To"] = recipient
    msg.attach(MIMEText(html_body, "html", "utf-8"))

    try:
        with smtplib.SMTP(env["smtp_host"], env["smtp_port"], timeout=20) as server:
            server.starttls()
            server.login(user, password)
            server.sendmail(user, [recipient], msg.as_string())
        return True, f"E-posta gönderildi -> {recipient}"
    except Exception:
        # SMTP sunucu hata metinleri hassas ayrıntılar içerebilir; kullanıcıya yansıtma.
        return False, "E-posta gönderilemedi. SMTP ayarlarını ve sunucu erişimini kontrol edin."
