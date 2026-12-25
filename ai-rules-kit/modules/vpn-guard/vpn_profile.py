"""Собирает профиль VPN из данных человека для программы, которая принимает настройки Xray (JSON).

Данные вводит сам человек в этом окне. Секреты не печатаются, в чат и в сеть не уходят.
Нужен только тем, у кого есть ссылка vless:// и свои прокси. Если VPN-программа уже работает, это не требуется.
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
    # Вход в Google идёт той же дорогой, что и Gemini: иначе Google видит один аккаунт из двух стран.
    "gemini": ("Gemini, NotebookLM, Antigravity и вход в Google", [
        "gemini.google.com", "gemini.google", "aistudio.google.com", "generativelanguage.googleapis.com", "cloudcode-pa.googleapis.com", "daily-cloudcode-pa.googleapis.com",
        "notebooklm.google.com", "notebooklm.google", "antigravity.google", "accounts.google.com", "oauth2.googleapis.com"]),
}
# Известные сайты «какой у меня адрес». Прямая дорога к ним выдала бы обычный адрес любой программе, поэтому они идут через VPN.
# Полного списка таких сайтов нет: правило страны пускает напрямую любой другой сервер в стране человека.
MY_IP = ["ipify.org", "checkip.amazonaws.com", "icanhazip.com", "ifconfig.me", "ifconfig.co", "ipinfo.io", "ident.me", "ip-api.com", "myip.com", "whatismyip.com", "2ip.ru", "2ip.io",
         "ifconfig.io", "ipwho.is", "ipapi.co", "whoer.net", "ipleak.net", "browserleaks.com", "dnsleaktest.com", "cloudflare.com", "one.one.one.one"]
ADS = "geosite:category-ads-all"
# XHTTP: два соединения вместо десятков, каждое время от времени обновляется.
FEW = {"maxConcurrency": 0, "maxConnections": 2, "cMaxReuseTimes": 0, "hMaxRequestTimes": "600-900", "hMaxReusableSecs": "1800-3000", "hKeepAlivePeriod": 0}
# Что можно взять из поля extra: только числа, пределы вида «100-1000» и да/нет. Остальное (другой сервер, файлы, заголовки) не берём.
EXTRA = {"xPaddingBytes", "noGRPCHeader", "noSSEHeader", "scMaxEachPostBytes", "scMinPostsIntervalMs", "scMaxBufferedPosts", "scStreamUpServerSecs"}
NAME = "My VPN"
LOCAL = ["10.0.0.0/8", "100.64.0.0/10", "127.0.0.0/8", "169.254.0.0/16", "172.16.0.0/12", "192.168.0.0/16", "::1/128", "fc00::/7", "fe80::/10"]


class ProfileError(Exception):
    """Текст ошибки не должен содержать введённых данных."""


def _port(value, what):
    if not str(value or "").isdigit() or not 1 <= int(value) <= 65535:
        raise ProfileError(f"{what}: порт — число от 1 до 65535")
    return int(value)


def _host(value, what):
    value = (value or "").strip("[]")
    try:
        return str(ipaddress.ip_address(value))
    except ValueError:
        if re.fullmatch(r"(?=.{1,253}$)[A-Za-z0-9]([A-Za-z0-9-]*[A-Za-z0-9])?(\.[A-Za-z0-9]([A-Za-z0-9-]*[A-Za-z0-9])?)+", value):
            return value
    raise ProfileError(f"{what}: адрес не похож на адрес сервера")


def _extra(text):
    plain = lambda v: isinstance(v, bool) or isinstance(v, int) and abs(v) < 10 ** 9 or isinstance(v, str) and re.fullmatch(r"[0-9]{1,9}(-[0-9]{1,9})?", v)
    try:
        data = json.loads(text) if len(text) <= 5000 else None
    except (ValueError, RecursionError):
        data = None
    if not isinstance(data, dict):
        raise ProfileError("VPN: в ссылке XHTTP повреждено поле extra")
    xmux = data.get("xmux", {})
    if not isinstance(xmux, dict) or not set(data) <= EXTRA | {"xmux"} or not set(xmux) <= set(FEW) or not all(map(plain, [*xmux.values(), *(v for k, v in data.items() if k != "xmux")])):
        raise ProfileError("VPN: в поле extra есть настройки, которые этот модуль не переносит. Добавьте ссылку прямо в свою VPN-программу")
    return data


def _split(link, what):
    try:
        url = urlsplit(link.strip())
        return url, url.port
    except ValueError:
        raise ProfileError(f"{what}: ссылка повреждена") from None


def parse_vpn(link):
    link = (link or "").strip()
    if not link.lower().startswith("vless://"):
        raise ProfileError("Поддерживается только ссылка vless://. Другую ссылку добавьте прямо в свою VPN-программу")
    url, port = _split(link, "VPN")
    q = {k: v[0] for k, v in parse_qs(url.query).items()}
    kind = {"raw": "tcp"}.get(q.get("type", "tcp").lower(), q.get("type", "tcp").lower())
    if q.get("security", "").lower() != "reality" or kind not in ("tcp", "xhttp"):
        raise ProfileError("Поддерживается только VLESS с REALITY, type=tcp или type=xhttp. Другую ссылку добавьте прямо в свою VPN-программу")
    if kind == "xhttp" and not q.get("path", "").startswith("/"):
        raise ProfileError("VPN: в ссылке XHTTP нет поля path")
    if kind == "xhttp" and q.get("mode", "auto") not in ("auto", "packet-up", "stream-up", "stream-one"):
        raise ProfileError("VPN: в ссылке XHTTP неизвестный mode")
    extra = _extra(q["extra"]) if kind == "xhttp" and q.get("extra") else {}
    user = unquote(url.username or "")
    if not re.fullmatch(r"[0-9a-fA-F]{8}(-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}", user):
        raise ProfileError("VPN: в ссылке неверный идентификатор пользователя")
    for key, name in (("sni", "sni"), ("pbk", "pbk")):
        if not q.get(key):
            raise ProfileError(f"VPN: в ссылке нет поля {name}")
    return {"address": _host(url.hostname, "VPN"), "port": _port(port, "VPN"), "id": user, "sni": q["sni"], "pbk": q["pbk"],
            "sid": q.get("sid", ""), "flow": q.get("flow", "") if kind == "tcp" else "", "fp": q.get("fp") or "firefox",
            "type": kind, "path": q.get("path", ""), "host": q.get("host", ""), "mode": q.get("mode", "auto"), "extra": extra}


def parse_proxy(text, number=1):
    what = f"Прокси {number}"
    text = (text or "").strip()
    kind = "socks"
    if "://" in text:
        url, port = _split(text, what)
        if url.scheme.lower() not in ("socks5", "socks5h", "socks", "http"):
            raise ProfileError(f"{what}: поддерживаются socks5:// и http://")
        kind = "http" if url.scheme.lower() == "http" else "socks"
        host, user, password = url.hostname, unquote(url.username or ""), unquote(url.password or "")
    else:
        parts = text.split(":")
        if len(parts) not in (2, 4):
            raise ProfileError(f"{what}: нужен вид socks5://логин:пароль@адрес:порт")
        host, port, user, password = (parts + ["", ""])[:4]
    return {"kind": kind, "address": _host(host, what), "port": _port(port, what), "user": user, "password": password}


def _stream(vpn):
    """Как соединяться с сервером: XHTTP собирает запросы в два соединения, tcp — обычный вход. Поле extra из ссылки важнее наших чисел."""
    stream = {"network": vpn["type"], "security": "reality",
              "realitySettings": {"serverName": vpn["sni"], "publicKey": vpn["pbk"], "shortId": vpn["sid"], "fingerprint": vpn["fp"]},
              "sockopt": {"tcpKeepAliveIdle": 30, "tcpKeepAliveInterval": 15}}
    if vpn["type"] == "xhttp":
        stream["xhttpSettings"] = {"path": vpn["path"], "mode": vpn["mode"], **({"host": vpn["host"]} if vpn["host"] else {}), "extra": {"xmux": FEW, **vpn.get("extra", {})}}
    return stream


def build(vpn, proxies=(), assign=None, country="", ads=False):
    """assign: сайт из SITES -> номер прокси с 1. Сайт без номера идёт через VPN. ads — блокировать рекламу."""
    assign = dict(assign or {})
    if any(k not in SITES or not 1 <= n <= len(proxies) for k, n in assign.items()):
        raise ProfileError("Неверный номер прокси")
    if country and not re.fullmatch(r"[A-Za-z]{2}", country):
        raise ProfileError("Страна — две латинские буквы, например DE")
    outbounds = [{"tag": "vpn", "protocol": "vless",
                  "settings": {"vnext": [{"address": vpn["address"], "port": vpn["port"],
                                          "users": [{"id": vpn["id"], "encryption": "none", "flow": vpn["flow"]}]}]},
                  "streamSettings": _stream(vpn)}]
    for n, p in enumerate(proxies, 1):
        server = {"address": p["address"], "port": p["port"]}
        if p["user"]:
            server["users"] = [{"user": p["user"], "pass": p["password"]}]
        # Прокси работает через VPN и не видит домашний адрес.
        outbounds.append({"tag": f"proxy-{n}", "protocol": p["kind"], "settings": {"servers": [server]},
                          "streamSettings": {"sockopt": {"dialerProxy": "vpn"}}})
    outbounds += [{"tag": "direct", "protocol": "freedom"}, {"tag": "block", "protocol": "blackhole"}]
    rules = [{"type": "field", "ip": LOCAL, "outboundTag": "direct"}]
    if ads:
        rules.append({"type": "field", "domain": [ADS], "outboundTag": "block"})
    for key, n in assign.items():
        domains = [f"domain:{d}" for d in SITES[key][1]]
        # Без UDP сайт сам переходит на обычное соединение: не каждый прокси умеет UDP.
        rules += [{"type": "field", "domain": domains, "network": "udp", "outboundTag": "block"},
                  {"type": "field", "domain": domains, "outboundTag": f"proxy-{n}"}]
    if country:
        # Сервисы ИИ без своего прокси — всегда через VPN, даже если их сервер стоит в стране человека.
        rules += [{"type": "field", "domain": [f"domain:{d}" for d in sites], "outboundTag": "vpn"} for key, (_, sites) in SITES.items() if key not in assign]
        rules.append({"type": "field", "domain": [f"domain:{d}" for d in MY_IP], "outboundTag": "vpn"})
        # Правила «всё остальное» здесь нет: с ним ядро не узнаёт адрес сайта, и страна не срабатывает.
        # Остальное и так идёт в первый выход из списка — это VPN.
        rules.append({"type": "field", "ip": [f"geoip:{country.lower()}"], "outboundTag": "direct"})
    else:
        rules.append({"type": "field", "network": "tcp,udp", "outboundTag": "vpn"})
    sniff = {"enabled": True, "destOverride": ["http", "tls", "quic"], "routeOnly": True}
    return {"remarks": NAME, "log": {"loglevel": "warning"},
            "dns": {"servers": ["https://1.1.1.1/dns-query", "https://8.8.8.8/dns-query"]},
            "inbounds": [{"tag": "socks", "listen": "127.0.0.1", "port": 10808, "protocol": "socks", "settings": {"udp": True}, "sniffing": sniff},
                         {"tag": "http", "listen": "127.0.0.1", "port": 10809, "protocol": "http", "sniffing": sniff}],
            "outbounds": outbounds, "routing": {"domainStrategy": "IPIfNonMatch", "rules": rules}}


def flat(profile):
    """Тот же профиль для новых программ. С Xray 26.12.22 прежний вид записи сервера удалён, а новый читают и ядра с 26.6.27."""
    new = json.loads(json.dumps(profile))
    for out in new["outbounds"]:
        settings = out.get("settings", {})
        for key in ("vnext", "servers"):
            for server in settings.pop(key, []):  # всегда один сервер
                users = server.pop("users", [])
                settings.update(server, **(users[0] if users else {}))
    return new


def summary(proxies, assign, country, ads=False, spare=False):
    """Без адресов, логинов и ключей: этот текст можно показать помощнику."""
    lines = ["# Что куда идёт", ""]
    for key, (title, _) in SITES.items():
        lines.append(f"- {title}: " + (f"прокси {assign[key]}, до него — через VPN" if key in assign else "через VPN"))
    lines += [f"- Серверы в стране {country.upper()}, даже у зарубежных сайтов: напрямую, видят ваш обычный адрес. Основные адреса Claude, ChatGPT и Gemini — нет" if country else "- Прямых сайтов нет", "- Домашняя сеть: напрямую",
              "- Реклама и счётчики: " + ("закрыты" if ads else "не закрыты"), "- Всё остальное: через VPN",
              "- Известные сайты «какой у меня адрес»: через VPN" + (". Другой такой сайт с сервером в вашей стране увидит обычный адрес" if country else ""),
              "- Программа пишет, что формат удалён (`removed`), или не запускает профиль после обновления: загрузите `profile-new.json`"
              + (". В нём сайты вашей страны тоже идут через VPN: в новых программах нет списка стран" if country else ""),
              "- Запасной профиль: " + ("`profile-spare.json`, загрузите его, если основной не соединяется. Для новых программ — `profile-spare-new.json`" if spare else "нет"), ""]
    return "\n".join(lines)


def output_dir():
    base = os.environ.get("LOCALAPPDATA")
    if not base:
        raise ProfileError("Не нашёл личную папку Windows")
    return Path(base) / "AiRulesKit" / "vpn-profile"


SPARE = ("profile-spare.json", "profile-spare-new.json")
FILES = ("profile.json", "profile-new.json", *SPARE, "Что куда идёт.md")


def _version_of(folder):
    """Номер текущего профиля. Модуль 1.0 номера не писал, это был v1."""
    if not (folder / "profile.json").exists():
        return 0
    try:
        found = re.search(r" v(\d+)$", json.loads((folder / "profile.json").read_text(encoding="utf-8")).get("remarks", ""))
    except (OSError, ValueError, AttributeError):
        found = None
    return int(found.group(1)) if found else 1


def save(profile, text, folder, spare=None, new=None, spare_new=None, place=""):
    """place — страна VPN двумя буквами: программа берёт флаг из имени, а не из базы адресов, которая может ошибаться. new, spare_new — те же профили для новых программ. Номер версии стоит в имени профиля. Прежняя версия целиком остаётся в папке «Версии»: сломалось — есть что вернуть."""
    folder.mkdir(parents=True, exist_ok=True)
    kept, current = folder / "Версии", _version_of(folder)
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
    texts["Что куда идёт.md"] = text + f"\nВерсия профиля: v{version}\n"
    ready = {name: body.encode("utf-8") for name, body in texts.items()}  # всё готово до первой записи
    for name, body in ready.items():
        (folder / (name + ".new")).write_bytes(body)
    for name in texts:
        os.replace(folder / (name + ".new"), folder / name)
    for name in FILES:
        if name not in texts and (folder / name).exists():
            os.replace(folder / name, folder / (name + ".bak"))  # от прошлой версии, к новой не подходит
    return folder / "profile.json"


def ask(secret=getpass.getpass, plain=input, say=print):
    def again(question, check, reader):
        for _ in range(3):
            try:
                return check(reader(question))
            except ProfileError as exc:
                say(f"  {exc}")
        raise ProfileError("Три неудачные попытки. Ничего не записано")

    def number(low, high):
        def check(text):
            if not text.strip().isdigit() or not low <= int(text) <= high:
                raise ProfileError(f"Нужно число от {low} до {high}")
            return int(text)
        return check

    def place(text):
        if text.strip() and not re.fullmatch(r"[A-Za-z]{2}", text.strip()):
            raise ProfileError("Нужны две латинские буквы или пустой ответ")
        return text.strip()

    def yes(text):
        if text.strip().lower() not in ("", "нет", "н", "no", "n", "0", "да", "д", "yes", "y", "1"):
            raise ProfileError("Напишите да или нет")
        return text.strip().lower() in ("да", "д", "yes", "y", "1")

    say("Ссылка и прокси при вводе не видны. Вставка — правой кнопкой мыши, затем Enter.\n")
    vpn = again("Ссылка VPN (vless://…): ", parse_vpn, secret)
    spare = again("Запасная ссылка того же VPN, например обычный вход к XHTTP. Нет — Enter: ", lambda t: parse_vpn(t) if t.strip() else None, secret)
    if spare and all(spare[key] == vpn[key] for key in ("address", "port", "sni")):
        say("  У запасной ссылки тот же порт и то же имя маскировки. Если провайдер отсеет основной вход, замолчат оба.\n"
            "  Профиль соберётся. Надёжнее попросить у владельца сервера запасную ссылку с другим портом или именем (sni).")
    vpn_place = again("Страна VPN для имени профиля (две буквы, например AT). Не нужно — Enter: ", place, plain)
    count = again("Сколько у вас своих прокси? Нет — 0: ", number(0, 9), plain)
    proxies = [again(f"Прокси {n} (socks5://логин:пароль@адрес:порт): ", lambda t, n=n: parse_proxy(t, n), secret) for n in range(1, count + 1)]
    assign = {}
    for key, (title, _) in SITES.items() if count else ():
        n = again(f"{title} — номер прокси, 0 — через VPN: ", number(0, count), plain)
        if n:
            assign[key] = n
    say("\nСайты своей страны можно пускать напрямую. Они увидят ваш обычный адрес.")
    country = again("Код страны (две буквы, например DE). Не нужно — Enter: ", place, plain)
    if country:
        say("Это правило работает, если в VPN-программе есть полный список стран geoip.dat. Программа не принимает профиль — возьмите profile-new.json: в нём этого правила нет.")
    say("\nБлокировка рекламы работает, если в VPN-программе есть свежий файл geosite.dat. Без него профиль не запустится.")
    ads = again("Закрыть рекламу? да или нет, Enter — нет: ", yes, plain)
    return {"vpn": vpn, "spare": spare, "proxies": proxies, "assign": assign, "country": country, "ads": ads, "vpn_place": vpn_place}


def make(answers, folder):
    a = answers
    one = lambda link, country: build(link, a["proxies"], a["assign"], country, a["ads"]) if link else None
    main_, spare = one(a["vpn"], a["country"]), one(a["spare"], a["country"])
    # В новых ядрах Xray нет полного списка стран: с правилом страны профиль не запустился бы.
    new, spare_new = (flat(p) if p else None for p in (one(a["vpn"], ""), one(a["spare"], "")))
    return save(main_, summary(a["proxies"], a["assign"], a["country"], a["ads"], bool(a["spare"])), folder, spare, new, spare_new, a.get("vpn_place", ""))


def main():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    if not sys.stdin.isatty():
        print("Запустите «Ввести данные VPN.cmd» двойным щелчком. Данные вводит человек, а не помощник.")
        return 2
    try:
        path = make(ask(), output_dir())
    except ProfileError as exc:
        print(f"Ошибка: {exc}")
        return 2
    except (KeyboardInterrupt, EOFError):
        print("\nОтменено. Ничего не записано.")
        return 2
    except Exception as exc:  # без подробностей: в них могли бы оказаться введённые данные
        print(f"Ошибка: {type(exc).__name__}. Ничего не записано.")
        return 3
    print(f"\nГотово: {path}")
    print("Загрузите этот файл в свою VPN-программу. Не запускается или программа пишет removed — загрузите profile-new.json из той же папки. В них ваши ключи: не отправляйте его никому и не показывайте помощнику.")
    print("Потом запустите «Проверить VPN.cmd». Стало хуже — прежний профиль лежит в папке «Версии».")
    return 0


if __name__ == "__main__":
    sys.exit(main())
