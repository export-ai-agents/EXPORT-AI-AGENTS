"""Builds a VPN profile from the data of the person for a program that takes settings of Xray (JSON).

The person types the data in this window. Secrets are not printed and do not go to the chat or the network.
Needed only by those who have a vless:// link and proxies of their own. The VPN program works already — this is not required.
"""
import getpass
import ipaddress
import json
import os
import re
import shutil
import sys
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

SITES = {
    "claude": ("Claude", ["claude.ai", "claude.com", "anthropic.com", "claudeusercontent.com"]),
    "chatgpt": ("ChatGPT", ["chatgpt.com", "openai.com", "oaistatic.com", "oaiusercontent.com", "chat.com", "sora.com"]),
    # Signing in to Google goes the same way as Gemini: otherwise Google sees one account from two countries.
    "gemini": ("Gemini, NotebookLM, Antigravity and signing in to Google", [
        "gemini.google.com", "gemini.google", "aistudio.google.com", "generativelanguage.googleapis.com", "cloudcode-pa.googleapis.com", "daily-cloudcode-pa.googleapis.com",
        "notebooklm.google.com", "notebooklm.google", "antigravity.google", "accounts.google.com", "oauth2.googleapis.com"]),
}
# Known "what is my address" websites. The direct way to them would give the usual address to any program, so they go through the VPN.
# There is no full list of such websites: the country rule lets any other server in the country of the person go directly.
MY_IP = ["ipify.org", "checkip.amazonaws.com", "icanhazip.com", "ifconfig.me", "ifconfig.co", "ipinfo.io", "ident.me", "ip-api.com", "myip.com", "whatismyip.com", "2ip.ru", "2ip.io",
         "ifconfig.io", "ip.sb", "2ip.ua", "checkip.dyndns.org", "ipwho.is", "ipapi.co", "whoer.net", "ipleak.net", "browserleaks.com", "dnsleaktest.com", "cloudflare.com", "one.one.one.one"]
# Payment websites the person lets go directly. Never these: the AI services and Google (any part of the name), other AI, and names many websites share.
PROTECTED = {"openai", "chatgpt", "anthropic", "claude", "claudeusercontent", "oaistatic", "oaiusercontent", "sora", "gemini", "google", "googleapis", "googleusercontent", "gstatic", "ggpht", "withgoogle", "antigravity", "youtube", "notebooklm",
             "gmail", "googlevideo", "ytimg", "goog", "perplexity", "bing"}
OTHER_AI = ["ai.com", "youtu.be", "goo.gl", "grok.com", "copilot.com", "copilot.microsoft.com", "deepseek.com", "midjourney.com", "huggingface.co", "poe.com", "cursor.com", "cursor.sh", "runwayml.com", "suno.com", "openrouter.com"]
SHARED = ["cloudflare.net", "cloudflare-dns.com", "cloudfront.net", "amazonaws.com", "awsglobalaccelerator.com", "akamai.net", "akamaiedge.net", "akamaihd.net", "akamaized.net", "edgekey.net", "edgesuite.net", "fastly.net", "fastlylb.net",
          "azureedge.net", "azurefd.net", "azurewebsites.net", "windows.net", "cloudapp.net", "b-cdn.net", "cdn77.org", "gcdn.co", "jsdelivr.net", "unpkg.com", "pages.dev", "workers.dev", "vercel.app", "netlify.app", "github.io", "herokuapp.com",
          "web.app", "firebaseapp.com", "appspot.com", "run.app", "onrender.com", "fly.dev", "myshopify.com", "selcdn.ru", "yandexcloud.net",
          "r2.dev", "trycloudflare.com", "blogspot.com", "wixsite.com", "weebly.com", "wordpress.com", "tilda.ws", "ngrok.io", "ngrok-free.app"]
ZONES = {"com", "co", "net", "org", "gov", "edu", "ac", "mil", "or", "ne", "go", "gob", "nom", "biz", "info", "msk", "spb", "in", "me", "pp", "gouv", "gen", "ltd", "plc", "sch", "kiev", "kyiv"}  # com.tr, co.uk: thousands of websites, not one
WHOLE = {"uk.com", "us.com", "eu.com", "de.com", "ru.com", "co.com", "eu.org", "web.tr", "web.id", "web.za"}
PAY_TAG = "pay-sites"  # marks the rule of this program: direct rules the person wrote are not touched
MANY = 20
ADS = "geosite:category-ads-all"
# XHTTP: two connections instead of dozens, each is renewed from time to time.
FEW = {"maxConcurrency": 0, "maxConnections": 2, "cMaxReuseTimes": 0, "hMaxRequestTimes": "600-900", "hMaxReusableSecs": "1800-3000", "hKeepAlivePeriod": 0}
# What may be taken from the field extra: only numbers, limits like "100-1000" and yes/no. The rest (another server, files, headers) is not taken.
EXTRA = {"xPaddingBytes", "noGRPCHeader", "noSSEHeader", "scMaxEachPostBytes", "scMinPostsIntervalMs", "scMaxBufferedPosts", "scStreamUpServerSecs"}
NAME = "My VPN"
LOCAL = ["10.0.0.0/8", "100.64.0.0/10", "127.0.0.0/8", "169.254.0.0/16", "172.16.0.0/12", "192.168.0.0/16", "::1/128", "fc00::/7", "fe80::/10"]


class ProfileError(Exception):
    """The text of an error must not hold the data that was typed."""


def _port(value, what):
    if not str(value or "").isdigit() or not 1 <= int(value) <= 65535:
        raise ProfileError(f"{what}: the port is a number from 1 to 65535")
    return int(value)


def _host(value, what):
    value = (value or "").strip("[]")
    try:
        return str(ipaddress.ip_address(value))
    except ValueError:
        if re.fullmatch(r"(?=.{1,253}$)[A-Za-z0-9]([A-Za-z0-9-]*[A-Za-z0-9])?(\.[A-Za-z0-9]([A-Za-z0-9-]*[A-Za-z0-9])?)+", value):
            return value
    raise ProfileError(f"{what}: the address does not look like the address of a server")


def pay_name(text):
    """One payment website as a plain name. A refusal says why, and what to type instead."""
    name = text.strip().lower().rstrip(".")
    if re.search(r"[/:@*?\\]", name):
        raise ProfileError("Only the name of the website is needed, like shop.example: without https://, slashes and signs")
    try:
        name = name.encode("idna").decode("ascii")
    except UnicodeError:
        raise ProfileError("This does not look like the name of a website") from None
    labels = name.split(".")
    if not re.fullmatch(r"(?=.{1,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)*[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?", name) or labels[-1].isdigit():
        raise ProfileError("This does not look like the name of a website")
    if len(labels) == 1 or len(labels) == 2 and (len(labels[1]) == 2 and labels[0] in ZONES or name in WHOLE):
        raise ProfileError("This is a whole zone with thousands of websites. The full name of one website is needed")
    family = lambda known: any(name == d or name.endswith("." + d) or d.endswith("." + name) for d in known)
    if labels[-1] == "ai" or PROTECTED & set(labels) or family([*OTHER_AI, *(d for _, sites in SITES.values() for d in sites)]):
        raise ProfileError("AI services and Google always go through the VPN: they must not see your usual address")
    if family(MY_IP):
        raise ProfileError("This website shows or passes on the address, it always goes through the VPN")
    if family(SHARED):
        raise ProfileError("Many websites share this name. Take the name from the address bar of the page with the refusal")
    return name


def pay_names(text, say=None):
    """Names with a space, a comma or a semicolon between. say: a wrong name is named and left out, without it the first one stops."""
    out = []
    for number, part in enumerate(filter(None, re.split(r"[\s,;]+", text)), 1):
        try:
            name = pay_name(part)
        except ProfileError as exc:
            if not say:
                raise
            say(f"  Name {number} is left out. {exc}")  # not repeated: a link with a key may be pasted here by mistake
            continue
        if name not in out:
            out.append(name)
    if len(out) > MANY:
        raise ProfileError(f"At most {MANY} names: every one of them sees your usual address")
    return out


def with_pay(profile, names):
    """The same profile with this list of payment websites. Only the rule of this program changes."""
    try:
        rules = [r for r in profile["routing"]["rules"] if r.get("ruleTag") != PAY_TAG]
        if not rules or not any(o.get("tag") == "direct" for o in profile["outbounds"]):
            raise KeyError
    except (KeyError, TypeError, AttributeError):
        raise ProfileError("The former profile is not clear. Enter the data anew") from None
    if names:  # after AI, proxies and ads, before the last rule: the country or "everything else"
        rules.insert(len(rules) - 1, {"type": "field", "ruleTag": PAY_TAG, "domain": [f"domain:{n}" for n in names], "outboundTag": "direct"})
    return {**profile, "routing": {**profile["routing"], "rules": rules}}


def pay_line(names):
    return "- Payment websites: " + (f"directly, they see your usual address: {', '.join(names)}" if names else "none go directly")


def _extra(text):
    plain = lambda v: isinstance(v, bool) or isinstance(v, int) and abs(v) < 10 ** 9 or isinstance(v, str) and re.fullmatch(r"[0-9]{1,9}(-[0-9]{1,9})?", v)
    try:
        data = json.loads(text) if len(text) <= 5000 else None
    except (ValueError, RecursionError):
        data = None
    if not isinstance(data, dict):
        raise ProfileError("VPN: the field in the XHTTP link is damaged: extra")
    xmux = data.get("xmux", {})
    if not isinstance(xmux, dict) or not set(data) <= EXTRA | {"xmux"} or not set(xmux) <= set(FEW) or not all(map(plain, [*xmux.values(), *(v for k, v in data.items() if k != "xmux")])):
        raise ProfileError("VPN: the field extra has settings this module does not carry over. Add the link right in your VPN program")
    return data


def _split(link, what):
    try:
        url = urlsplit(link.strip())
        return url, url.port
    except ValueError:
        raise ProfileError(f"{what}: the link is damaged") from None


def parse_vpn(link):
    link = (link or "").strip()
    if not link.lower().startswith("vless://"):
        raise ProfileError("Only a vless:// link is supported. Add another link right in your VPN program")
    url, port = _split(link, "VPN")
    q = {k: v[0] for k, v in parse_qs(url.query).items()}
    kind = {"raw": "tcp"}.get(q.get("type", "tcp").lower(), q.get("type", "tcp").lower())
    if q.get("security", "").lower() != "reality" or kind not in ("tcp", "xhttp"):
        raise ProfileError("Only VLESS with REALITY, type=tcp or type=xhttp is supported. Add another link right in your VPN program")
    if kind == "xhttp" and not q.get("path", "").startswith("/"):
        raise ProfileError("VPN: the XHTTP link has no field path")
    if kind == "xhttp" and q.get("mode", "auto") not in ("auto", "packet-up", "stream-up", "stream-one"):
        raise ProfileError("VPN: the XHTTP link has an unknown mode")
    extra = _extra(q["extra"]) if kind == "xhttp" and q.get("extra") else {}
    user = unquote(url.username or "")
    if not re.fullmatch(r"[0-9a-fA-F]{8}(-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}", user):
        raise ProfileError("VPN: the user identifier in the link is wrong")
    for key, name in (("sni", "sni"), ("pbk", "pbk")):
        if not q.get(key):
            raise ProfileError(f"VPN: the link has no field {name}")
    return {"address": _host(url.hostname, "VPN"), "port": _port(port, "VPN"), "id": user, "sni": q["sni"], "pbk": q["pbk"],
            "sid": q.get("sid", ""), "flow": q.get("flow", "") if kind == "tcp" else "", "fp": q.get("fp") or "firefox",
            "type": kind, "path": q.get("path", ""), "host": q.get("host", ""), "mode": q.get("mode", "auto"), "extra": extra}


def parse_proxy(text, number=1):
    what = f"Proxy {number}"
    text = (text or "").strip()
    kind = "socks"
    if "://" in text:
        url, port = _split(text, what)
        if url.scheme.lower() not in ("socks5", "socks5h", "socks", "http"):
            raise ProfileError(f"{what}: supported are socks5:// and http://")
        kind = "http" if url.scheme.lower() == "http" else "socks"
        host, user, password = url.hostname, unquote(url.username or ""), unquote(url.password or "")
    else:
        parts = text.split(":")
        if len(parts) not in (2, 4):
            raise ProfileError(f"{what}: the form socks5://login:password@address:port is needed")
        host, port, user, password = (parts + ["", ""])[:4]
    return {"kind": kind, "address": _host(host, what), "port": _port(port, what), "user": user, "password": password}


def _stream(vpn):
    """How to connect to the server: XHTTP gathers requests into two connections, tcp is the usual entry. The field extra of the link goes before our numbers."""
    stream = {"network": vpn["type"], "security": "reality",
              "realitySettings": {"serverName": vpn["sni"], "publicKey": vpn["pbk"], "shortId": vpn["sid"], "fingerprint": vpn["fp"]},
              "sockopt": {"tcpKeepAliveIdle": 30, "tcpKeepAliveInterval": 15}}
    if vpn["type"] == "xhttp":
        stream["xhttpSettings"] = {"path": vpn["path"], "mode": vpn["mode"], **({"host": vpn["host"]} if vpn["host"] else {}), "extra": {"xmux": FEW, **vpn.get("extra", {})}}
    return stream


def build(vpn, proxies=(), assign=None, country="", ads=False, pay=()):
    """assign: a website from SITES -> number of the proxy from 1. A website without a number goes through the VPN. ads — block ads. pay — names that go directly."""
    assign = dict(assign or {})
    if any(k not in SITES or not 1 <= n <= len(proxies) for k, n in assign.items()):
        raise ProfileError("The number of the proxy is wrong")
    if country and not re.fullmatch(r"[A-Za-z]{2}", country):
        raise ProfileError("A country is two Latin letters, for example DE")
    outbounds = [{"tag": "vpn", "protocol": "vless",
                  "settings": {"vnext": [{"address": vpn["address"], "port": vpn["port"],
                                          "users": [{"id": vpn["id"], "encryption": "none", "flow": vpn["flow"]}]}]},
                  "streamSettings": _stream(vpn)}]
    for n, p in enumerate(proxies, 1):
        server = {"address": p["address"], "port": p["port"]}
        if p["user"]:
            server["users"] = [{"user": p["user"], "pass": p["password"]}]
        # The proxy works through the VPN and does not see the home address.
        outbounds.append({"tag": f"proxy-{n}", "protocol": p["kind"], "settings": {"servers": [server]},
                          "streamSettings": {"sockopt": {"dialerProxy": "vpn"}}})
    outbounds += [{"tag": "direct", "protocol": "freedom"}, {"tag": "block", "protocol": "blackhole"}]
    rules = [{"type": "field", "ip": LOCAL, "outboundTag": "direct"}]
    if ads:
        rules.append({"type": "field", "domain": [ADS], "outboundTag": "block"})
    for key, n in assign.items():
        domains = [f"domain:{d}" for d in SITES[key][1]]
        # Without UDP a website moves to a usual connection by itself: not every proxy can do UDP.
        rules += [{"type": "field", "domain": domains, "network": "udp", "outboundTag": "block"},
                  {"type": "field", "domain": domains, "outboundTag": f"proxy-{n}"}]
    if country:
        # AI services without a proxy of their own always go through the VPN, even if their server stands in the country of the person.
        rules += [{"type": "field", "domain": [f"domain:{d}" for d in sites], "outboundTag": "vpn"} for key, (_, sites) in SITES.items() if key not in assign]
        rules.append({"type": "field", "domain": [f"domain:{d}" for d in MY_IP], "outboundTag": "vpn"})
        # There is no rule "everything else" here: with it the core does not find out the address of a website and the country does not work.
        # The rest goes into the first exit of the list anyway, which is the VPN.
        rules.append({"type": "field", "ip": [f"geoip:{country.lower()}"], "outboundTag": "direct"})
    else:
        rules.append({"type": "field", "network": "tcp,udp", "outboundTag": "vpn"})
    sniff = {"enabled": True, "destOverride": ["http", "tls", "quic"], "routeOnly": True}
    profile = {"remarks": NAME, "log": {"loglevel": "warning"},
            "dns": {"servers": ["https://1.1.1.1/dns-query", "https://8.8.8.8/dns-query"]},
            "inbounds": [{"tag": "socks", "listen": "127.0.0.1", "port": 10808, "protocol": "socks", "settings": {"udp": True}, "sniffing": sniff},
                         {"tag": "http", "listen": "127.0.0.1", "port": 10809, "protocol": "http", "sniffing": sniff}],
            "outbounds": outbounds, "routing": {"domainStrategy": "IPIfNonMatch", "rules": rules}}
    return with_pay(profile, pay_names(" ".join(pay)))


def flat(profile):
    """The same profile for new programs. Since Xray 26.12.22 the former form of a server is removed, the new one is read by the cores from 26.6.27."""
    new = json.loads(json.dumps(profile))
    for out in new["outbounds"]:
        settings = out.get("settings", {})
        for key in ("vnext", "servers"):
            for server in settings.pop(key, []):  # always one server
                users = server.pop("users", [])
                settings.update(server, **(users[0] if users else {}))
    return new


def summary(proxies, assign, country, ads=False, spare=False, pay=()):
    """Without addresses, logins and keys: this text may be shown to the assistant."""
    lines = ["# Where everything goes", ""]
    for key, (title, _) in SITES.items():
        lines.append(f"- {title}: " + (f"proxy {assign[key]}, up to it through the VPN" if key in assign else "through the VPN"))
    lines += [f"- Servers in the country {country.upper()}, even of foreign websites: directly, they see your usual address. The main addresses of Claude, ChatGPT and Gemini never go directly" if country else NO_COUNTRY, pay_line(pay), "- Home network: directly",
              "- Ads and counters: " + ("blocked" if ads else "not blocked"), "- Everything else: through the VPN",
              "- Known \"what is my address\" websites: through the VPN" + (". Another such website with a server in your country sees the usual address" if country else ""),
              "- The program says that the format is removed (`removed`) or does not start the profile after an update: load `profile-new.json`"
              + (". In it websites of your country go through the VPN too: new programs have no list of countries" if country else ""),
              "- Spare profile: " + ("`profile-spare.json`, load it if the main one does not connect. For new programs `profile-spare-new.json`" if spare else "none"), ""]
    return "\n".join(lines)


NO_COUNTRY = "- Websites of your country: through the VPN"


def output_dir():
    base = os.environ.get("LOCALAPPDATA")
    if not base:
        raise ProfileError("Did not find the personal folder of Windows")
    return Path(base) / "AiRulesKit" / "vpn-profile"


SPARE = ("profile-spare.json", "profile-spare-new.json")
FILES = ("profile.json", "profile-new.json", *SPARE, "Where everything goes.md")
FORMER = {"Версии": "Versions", "Что куда идёт.md": "Where everything goes.md"}  # names the module gave up to 1.4.1


def _version_of(folder):
    """The number of the current profile. Module 1.0 wrote no numbers, it was v1."""
    if not (folder / "profile.json").exists():
        return 0
    try:
        found = re.search(r" v(\d+)$", json.loads((folder / "profile.json").read_text(encoding="utf-8")).get("remarks", ""))
    except (OSError, ValueError, AttributeError):
        found = None
    return int(found.group(1)) if found else 1


def save(profile, text, folder, spare=None, new=None, spare_new=None, place=""):
    """place — the country of the VPN in two letters: a program takes the flag from the name, not from a database of addresses, which can be wrong. new, spare_new — the same profiles for new programs. The number of the version is in the name of the profile. The former version stays whole in the folder "Versions": something broke, there is what to go back to."""
    folder.mkdir(parents=True, exist_ok=True)
    for was, now in FORMER.items():
        if (folder / was).exists() and not (folder / now).exists():
            os.replace(folder / was, folder / now)
    kept, current = folder / "Versions", _version_of(folder)
    known = [int(p.name[1:]) for p in kept.glob("v*") if p.name[1:].isdigit()]
    version = max([current, *known]) + 1
    if current:
        old = kept / f"v{current if current not in known else version}"
        version += current in known
        old.mkdir(parents=True)
        for name in FILES:
            if (folder / name).exists():
                shutil.copy2(folder / name, old / name)
    named = lambda body, tail="": body and {**body, "remarks": f"{place.upper()} {NAME} v{version}{tail}".strip()}
    bodies = {"profile.json": named(profile), "profile-new.json": named(new, " new"),
              "profile-spare.json": named(spare, " spare"), "profile-spare-new.json": named(spare_new, " spare new")}
    texts = {name: json.dumps(body, ensure_ascii=False, indent=2, allow_nan=False) + "\n" for name, body in bodies.items() if body}
    texts["Where everything goes.md"] = text + f"\nVersion of the profile: v{version}\n"
    ready = {name: body.encode("utf-8") for name, body in texts.items()}  # everything is ready before the first write
    for name, body in ready.items():
        (folder / (name + ".new")).write_bytes(body)
    for name in texts:
        os.replace(folder / (name + ".new"), folder / name)
    for name in FILES:
        if name not in texts and (folder / name).exists():
            os.replace(folder / name, folder / (name + ".bak"))  # from the former version, does not suit the new one
    return folder / "profile.json"


def _again(question, check, reader, say):
    for _ in range(3):
        try:
            return check(reader(question))
        except ProfileError as exc:
            say(f"  {exc}")
    raise ProfileError("Three failed attempts. Nothing is written")


def yes(text):
    if text.strip().lower() not in ("", "нет", "н", "no", "n", "0", "да", "д", "yes", "y", "1"):
        raise ProfileError("Type yes or no")
    return text.strip().lower() in ("да", "д", "yes", "y", "1")


def chosen_before():
    """Names from the setup page or "My settings": the installer puts them beside this program. They are only offered, the "yes" is given here."""
    try:
        text = json.loads((Path(__file__).resolve().parent / "pay-sites.json").read_text(encoding="utf-8"))
        return text if isinstance(text, str) else ""
    except (OSError, ValueError):
        return ""


def ask_pay(plain=input, say=print, offered="", now=()):
    """The list of payment websites, a "yes" for each name."""
    say("\nSome payment websites refuse a payer who comes through a VPN. Such a website can go directly, it sees your usual address then.\n"
        "Often it is not the shop that refuses but the payment service: take the name from the address bar of the page with the refusal.")
    if now:
        say(f"Now they go directly: {', '.join(now)}. The new list takes the place of this one.")
    if offered.strip():
        say(f"From your settings: {offered.strip()}")
    hint = "Enter — these names, 0 — none" if offered.strip() else "None — Enter"
    typed = _again(f"Names with a space between, for example shop.example. {hint}: ", lambda t: pay_names("" if t.strip() == "0" else t.strip() or offered, say), plain, say)
    return [name for name in typed if _again(f"{name} and its subdomains will see your usual address. Let it go directly? yes or no, Enter — no: ", yes, plain, say)]


def ask(secret=getpass.getpass, plain=input, say=print, offered=""):
    def again(question, check, reader):
        return _again(question, check, reader, say)

    def number(low, high):
        def check(text):
            if not text.strip().isdigit() or not low <= int(text) <= high:
                raise ProfileError(f"A number from {low} to {high} is needed")
            return int(text)
        return check

    def place(text):
        if text.strip() and not re.fullmatch(r"[A-Za-z]{2}", text.strip()):
            raise ProfileError("Two Latin letters or an empty answer are needed")
        return text.strip()

    say("The link and the proxies are not shown while you type. To paste: the right mouse button, then Enter.\n")
    vpn = again("Link of the VPN (vless://…): ", parse_vpn, secret)
    spare = again("A spare link of the same VPN, for example the usual entry besides XHTTP. None — Enter: ", lambda t: parse_vpn(t) if t.strip() else None, secret)
    if spare and all(spare[key] == vpn[key] for key in ("address", "port", "sni")):
        say("  The spare link has the same port and the same masking name. If the provider filters out the main entry, both go silent.\n"
            "  The profile is built anyway. It is safer to ask the owner of the server for a spare link with another port or name (sni).")
    vpn_place = again("Country of the VPN for the name of the profile (two letters, for example AT). Not needed — Enter: ", place, plain)
    count = again("How many proxies of your own do you have? None — 0: ", number(0, 9), plain)
    proxies = [again(f"Proxy {n} (socks5://login:password@address:port): ", lambda t, n=n: parse_proxy(t, n), secret) for n in range(1, count + 1)]
    assign = {}
    for key, (title, _) in SITES.items() if count else ():
        n = again(f"{title} — number of the proxy, 0 — through the VPN: ", number(0, count), plain)
        if n:
            assign[key] = n
    say("\nWebsites of your country may go directly. They see your usual address then.")
    country = again("Code of the country (two letters, for example DE). Not needed — Enter: ", place, plain)
    if country:
        say("This rule works if the VPN program has the full list of countries geoip.dat. The program does not take the profile — use profile-new.json: it has no such rule.")
    pay = ask_pay(plain, say, offered)
    say("\nBlocking ads works if the VPN program has a fresh file geosite.dat. Without it the profile does not start.")
    ads = again("Block ads? yes or no, Enter — no: ", yes, plain)
    return {"vpn": vpn, "spare": spare, "proxies": proxies, "assign": assign, "country": country, "ads": ads, "vpn_place": vpn_place, "pay": pay}


def make(answers, folder):
    a = answers
    one = lambda link, country: build(link, a["proxies"], a["assign"], country, a["ads"], a.get("pay", ())) if link else None
    main_, spare = one(a["vpn"], a["country"]), one(a["spare"], a["country"])
    # The new Xray cores have no full list of countries: a profile with the country rule would not start.
    new, spare_new = (flat(p) if p else None for p in (one(a["vpn"], ""), one(a["spare"], "")))
    return save(main_, summary(a["proxies"], a["assign"], a["country"], a["ads"], bool(a["spare"]), a.get("pay", ())), folder, spare, new, spare_new, a.get("vpn_place", ""))


def _read(path):
    try:
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
    except (OSError, ValueError):
        raise ProfileError("The former profile cannot be read. Enter the data anew") from None


def pay_now(profile):
    """The names that go directly in a ready profile."""
    rules = profile.get("routing", {}).get("rules", []) if isinstance(profile, dict) else []
    return [d.removeprefix("domain:") for r in rules if r.get("ruleTag") == PAY_TAG for d in r.get("domain", [])]


def change_pay(folder, names):
    """Only the payment websites, in every ready file. The keys are not typed again, the former version is kept."""
    files = [_read(folder / name) for name in ("profile.json", "profile-spare.json", "profile-new.json", "profile-spare-new.json")]
    if not files[0]:
        raise ProfileError("There is no profile yet. Enter the data of the VPN")
    names = pay_names(" ".join(names))
    main_, spare, new, spare_new = (with_pay(p, names) if p else None for p in files)
    note = folder / "Where everything goes.md"
    if not note.exists():
        note = folder / next(was for was, now in FORMER.items() if now == note.name)
    lines = note.read_text(encoding="utf-8").splitlines() if note.exists() else ["# Where everything goes", ""]
    lines = [NO_COUNTRY if x == "- No direct websites" else x for x in lines if not x.startswith("- Payment websites:") and not re.search(r": v\d+$", x)]  # the number is written anew, in the former Russian text too
    at = next((n for n, x in enumerate(lines) if x.startswith("- Home network")), len(lines))
    lines.insert(at, pay_line(names))
    place = re.match(r"([A-Z]{2}) " + NAME, str(files[0].get("remarks", "")))
    return save(main_, "\n".join(lines).rstrip() + "\n", folder, spare, new, spare_new, place.group(1) if place else "")


def work(folder, secret=getpass.getpass, plain=input, say=print):
    """A ready profile: the person may change only the payment websites."""
    offered = chosen_before()
    if (folder / "profile.json").exists():
        def which(text):
            if text.strip() not in ("1", "2"):
                raise ProfileError("Type 1 or 2")
            return text.strip()
        if _again("You have a profile already. 1 — change only the payment websites, 2 — enter everything anew: ", which, plain, say) == "1":
            return change_pay(folder, ask_pay(plain, say, offered, pay_now(_read(folder / "profile.json"))))
    return make(ask(secret, plain, say, offered), folder)


def main():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    if not sys.stdin.isatty():
        print("Start \"Enter VPN data.cmd\" with a double click. The person types the data, not the assistant.")
        return 2
    try:
        path = work(output_dir())
    except ProfileError as exc:
        print(f"Error: {exc}")
        return 2
    except (KeyboardInterrupt, EOFError):
        print("\nCancelled. Nothing is written.")
        return 2
    except Exception as exc:  # without details: they could hold the data that was typed
        print(f"Error: {type(exc).__name__}. Nothing is written.")
        return 3
    print(f"\nDone: {path}")
    print("Load this file into your VPN program. It does not start or the program says removed — load profile-new.json from the same folder. They hold your keys: do not send them to anybody and do not show them to the assistant.")
    print("Then start \"Check VPN.cmd\". It got worse — the former profile is in the folder \"Versions\".")
    return 0


if __name__ == "__main__":
    sys.exit(main())
