from __future__ import annotations

import base64
import html
import io

import qrcode

from app.kpi import pm_status
from app.mobile_ppm import MobilePPMAccess


def _escape(value: object) -> str:
    return html.escape(str(value or "-"), quote=True)


def _qr_data(row, mobile_access: MobilePPMAccess | None) -> str:
    if mobile_access is not None and mobile_access.public_url:
        try:
            payload = mobile_access.device_url(row["branch"], row["asset_id"])
        except (RuntimeError, ValueError):
            payload = ""
    else:
        payload = ""
    if not payload:
        branch = str(row["branch"]).upper()
        payload = "\n".join(
            (
                f"{branch} HOSPITAL BIOMEDICAL ASSET",
                f"ID: {row['asset_id']}",
                f"Device: {row['device'] or ''}",
                f"Model: {row['model'] or ''} | SN: {row['serial'] or ''}",
                f"Mfr: {row['mfr'] or ''}",
                f"Dept: {row['dept'] or ''}",
                f"Next PM: {row['next_pm'] or '-'}",
                f"Next Cal: {row['next_cal'] or '-'}",
            )
        )
    image = qrcode.make(payload)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
    return f"data:image/png;base64,{encoded}"


def render_device_cards(rows, mobile_access: MobilePPMAccess | None = None) -> str:
    card_sets = []
    for row in rows:
        branch = str(row["branch"])
        initials = {"Capital": "CH", "Sharq": "SH", "Gharb": "GH"}.get(branch, "CH")
        hospital = f"{branch.upper()} HOSPITAL"
        qr = _qr_data(row, mobile_access)
        maintenance_status, _ = pm_status(row["next_pm"] or "")
        card_sets.append(
            f"""
            <section class="cardset">
              <article class="idcard">
                <header class="head"><span class="logo">{initials}</span><strong>{_escape(hospital)}</strong><small>Biomedical Engineering</small></header>
                <table>
                  <tr><th>Name</th><td>{_escape(row['device'])}</td></tr>
                  <tr><th>Brand</th><td>{_escape(row['mfr'])}</td></tr>
                  <tr><th>Model</th><td>{_escape(row['model'])}</td></tr>
                  <tr><th>S.N.</th><td>{_escape(row['serial'])}</td></tr>
                  <tr><th>Year of Operation</th><td>{_escape(row['year_mfg'])}</td></tr>
                  <tr><th>Department</th><td>{_escape(row['dept'])}</td></tr>
                  <tr><th>CODE</th><td class="mono">{_escape(row['asset_id'])}</td></tr>
                  <tr><th>Status</th><td>{_escape(row['status'])}</td></tr>
                </table>
                <footer>{_escape(branch)} Biomedical Registry</footer>
              </article>
              <article class="idcard ppm">
                <header class="head"><span class="logo">{initials}</span><strong>PERIODIC PREVENTIVE MAINTENANCE</strong><small>{_escape(row['asset_id'])}</small></header>
                <table>
                  <tr><th>Current Maintenance Date</th><td>{_escape(row['last_pm'])}</td></tr>
                  <tr><th>Next Maintenance Date</th><td>{_escape(row['next_pm'])}</td></tr>
                  <tr><th>Maintenance Performed By</th><td>{_escape(row['maint_vendor'] or 'Not yet on file')}</td></tr>
                  <tr><th>PM Status</th><td>{_escape(maintenance_status)}</td></tr>
                </table>
                <div class="qr"><img src="{qr}" alt="Device QR code"></div>
                <footer>Scan for full asset record</footer>
              </article>
            </section>"""
        )
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Biomedical Device ID Cards</title>
<style>
*{{box-sizing:border-box}}body{{font-family:Arial,sans-serif;color:#172334;margin:18px}}
.grid{{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:18px}}
.cardset{{display:flex;flex-direction:column;gap:6px;break-inside:avoid;page-break-inside:avoid}}
.idcard{{border:1.4px solid #172334;border-radius:4px;overflow:hidden;aspect-ratio:9/8;display:flex;flex-direction:column}}
.head{{text-align:center;padding:8px 6px 6px;border-bottom:1.4px solid #172334;display:flex;flex-direction:column;align-items:center;gap:3px}}
.head strong{{font-size:11px;letter-spacing:.3px}}.head small{{font-size:8px;letter-spacing:.4px;text-transform:uppercase;color:#536273}}
.logo{{width:26px;height:26px;border:1.6px solid #172334;border-radius:50%;display:grid;place-items:center;font-size:10px;font-weight:800}}
table{{width:100%;border-collapse:collapse;flex:1}}td,th{{border-top:1px solid #172334;padding:5px 8px;font-size:10px;text-align:left;vertical-align:middle}}
th{{background:#f0f2f5;width:44%;font-weight:700}}td{{font-weight:600}}.mono{{font-family:monospace}}
.ppm .head{{background:#e1f1ef}}footer{{text-align:center;font-size:7px;color:#78838c;padding:4px}}
.qr{{text-align:center;padding:5px;flex:1;display:grid;place-items:center}}.qr img{{width:64px;height:64px}}
@media print{{@page{{size:A4 portrait;margin:10mm}}body{{margin:0}}.grid{{gap:6mm}}.idcard{{border:1.2px solid #000}}}}
</style></head><body><main class="grid">{''.join(card_sets)}</main>
<script>window.addEventListener('load',()=>setTimeout(()=>window.print(),350));</script>
</body></html>"""
