from pathlib import Path
from datetime import datetime
import re
import shutil

ROOT = Path(__file__).resolve().parent
TEMPLATES = ROOT / "app" / "templates"

if not TEMPLATES.exists():
    raise SystemExit("Templates folder was not found.")

backup = ROOT / "backups" / ("paybill_upgrade_" + datetime.now().strftime("%Y%m%d_%H%M%S"))
backup.mkdir(parents=True, exist_ok=True)

PAYMENT_HTML = """
<div class="afya-client-payment">
  <div class="afya-payment-heading">AFYALINK HEALTH - M-PESA</div>
  <div><strong>Paybill:</strong> 880100</div>
  <div><strong>Account:</strong> 776391</div>
  <div><strong>Account name:</strong> AFYALINK HEALTH</div>
  <div class="afya-payment-actions">
    <a class="afya-pay-button" href="https://wa.me/254713257128?text=Hello%20AFYALINK%2C%20I%20need%20assistance%20with%20my%20service." target="_blank" rel="noopener">WhatsApp Client</a>
    <button class="afya-copy-button" type="button"
      onclick="navigator.clipboard.writeText('Paybill: 880100 | Account: 776391 | Account Name: AFYALINK HEALTH').then(()=>this.innerText='Copied!')">
      Copy Paybill Details
    </button>
  </div>
</div>
"""

CSS = """
<style id="afyalink-payment-upgrade">
.afya-client-payment {
    margin: 9px 0;
    padding: 12px 14px;
    border: 1px solid #cbd5e1;
    border-left: 4px solid #0d9488;
    border-radius: 10px;
    background: #f8fafc;
    color: #172554;
    font-family: Arial, sans-serif;
    font-size: 13px;
    line-height: 1.8;
    max-width: 390px;
}
.afya-payment-heading {
    font-weight: 800;
    color: #0f766e;
    margin-bottom: 5px;
}
.afya-payment-actions {
    display: flex;
    flex-wrap: wrap;
    gap: 7px;
    margin-top: 9px;
}
.afya-pay-button, .afya-copy-button {
    display: inline-block;
    border: 0;
    border-radius: 7px;
    padding: 8px 11px;
    background: #0f766e;
    color: white !important;
    text-decoration: none !important;
    font-weight: 700;
    font-size: 12px;
    cursor: pointer;
}
.afya-copy-button { background: #1e3a8a; }
.afya-global-payment {
    position: fixed;
    right: 18px;
    bottom: 18px;
    z-index: 9999;
    width: 245px;
    padding: 14px;
    border-radius: 13px;
    background: #0f172a;
    color: white;
    box-shadow: 0 8px 30px #0004;
    font: 13px/1.7 Arial, sans-serif;
}
.afya-global-payment strong { color: #5eead4; }
.afya-global-payment a {
    display: block;
    text-align: center;
    margin-top: 9px;
    padding: 8px;
    border-radius: 7px;
    background: #0f766e;
    color: white !important;
    text-decoration: none !important;
    font-weight: bold;
}
@media(max-width:600px) {
    .afya-global-payment { right: 8px; bottom: 8px; width: 210px; }
}
</style>
"""

FLOATING_PANEL = """
<div class="afya-global-payment">
  <strong>AFYALINK HEALTH PAYMENTS</strong><br>
  Paybill: <strong>880100</strong><br>
  Account: <strong>776391</strong><br>
  Account name: AFYALINK HEALTH
  <a href="https://wa.me/254713257128" target="_blank" rel="noopener">Chat on WhatsApp: 0713257128</a>
</div>
"""

changed = []
client_insertions = 0

for file in TEMPLATES.rglob("*.html"):
    original = file.read_text(encoding="utf-8-sig")
    updated = original

    # Add payment information beside client names in case/client listings.
    patterns = [
        r"(\{\{\s*case\.customer\.full_name\s*\}\})",
        r"(\{\{\s*customer\.full_name\s*\}\})",
    ]

    for pattern in patterns:
        updated, count = re.subn(
            pattern,
            lambda match: match.group(1) + PAYMENT_HTML,
            updated
        )
        client_insertions += count

    # Keep a backup before changing any file.
    if updated != original:
        destination = backup / file.relative_to(TEMPLATES)
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(file, destination)
        file.write_text(updated, encoding="utf-8")
        changed.append(str(file.relative_to(ROOT)))

# Add a permanent payment information panel to the shared layout.
base = TEMPLATES / "base.html"

if base.exists():
    original = base.read_text(encoding="utf-8-sig")
    updated = original

    if "afyalink-payment-upgrade" not in updated:
        if re.search(r"</head\s*>", updated, flags=re.I):
            updated = re.sub(r"</head\s*>", CSS + "\n</head>", updated, count=1, flags=re.I)
        else:
            updated = CSS + "\n" + updated

    if "afya-global-payment" not in updated:
        if re.search(r"</body\s*>", updated, flags=re.I):
            updated = re.sub(r"</body\s*>", FLOATING_PANEL + "\n</body>", updated, count=1, flags=re.I)
        else:
            updated += "\n" + FLOATING_PANEL

    if updated != original:
        destination = backup / "base.html"
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(base, destination)
        base.write_text(updated, encoding="utf-8")
        changed.append("app/templates/base.html")

print("\nAFYALINK PAYMENT UPGRADE INSTALLED")
print("---------------------------------")
print("Paybill: 880100")
print("Account: 776391")
print("Account name: AFYALINK HEALTH")
print("WhatsApp: 0713257128")
print("Client payment panels inserted:", client_insertions)
print("Templates updated:", len(changed))
for item in changed:
    print("UPDATED:", item)
print("Backups saved in:", backup)
print("\nExisting database and administrator records were not changed.")
