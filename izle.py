"""Roompot De Katjeskelder - FV22 Comfort müsaitlik takipçisi.

Belirli tarihler için boş ev listesini düzenli aralıklarla kontrol eder,
bir ev tutulduğunda (veya tekrar boşaldığında) Windows bildirimi gönderir.

Kullanım:
    python izle.py            sürekli izler (config.json'daki aralıkla)
    python izle.py --once     tek sefer kontrol edip çıkar
    python izle.py --test     deneme bildirimi gönderir
    python izle.py --uyar BAŞLIK METİN   verilen bildirimi gönderir
"""
import base64
import json
import os
import re
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG_FILE = os.path.join(HERE, "config.json")
LOG_FILE = os.path.join(HERE, "kayit.log")

IN_CLOUD = bool(os.environ.get("GITHUB_ACTIONS"))
# durum.json bulut (GitHub Actions) tarafından commit edilir; bilgisayardaki
# izleyici kendi dosyasını kullanır ki git çakışması olmasın.
STATE_FILE = os.path.join(HERE, "durum.json" if IN_CLOUD else "durum-yerel.json")

DEFAULT_CONFIG = {
    "url": "https://www.roompot.nl/parken/de-katjeskelder/accommodaties/fv22-comfort",
    "giris": "28-12-2026",
    "cikis": "04-01-2027",
    "gece": 7,
    "numberOfDays": 5,
    "stayType": 968,
    "kontrol_dakika": 10,
    # Fiyat en az bu kadar euro değişirse bildirim gelir (küçük oynamalar yok sayılır)
    "fiyat_esik": 25,
    # Telefona bildirim için (isteğe bağlı): ntfy uygulamasında abone olduğun
    # konu adını yaz, örn. "kampyeri-x7k2p9". Boş bırakılırsa kullanılmaz.
    "ntfy_konu": "",
}


def load_config():
    cfg = dict(DEFAULT_CONFIG)
    if os.path.exists(CONFIG_FILE):
        with open(CONFIG_FILE, encoding="utf-8") as f:
            cfg.update(json.load(f))
    elif not IN_CLOUD:
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
    # GitHub Actions'ta konu adı gizli değişkenden (secret) gelir
    if os.environ.get("NTFY_KONU"):
        cfg["ntfy_konu"] = os.environ["NTFY_KONU"].strip()
    if os.environ.get("NTFY_KONU_HETZNER"):
        cfg["ntfy_konu_hetzner"] = os.environ["NTFY_KONU_HETZNER"].strip()
    return cfg


def log(msg):
    line = f"{datetime.now():%Y-%m-%d %H:%M:%S}  {msg}"
    try:
        print(line, flush=True)
    except Exception:
        pass  # pythonw altında konsol yok
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def fetch(cfg):
    """Siteden boş evlerin listesini ve fiyatı getirir."""
    fields = [
        ("scController", "PriceGridComponent"),
        ("scAction", "SelectCell"),
        ("arrivalDate", cfg["giris"]),
        ("departureDate", cfg["cikis"]),
        ("numberOfDays", cfg["numberOfDays"]),
        ("stayType", cfg["stayType"]),
    ]
    for i, gid in enumerate(["18-120", "3-17", "0-2", "pets"]):
        fields.append((f"travelGroup[{i}][Id]", gid))
        fields.append((f"travelGroup[{i}][Amount]", 0))
    fields += [("travelGroupCombiEnabled", "false"), ("numberOfNights", cfg["gece"])]

    req = urllib.request.Request(
        cfg["url"],
        data=urllib.parse.urlencode(fields).encode(),
        headers={
            "Accept": "application/json, text/plain, */*",
            "Content-Type": "application/x-www-form-urlencoded",
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                          "(KHTML, like Gecko) Chrome/130.0 Safari/537.36",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.loads(r.read().decode("utf-8"))

    if not data.get("IsSuccess"):
        raise RuntimeError("Site IsSuccess=false döndürdü")
    if "Units" not in data:
        raise RuntimeError("Yanıtta 'Units' alanı yok (site değişmiş olabilir)")

    units = sorted(u["number"].strip() for u in (data["Units"] or []))
    m = re.search(r'"formattedPrice":\s*"([^"]+)"', data.get("SelectedPriceHtml") or "")
    return units, (m.group(1) if m else None)


def click_url(cfg):
    """Sitede doğru tarihler seçili açılan bağlantı (#filter:<base64 json>)."""
    model = {"a": cfg["giris"], "d": cfg["cikis"],
             "nd": cfg["numberOfDays"], "st": cfg["stayType"]}
    raw = json.dumps(model, separators=(",", ":")).encode()
    return cfg["url"] + "#filter:" + base64.b64encode(raw).decode()


def euro(price):
    """'5.133' / '5.133,50' -> 5133.0 / 5133.5"""
    return float(price.replace(".", "").replace(",", "."))


def notify(title, body, cfg, link=None):
    # İki takip telefonda ayırt edilsin: ayrı başlık öneki ve renkli simge
    konu = cfg.get("ntfy_konu")
    if title.startswith("Hetzner"):
        konu = cfg.get("ntfy_konu_hetzner") or konu
        tags = "red_circle,computer"
    else:
        tags = "green_circle,camping"
        title = "KAMP · " + title
    log(f"BİLDİRİM: {title} | {body}")
    toast(title, body)
    if konu:
        try:
            req = urllib.request.Request(
                "https://ntfy.sh/" + urllib.parse.quote(konu),
                data=body.encode("utf-8"),
                headers={"Title": title.encode("utf-8").decode("latin-1"),
                         "Priority": "high", "Tags": tags, "Click": link or click_url(cfg)},
            )
            urllib.request.urlopen(req, timeout=20).close()
        except Exception as e:
            log(f"ntfy gönderilemedi: {e}")


TOAST_PS = r"""
[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null
[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] | Out-Null
$t = [System.Security.SecurityElement]::Escape($env:KAMP_TITLE)
$b = [System.Security.SecurityElement]::Escape($env:KAMP_BODY)
$xml = New-Object Windows.Data.Xml.Dom.XmlDocument
$xml.LoadXml("<toast duration='long'><visual><binding template='ToastGeneric'><text>$t</text><text>$b</text></binding></visual><audio src='ms-winsoundevent:Notification.Reminder'/></toast>")
$toast = New-Object Windows.UI.Notifications.ToastNotification $xml
$app = '{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\WindowsPowerShell\v1.0\powershell.exe'
[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($app).Show($toast)
"""


def toast(title, body):
    if os.name != "nt":
        return
    env = dict(os.environ, KAMP_TITLE=title, KAMP_BODY=body)
    try:
        subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
             "-Command", TOAST_PS],
            env=env, timeout=30, capture_output=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except Exception as e:
        log(f"Windows bildirimi gönderilemedi: {e}")


def load_state():
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, encoding="utf-8") as f:
            return json.load(f)
    return None


def save_state(state):
    tmp = STATE_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)
    os.replace(tmp, STATE_FILE)


def check(cfg):
    units, price = fetch(cfg)
    state = load_state()
    donem = f"{cfg['giris']} → {cfg['cikis']}"
    fiyat = f"€{price}" if price else "fiyat yok"
    if not price and state:
        price = state.get("fiyat")  # fiyat okunamadıysa eskisini koru

    if state is None or state.get("donem") != donem:
        log(f"İlk kayıt: {len(units)} ev boş ({fiyat}): {', '.join(units) or '-'}")
        notify("Kamp takibi başladı",
               f"{donem}: şu an {len(units)} ev boş ({fiyat}).", cfg)
    else:
        old = set(state["evler"])
        new = set(units)
        gone, back = sorted(old - new), sorted(new - old)
        if gone:
            notify(f"Ev tutuldu! Kalan: {len(units)}",
                   f"Tutulan: {', '.join(gone)}. {donem} için {len(units)} ev kaldı ({fiyat}).",
                   cfg)
        if back:
            notify(f"Ev tekrar boşaldı. Boş: {len(units)}",
                   f"Boşalan: {', '.join(back)}. {donem} için {len(units)} ev boş ({fiyat}).",
                   cfg)
        if price and state.get("fiyat") and price != state["fiyat"]:
            if abs(euro(price) - euro(state["fiyat"])) >= float(cfg["fiyat_esik"]):
                notify("Fiyat değişti", f"{donem}: €{state['fiyat']} → €{price}", cfg)
            else:
                # Küçük oynama: karşılaştırma fiyatı aynı kalsın ki yavaş yavaş
                # biriken değişiklik de eşiği aşınca bildirilsin
                price = state["fiyat"]
        if not gone and not back:
            log(f"Değişiklik yok: {len(units)} ev boş ({fiyat})")

    new_state = {"donem": donem, "evler": units, "fiyat": price}
    if IN_CLOUD:
        # Bulutta dosya yalnızca gerçek bir değişiklikte yazılır (gereksiz commit olmasın)
        if state is None or any(state.get(k) != v for k, v in new_state.items()):
            save_state(new_state)
    else:
        new_state["son_kontrol"] = datetime.now().isoformat(timespec="seconds")
        save_state(new_state)


def main():
    cfg = load_config()
    if "--test" in sys.argv:
        notify("Deneme bildirimi", "Bildirimler çalışıyor.", cfg)
        return
    if "--uyar" in sys.argv:
        i = sys.argv.index("--uyar")
        notify(sys.argv[i + 1], sys.argv[i + 2], cfg)
        return
    if "--once" in sys.argv:
        check(cfg)
        return

    log(f"İzleme başladı ({cfg['kontrol_dakika']} dakikada bir).")
    fails = 0
    while True:
        try:
            check(cfg)
            if fails >= 6:
                notify("Kamp takibi düzeldi", "Site tekrar yanıt veriyor.", cfg)
            fails = 0
        except Exception as e:
            fails += 1
            log(f"HATA ({fails}): {e}")
            if fails == 6:
                notify("Kamp takibi çalışmıyor",
                       f"Art arda 6 kontrol başarısız oldu: {e}", cfg)
        time.sleep(max(1, float(cfg["kontrol_dakika"])) * 60)


if __name__ == "__main__":
    main()
