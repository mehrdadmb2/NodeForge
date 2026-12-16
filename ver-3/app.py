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
import threading
import time
import webbrowser
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.error import HTTPError, URLError
from urllib.parse import quote, unquote, urlsplit, parse_qs
from urllib.request import Request, urlopen

APP_NAME = "V2Ray Config Renamer Pro"
VERSION = "5.1.0"
BASE_DIR = Path(__file__).resolve().parent
WEB_DIR = BASE_DIR / "web"
CONFIG_PATH = BASE_DIR / "config.json"
CACHE_PATH = BASE_DIR / "geo_cache.json"
LOG_DIR = BASE_DIR / "logs"
UNKNOWN_FLAG = "🏴\u200d☠️"
MAX_BODY_BYTES = 32 * 1024 * 1024
MAX_CONFIGS = 50_000
MAX_LINE_LENGTH = 20_000
SUPPORTED_SCHEMES = {
    "vmess", "vless", "trojan", "ss", "socks", "socks4", "socks5", "http", "https",
    "ssh", "wireguard", "hysteria", "hysteria2", "tuic", "reality", "grpc", "quic", "anytls"
}
PROTOCOL_LABELS = {
    "vmess": "VMess", "vless": "VLESS", "trojan": "Trojan", "ss": "Shadowsocks",
    "socks": "SOCKS", "socks4": "SOCKS4", "socks5": "SOCKS5", "http": "HTTP",
    "https": "HTTPS", "ssh": "SSH", "wireguard": "WireGuard", "hysteria": "Hysteria",
    "hysteria2": "Hysteria2", "tuic": "TUIC", "reality": "Reality", "grpc": "gRPC",
    "quic": "QUIC", "anytls": "AnyTLS"
}
DEFAULT_SETTINGS: Dict[str, Any] = {
    "prefix": "Node-", "start_num": 0, "timestamp_enabled": False,
    "timestamp_format": "%Y%m%d_%H%M%S", "flag_enabled": True,
    "unknown_flag_enabled": True, "preserve_country": True, "country_position": "prefix",
    "theme": "midnight", "language": "fa", "max_threads": 8,
    "remove_duplicates": True, "sort_by": "none", "filter_protocol": "",
    "github_token": "", "github_repo": "mehrdadmb2/V2ray_Sub", "github_path": "Mix.txt",
    "github_branch": "main", "upload_mode": "replace", "remember_token": False,
    "geo_cache_days": 30, "settings_schema": 2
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


def ensure_text(value: Any, default: str = "") -> str:
    return value.strip() if isinstance(value, str) else default


def country_code_to_flag(code: str) -> str:
    code = (code or "").strip().upper()
    if len(code) != 2 or code not in ISO_CODES:
        return ""
    return chr(ord(code[0]) + 127397) + chr(ord(code[1]) + 127397)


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
    lower_name = name.casefold()
    for country in sorted(COUNTRY_NAMES, key=len, reverse=True):
        if re.search(r"(?<![a-z])" + re.escape(country) + r"(?![a-z])", lower_name):
            return country_code_to_flag(COUNTRY_NAMES[country])
    # ISO abbreviations are considered only when uppercase and token-delimited.
    for token in re.findall(r"(?<![A-Za-z0-9_-])[A-Z]{2}(?![A-Za-z0-9_-])", name):
        # ID is particularly ambiguous in node labels (e.g. "Node-ID-03"); do not guess Indonesia.
        if token == "ID":
            continue
        flag = country_code_to_flag(token)
        if flag:
            return flag
    return ""


def protocol_from_link(link: str) -> str:
    scheme = link.strip().split(":", 1)[0].lower() if ":" in link else ""
    return PROTOCOL_LABELS.get(scheme, scheme.upper() if scheme else "Other")


def decode_vmess(link: str) -> Optional[dict]:
    try:
        payload = link.strip()[len("vmess://"):].strip().lstrip("/")
        payload += "=" * ((4 - len(payload) % 4) % 4)
        decoded = base64.urlsafe_b64decode(payload.encode("ascii"))
        value = json.loads(decoded.decode("utf-8-sig"))
        return value if isinstance(value, dict) else None
    except Exception:
        return None


def extract_host(link: str) -> str:
    link = link.strip()
    if link.lower().startswith("vmess://"):
        config = decode_vmess(link)
        return ensure_text(config.get("add")) if config else ""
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


def extract_old_name(link: str) -> str:
    if link.lower().startswith("vmess://"):
        config = decode_vmess(link)
        if config:
            return str(config.get("ps", ""))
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
            if "://" in decoded and any(s + "://" in decoded.lower() for s in SUPPORTED_SCHEMES):
                return decoded.replace("\r\n", "\n").replace("\r", "\n")
        except Exception:
            pass
    return text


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
        # One-time v5.1 migration: the prior version defaulted GeoIP off and used only five workers.
        # The new default detects real countries when possible, preserves explicit country labels,
        # and emits the pirate flag for unknown entries. Persist the schema so future launches
        # respect deliberate user changes after this migration.
        try:
            schema = int(saved.get("settings_schema", 0) or 0)
        except Exception:
            schema = 0
        migration_needed = schema < 2 and bool(saved)
        if migration_needed:
            self.data["flag_enabled"] = True
            self.data["preserve_country"] = True
            self.data["max_threads"] = 8
            self.data["language"] = "fa"
        self.data["settings_schema"] = 2
        # Migrate names and values from the earlier Tkinter version.
        if "unknown_flag_enabled" not in self.data:
            self.data["unknown_flag_enabled"] = True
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
        req = Request(url, headers={"User-Agent": f"ConfigRenamerPro/{VERSION}", "Accept": "application/json"})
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
        # Resolve locally first, then send only the public IP (not the full config or hostname)
        # to the GeoIP services. HTTPS is preferred; the second provider is a fallback.
        try:
            with self.network_semaphore:
                data = self._request_json(f"https://ipapi.co/{quote(public_ip, safe='')}/json/")
                candidate = str(data.get("country_code", "")).upper() if isinstance(data, dict) else ""
                if country_code_to_flag(candidate):
                    code = candidate
        except Exception as exc:
            logging.info("GeoIP HTTPS lookup unavailable for %s: %s", host, type(exc).__name__)
        if not code:
            try:
                with self.network_semaphore:
                    data = self._request_json(f"https://ipwho.is/{quote(public_ip, safe='')}")
                    candidate = str(data.get("country_code", "")).upper() if isinstance(data, dict) and data.get("success") is True else ""
                    if country_code_to_flag(candidate):
                        code = candidate
            except Exception as exc:
                logging.info("GeoIP HTTPS fallback unavailable for %s: %s", host, type(exc).__name__)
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
            "output": "", "results": [], "stats": {"total": 0, "renamed": 0, "failed": 0, "duplicates": 0, "unknown": 0, "invalid": 0, "protocols": {}, "countries": {}},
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
                        fields = ("protocol", "old_name", "new_name", "host", "country_code", "flag", "status", "error", "original")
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
            normalized = normalize_subscription_text(raw_text)
            raw_lines = [line.strip() for line in normalized.splitlines() if line.strip() and not line.lstrip().startswith(("#", ";"))]
            if len(raw_lines) > MAX_CONFIGS:
                return False, f"Too many entries. Limit: {MAX_CONFIGS:,}."
            candidates = []
            invalid = 0
            for raw in raw_lines:
                if len(raw) > MAX_LINE_LENGTH:
                    invalid += 1
                    continue
                scheme = raw.split(":", 1)[0].lower() if ":" in raw else ""
                if "://" not in raw or not scheme:
                    invalid += 1
                    continue
                candidates.append(raw)
            if not candidates:
                return False, "No valid configuration links were found. Paste links or a Base64 subscription body."
            self.cancel_event.clear()
            self.resume_event.set()
            self.job = self._empty_job()
            self.job.update({"running": True, "phase": "starting", "message": "Preparing configuration list…", "total": len(candidates), "started_at": time.time(), "stats": {"total": len(candidates), "renamed": 0, "failed": 0, "duplicates": 0, "unknown": 0, "invalid": invalid, "protocols": {}, "countries": {}}})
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
        unknown_flag_enabled = bool(opts.get("unknown_flag_enabled", True))
        preserve_country = bool(opts.get("preserve_country"))
        country_position = "suffix" if opts.get("country_position") == "suffix" else "prefix"
        remove_duplicates = bool(opts.get("remove_duplicates", True))
        filter_protocol = ensure_text(opts.get("filter_protocol", "")).casefold()
        results: List[ConfigResult] = []
        seen = set()
        host_list = []
        stats = {"total": len(lines), "renamed": 0, "failed": 0, "duplicates": 0, "unknown": 0, "invalid": invalid_count, "protocols": {}, "countries": {}}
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
                result = ConfigResult(index=idx, original=link, protocol=protocol, host=extract_host(link), old_name=extract_old_name(link))
                if remove_duplicates and duplicate:
                    result.status = "duplicate"
                    result.renamed = ""
                    stats["duplicates"] += 1
                else:
                    result.status = "ready"
                    host_list.append(result.host)
                    stats["protocols"][protocol] = stats["protocols"].get(protocol, 0) + 1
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
                self._update(phase="geolocation", message=f"Resolving country for {len(hosts):,} unique host(s)…", progress=3)
                def geo_progress(done: int, total: int, host: str) -> None:
                    if self.cancel_event.is_set():
                        return
                    pct = 3 + int(17 * done / max(1, total))
                    self._update(progress=pct, message=f"GeoIP lookup {done:,}/{total:,}: {host[:70]}")
                geo_map = self.geo.resolve_batch(hosts, callback=geo_progress, max_workers=max_workers, stop_event=self.cancel_event)

            self._update(phase="renaming", message="Applying names and rebuilding links…", progress=20)
            to_process = active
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
                elif geo_flag:
                    item.flag = geo_flag
                    country_flag = geo_flag
                elif unknown_flag_enabled:
                    # Unknown is an explicit pirate flag in the actual final URI name,
                    # even when GeoIP is disabled or unavailable.
                    item.flag = UNKNOWN_FLAG
                    country_flag = UNKNOWN_FLAG
                    stats["unknown"] += 1
                else:
                    item.flag = ""
                    country_flag = ""
                if timestamp_enabled:
                    try:
                        stamp = str(int(time.time())) if timestamp_format == "unix" else datetime.now().strftime(timestamp_format)
                    except Exception:
                        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                else:
                    stamp = ""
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
                progress = 20 + int(80 * processed / max(1, len(to_process)))
                self._update(phase="renaming", processed=processed, progress=progress, message=f"Processed {processed:,}/{len(to_process):,}")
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

    def _request(self, method: str, url: str, payload: Optional[dict] = None, timeout: int = 15) -> Tuple[int, Any]:
        headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28", "User-Agent": f"ConfigRenamerPro/{VERSION}"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        if data is not None:
            headers["Content-Type"] = "application/json; charset=utf-8"
        req = Request(url, data=data, headers=headers, method=method)
        try:
            with urlopen(req, timeout=timeout) as response:
                body = response.read(4_000_000).decode("utf-8", "replace")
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
        return f"GitHub API returned HTTP {status}: {detail}"

    def test_connection(self, repo: str, path: str, branch: str) -> Tuple[bool, str]:
        repo = repo.strip().strip("/")
        if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo):
            return False, "Repository must use owner/repo format."
        code, data = self._request("GET", f"{self.API}/repos/{repo}")
        if code != 200:
            return False, self._err(code, data)
        code, branch_data = self._request("GET", f"{self.API}/repos/{repo}/branches/{quote(branch, safe='')}")
        if code != 200:
            return False, self._err(code, branch_data)
        encoded_path = quote(path.strip().lstrip("/"), safe="/")
        if encoded_path:
            file_code, file_data = self._request("GET", f"{self.API}/repos/{repo}/contents/{encoded_path}?ref={quote(branch, safe='')}")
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
        if mode not in {"replace", "prepend", "append"}:
            return False, "Invalid upload mode."
        encoded_path = quote(path, safe="/")
        api_url = f"{self.API}/repos/{repo}/contents/{encoded_path}"
        code, current = self._request("GET", api_url + "?ref=" + quote(branch, safe=""))
        sha = None
        existing = ""
        if code == 200 and isinstance(current, dict):
            sha = current.get("sha")
            try:
                if current.get("encoding") == "base64":
                    existing = base64.b64decode(re.sub(r"\s+", "", current.get("content", ""))).decode("utf-8-sig")
                elif current.get("download_url"):
                    # GitHub's contents endpoint normally returns Base64; avoid an extra uncontrolled download.
                    existing = ""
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
        payload = {
            "message": f"Update configs via {APP_NAME} {VERSION}", "content": base64.b64encode(final_content.encode("utf-8")).decode("ascii"),
            "branch": branch,
        }
        if sha:
            payload["sha"] = sha
        put_code, put_data = self._request("PUT", api_url, payload, timeout=25)
        if put_code in (200, 201):
            commit = put_data.get("commit", {}) if isinstance(put_data, dict) else {}
            short_sha = str(commit.get("sha", ""))[:7]
            return True, f"Upload successful — {repo}/{path}" + (f" (commit {short_sha})" if short_sha else "")
        if put_code in (409, 422):
            return False, "GitHub rejected the update (possible concurrent edit or stale SHA). Reload and retry to avoid overwriting someone else's changes."
        return False, self._err(put_code, put_data)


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
    server_version = f"ConfigRenamerLocal/{VERSION}"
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
                req = Request(url, headers={"User-Agent": f"ConfigRenamerPro/{VERSION}", "Accept": "text/plain, */*"})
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


def run() -> None:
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
