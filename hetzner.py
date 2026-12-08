"""Hetzner Cost-Optimized sunucuları satışa açılınca telefona bildirim gönderir."""
import json
import os
import re
import urllib.request

import izle

URL = "https://www.hetzner.com/cloud/cost-optimized/"
STATE_FILE = os.path.join(izle.HERE, "durum-hetzner.json")
PLAN = re.compile(r'class="cloud-matrix-product(?P<sinif>[ \w-]*)"[^>]*>\s*'
                  r'<div class="cell name-cell">\s*<div[^>]*>\s*(?P<ad>C[A-Z]*X\d+)\s*<')


def parse(html):
    """{plan adı: satışta mı}"""
    plans = {m["ad"]: "not-available" not in m["sinif"] for m in PLAN.finditer(html)}
    if not plans:
        raise RuntimeError("Sayfada plan bulunamadı (site değişmiş olabilir)")
    return plans


def check(cfg):
    req = urllib.request.Request(URL, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        plans = parse(r.read().decode("utf-8"))
    available = sorted(p for p, ok in plans.items() if ok)

    old = []
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, encoding="utf-8") as f:
            old = json.load(f)
    new = sorted(set(available) - set(old))
    if new:
        izle.notify("Hetzner sunucu satışta!", f"Şu an alınabilir: {', '.join(available)}",
                    cfg,
                    "https://console.hetzner.com/create/server?type="
                    + min(new, key=list(plans).index).lower())
    izle.log(f"Hetzner: {len(plans)} plandan {len(available)} tanesi satışta")
    if available != old:
        with open(STATE_FILE, "w", encoding="utf-8") as f:
            json.dump(available, f)


if __name__ == "__main__":
    check(izle.load_config())
