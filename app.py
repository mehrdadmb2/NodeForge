#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""V2Ray / Xray Config Renamer Pro — local-first modern edition.

Runs a responsive web UI on 127.0.0.1 only. No cloud service is required.
Optional: pywebview opens the UI in a dedicated desktop window.
"""
from __future__ import annotations

import base64
import csv
import io
import ipaddress
import json
import logging
import os
import re
import secrets
import socket
import sys
import threading
import time
import webbrowser
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from functools import lru_cache
from typing import Any, Dict, List, Optional, Tuple
from urllib.error import HTTPError, URLError
from urllib.parse import quote, unquote, urlsplit, parse_qs, parse_qsl, urlencode
from urllib.request import Request, urlopen

APP_NAME = "NodeForge — Universal Config Studio"
VERSION = "6.1.1"
# PyInstaller one-file builds unpack immutable web/assets into _MEIPASS. User data
# remains beside the executable, never inside the temporary extraction directory.
RESOURCE_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
BASE_DIR = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
WEB_DIR = RESOURCE_DIR / "web"
ASSETS_DIR = RESOURCE_DIR / "assets"
CONFIG_PATH = BASE_DIR / "config.json"
CACHE_PATH = BASE_DIR / "geo_cache.json"
LOG_DIR = BASE_DIR / "logs"
UNKNOWN_FLAG = "🏴\u200d☠️"
MAX_BODY_BYTES = 32 * 1024 * 1024
MAX_CONFIGS = 50_000
MAX_LINE_LENGTH = 20_000
SUPPORTED_SCHEMES = {
    "vmess", "vless", "trojan", "trojan-go", "ss", "ssr", "shadowsocks",
    "socks", "socks4", "socks4a", "socks5", "socks5h", "socks5+tls", "socks5+udp",
    "http", "https", "httpconnect", "ssh", "wireguard", "wg",
    "hysteria", "hysteria2", "hy2", "tuic", "anytls", "shadowtls",
    "snell", "mieru", "brook", "naive", "naive+https", "juicity",
    "outline", "socks5s", "socks5-over-tls"
}
PROTOCOL_LABELS = {
    "vmess": "VMess", "vless": "VLESS", "trojan": "Trojan", "trojan-go": "Trojan-Go",
    "ss": "Shadowsocks", "shadowsocks": "Shadowsocks", "ssr": "ShadowsocksR",
    "socks": "SOCKS", "socks4": "SOCKS4", "socks4a": "SOCKS4a",
    "socks5": "SOCKS5", "socks5h": "SOCKS5", "socks5+tls": "SOCKS5 over TLS",
    "socks5+udp": "SOCKS5 UDP", "socks5s": "SOCKS5 over TLS",
    "socks5-over-tls": "SOCKS5 over TLS", "http": "HTTP Proxy",
    "https": "HTTPS Proxy", "httpconnect": "HTTP CONNECT", "ssh": "SSH",
    "wireguard": "WireGuard", "wg": "WireGuard", "hysteria": "Hysteria",
    "hysteria2": "Hysteria2", "hy2": "Hysteria2", "tuic": "TUIC",
    "anytls": "AnyTLS", "shadowtls": "ShadowTLS", "snell": "Snell",
    "mieru": "Mieru", "brook": "Brook", "naive": "NaiveProxy",
    "naive+https": "NaiveProxy", "juicity": "Juicity", "outline": "Outline"
}
DEFAULT_SETTINGS: Dict[str, Any] = {
    "prefix": "Node-", "start_num": 0, "timestamp_enabled": False,
    "timestamp_format": "%Y%m%d_%H%M%S", "flag_enabled": False,
    "unknown_flag_enabled": False, "preserve_country": True, "country_position": "prefix",
    "theme": "midnight", "language": "fa", "max_threads": 8,
    "remove_duplicates": True, "sort_by": "none", "filter_protocol": "",
    "github_token": "", "github_repo": "mehrdadmb2/V2ray_Sub", "github_path": "Mix.txt",
    "github_branch": "main", "upload_mode": "replace", "remember_token": False,
    "geo_cache_days": 30, "settings_schema": 4
}

LOG_DIR.mkdir(parents=True, exist_ok=True)
logging.basicConfig(
    filename=str(LOG_DIR / f"{datetime.now():%Y-%m-%d}.log"),
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    encoding="utf-8",
)

# ISO alpha-2 codes, explicitly listed so arbitrary two-character strings never become flags.
ISO_CODES = set("AD AE AF AG AI AL AM AO AQ AR AS AT AU AW AX AZ BA BB BD BE BF BG BH BI BJ BL BM BN BO BQ BR BS BT BV BW BY BZ CA CC CD CF CG CH CI CK CL CM CN CO CR CU CV CW CX CY CZ DE DJ DK DM DO DZ EC EE EG EH ER ES ET FI FJ FK FM FO FR GA GB GD GE GF GG GH GI GL GM GN GP GQ GR GS GT GU GW GY HK HM HN HR HT HU ID IE IL IM IN IO IQ IR IS IT JE JM JO JP KE KG KH KI KM KN KP KR KW KY KZ LA LB LC LI LK LR LS LT LU LV LY MA MC MD ME MF MG MH MK ML MM MN MO MP MQ MR MS MT MU MV MW MX MY MZ NA NC NE NF NG NI NL NO NP NR NU NZ OM PA PE PF PG PH PK PL PM PN PR PS PT PW PY QA RE RO RS RU RW SA SB SC SD SE SG SH SI SJ SK SL SM SN SO SR SS ST SV SX SY SZ TC TD TF TG TH TJ TK TL TM TN TO TR TT TV TW TZ UA UG UM US UY UZ VA VC VE VG VI VN VU WF WS YE YT ZA ZM ZW".split())

COUNTRY_NAMES: Dict[str, str] = {
    "united states": "US", "usa": "US", "america": "US", "germany": "DE", "netherlands": "NL",
    "france": "FR", "united kingdom": "GB", "britain": "GB", "england": "GB", "canada": "CA",
    "japan": "JP", "singapore": "SG", "sweden": "SE", "switzerland": "CH", "finland": "FI",
    "norway": "NO", "denmark": "DK", "italy": "IT", "spain": "ES", "australia": "AU",
    "new zealand": "NZ", "brazil": "BR", "india": "IN", "russia": "RU", "china": "CN",
    "turkey": "TR", "iran": "IR", "uae": "AE", "united arab emirates": "AE", "saudi arabia": "SA",
    "israel": "IL", "south korea": "KR", "korea": "KR", "hong kong": "HK", "taiwan": "TW",
    "indonesia": "ID", "malaysia": "MY", "thailand": "TH", "vietnam": "VN", "poland": "PL",
    "austria": "AT", "belgium": "BE", "czech republic": "CZ", "czechia": "CZ", "ireland": "IE",
    "portugal": "PT", "greece": "GR", "romania": "RO", "bulgaria": "BG", "hungary": "HU",
    "slovakia": "SK", "slovenia": "SI", "croatia": "HR", "serbia": "RS", "ukraine": "UA",
    "latvia": "LV", "lithuania": "LT", "estonia": "EE", "luxembourg": "LU", "iceland": "IS",
    "cyprus": "CY", "malta": "MT", "moldova": "MD", "georgia": "GE", "armenia": "AM",
    "azerbaijan": "AZ", "kazakhstan": "KZ", "uzbekistan": "UZ", "kyrgyzstan": "KG",
    "turkmenistan": "TM", "tajikistan": "TJ", "afghanistan": "AF", "pakistan": "PK",
    "bangladesh": "BD", "sri lanka": "LK", "nepal": "NP", "bhutan": "BT", "maldives": "MV",
    "myanmar": "MM", "laos": "LA", "cambodia": "KH", "brunei": "BN", "philippines": "PH",
    "mongolia": "MN", "north korea": "KP", "egypt": "EG", "libya": "LY", "tunisia": "TN",
    "algeria": "DZ", "morocco": "MA", "sudan": "SD", "south sudan": "SS", "ethiopia": "ET",
    "somalia": "SO", "kenya": "KE", "uganda": "UG", "rwanda": "RW", "tanzania": "TZ",
    "mozambique": "MZ", "zambia": "ZM", "zimbabwe": "ZW", "namibia": "NA", "south africa": "ZA",
    "nigeria": "NG", "ghana": "GH", "ivory coast": "CI", "senegal": "SN", "cameroon": "CM",
    "congo": "CG", "dr congo": "CD", "democratic republic of the congo": "CD", "angola": "AO",
    "madagascar": "MG", "mauritius": "MU", "seychelles": "SC", "qatar": "QA", "kuwait": "KW",
    "bahrain": "BH", "oman": "OM", "iraq": "IQ", "lebanon": "LB", "jordan": "JO", "mexico": "MX",
    "argentina": "AR", "chile": "CL", "colombia": "CO", "peru": "PE", "panama": "PA",
    "iceland": "IS", "bosnia": "BA", "montenegro": "ME", "north macedonia": "MK", "albania": "AL",
}

# Full ISO-3166 country/territory name catalog generated from pycountry at build time.
# This static fallback keeps country-name recognition fully offline at runtime.
try:
    _country_catalog = json.loads((RESOURCE_DIR / "country_names.json").read_text(encoding="utf-8"))
    if isinstance(_country_catalog, dict):
        COUNTRY_NAMES.update({str(k).casefold(): str(v).upper() for k, v in _country_catalog.items()})
except Exception:
    pass
COUNTRY_NAMES.update({
    "usa": "US", "u.s.a.": "US", "united states of america": "US",
    "uk": "GB", "u.k.": "GB", "great britain": "GB",
    "russian federation": "RU", "iran, islamic republic of": "IR",
    "viet nam": "VN", "republic of korea": "KR", "korea, republic of": "KR",
    "taiwan, province of china": "TW", "hong kong sar": "HK",
    "macao": "MO", "macao sar": "MO", "bolivia": "BO",
    "venezuela": "VE", "tanzania, united republic of": "TZ",
    "moldova, republic of": "MD", "brunei darussalam": "BN",
    "lao people's democratic republic": "LA", "syrian arab republic": "SY",
    "palestine": "PS", "state of palestine": "PS",
})

# Compile the complete country-name matcher once; rebuilding hundreds of regexes per label
# made large subscriptions unnecessarily CPU-heavy. Longest aliases win.
COUNTRY_NAME_KEYS = tuple(sorted(COUNTRY_NAMES, key=len, reverse=True))
COUNTRY_NAME_PATTERN = re.compile(r"(?<![a-z])(" + "|".join(re.escape(x) for x in COUNTRY_NAME_KEYS) + r")(?![a-z])", re.IGNORECASE)


def ensure_text(value: Any, default: str = "") -> str:
    return value.strip() if isinstance(value, str) else default


def country_code_to_flag(code: str) -> str:
    code = (code or "").strip().upper()
    if len(code) != 2 or code not in ISO_CODES:
        return ""
    return chr(ord(code[0]) + 127397) + chr(ord(code[1]) + 127397)


@lru_cache(maxsize=50000)
def extract_country_flag_from_name(name: str) -> str:
    """Detect an explicit flag, full country name, or clearly-uppercase ISO token.

    Avoids guessing from ambiguous identifier text such as `id` / `ID` inside node labels;
    explicit flag emojis and full country names still take priority.
    """
    if not name:
        return ""
    if UNKNOWN_FLAG in name:
        return UNKNOWN_FLAG
    match = re.search(r"[\U0001F1E6-\U0001F1FF]{2}", name)
    if match:
        return match.group(0)
    match_country = COUNTRY_NAME_PATTERN.search(name)
    if match_country:
        return country_code_to_flag(COUNTRY_NAMES.get(match_country.group(1).casefold(), ""))
    # ISO abbreviations are considered only when uppercase and token-delimited.
    for token in re.findall(r"(?<![A-Za-z0-9_-])[A-Z]{2}(?![A-Za-z0-9_-])", name):
        # ID is particularly ambiguous in node labels (e.g. "Node-ID-03"); do not guess Indonesia.
        if token == "ID":
            continue
        flag = country_code_to_flag(token)
        if flag:
            return flag
    return ""


@lru_cache(maxsize=50000)
def protocol_from_link(link: str) -> str:
    scheme = link.strip().split(":", 1)[0].lower() if ":" in link else ""
    label = PROTOCOL_LABELS.get(scheme)
    return label or (f"Other ({scheme.upper()})" if scheme else "Other")


TRANSPORT_LABELS = {
    "tcp": "TCP", "raw": "TCP", "ws": "WebSocket", "websocket": "WebSocket",
    "grpc": "gRPC", "xhttp": "XHTTP", "splithttp": "XHTTP", "split-http": "XHTTP",
    "httpupgrade": "HTTP Upgrade", "http_upgrade": "HTTP Upgrade",
    "http": "HTTP", "h2": "HTTP/2", "http2": "HTTP/2",
    "kcp": "mKCP", "mkcp": "mKCP", "quic": "QUIC",
    "hysteria": "Hysteria", "udp": "UDP", "tuic": "QUIC",
    "": "TCP",
}
SECURITY_LABELS = {
    "tls": "TLS", "reality": "REALITY", "none": "None", "encrypted": "Encrypted",
    "ssh": "SSH", "wireguard": "WireGuard", "": "Unspecified",
    "xtls": "XTLS", "tls13": "TLS 1.3",
}


@lru_cache(maxsize=50000)
def analyze_connection_scenario(link: str) -> dict:
    """Parse protocol/transport/security metadata without dropping opaque URI parameters."""
    raw_link = (link or "").strip()
    scheme = raw_link.split(":", 1)[0].lower() if ":" in raw_link else ""
    config = decode_vmess(raw_link) if scheme == "vmess" else None
    try:
        query = parse_qs(urlsplit(raw_link).query, keep_blank_values=True)
    except Exception:
        query = {}

    def first(*keys: str, default: str = "") -> str:
        for key in keys:
            if config is not None and config.get(key) not in (None, ""):
                return str(config.get(key))
            values = query.get(key) or query.get(key.lower()) or query.get(key.upper())
            if values and values[0] not in (None, ""):
                return str(values[0])
        return default

    extra: dict = {}
    extra_raw = first("extra")
    if extra_raw:
        try:
            candidate = json.loads(extra_raw)
            if isinstance(candidate, dict):
                extra = candidate
        except Exception:
            pass

    transport_raw = first("type", "net", "network", "transport", default="").casefold()
    if not transport_raw and config:
        transport_raw = str(config.get("net", "")).casefold()
    if not transport_raw:
        transport_raw = "quic" if scheme in {"hysteria", "hysteria2", "hy2", "tuic", "juicity"} else "tcp"
    if transport_raw in {"", "none", "auto"}:
        transport_raw = "tcp"

    security_raw = first("security", "tls", "streamSecurity", "stream_security", default="").casefold()
    cipher = first("method", "cipher")
    ssr_data = decode_ssr(raw_link) if scheme == "ssr" else None
    if scheme in {"ss", "shadowsocks"} and not cipher:
        cipher = extract_ss_method(raw_link)
    if ssr_data:
        cipher = ssr_data.get("method", "") or cipher
    flow = first("flow")
    mode = first("mode", default=str(extra.get("mode", "")))
    header_type = first("headerType", "header_type")
    alpn = first("alpn")
    service_name = first("serviceName", "service_name", default=str(extra.get("serviceName", "")))
    authority = first("authority")
    fingerprint = first("fp", "fingerprint")
    sni = first("sni", "serverName", "servername")
    public_key = first("pbk", "publicKey", "public_key")
    short_id = first("sid", "shortId", "short_id")

    if not security_raw and public_key and (short_id or sni):
        security_raw = "reality"
    elif not security_raw and scheme in {"trojan", "trojan-go", "hysteria", "hysteria2", "hy2", "tuic", "juicity", "anytls", "naive", "naive+https"}:
        security_raw = "tls"
    elif not security_raw and scheme in {"ss", "ssr", "shadowsocks"}:
        security_raw = "encrypted"
    elif not security_raw and scheme in {"ssh"}:
        security_raw = "ssh"
    elif not security_raw and scheme in {"wireguard", "wg"}:
        security_raw = "wireguard"
    elif not security_raw and (sni or alpn or fingerprint):
        security_raw = "tls"

    transport = TRANSPORT_LABELS.get(transport_raw, transport_raw.upper() if transport_raw else "TCP")
    security = SECURITY_LABELS.get(security_raw, security_raw.upper() if security_raw else "Unspecified")
    scenario_parts = [transport, security]
    if flow:
        scenario_parts.append(flow)
    elif mode:
        scenario_parts.append(mode)
    if header_type and header_type.casefold() not in {"none", "auto"}:
        scenario_parts.append(f"Header:{header_type}")
    if cipher:
        scenario_parts.append(f"Cipher:{cipher[:48]}")
    if ssr_data:
        ssr_parts = [ssr_data.get("protocol", ""), ssr_data.get("obfs", "")]
        ssr_label = "/".join(part for part in ssr_parts if part)
        if ssr_label:
            scenario_parts.append(f"SSR:{ssr_label[:48]}")
    if service_name:
        scenario_parts.append(f"Service:{service_name[:48]}")
    if authority:
        scenario_parts.append(f"Authority:{authority[:48]}")
    if alpn:
        scenario_parts.append("ALPN:" + alpn.replace(",", "/")[:36])

    return {
        "transport": transport, "security": security, "flow": flow, "mode": mode,
        "header_type": header_type, "alpn": alpn, "service_name": service_name,
        "authority": authority, "fingerprint": fingerprint, "sni": sni,
        "cipher": cipher,
        "scenario": " · ".join(scenario_parts),
    }


def decode_vmess(link: str) -> Optional[dict]:
    try:
        payload = link.strip()[len("vmess://"):].strip().lstrip("/")
        payload += "=" * ((4 - len(payload) % 4) % 4)
        decoded = base64.urlsafe_b64decode(payload.encode("ascii"))
        value = json.loads(decoded.decode("utf-8-sig"))
        return value if isinstance(value, dict) else None
    except Exception:
        return None



def _decode_b64_text(value: str) -> str:
    try:
        cleaned = value.strip()
        cleaned += "=" * ((4 - len(cleaned) % 4) % 4)
        return base64.urlsafe_b64decode(cleaned.encode("ascii")).decode("utf-8-sig")
    except Exception:
        return ""


def decode_ssr(link: str) -> Optional[dict]:
    """Decode legacy ShadowsocksR share links without exposing their password in metadata."""
    if not (link or "").lower().startswith("ssr://"):
        return None
    decoded = _decode_b64_text(link.strip()[6:].split("#", 1)[0])
    if not decoded:
        return None
    base, marker, query_text = decoded.partition("/?")
    # Bracketed IPv6 is supported; unbracketed IPv6 is inherently ambiguous in SSR's format.
    ipv6_match = re.match(r"^(\[[^]]+\]):(\d+):([^:]*):([^:]*):([^:]*):(.*)$", base)
    if ipv6_match:
        fields = list(ipv6_match.groups())
    else:
        fields = base.split(":", 5)
    if len(fields) != 6 or not fields[0] or not fields[1].isdigit():
        return None
    params = dict(parse_qsl(query_text, keep_blank_values=True)) if marker else {}
    return {
        "host": fields[0].strip("[]"), "port": fields[1],
        "protocol": fields[2], "method": fields[3], "obfs": fields[4],
        "password": fields[5].split("/", 1)[0], "params": params,
        "raw_query": query_text,
    }


def extract_ss_method(link: str) -> str:
    """Best-effort Shadowsocks cipher name extraction; never returns the password."""
    try:
        parsed = urlsplit(link.strip())
        userinfo = parsed.netloc.rsplit("@", 1)[0] if "@" in parsed.netloc else ""
        if userinfo:
            decoded = _decode_b64_text(userinfo)
            candidate = decoded if ":" in decoded else unquote(userinfo)
        else:
            authority = link.strip()[len("ss://"):].split("#", 1)[0].split("?", 1)[0]
            decoded = _decode_b64_text(authority)
            candidate = decoded
        # Legacy form includes @host; SIP002 only carries method:password in userinfo.
        candidate = candidate.rsplit("@", 1)[0]
        method = candidate.split(":", 1)[0].strip()
        if method and len(method) < 80 and re.fullmatch(r"[A-Za-z0-9._+-]+", method):
            return method
    except Exception:
        pass
    return ""

@lru_cache(maxsize=50000)
def extract_host(link: str) -> str:
    link = link.strip()
    if link.lower().startswith("vmess://"):
        config = decode_vmess(link)
        return ensure_text(config.get("add") or config.get("server") or config.get("address")) if config else ""
    if link.lower().startswith("ssr://"):
        parsed_ssr = decode_ssr(link)
        return ensure_text(parsed_ssr.get("host")) if parsed_ssr else ""
    # Legacy Shadowsocks links may contain the whole method:password@host tuple in Base64.
    # Detect this before urlsplit, otherwise the encoded token could be mistaken for a hostname.
    if link.lower().startswith("ss://"):
        try:
            authority = link[5:].split("#", 1)[0].split("?", 1)[0]
            if "@" not in authority:
                encoded = authority.split(":", 1)[0]
                encoded += "=" * ((4 - len(encoded) % 4) % 4)
                decoded = base64.urlsafe_b64decode(encoded.encode()).decode("utf-8", "ignore")
                after_at = decoded.rsplit("@", 1)[-1]
                decoded_host = urlsplit("//" + after_at).hostname or ""
                if decoded_host:
                    return decoded_host.strip().rstrip(".")
        except Exception:
            pass
    # urlsplit handles userinfo, IPv6 in brackets, query strings and fragments.
    try:
        candidate = link if "://" in link else "//" + link
        parsed = urlsplit(candidate)
        host = parsed.hostname or ""
        if host:
            return host.strip().strip("[]").rstrip(".")
    except Exception:
        pass
    return ""


@lru_cache(maxsize=50000)
def extract_old_name(link: str) -> str:
    if link.lower().startswith("vmess://"):
        config = decode_vmess(link)
        if config:
            return str(config.get("ps", ""))
    if link.lower().startswith("ssr://"):
        parsed_ssr = decode_ssr(link)
        if parsed_ssr:
            remarks = parsed_ssr.get("params", {}).get("remarks", "")
            return _decode_b64_text(remarks) or unquote(remarks)
    try:
        return unquote(urlsplit(link).fragment or "")
    except Exception:
        return ""


def rename_link(link: str, new_name: str) -> str:
    link = link.strip()
    if link.lower().startswith("vmess://"):
        config = decode_vmess(link)
        if config is None:
            raise ValueError("VMess JSON/Base64 is not valid")
        config["ps"] = new_name
        packed = json.dumps(config, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        return "vmess://" + base64.b64encode(packed).decode("ascii")
    if link.lower().startswith("ssr://"):
        parsed_ssr = decode_ssr(link)
        if parsed_ssr is None:
            raise ValueError("ShadowsocksR Base64 payload is not valid")
        decoded = _decode_b64_text(link.strip()[6:].split("#", 1)[0])
        base, marker, query_text = decoded.partition("/?")
        params = parse_qsl(query_text, keep_blank_values=True) if marker else []
        params = [(key, value) for key, value in params if key != "remarks"]
        params.append(("remarks", base64.urlsafe_b64encode(new_name.encode("utf-8")).decode("ascii").rstrip("=")))
        rebuilt = base + "/?" + urlencode(params, doseq=True)
        return "ssr://" + base64.urlsafe_b64encode(rebuilt.encode("utf-8")).decode("ascii").rstrip("=")
    if "://" not in link:
        raise ValueError("Configuration URL is missing a protocol scheme")
    base = link.split("#", 1)[0]
    return base + "#" + quote(new_name, safe="")


def normalize_subscription_text(text: str) -> str:
    """Decode common Base64 subscription bodies only when the decoded text looks useful."""
    text = (text or "").lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    if "://" in text:
        return text
    compact = re.sub(r"\s+", "", text)
    if len(compact) >= 16 and re.fullmatch(r"[A-Za-z0-9_+/=-]+", compact):
        try:
            candidate = compact + "=" * ((4 - len(compact) % 4) % 4)
            decoded = base64.urlsafe_b64decode(candidate.encode("ascii")).decode("utf-8-sig")
            # Any syntactically valid URI scheme is accepted so new protocols remain
            # forward-compatible even before a friendly display label is added.
            if re.search(r"(?i)\b[a-z][a-z0-9+.-]*://", decoded):
                return decoded.replace("\r\n", "\n").replace("\r", "\n")
        except Exception:
            pass
    return text


SHARE_LINK_RE = re.compile(r"""(?i)[a-z][a-z0-9+.-]*://[^\s<>"'`]+""")


def extract_config_links(text: str) -> Tuple[List[str], int]:
    """Extract one or more share links per line, tolerating bullets and Markdown wrappers."""
    normalized = normalize_subscription_text(text)
    candidates: List[str] = []
    invalid = 0
    for raw_line in normalized.splitlines():
        line = raw_line.strip().lstrip("\ufeff")
        if not line or line.startswith(("#", ";", "//")):
            continue
        if len(line) > MAX_LINE_LENGTH:
            invalid += 1
            continue
        matches = SHARE_LINK_RE.findall(line)
        if not matches:
            invalid += 1
            continue
        for match in matches:
            link = match.strip().strip("`'\"<>")
            # Remove punctuation commonly added by Markdown prose/list formatting.
            link = link.rstrip(",;)")
            if len(link) > MAX_LINE_LENGTH or "://" not in link:
                invalid += 1
                continue
            candidates.append(link)
            if len(candidates) > MAX_CONFIGS:
                raise ValueError(f"Too many entries. Limit: {MAX_CONFIGS:,}.")
    return candidates, invalid


class AppSettings:
    def __init__(self) -> None:
        self.data = dict(DEFAULT_SETTINGS)
        self.lock = threading.RLock()
        self.load()

    def load(self) -> None:
        saved: dict = {}
        try:
            raw = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                saved = raw
                self.data.update(saved)
        except FileNotFoundError:
            pass
        except Exception as exc:
            logging.warning("Settings could not be loaded: %s", exc)
        # v6.0.1 migration: GeoIP is opt-in. Existing profiles are migrated once
        # so a prior default-on value does not silently trigger third-party IP lookups.
        try:
            schema = int(saved.get("settings_schema", 0) or 0)
        except Exception:
            schema = 0
        migration_needed = schema < 4 and bool(saved)
        if migration_needed:
            self.data["flag_enabled"] = False
            self.data["unknown_flag_enabled"] = False
            self.data["github_token"] = ""
            self.data["remember_token"] = False
        self.data["settings_schema"] = 4
        if not migration_needed and not bool(self.data.get("remember_token", False)):
            self.data["github_token"] = ""
        if "unknown_flag_enabled" not in self.data:
            self.data["unknown_flag_enabled"] = False
        try:
            self.data["max_threads"] = max(1, min(12, int(self.data.get("max_threads", 5))))
        except Exception:
            self.data["max_threads"] = 5
        self.data["theme"] = "midnight"
        # Older versions stored tokens automatically. Do not use that token silently unless
        # the user explicitly enables the new "remember token" option.
        if not bool(self.data.get("remember_token", False)):
            self.data["github_token"] = ""
        if migration_needed:
            # Persist the schema and migration once; subsequent launches respect user preferences.
            self.save(self.data)

    def public(self) -> dict:
        with self.lock:
            result = dict(self.data)
            if not result.get("remember_token", False):
                result["github_token"] = ""
            return result

    def save(self, incoming: dict) -> dict:
        allowed = set(DEFAULT_SETTINGS)
        clean = {k: v for k, v in incoming.items() if k in allowed}
        with self.lock:
            self.data.update(clean)
            # Do not save a token unless the user explicitly opts in.
            if not bool(self.data.get("remember_token")):
                self.data["github_token"] = ""
            self.data["prefix"] = str(self.data.get("prefix", "Node-"))[:100]
            try:
                self.data["start_num"] = max(0, min(2_000_000_000, int(self.data.get("start_num", 0))))
            except Exception:
                self.data["start_num"] = 0
            try:
                self.data["max_threads"] = max(1, min(12, int(self.data.get("max_threads", 5))))
            except Exception:
                self.data["max_threads"] = 5
            safe_data = dict(self.data)
            temp_path = CONFIG_PATH.with_suffix(".tmp")
            temp_path.write_text(json.dumps(safe_data, ensure_ascii=False, indent=2), encoding="utf-8")
            temp_path.replace(CONFIG_PATH)
            return self.public()

    def get(self, key: str, default: Any = None) -> Any:
        with self.lock:
            return self.data.get(key, default)


class GeoCache:
    def __init__(self) -> None:
        self.lock = threading.RLock()
        self.entries: Dict[str, dict] = {}
        try:
            raw = json.loads(CACHE_PATH.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                for host, value in raw.items():
                    # Backward compatibility with v4 cache: host -> [code, flag].
                    if isinstance(value, (list, tuple)) and len(value) >= 2:
                        legacy_code = str(value[0] or "").upper()
                        legacy_ttl = 30 * 86400 if country_code_to_flag(legacy_code) else 3600
                        self.entries[host] = {"code": legacy_code, "flag": value[1], "expires": time.time() + legacy_ttl}
                    elif isinstance(value, dict):
                        self.entries[host] = value
        except FileNotFoundError:
            pass
        except Exception as exc:
            logging.warning("Geo cache could not be loaded: %s", exc)

    def get(self, host: str) -> Optional[Tuple[str, str]]:
        with self.lock:
            value = self.entries.get(host.casefold())
            if not value:
                return None
            expires = float(value.get("expires", 0) or 0)
            if expires and expires < time.time():
                self.entries.pop(host.casefold(), None)
                return None
            code = str(value.get("code", "") or "").upper()
            return code, country_code_to_flag(code)

    def set(self, host: str, code: str) -> None:
        """Update memory only; the batch resolver flushes once after a batch, not per host."""
        code = (code or "").upper()
        ttl_days = 30 if country_code_to_flag(code) else (1 / 24)  # negative cache: one hour
        with self.lock:
            self.entries[host.casefold()] = {"code": code if country_code_to_flag(code) else "", "flag": country_code_to_flag(code), "expires": time.time() + ttl_days * 86400}

    def save(self) -> None:
        with self.lock:
            try:
                tmp = CACHE_PATH.with_suffix(".tmp")
                tmp.write_text(json.dumps(self.entries, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
                tmp.replace(CACHE_PATH)
            except Exception as exc:
                logging.warning("Geo cache save failed: %s", exc)


class GeoIPResolver:
    def __init__(self, cache: GeoCache) -> None:
        self.cache = cache
        self.network_semaphore = threading.Semaphore(4)

    @staticmethod
    def _is_private_or_local(host: str) -> bool:
        if not host or host.casefold() in {"localhost", "localhost.localdomain"}:
            return True
        try:
            ip = ipaddress.ip_address(host)
            return not ip.is_global
        except ValueError:
            pass
        try:
            # Avoid sending a local/internal hostname to a third-party GeoIP service.
            if "." not in host or host.casefold().endswith((".local", ".internal", ".lan", ".home")):
                return True
        except Exception:
            return True
        return False

    def _request_json(self, url: str) -> Optional[dict]:
        req = Request(url, headers={"User-Agent": f"NodeForge/{VERSION}", "Accept": "application/json"})
        with urlopen(req, timeout=5) as response:
            body = response.read(256_000).decode("utf-8", "replace")
            parsed = json.loads(body)
            return parsed if isinstance(parsed, dict) else None

    @staticmethod
    def _public_ip_for_host(host: str) -> str:
        try:
            address = ipaddress.ip_address(host)
            return str(address) if address.is_global else ""
        except ValueError:
            pass
        try:
            addresses = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
            # Prefer an IPv4 result for broad GeoIP-service compatibility, otherwise IPv6.
            candidates = []
            for item in addresses:
                try:
                    address = ipaddress.ip_address(item[4][0])
                    if address.is_global:
                        candidates.append(address)
                except ValueError:
                    continue
            candidates.sort(key=lambda item: item.version != 4)
            return str(candidates[0]) if candidates else ""
        except Exception:
            return ""

    def _resolve_single(self, host: str) -> Tuple[str, str]:
        host = (host or "").strip().strip("[]")
        if not host or self._is_private_or_local(host):
            return "", ""
        cached = self.cache.get(host)
        if cached is not None:
            return cached
        code = ""
        public_ip = self._public_ip_for_host(host)
        if not public_ip:
            self.cache.set(host, "")
            return "", ""
        # Resolve the hostname locally; only the resulting public IP is sent to GeoIP providers.
        # Providers are attempted in sequence so blocked/degraded endpoints do not force an
        # "unknown" result when another independent provider is reachable.
        encoded_ip = quote(public_ip, safe="")
        providers = (
            ("country.is", f"https://api.country.is/{encoded_ip}", ("country",)),
            ("GeoJS", f"https://get.geojs.io/v1/ip/geo/{encoded_ip}.json", ("country_code",)),
            ("ipapi.co", f"https://ipapi.co/{encoded_ip}/json/", ("country_code",)),
            ("ipwho.is", f"https://ipwho.is/{encoded_ip}", ("country_code",)),
        )
        for provider, endpoint, fields in providers:
            try:
                with self.network_semaphore:
                    data = self._request_json(endpoint)
                if not isinstance(data, dict):
                    continue
                if provider == "ipwho.is" and data.get("success") is False:
                    continue
                candidate = next((str(data.get(field, "")).upper() for field in fields if data.get(field)), "")
                if country_code_to_flag(candidate):
                    code = candidate
                    break
            except Exception as exc:
                logging.info("GeoIP provider %s unavailable (%s)", provider, type(exc).__name__)
        self.cache.set(host, code)
        return code, country_code_to_flag(code)

    def resolve_batch(self, hosts: List[str], callback=None, max_workers: int = 5, stop_event: Optional[threading.Event] = None) -> Dict[str, Tuple[str, str]]:
        unique_hosts = list(dict.fromkeys(h for h in hosts if h))
        results: Dict[str, Tuple[str, str]] = {}
        if not unique_hosts:
            return results
        executor = ThreadPoolExecutor(max_workers=max(1, min(8, int(max_workers))))
        futures = {executor.submit(self._resolve_single, host): host for host in unique_hosts}
        finished = 0
        try:
            for future in as_completed(futures):
                if stop_event and stop_event.is_set():
                    for pending in futures:
                        pending.cancel()
                    break
                host = futures[future]
                try:
                    results[host] = future.result()
                except Exception as exc:
                    logging.warning("Geo lookup failed (%s): %s", host, exc)
                    results[host] = ("", "")
                finished += 1
                if callback:
                    callback(finished, len(unique_hosts), host)
        finally:
            # Cancel pending lookups if the user stopped a long-running job. In-flight network
            # calls still finish within their bounded timeouts. Flush disk cache once per batch.
            executor.shutdown(wait=True, cancel_futures=True)
            self.cache.save()
        return results



def _gregorian_to_jalali(year: int, month: int, day: int) -> Tuple[int, int, int]:
    """Convert a Gregorian date to the Solar Hijri calendar without third-party packages."""
    gy, gm, gd = int(year), int(month), int(day)
    gy -= 1600
    gm -= 1
    gd -= 1
    g_month_days = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    g_day_no = 365 * gy + (gy + 3) // 4 - (gy + 99) // 100 + (gy + 399) // 400
    for index in range(gm):
        g_day_no += g_month_days[index]
    if gm > 1 and ((year % 4 == 0 and year % 100 != 0) or year % 400 == 0):
        g_day_no += 1
    g_day_no += gd
    j_day_no = g_day_no - 79
    j_np = j_day_no // 12053
    j_day_no %= 12053
    jy = 979 + 33 * j_np + 4 * (j_day_no // 1461)
    j_day_no %= 1461
    if j_day_no >= 366:
        jy += (j_day_no - 1) // 365
        j_day_no = (j_day_no - 1) % 365
    if j_day_no < 186:
        jm = 1 + j_day_no // 31
        jd = 1 + j_day_no % 31
    else:
        jm = 7 + (j_day_no - 186) // 30
        jd = 1 + (j_day_no - 186) % 30
    return jy, jm, jd


def format_timestamp(timestamp_format: str, now: Optional[datetime] = None) -> str:
    """Format the same batch timestamp using standard, Unix, ISO, Jalali or strftime patterns."""
    dt = now or datetime.now().astimezone()
    fmt = str(timestamp_format or "%Y%m%d_%H%M%S")
    if fmt == "unix":
        return str(int(dt.timestamp()))
    if fmt == "unix_ms":
        return str(int(dt.timestamp() * 1000))
    if fmt in {"iso", "@local_iso"}:
        return dt.replace(tzinfo=None).isoformat(timespec="seconds")
    if fmt == "iso_utc":
        return dt.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    if fmt in {"jalali", "jalali_datetime", "jalali_compact"}:
        jy, jm, jd = _gregorian_to_jalali(dt.year, dt.month, dt.day)
        date = f"{jy:04d}-{jm:02d}-{jd:02d}"
        if fmt == "jalali":
            return date
        if fmt == "jalali_compact":
            return f"{jy:04d}{jm:02d}{jd:02d}_{dt:%H%M%S}"
        return f"{date}_{dt:%H-%M-%S}"
    if fmt == "@time12":
        return dt.strftime("%I-%M-%S_%p")
    if fmt == "@time24":
        return dt.strftime("%H-%M-%S")
    if fmt == "@weekday":
        return dt.strftime("%A")
    # %w/%u are not implemented consistently by every Windows C runtime.
    fmt = re.sub(r"(?<!%)%w", str((dt.weekday() + 1) % 7), fmt)
    fmt = re.sub(r"(?<!%)%u", str(dt.isoweekday()), fmt)
    return dt.strftime(fmt)

@dataclass
class ConfigResult:
    index: int
    original: str
    protocol: str
    host: str
    old_name: str = ""
    new_name: str = ""
    country_code: str = ""
    flag: str = ""
    transport: str = ""
    security: str = ""
    flow: str = ""
    scenario: str = ""
    status: str = "pending"
    error: str = ""
    renamed: str = ""


class JobController:
    def __init__(self, settings: AppSettings, cache: GeoCache) -> None:
        self.settings = settings
        self.geo = GeoIPResolver(cache)
        self.lock = threading.RLock()
        self.cancel_event = threading.Event()
        self.resume_event = threading.Event()
        self.resume_event.set()
        self.job: Dict[str, Any] = self._empty_job()
        self.thread: Optional[threading.Thread] = None
        self.output_revision = 0

    @staticmethod
    def _empty_job() -> dict:
        return {
            "running": False, "paused": False, "cancelled": False, "phase": "idle",
            "progress": 0, "processed": 0, "total": 0, "message": "Ready",
            "started_at": None, "finished_at": None, "elapsed": 0, "rate": 0,
            "output": "", "results": [], "stats": {
                "total": 0, "renamed": 0, "failed": 0, "duplicates": 0,
                "unknown": 0, "invalid": 0, "protocols": {}, "countries": {},
                "scenarios": {}, "geo_enabled": False, "geo_resolved": 0,
                "geo_unknown": 0, "geo_skipped": 0, "country_preserved": 0
            },
            "error": ""
        }

    def snapshot(self, include_output: bool = False, include_results: bool = False) -> dict:
        """Return a lightweight status snapshot; large output/results are fetched on demand."""
        with self.lock:
            result = {key: value for key, value in self.job.items() if key not in {"output", "results"}}
            result["stats"] = dict(self.job.get("stats", {}))
            result["output_revision"] = self.output_revision
            result["output_length"] = len(self.job.get("output", ""))
            result["result_count"] = len(self.job.get("results", []))
            if include_output:
                result["output"] = self.job.get("output", "")
            if include_results:
                result["results"] = [asdict(item) if isinstance(item, ConfigResult) else item for item in self.job.get("results", [])]
            return result

    def get_output(self) -> dict:
        with self.lock:
            return {"revision": self.output_revision, "output": self.job.get("output", "")}

    def query_results(self, page: int = 1, page_size: int = 100, query: str = "", status: str = "") -> dict:
        page = max(1, int(page or 1))
        page_size = max(1, min(200, int(page_size or 100)))
        query = str(query or "").strip().casefold()
        status = str(status or "").strip().casefold()
        with self.lock:
            source = self.job.get("results", [])
            if query or status:
                filtered = []
                for row in source:
                    status_value = str(getattr(row, "status", row.get("status", "") if isinstance(row, dict) else "")).casefold()
                    if status and status_value != status:
                        continue
                    if query:
                        fields = ("protocol", "transport", "security", "flow", "scenario", "old_name", "new_name", "host", "country_code", "flag", "status", "error", "original")
                        haystack = " ".join(str(getattr(row, field, row.get(field, "") if isinstance(row, dict) else "")) for field in fields).casefold()
                        if query not in haystack:
                            continue
                    filtered.append(row)
                total = len(filtered)
                selected = filtered[(page - 1) * page_size:page * page_size]
            else:
                total = len(source)
                selected = source[(page - 1) * page_size:page * page_size]
            rows = [asdict(item) if isinstance(item, ConfigResult) else dict(item) for item in selected]
            pages = max(1, (total + page_size - 1) // page_size)
            return {"results": rows, "total": total, "page": page, "page_size": page_size, "pages": pages}

    def start(self, raw_text: str, options: dict) -> Tuple[bool, str]:
        with self.lock:
            if self.job.get("running"):
                return False, "A processing job is already running."
            try:
                candidates, invalid = extract_config_links(raw_text)
            except ValueError as exc:
                return False, str(exc)
            if not candidates:
                return False, "No valid configuration links were found. Paste links or a Base64 subscription body."
            self.cancel_event.clear()
            self.resume_event.set()
            self.job = self._empty_job()
            self.job.update({"running": True, "phase": "starting", "message": "Preparing configuration list…", "total": len(candidates), "started_at": time.time(), "stats": {
                "total": len(candidates), "renamed": 0, "failed": 0, "duplicates": 0,
                "unknown": 0, "invalid": invalid, "protocols": {}, "countries": {},
                "scenarios": {}, "geo_enabled": bool(options.get("flag_enabled", False)),
                "geo_resolved": 0, "geo_unknown": 0, "geo_skipped": 0, "country_preserved": 0
            }})
            self.thread = threading.Thread(target=self._run_job, args=(candidates, dict(options), invalid), daemon=True, name="config-processing")
            self.thread.start()
            return True, f"Processing {len(candidates):,} configuration(s)."

    def control(self, action: str) -> Tuple[bool, str]:
        with self.lock:
            if not self.job.get("running"):
                return False, "There is no active job."
            if action == "pause":
                self.resume_event.clear()
                self.job["paused"] = True
                self.job["message"] = "Paused — press Resume to continue."
                return True, "Processing paused."
            if action == "resume":
                self.resume_event.set()
                self.job["paused"] = False
                self.job["message"] = "Resuming processing…"
                return True, "Processing resumed."
            if action == "cancel":
                self.cancel_event.set()
                self.resume_event.set()
                self.job["cancelled"] = True
                self.job["message"] = "Cancellation requested…"
                return True, "Cancellation requested."
            return False, "Unknown job action."

    def _update(self, **kwargs) -> None:
        with self.lock:
            self.job.update(kwargs)
            started = self.job.get("started_at")
            if started:
                elapsed = max(0.0, time.time() - started)
                self.job["elapsed"] = elapsed
                processed = int(self.job.get("processed", 0))
                self.job["rate"] = round(processed / elapsed, 2) if elapsed else 0

    def _run_job(self, lines: List[str], opts: dict, invalid_count: int) -> None:
        started = time.time()
        max_workers = max(1, min(8, int(opts.get("max_threads", 5) or 5)))
        prefix = ensure_text(opts.get("prefix", "Node-"))
        try:
            start_num = max(0, int(opts.get("start_num", 0)))
        except Exception:
            start_num = 0
        timestamp_enabled = bool(opts.get("timestamp_enabled"))
        timestamp_format = str(opts.get("timestamp_format") or "%Y%m%d_%H%M%S")
        flag_enabled = bool(opts.get("flag_enabled"))
        unknown_flag_enabled = bool(opts.get("unknown_flag_enabled", False))
        preserve_country = bool(opts.get("preserve_country"))
        country_position = "suffix" if opts.get("country_position") == "suffix" else "prefix"
        remove_duplicates = bool(opts.get("remove_duplicates", True))
        filter_protocol = ensure_text(opts.get("filter_protocol", "")).casefold()
        results: List[ConfigResult] = []
        seen = set()
        host_list = []
        stats = {
            "total": len(lines), "renamed": 0, "failed": 0, "duplicates": 0,
            "unknown": 0, "invalid": invalid_count, "protocols": {}, "countries": {},
            "scenarios": {}, "geo_enabled": flag_enabled, "geo_resolved": 0,
            "geo_unknown": 0, "geo_skipped": 0, "country_preserved": 0,
        }
        try:
            self._update(phase="analyze", message="Analyzing protocols and endpoints…", progress=2)
            for idx, link in enumerate(lines, 1):
                if self.cancel_event.is_set():
                    break
                protocol = protocol_from_link(link)
                if filter_protocol and filter_protocol not in {protocol.casefold(), link.split(":", 1)[0].casefold()}:
                    continue
                identity = link.split("#", 1)[0].strip()
                duplicate = identity in seen
                seen.add(identity)
                scenario = analyze_connection_scenario(link)
                result = ConfigResult(
                    index=idx, original=link, protocol=protocol, host=extract_host(link),
                    old_name=extract_old_name(link), transport=scenario["transport"],
                    security=scenario["security"], flow=scenario["flow"], scenario=scenario["scenario"]
                )
                if remove_duplicates and duplicate:
                    result.status = "duplicate"
                    result.renamed = ""
                    stats["duplicates"] += 1
                else:
                    result.status = "ready"
                    host_list.append(result.host)
                    stats["protocols"][protocol] = stats["protocols"].get(protocol, 0) + 1
                    scenario_key = result.scenario or "Unspecified"
                    stats.setdefault("scenarios", {})[scenario_key] = stats.setdefault("scenarios", {}).get(scenario_key, 0) + 1
                results.append(result)
            active = [item for item in results if item.status == "ready"]
            if not active:
                no_active_message = (
                    "All matching entries were duplicates; nothing new needs processing."
                    if stats["duplicates"] and not filter_protocol
                    else "No entries matched the selected protocol filter or processing rules."
                )
                self._finish(results, stats, no_active_message, sort_by=opts.get("sort_by", "none"))
                return

            geo_map: Dict[str, Tuple[str, str]] = {}
            if flag_enabled:
                # Preserve explicit country labels first; avoid network lookups for those hosts.
                hosts = list(dict.fromkeys(
                    item.host for item in active
                    if item.host and not (preserve_country and extract_country_flag_from_name(item.old_name))
                ))
                stats["geo_skipped"] = max(0, len(active) - len(hosts))
                self._update(phase="geolocation", message=f"Resolving country for {len(hosts):,} unique host(s)…", progress=3)
                def geo_progress(done: int, total: int, host: str) -> None:
                    if self.cancel_event.is_set():
                        return
                    pct = 3 + int(17 * done / max(1, total))
                    self._update(progress=pct, message=f"GeoIP lookup {done:,}/{total:,}: {host[:70]}")
                geo_map = self.geo.resolve_batch(hosts, callback=geo_progress, max_workers=max_workers, stop_event=self.cancel_event)
            else:
                # GeoIP disabled means no remote lookup and no "unknown country" warning.
                stats["geo_skipped"] = len(active)

            self._update(phase="renaming", message="Applying names and rebuilding links…", progress=20)
            batch_timestamp = format_timestamp(timestamp_format) if timestamp_enabled else ""
            to_process = active
            update_every = max(1, len(to_process) // 180)
            for position, item in enumerate(to_process):
                self.resume_event.wait()
                if self.cancel_event.is_set():
                    item.status = "cancelled"
                    item.renamed = item.original
                    continue
                code, geo_flag = geo_map.get(item.host, ("", "")) if flag_enabled else ("", "")
                item.country_code = code
                old_country_flag = extract_country_flag_from_name(item.old_name) if preserve_country else ""
                if old_country_flag:
                    item.flag = old_country_flag
                    country_flag = old_country_flag
                    stats["country_preserved"] += 1
                elif flag_enabled and geo_flag:
                    item.flag = geo_flag
                    country_flag = geo_flag
                    stats["geo_resolved"] += 1
                elif flag_enabled and unknown_flag_enabled:
                    # Use the pirate marker only after an enabled GeoIP lookup failed.
                    item.flag = UNKNOWN_FLAG
                    country_flag = UNKNOWN_FLAG
                    stats["geo_unknown"] += 1
                else:
                    item.flag = ""
                    country_flag = ""
                    if flag_enabled:
                        stats["geo_unknown"] += 1
                stamp = batch_timestamp
                label_number = start_num + position
                base_name = f"{prefix}{label_number}" if prefix else str(label_number)
                new_name = f"{base_name}_{stamp}" if stamp else base_name
                if country_flag:
                    new_name = f"{country_flag} {new_name}" if country_position == "prefix" else f"{new_name} {country_flag}"
                try:
                    item.renamed = rename_link(item.original, new_name)
                    item.new_name = new_name
                    item.status = "success"
                    stats["renamed"] += 1
                    if country_flag:
                        stats["countries"][country_flag] = stats["countries"].get(country_flag, 0) + 1
                except Exception as exc:
                    item.status = "failed"
                    item.error = str(exc)[:240]
                    item.renamed = item.original
                    stats["failed"] += 1
                processed = position + 1
                # Avoid one lock acquisition + snapshot update per config. For large
                # subscriptions this cuts thousands of tiny Python/UI synchronizations.
                if processed % update_every == 0 or processed == len(to_process):
                    progress = 20 + int(80 * processed / max(1, len(to_process)))
                    self._update(phase="renaming", processed=processed, progress=progress, message=f"Processed {processed:,}/{len(to_process):,}")
            stats["unknown"] = stats.get("geo_unknown", 0)
            if self.cancel_event.is_set():
                for item in results:
                    if item.status == "ready":
                        item.status = "cancelled"
                        item.renamed = item.original
                self._finish(results, stats, "Processing stopped by request.", cancelled=True, sort_by=opts.get("sort_by", "none"))
            else:
                self._finish(results, stats, "Processing completed successfully.", sort_by=opts.get("sort_by", "none"))
        except Exception as exc:
            logging.exception("Processing job crashed")
            self._finish(results, stats, f"Processing stopped because of an internal error: {exc}", error=str(exc), sort_by=opts.get("sort_by", "none"))

    def _finish(self, results: List[ConfigResult], stats: dict, message: str, cancelled: bool = False, error: str = "", sort_by: Optional[str] = None) -> None:
        sort_by = sort_by or self.settings.get("sort_by", "none")
        if sort_by == "name":
            results.sort(key=lambda item: (item.new_name or item.old_name or "").casefold())
        elif sort_by == "country":
            results.sort(key=lambda item: (item.country_code or "ZZ", item.index))
        elif sort_by == "protocol":
            results.sort(key=lambda item: item.protocol.casefold())
        # Exclude duplicate rows from output and never append diagnostic text to a URI.
        output_lines = []
        for item in results:
            if item.status == "duplicate":
                continue
            if item.renamed:
                output_lines.append(item.renamed)
            elif item.original:
                output_lines.append(item.original)
        output = "\n".join(output_lines)
        with self.lock:
            self.output_revision += 1
            self.job.update({
                "running": False, "paused": False, "cancelled": cancelled, "phase": "finished",
                "progress": int(self.job.get("progress", 0)) if (error or cancelled) else 100, "processed": int(self.job.get("processed", 0)),
                "total": len([r for r in results if r.status != "duplicate"]), "message": message,
                "finished_at": time.time(), "elapsed": max(0, time.time() - (self.job.get("started_at") or time.time())),
                "output": output, "results": results, "stats": stats, "error": error
            })
        logging.info("Job finished: total=%s renamed=%s failed=%s duplicates=%s unknown=%s", stats.get("total"), stats.get("renamed"), stats.get("failed"), stats.get("duplicates"), stats.get("unknown"))


class GitHubUploader:
    API = "https://api.github.com"

    def __init__(self, token: str) -> None:
        self.token = token.strip()

    def _request(
        self, method: str, url: str, payload: Optional[dict] = None, timeout: int = 15,
        accept: str = "application/vnd.github+json",
    ) -> Tuple[int, Any]:
        headers = {
            "Accept": accept,
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": f"NodeForge/{VERSION}",
        }
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
        if data is not None:
            headers["Content-Type"] = "application/json; charset=utf-8"
        req = Request(url, data=data, headers=headers, method=method)
        try:
            with urlopen(req, timeout=timeout) as response:
                raw_body = response.read(16 * 1024 * 1024 + 1)
                if len(raw_body) > 16 * 1024 * 1024:
                    return response.status, {"message": "GitHub response exceeds the safe 16 MB read limit."}
                body = raw_body.decode("utf-8", "replace")
                content_type = str(response.headers.get("Content-Type", "")).casefold()
                if "application/vnd.github.raw" in accept and "json" not in content_type:
                    parsed = body
                else:
                    try:
                        parsed = json.loads(body) if body else {}
                    except Exception:
                        parsed = body
                return response.status, parsed
        except HTTPError as exc:
            try:
                body = exc.read(1_000_000).decode("utf-8", "replace")
                parsed = json.loads(body) if body else {}
            except Exception:
                parsed = {}
            return exc.code, parsed
        except (URLError, TimeoutError, OSError) as exc:
            return 0, {"message": str(exc)}

    @staticmethod
    def _err(status: int, data: Any) -> str:
        detail = data.get("message", "Unknown error") if isinstance(data, dict) else str(data)
        if status == 401:
            return (
                "GitHub authentication failed (HTTP 401): " + str(detail)
                + ". Check that the token is valid and not expired. For a fine-grained PAT, grant "
                "Metadata: read and Contents: read/write to this repository."
            )
        if status == 403:
            return (
                "GitHub denied access (HTTP 403): " + str(detail)
                + ". Check repository access, Contents: read/write permission, organization SSO, "
                "branch protection, and API rate limits."
            )
        if status == 404:
            return (
                "GitHub returned HTTP 404. The repository, branch or file path may be wrong, "
                "or the token may not have access to a private repository."
            )
        if status == 0:
            return "Could not reach GitHub: " + str(detail)
        return f"GitHub API returned HTTP {status}: {detail}"

    def _repo_and_branch(self, repo: str, branch: str) -> Tuple[bool, str]:
        code, repo_data = self._request("GET", f"{self.API}/repos/{repo}")
        if code != 200:
            return False, self._err(code, repo_data)
        code, branch_data = self._request(
            "GET", f"{self.API}/repos/{repo}/branches/{quote(branch, safe='')}"
        )
        if code != 200:
            return False, self._err(code, branch_data)
        permissions = repo_data.get("permissions", {}) if isinstance(repo_data, dict) else {}
        if self.token and isinstance(permissions, dict) and permissions.get("push") is False:
            return False, "The authenticated GitHub account does not have push access to this repository."
        return True, ""

    def test_connection(self, repo: str, path: str, branch: str) -> Tuple[bool, str]:
        repo = repo.strip().strip("/")
        branch = branch.strip()
        if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo):
            return False, "Repository must use owner/repo format."
        if not branch:
            return False, "Branch is required."
        ok, message = self._repo_and_branch(repo, branch)
        if not ok:
            return False, message
        encoded_path = quote(path.strip().lstrip("/"), safe="/")
        if encoded_path:
            file_code, file_data = self._request(
                "GET", f"{self.API}/repos/{repo}/contents/{encoded_path}?ref={quote(branch, safe='')}"
            )
            if file_code == 200:
                return True, "Connection successful — repository, branch and target file are accessible."
            if file_code == 404:
                return True, "Connection successful — repository and branch are accessible; target file will be created if needed."
            return False, self._err(file_code, file_data)
        return True, "Connection successful — repository and branch are accessible."

    def upload(self, repo: str, path: str, content: str, branch: str, mode: str = "replace") -> Tuple[bool, str]:
        repo = repo.strip().strip("/")
        path = path.strip().lstrip("/")
        branch = branch.strip()
        if not self.token:
            return False, "A GitHub token is required for upload."
        if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo):
            return False, "Repository must use owner/repo format."
        if not path or not branch:
            return False, "File path and branch are required."
        if len(path) > 240 or any(part in {"", ".", ".."} for part in path.split("/")):
            return False, "File path is too long or contains an invalid path segment."
        if mode not in {"replace", "prepend", "append"}:
            return False, "Invalid upload mode."
        if len(content.encode("utf-8")) > 8 * 1024 * 1024:
            return False, "Output exceeds the 8 MB safe upload limit."

        # Validate repository and branch separately so a 404 on the file lookup can
        # only mean that the target file is new, never a typo or missing permission.
        valid, reason = self._repo_and_branch(repo, branch)
        if not valid:
            return False, reason

        encoded_path = quote(path, safe="/")
        api_url = f"{self.API}/repos/{repo}/contents/{encoded_path}"
        code, current = self._request("GET", api_url + "?ref=" + quote(branch, safe=""))
        sha = None
        existing = ""
        if code == 200 and isinstance(current, dict):
            sha = str(current.get("sha") or "")
            if not re.fullmatch(r"[0-9a-f]{40}", sha, re.IGNORECASE):
                return False, "GitHub returned an existing file without a valid Blob SHA; refusing to overwrite it."
            try:
                if current.get("encoding") == "base64" and current.get("content"):
                    existing = base64.b64decode(
                        re.sub(r"\s+", "", current.get("content", "")), validate=False
                    ).decode("utf-8-sig")
                elif current.get("sha"):
                    # For larger files the Contents endpoint may omit inline Base64.
                    # Read the Git blob through api.github.com itself; do not forward
                    # the PAT to a separate download_url host or silently append to empty text.
                    blob_url = f"{self.API}/repos/{repo}/git/blobs/{quote(str(current['sha']), safe='')}"
                    raw_code, raw_data = self._request(
                        "GET", blob_url, timeout=25, accept="application/vnd.github.raw+json"
                    )
                    if raw_code != 200:
                        return False, self._err(raw_code, raw_data)
                    if isinstance(raw_data, str):
                        existing = raw_data.lstrip("\ufeff")
                    elif isinstance(raw_data, dict) and raw_data.get("encoding") == "base64":
                        existing = base64.b64decode(raw_data.get("content", "")).decode("utf-8-sig")
                    else:
                        return False, "Could not read the existing Git blob; refusing to overwrite or append blindly."
                elif int(current.get("size") or 0) > 0:
                    return False, "GitHub did not return the existing file content; refusing to overwrite it."
            except Exception as exc:
                return False, f"Could not decode existing file: {exc}"
        elif code == 404:
            existing = ""
        else:
            return False, self._err(code, current)

        if mode == "replace":
            final_content = content
        elif mode == "append":
            final_content = existing.rstrip() + ("\n" if existing.strip() and content.strip() else "") + content.lstrip("\n")
        else:
            final_content = content.rstrip() + ("\n" if existing.strip() and content.strip() else "") + existing.lstrip("\n")
        if len(final_content.encode("utf-8")) > 8 * 1024 * 1024:
            return False, "Final file exceeds the 8 MB safe upload limit; split the destination before retrying."

        payload = {
            "message": f"Update configs via {APP_NAME} {VERSION}",
            "content": base64.b64encode(final_content.encode("utf-8")).decode("ascii"),
            "branch": branch,
        }
        if sha:
            payload["sha"] = sha
        put_code, put_data = self._request("PUT", api_url, payload, timeout=35)
        if put_code not in (200, 201) or not isinstance(put_data, dict):
            return False, self._err(put_code, put_data)

        commit = put_data.get("commit") if isinstance(put_data.get("commit"), dict) else {}
        saved_file = put_data.get("content") if isinstance(put_data.get("content"), dict) else {}
        commit_sha = str(commit.get("sha") or "")
        content_sha = str(saved_file.get("sha") or "")
        if not re.fullmatch(r"[0-9a-f]{40}", commit_sha, re.IGNORECASE) or not re.fullmatch(r"[0-9a-f]{40}", content_sha, re.IGNORECASE):
            return False, "GitHub returned HTTP success but did not provide verifiable Commit and Blob SHAs; upload is not marked successful. Check the repository before retrying."

        # Read-after-write verification. This avoids a false positive based solely
        # on an HTTP response and confirms that the intended branch points at our blob.
        verify_code, verify_data = self._request(
            "GET", api_url + "?ref=" + quote(branch, safe=""), timeout=20
        )
        if verify_code != 200 or not isinstance(verify_data, dict):
            return False, (
                f"GitHub created commit {commit_sha[:7]}, but read-after-write verification failed: "
                + self._err(verify_code, verify_data)
                + ". Check the commit in GitHub before retrying, especially when using Append/Prepend."
            )
        if str(verify_data.get("sha") or "") != content_sha or str(verify_data.get("path") or "") != path:
            return False, (
                f"Commit {commit_sha[:7]} was created, but the file SHA/path did not match the write response. "
                "Do not repeat an Append/Prepend until the repository history has been checked."
            )

        return True, (
            f"Upload verified — {repo}/{path} (branch {branch}, commit {commit_sha[:7]}). "
            f"https://github.com/{repo}/commit/{commit_sha}"
        )

class AppService:
    def __init__(self) -> None:
        self.settings = AppSettings()
        self.cache = GeoCache()
        self.jobs = JobController(self.settings, self.cache)
        self.logs_lock = threading.Lock()
        self.last_activity: List[dict] = []

    def log_activity(self, level: str, message: str) -> None:
        line = {"time": datetime.now().strftime("%H:%M:%S"), "level": level, "message": str(message)[:600]}
        with self.logs_lock:
            self.last_activity.insert(0, line)
            self.last_activity = self.last_activity[:250]
        getattr(logging, level.lower() if level.lower() in {"info", "warning", "error"} else "info")(message)

    def get_logs(self) -> dict:
        with self.logs_lock:
            items = list(self.last_activity)
        disk_logs = []
        try:
            today = LOG_DIR / f"{datetime.now():%Y-%m-%d}.log"
            if today.exists():
                disk_logs = today.read_text(encoding="utf-8", errors="replace").splitlines()[-200:]
        except Exception:
            pass
        return {"activity": items, "disk": disk_logs}


SERVICE = AppService()
APP_TOKEN = secrets.token_urlsafe(24)
SERVER: Optional[ThreadingHTTPServer] = None


class RequestHandler(BaseHTTPRequestHandler):
    server_version = f"NodeForgeLocal/{VERSION}"
    sys_version = ""

    def log_message(self, fmt: str, *args: Any) -> None:
        logging.debug("Local HTTP: " + fmt, *args)

    def _host_allowed(self) -> bool:
        host = self.headers.get("Host", "").split(":", 1)[0].strip("[]").lower()
        return host in {"127.0.0.1", "localhost"}

    def _send(self, code: int, body: bytes, content_type: str = "application/json; charset=utf-8") -> None:
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code: int, data: Any) -> None:
        self._send(code, json.dumps(data, ensure_ascii=False).encode("utf-8"))

    def _read_json(self) -> dict:
        if self.headers.get("X-App-Token", "") != APP_TOKEN:
            raise PermissionError("Local app session token is missing or invalid.")
        origin = self.headers.get("Origin")
        if origin:
            expected = f"http://127.0.0.1:{SERVER.server_port}" if SERVER else ""
            if origin != expected:
                raise PermissionError("Request origin was rejected.")
        length = int(self.headers.get("Content-Length", "0") or 0)
        if length < 0 or length > MAX_BODY_BYTES:
            raise ValueError("Request payload is too large.")
        body = self.rfile.read(length)
        parsed = json.loads(body.decode("utf-8")) if body else {}
        if not isinstance(parsed, dict):
            raise ValueError("JSON request body must be an object.")
        return parsed

    def do_GET(self) -> None:
        if not self._host_allowed():
            self._json(403, {"ok": False, "error": "Only local requests are allowed."})
            return
        path = urlsplit(self.path).path
        if path == "/favicon.ico":
            self._send(204, b"", "image/x-icon")
            return
        if path == "/" or path == "/index.html":
            query = parse_qs(urlsplit(self.path).query)
            if query.get("session", [""])[0] != APP_TOKEN:
                self._json(403, {"ok": False, "error": "Open this app using the session URL printed by the launcher."})
                return
            try:
                html = (WEB_DIR / "index.html").read_text(encoding="utf-8").replace("__APP_TOKEN__", APP_TOKEN).encode("utf-8")
                self._send(200, html, "text/html; charset=utf-8")
            except Exception as exc:
                self._json(500, {"ok": False, "error": f"Could not load UI: {exc}"})
            return
        if path == "/app.css":
            try:
                self._send(200, (WEB_DIR / "app.css").read_bytes(), "text/css; charset=utf-8")
            except Exception:
                self._send(404, b"Not found", "text/plain; charset=utf-8")
            return
        if path == "/app.js":
            try:
                self._send(200, (WEB_DIR / "app.js").read_bytes(), "text/javascript; charset=utf-8")
            except Exception:
                self._send(404, b"Not found", "text/plain; charset=utf-8")
            return
        if path in {"/assets/nodeforge-hero.png", "/assets/nodeforge-logo.svg", "/assets/favicon.ico"}:
            asset_name = Path(path).name
            mime = {"png": "image/png", "svg": "image/svg+xml", "ico": "image/x-icon"}.get(asset_name.rsplit(".", 1)[-1], "application/octet-stream")
            try:
                self._send(200, (ASSETS_DIR / asset_name).read_bytes(), mime)
            except Exception:
                self._send(404, b"Not found", "text/plain; charset=utf-8")
            return
        if path in {"/api/state", "/api/settings", "/api/logs", "/api/output", "/api/results", "/api/export-results.csv"}:
            # A per-launch session token protects read endpoints as well as mutations.
            if self.headers.get("X-App-Token", "") != APP_TOKEN:
                self._json(403, {"ok": False, "error": "Local app session token is missing or invalid."})
                return
            if path == "/api/export-results.csv":
                # Explicit user action only: build the complete file once, never on polling.
                buffer = io.StringIO(newline="")
                writer = csv.writer(buffer)
                headers = ["index", "protocol", "old_name", "new_name", "host", "country_code", "flag", "status", "error", "original", "renamed"]
                writer.writerow(headers)
                with SERVICE.jobs.lock:
                    all_rows = list(SERVICE.jobs.job.get("results", []))
                for item in all_rows:
                    row = asdict(item) if isinstance(item, ConfigResult) else dict(item)
                    writer.writerow([row.get(header, "") for header in headers])
                self._send(200, ("\ufeff" + buffer.getvalue()).encode("utf-8"), "text/csv; charset=utf-8")
                return
            if path == "/api/state":
                self._json(200, {"ok": True, "job": SERVICE.jobs.snapshot(), "settings": SERVICE.settings.public()})
                return
            if path == "/api/output":
                self._json(200, {"ok": True, **SERVICE.jobs.get_output()})
                return
            if path == "/api/results":
                query = parse_qs(urlsplit(self.path).query)
                def int_param(name: str, fallback: int) -> int:
                    try:
                        return int(query.get(name, [str(fallback)])[0])
                    except (TypeError, ValueError):
                        return fallback
                data = SERVICE.jobs.query_results(
                    page=int_param("page", 1), page_size=int_param("page_size", 100),
                    query=query.get("q", [""])[0], status=query.get("status", [""])[0]
                )
                self._json(200, {"ok": True, **data})
                return
            if path == "/api/settings":
                self._json(200, {"ok": True, "settings": SERVICE.settings.public()})
                return
            if path == "/api/logs":
                self._json(200, {"ok": True, "logs": SERVICE.get_logs()})
                return
        self._json(404, {"ok": False, "error": "Endpoint not found."})

    def do_POST(self) -> None:
        if not self._host_allowed():
            self._json(403, {"ok": False, "error": "Only local requests are allowed."})
            return
        try:
            data = self._read_json()
            path = urlsplit(self.path).path
            if path == "/api/process":
                raw = data.get("input", "")
                if not isinstance(raw, str):
                    raise ValueError("Input must be text.")
                ok, message = SERVICE.jobs.start(raw, data.get("options") if isinstance(data.get("options"), dict) else SERVICE.settings.public())
                SERVICE.log_activity("info" if ok else "warning", message)
                self._json(200 if ok else 409, {"ok": ok, "message": message})
                return
            if path == "/api/control":
                ok, message = SERVICE.jobs.control(str(data.get("action", "")))
                SERVICE.log_activity("info" if ok else "warning", message)
                self._json(200 if ok else 409, {"ok": ok, "message": message})
                return
            if path == "/api/save-settings":
                settings = data.get("settings")
                if not isinstance(settings, dict):
                    raise ValueError("Settings object is required.")
                SERVICE.settings.save(settings)
                SERVICE.log_activity("info", "Settings saved.")
                self._json(200, {"ok": True, "message": "Settings saved.", "settings": SERVICE.settings.public()})
                return
            if path == "/api/clear-cache":
                with SERVICE.cache.lock:
                    SERVICE.cache.entries.clear()
                    try:
                        CACHE_PATH.unlink(missing_ok=True)
                    except Exception as exc:
                        logging.warning("Geo cache file could not be removed: %s", exc)
                SERVICE.log_activity("info", "GeoIP cache cleared.")
                self._json(200, {"ok": True, "message": "GeoIP cache cleared."})
                return
            if path == "/api/fetch":
                url = str(data.get("url", "")).strip()
                parts = urlsplit(url)
                if parts.scheme not in {"http", "https"} or not parts.hostname:
                    raise ValueError("Subscription URL must start with http:// or https://.")
                if parts.username or parts.password:
                    raise ValueError("Do not embed credentials in the subscription URL.")
                req = Request(url, headers={"User-Agent": f"NodeForge/{VERSION}", "Accept": "text/plain, */*"})
                with urlopen(req, timeout=20) as response:
                    body = response.read(8 * 1024 * 1024 + 1)
                    if len(body) > 8 * 1024 * 1024:
                        raise ValueError("Subscription response exceeds the 8 MB limit.")
                    text = body.decode("utf-8-sig", "replace")
                text = normalize_subscription_text(text)
                SERVICE.log_activity("info", f"Fetched subscription ({len(text.splitlines())} line(s)).")
                self._json(200, {"ok": True, "text": text, "lines": len([x for x in text.splitlines() if x.strip()])})
                return
            if path in {"/api/test-github", "/api/upload-github"}:
                cfg = data.get("settings") if isinstance(data.get("settings"), dict) else {}
                token = str(cfg.get("github_token", "")).strip() or str(SERVICE.settings.get("github_token", "")).strip()
                repo = str(cfg.get("github_repo", SERVICE.settings.get("github_repo", ""))).strip()
                file_path = str(cfg.get("github_path", SERVICE.settings.get("github_path", ""))).strip()
                branch = str(cfg.get("github_branch", SERVICE.settings.get("github_branch", "main"))).strip()
                uploader = GitHubUploader(token)
                if path == "/api/test-github":
                    ok, message = uploader.test_connection(repo, file_path, branch)
                else:
                    content = str(data.get("content", ""))
                    if not content.strip():
                        raise ValueError("There is no output to upload.")
                    mode = str(cfg.get("upload_mode", SERVICE.settings.get("upload_mode", "replace")))
                    ok, message = uploader.upload(repo, file_path, content, branch, mode)
                SERVICE.log_activity("info" if ok else "error", message)
                self._json(200 if ok else 400, {"ok": ok, "message": message})
                return
            self._json(404, {"ok": False, "error": "Endpoint not found."})
        except PermissionError as exc:
            self._json(403, {"ok": False, "error": str(exc)})
        except ValueError as exc:
            self._json(400, {"ok": False, "error": str(exc)})
        except HTTPError as exc:
            self._json(502, {"ok": False, "error": f"Remote server returned HTTP {exc.code}."})
        except Exception as exc:
            logging.exception("API request failed")
            self._json(500, {"ok": False, "error": str(exc)[:500]})


def run(force_browser: bool = False) -> None:
    global SERVER
    if not (WEB_DIR / "index.html").exists():
        raise SystemExit(f"UI assets were not found in: {WEB_DIR}")
    SERVER = ThreadingHTTPServer(("127.0.0.1", 0), RequestHandler)
    SERVER.daemon_threads = True
    server_thread = threading.Thread(target=SERVER.serve_forever, daemon=True, name="local-ui-server")
    server_thread.start()
    url = f"http://127.0.0.1:{SERVER.server_port}/?session={APP_TOKEN}"
    print(f"\n{APP_NAME} v{VERSION}")
    print("Local UI:", url)
    print("This app listens on 127.0.0.1 only. Close this terminal to stop it.\n")
    SERVICE.log_activity("info", f"Application started on localhost port {SERVER.server_port}.")
    if not force_browser:
        try:
            import webview  # Optional: pip install pywebview
            try:
                webview.create_window(APP_NAME, url, width=1440, height=940, min_size=(980, 680), background_color="#080d1a")
                webview.start(debug=False)
                return
            except Exception as exc:
                logging.warning("Could not launch pywebview window; using browser instead: %s", exc)
        except ImportError:
            pass
    webbrowser.open(url, new=1, autoraise=True)
    try:
        while True:
            time.sleep(0.5)
    except KeyboardInterrupt:
        print("\nStopping local app…")
    finally:
        SERVER.shutdown()
        SERVER.server_close()


if __name__ == "__main__":
    run()
