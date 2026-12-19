"""Small, dependency-free helpers for private-network connection UX.

The game deliberately does not perform discovery or configure a firewall.  This
module only validates an operator supplied endpoint, translates common socket
failures into player-facing messages, and reports advisory local addresses.
It must not be used as an authentication or reachability guarantee.
"""

from dataclasses import dataclass
import errno
import ipaddress
import os
import re
import socket
import struct
import sys


_HOST_LABEL = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?$")


class EndpointValidationError(ValueError):
    """An endpoint cannot be represented by the current IPv4 TCP client."""

    def __init__(self, error_code, user_message):
        self.error_code = str(error_code)
        self.user_message = str(user_message)
        super().__init__(self.user_message)


class NetworkConnectionError(ConnectionError):
    """A socket connection failed with a stable, player-facing reason."""

    def __init__(self, error_code, user_message, host, port, *, cause=None):
        self.error_code = str(error_code)
        self.user_message = str(user_message)
        self.host = host
        self.port = port
        self.cause = cause
        super().__init__(self.user_message)


@dataclass(frozen=True)
class NetworkEndpoint:
    """An advisory address that a room host may show to trusted friends."""

    address: str
    kind: str = "unknown"
    label: str = "系統候選（請確認）"
    interface: str | None = None
    shareable: bool = True

    @property
    def display(self):
        return f"{self.label}：{self.address}"


_ERROR_MESSAGES = {
    "INVALID_ADDRESS": "房主地址格式不正確，請輸入 IPv4 或合法 hostname。",
    "INVALID_PORT": "Port 必須是 1 到 65535 的整數。",
    "IPV6_UNSUPPORTED": "目前 TCP prototype 尚未支援 IPv6，請改用 IPv4 或 hostname。",
    "DNS_RESOLUTION_FAILED": "找不到房主地址，請確認 hostname 拼寫或 DNS 設定。",
    "CONNECTION_TIMEOUT": "連線逾時，請確認房主 Server、Port、網路及防火牆設定。",
    "CONNECTION_REFUSED": "房主拒絕連線，請確認 Server 已啟動且 Port 正確。",
    "NETWORK_UNREACHABLE": "目前網路無法抵達房主，請確認 LAN／Tailscale 路由及防火牆。",
    "SERVER_CLOSED": "房主 Server 已關閉連線。",
    "ROOM_FULL": "房間已額滿，請等待空位或加入其他房間。",
    "SERVER_ERROR": "房主 Server 發生錯誤，請查看房主端診斷紀錄。",
    "DISCONNECTED": "與房主的連線已中斷。",
}


def user_message_for_code(error_code, fallback=None):
    """Return concise Traditional Chinese without exposing socket internals."""
    return _ERROR_MESSAGES.get(str(error_code), fallback or "網路連線失敗，請檢查房主地址與 Port。")


def user_message_for_error(error):
    """Format a local validation/socket error for a GUI scene."""
    return user_message_for_code(
        getattr(error, "error_code", None),
        getattr(error, "user_message", None) or str(error),
    )


def validate_host_port(host, port, *, allow_ephemeral=False):
    """Validate the current IPv4/hostname endpoint without doing DNS I/O.

    DNS and TCP reachability are intentionally checked by the background join
    worker, so this function is safe to call from the Pygame event thread.
    """
    if not isinstance(host, str):
        raise EndpointValidationError("INVALID_ADDRESS", _ERROR_MESSAGES["INVALID_ADDRESS"])
    normalized_host = host.strip()
    if not normalized_host or any(character.isspace() for character in normalized_host):
        raise EndpointValidationError("INVALID_ADDRESS", _ERROR_MESSAGES["INVALID_ADDRESS"])
    if normalized_host.startswith("[") or ":" in normalized_host:
        raise EndpointValidationError("IPV6_UNSUPPORTED", _ERROR_MESSAGES["IPV6_UNSUPPORTED"])
    try:
        ipaddress.IPv4Address(normalized_host)
    except ipaddress.AddressValueError:
        if len(normalized_host.rstrip(".")) > 253:
            raise EndpointValidationError("INVALID_ADDRESS", _ERROR_MESSAGES["INVALID_ADDRESS"])
        labels = normalized_host.rstrip(".").split(".")
        if not labels or any(not _HOST_LABEL.fullmatch(label) for label in labels):
            raise EndpointValidationError("INVALID_ADDRESS", _ERROR_MESSAGES["INVALID_ADDRESS"])
    try:
        normalized_port = int(port)
    except (TypeError, ValueError) as error:
        raise EndpointValidationError("INVALID_PORT", _ERROR_MESSAGES["INVALID_PORT"]) from error
    minimum_port = 0 if allow_ephemeral else 1
    if not minimum_port <= normalized_port <= 65535:
        raise EndpointValidationError("INVALID_PORT", _ERROR_MESSAGES["INVALID_PORT"])
    return normalized_host.rstrip("."), normalized_port


def connection_error_for(error, host, port):
    """Convert a socket exception into a stable diagnostic exception."""
    if isinstance(error, EndpointValidationError):
        return NetworkConnectionError(
            error.error_code, error.user_message, host, port, cause=error
        )
    if isinstance(error, socket.gaierror):
        code = "DNS_RESOLUTION_FAILED"
    elif isinstance(error, (socket.timeout, TimeoutError)):
        code = "CONNECTION_TIMEOUT"
    elif isinstance(error, ConnectionRefusedError) or getattr(error, "errno", None) == errno.ECONNREFUSED:
        code = "CONNECTION_REFUSED"
    elif getattr(error, "errno", None) in {
        errno.EHOSTUNREACH,
        errno.ENETUNREACH,
        errno.ENETDOWN,
        errno.EHOSTDOWN,
    }:
        code = "NETWORK_UNREACHABLE"
    else:
        code = "SERVER_ERROR"
    return NetworkConnectionError(
        code,
        user_message_for_code(code),
        host,
        port,
        cause=error,
    )


def _is_wsl():
    if os.environ.get("WSL_INTEROP") or os.environ.get("WSL_DISTRO_NAME"):
        return True
    try:
        with open("/proc/version", encoding="utf-8") as handle:
            return "microsoft" in handle.read().lower()
    except (OSError, UnicodeError):
        return False


def _interface_ipv4_addresses():
    """Best-effort interface address lookup with Unix and portable fallbacks."""
    try:
        interfaces = socket.if_nameindex()
        import fcntl  # Unix-only; the fallback below keeps Windows usable.
    except (AttributeError, ImportError, OSError):
        return ()
    result = []
    request = 0x8915  # Linux SIOCGIFADDR
    if sys.platform == "darwin":
        request = 0xC0206921  # macOS SIOCGIFADDR
    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        for _index, name in interfaces:
            try:
                packed = struct.pack("256s", name.encode("utf-8")[:15])
                raw = fcntl.ioctl(probe.fileno(), request, packed)
                result.append((name, socket.inet_ntoa(raw[20:24])))
            except (OSError, UnicodeError):
                continue
    finally:
        probe.close()
    return tuple(result)


def _classify_interface(name):
    lower = (name or "").lower()
    if lower == "lo" or lower.startswith("lo"):
        return "loopback", "本機回送（不可分享）", False
    if lower == "tailscale0" or lower.startswith("tailscale"):
        return "tailscale", "Tailscale 候選", True
    if _is_wsl() and (lower == "eth0" or lower.startswith(("eth", "ens"))):
        return "wsl", "WSL 虛擬網路候選（請確認）", True
    if lower.startswith(("eth", "en", "wl", "wlan", "wifi")):
        return "lan", "區域網路候選", True
    if lower.startswith(("veth", "docker", "br-", "virbr", "tun", "tap", "wg")):
        return "virtual", "其他虛擬網路候選（請確認）", True
    return "unknown", "系統候選（請確認）", True


def detect_network_endpoints():
    """Return advisory non-loopback IPv4 endpoints for a host room.

    Tailscale is labelled only when the operating system exposes an interface
    whose name identifies it as Tailscale.  The function never labels an
    address merely because it falls inside a private or CGNAT range.
    """
    entries = list(_interface_ipv4_addresses())
    if not entries:
        try:
            hostname = socket.gethostname()
            _, _, addresses = socket.gethostbyname_ex(hostname)
            entries.extend(("", address) for address in addresses)
        except OSError:
            pass
        try:
            probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            try:
                probe.connect(("8.8.8.8", 80))
                entries.append(("", probe.getsockname()[0]))
            finally:
                probe.close()
        except OSError:
            pass
    result = {}
    for interface, address in entries:
        try:
            parsed = ipaddress.IPv4Address(address)
        except ipaddress.AddressValueError:
            continue
        if parsed.is_loopback:
            continue
        kind, label, shareable = _classify_interface(interface)
        result.setdefault(
            address,
            NetworkEndpoint(address, kind, label, interface or None, shareable),
        )
    priority = {"tailscale": 0, "lan": 1, "wsl": 2, "unknown": 3, "virtual": 4}
    return tuple(sorted(result.values(), key=lambda item: (priority.get(item.kind, 9), item.address)))


def detect_lan_ipv4_addresses():
    """Backward-compatible address-only view for existing callers."""
    return tuple(endpoint.address for endpoint in detect_network_endpoints() if endpoint.shareable)
