"""Read the IPv4 address of the Ethernet and Wi-Fi interfaces.

Works on Windows and on Linux (Ubuntu, Raspberry Pi OS on a Pi 3) with only
the standard library:
  - Windows: the GetAdaptersAddresses and WLAN APIs through ctypes
    (independent of the system language, unlike ipconfig/netsh output).
  - Linux: /sys/class/net, ioctl for the address, /proc/net/route for the
    gateway, and iwgetid / iw / nmcli (whichever exists) for the Wi-Fi SSID.

    import win_ipaddr
    info = win_ipaddr.get_ipaddress()
    # {'eth0': {...}, 'wlan0': {..., 'ssid': 'MyNet'}}
    print(info['eth0']['ip'])
"""

import ctypes
import ipaddress
import os
import shutil
import socket
import struct
import subprocess
import sys


#----------------------------------------------------
# common
#----------------------------------------------------
def _prefix_to_netmask(prefix):
    if prefix is None or not 0 <= prefix <= 32:
        return ""
    return str(ipaddress.IPv4Network(f"0.0.0.0/{prefix}").netmask)


def _netmask_to_prefix(netmask):
    try:
        return ipaddress.IPv4Network(f"0.0.0.0/{netmask}").prefixlen
    except ValueError:
        return None


def _make_entry(os_name, kind, ip, prefix, gateway, mac, ssid=""):
    entry = {
        "name": os_name,                 #interface name used by the OS
        "type": kind,                    #"ethernet" or "wifi"
        "ip": ip,                        #"" if no IPv4 address yet
        "netmask": _prefix_to_netmask(prefix) if ip else "",
        "prefix": prefix if ip else None,
        "gateway": gateway,              #"" if no default gateway
        "mac": mac,
    }
    if kind == "wifi":
        entry["ssid"] = ssid             #"" if not known
    return entry


def _assign_names(entries):
    """Key the entries as eth0, eth1.. / wlan0, wlan1..

    Interfaces with a default gateway come first, so the one actually used for
    the network gets eth0/wlan0 even when virtual adapters are present.
    """
    entries = sorted(entries, key=lambda e: e["gateway"] == "")  #stable sort
    result, count = {}, {"ethernet": 0, "wifi": 0}
    for e in entries:
        prefix = "eth" if e["type"] == "ethernet" else "wlan"
        result[f"{prefix}{count[e['type']]}"] = e
        count[e["type"]] += 1
    return result


#----------------------------------------------------
# Windows
#----------------------------------------------------
AF_INET = 2
GAA_FLAG_SKIP_ANYCAST = 0x0002
GAA_FLAG_SKIP_MULTICAST = 0x0004
GAA_FLAG_SKIP_DNS_SERVER = 0x0008
GAA_FLAG_INCLUDE_GATEWAYS = 0x0080
ERROR_SUCCESS = 0
ERROR_BUFFER_OVERFLOW = 111
ERROR_NO_DATA = 232
IF_OPER_STATUS_UP = 1
IF_TYPE_ETHERNET = 6
IF_TYPE_WIFI = 71
WLAN_INTF_OPCODE_CURRENT_CONNECTION = 7

#Win32 ULONG/DWORD are 32-bit; c_uint32 also keeps this importable on Linux
_U32 = ctypes.c_uint32


class _SOCKET_ADDRESS(ctypes.Structure):
    _fields_ = [("lpSockaddr", ctypes.c_void_p), ("iSockaddrLength", ctypes.c_int)]


#unicast address and gateway entries start with the same fields (iptypes.h)
class _ADDRESS_ENTRY(ctypes.Structure):
    pass

_ADDRESS_ENTRY._fields_ = [
    ("Length", _U32),
    ("Flags", _U32),
    ("Next", ctypes.POINTER(_ADDRESS_ENTRY)),
    ("Address", _SOCKET_ADDRESS),
]


class _UNICAST_ADDRESS(ctypes.Structure):
    pass

_UNICAST_ADDRESS._fields_ = [
    ("Length", _U32),
    ("Flags", _U32),
    ("Next", ctypes.POINTER(_UNICAST_ADDRESS)),
    ("Address", _SOCKET_ADDRESS),
    ("PrefixOrigin", ctypes.c_int),
    ("SuffixOrigin", ctypes.c_int),
    ("DadState", ctypes.c_int),
    ("ValidLifetime", _U32),
    ("PreferredLifetime", _U32),
    ("LeaseLifetime", _U32),
    ("OnLinkPrefixLength", ctypes.c_uint8),
]


#IP_ADAPTER_ADDRESSES - only up to the fields read here
class _ADAPTER_ADDRESSES(ctypes.Structure):
    pass

_ADAPTER_ADDRESSES._fields_ = [
    ("Length", _U32),
    ("IfIndex", _U32),
    ("Next", ctypes.POINTER(_ADAPTER_ADDRESSES)),
    ("AdapterName", ctypes.c_char_p),
    ("FirstUnicastAddress", ctypes.POINTER(_UNICAST_ADDRESS)),
    ("FirstAnycastAddress", ctypes.c_void_p),
    ("FirstMulticastAddress", ctypes.c_void_p),
    ("FirstDnsServerAddress", ctypes.c_void_p),
    ("DnsSuffix", ctypes.c_wchar_p),
    ("Description", ctypes.c_wchar_p),
    ("FriendlyName", ctypes.c_wchar_p),
    ("PhysicalAddress", ctypes.c_ubyte * 8),
    ("PhysicalAddressLength", _U32),
    ("Flags", _U32),
    ("Mtu", _U32),
    ("IfType", _U32),
    ("OperStatus", ctypes.c_int),
    ("Ipv6IfIndex", _U32),
    ("ZoneIndices", _U32 * 16),
    ("FirstPrefix", ctypes.c_void_p),
    ("TransmitLinkSpeed", ctypes.c_uint64),
    ("ReceiveLinkSpeed", ctypes.c_uint64),
    ("FirstWinsServerAddress", ctypes.c_void_p),
    ("FirstGatewayAddress", ctypes.POINTER(_ADDRESS_ENTRY)),
]


def _walk(first):
    node = first
    while node:
        yield node.contents
        node = node.contents.Next


def _sockaddr_ipv4(sock_addr):
    """IPv4 string from a SOCKET_ADDRESS, or "" if it is not IPv4."""
    if not sock_addr.lpSockaddr or sock_addr.iSockaddrLength < 8:
        return ""
    raw = ctypes.string_at(sock_addr.lpSockaddr, 8)
    if int.from_bytes(raw[0:2], "little") != AF_INET:
        return ""
    return socket.inet_ntoa(raw[4:8])


def _windows_adapters_buffer():
    iphlpapi = ctypes.windll.iphlpapi
    flags = (GAA_FLAG_SKIP_ANYCAST | GAA_FLAG_SKIP_MULTICAST |
             GAA_FLAG_SKIP_DNS_SERVER | GAA_FLAG_INCLUDE_GATEWAYS)
    size = _U32(15 * 1024)
    for _ in range(5):
        buf = ctypes.create_string_buffer(size.value)
        ret = iphlpapi.GetAdaptersAddresses(AF_INET, flags, None, buf, ctypes.byref(size))
        if ret == ERROR_SUCCESS:
            return buf
        if ret == ERROR_NO_DATA:
            return None
        if ret != ERROR_BUFFER_OVERFLOW:
            raise ctypes.WinError(ret)
    raise OSError("GetAdaptersAddresses: buffer keeps growing")


def _windows_ssid(adapter_name):
    """SSID of the network the Wi-Fi adapter is connected to, or ""."""
    import uuid
    try:
        guid = uuid.UUID(adapter_name.decode())       #AdapterName is "{GUID}"
        wlan = ctypes.windll.wlanapi
    except (ValueError, OSError):
        return ""
    handle, version = ctypes.c_void_p(), _U32()
    if wlan.WlanOpenHandle(2, None, ctypes.byref(version), ctypes.byref(handle)) != 0:
        return ""
    try:
        guid_buf = (ctypes.c_ubyte * 16).from_buffer_copy(guid.bytes_le)
        size, data = _U32(), ctypes.c_void_p()
        ret = wlan.WlanQueryInterface(handle, ctypes.byref(guid_buf),
                                      WLAN_INTF_OPCODE_CURRENT_CONNECTION, None,
                                      ctypes.byref(size), ctypes.byref(data), None)
        if ret != 0 or not data.value:
            return ""
        try:
            #WLAN_CONNECTION_ATTRIBUTES: state(4) mode(4) profile name(512 wchar bytes)
            #then DOT11_SSID {ULONG length; UCHAR ssid[32]}
            raw = ctypes.string_at(data.value, 520 + 4 + 32)
            length = min(int.from_bytes(raw[520:524], "little"), 32)
            return raw[524:524 + length].decode("utf-8", errors="replace")
        finally:
            wlan.WlanFreeMemory(data)
    finally:
        wlan.WlanCloseHandle(handle, None)


def _windows_interfaces():
    buf = _windows_adapters_buffer()
    if buf is None:
        return []
    entries = []
    for ad in _walk(ctypes.cast(buf, ctypes.POINTER(_ADAPTER_ADDRESSES))):
        if ad.OperStatus != IF_OPER_STATUS_UP:
            continue
        if ad.IfType == IF_TYPE_ETHERNET:
            kind = "ethernet"
        elif ad.IfType == IF_TYPE_WIFI:
            kind = "wifi"
        else:
            continue
        ip, prefix = "", None
        for ua in _walk(ad.FirstUnicastAddress):
            ip = _sockaddr_ipv4(ua.Address)
            if ip:
                prefix = ua.OnLinkPrefixLength
                break
        gateway = next((g for g in (_sockaddr_ipv4(e.Address) for e in _walk(ad.FirstGatewayAddress)) if g), "")
        mac = ":".join(f"{b:02x}" for b in ad.PhysicalAddress[:ad.PhysicalAddressLength])
        ssid = _windows_ssid(ad.AdapterName) if kind == "wifi" else ""
        os_name = ad.FriendlyName or ad.AdapterName.decode(errors="replace")
        entries.append(_make_entry(os_name, kind, ip, prefix, gateway, mac, ssid))
    return entries


#----------------------------------------------------
# Linux (Ubuntu, Raspberry Pi OS)
#----------------------------------------------------
SYS_NET = "/sys/class/net"
PROC_ROUTE = "/proc/net/route"
SIOCGIFADDR = 0x8915
SIOCGIFNETMASK = 0x891B
ARPHRD_ETHER = "1"
RTF_GATEWAY = 0x2
#iwgetid and iw live in /sbin or /usr/sbin, which a normal user's PATH may not include
_SBIN_PATH = os.pathsep.join([os.environ.get("PATH", ""), "/usr/sbin", "/sbin"])


def _read(path):
    try:
        with open(path) as f:
            return f.read().strip()
    except OSError:
        return ""


def _linux_gateways():
    """{interface: default gateway} from the kernel routing table."""
    gateways = {}
    try:
        with open(PROC_ROUTE) as f:
            lines = f.readlines()[1:]
    except OSError:
        return gateways
    for line in lines:
        fields = line.split()
        if len(fields) < 4 or fields[1] != "00000000":
            continue
        if not int(fields[3], 16) & RTF_GATEWAY:
            continue
        gw = socket.inet_ntoa(struct.pack("<L", int(fields[2], 16)))
        gateways.setdefault(fields[0], gw)        #first = preferred route
    return gateways


def _linux_ipv4(sock, name):
    """(ip, netmask) of an interface, or ("", "") if it has no IPv4 address."""
    import fcntl
    ifreq = struct.pack("256s", name.encode()[:15])
    try:
        ip = socket.inet_ntoa(fcntl.ioctl(sock.fileno(), SIOCGIFADDR, ifreq)[20:24])
        mask = socket.inet_ntoa(fcntl.ioctl(sock.fileno(), SIOCGIFNETMASK, ifreq)[20:24])
    except OSError:
        return "", ""
    return ip, mask


def _run(cmd):
    exe = shutil.which(cmd[0], path=_SBIN_PATH)
    if not exe:
        return None
    try:
        out = subprocess.run([exe] + cmd[1:], capture_output=True, text=True, timeout=3,
                             env=dict(os.environ, LC_ALL="C"))
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout if out.returncode == 0 else None


def _linux_ssid(name):
    """SSID via iwgetid (Raspberry Pi OS), iw or nmcli (Ubuntu), or ""."""
    out = _run(["iwgetid", "-r", name])
    if out and out.strip():
        return out.strip()
    out = _run(["iw", "dev", name, "link"])
    if out:
        for line in out.splitlines():
            line = line.strip()
            if line.startswith("SSID:"):
                return line[5:].strip()
    out = _run(["nmcli", "-t", "-f", "IN-USE,SSID", "dev", "wifi", "list", "ifname", name, "--rescan", "no"])
    if out:
        for line in out.splitlines():
            if line.startswith("*:"):
                return line[2:].replace("\\:", ":")
    return ""


def _linux_interfaces():
    try:
        names = sorted(os.listdir(SYS_NET))
    except OSError:
        return []
    gateways = _linux_gateways()
    entries = []
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        for name in names:
            path = os.path.join(SYS_NET, name)
            if os.path.isdir(os.path.join(path, "wireless")) or os.path.exists(os.path.join(path, "phy80211")):
                kind = "wifi"
            elif _read(os.path.join(path, "type")) == ARPHRD_ETHER and os.path.exists(os.path.join(path, "device")):
                #"device" exists only for real hardware - skips docker0, veth, bridges
                kind = "ethernet"
            else:
                continue
            state = _read(os.path.join(path, "operstate"))
            if state != "up" and not (state == "unknown" and _read(os.path.join(path, "carrier")) == "1"):
                continue
            ip, mask = _linux_ipv4(sock, name)
            ssid = _linux_ssid(name) if kind == "wifi" else ""
            entries.append(_make_entry(name, kind, ip, _netmask_to_prefix(mask) if ip else None,
                                       gateways.get(name, ""), _read(os.path.join(path, "address")), ssid))
    return entries


#----------------------------------------------------
# public API
#----------------------------------------------------
def get_ipaddress():
    """Return the IPv4 info of the Ethernet and Wi-Fi interfaces that are up.

    Keys are "eth0" for Ethernet and "wlan0" for Wi-Fi (eth1/wlan1.. if there
    are more). An interface that is disabled, unplugged or not connected is
    left out, so the dict can be empty. Each value is a dict:
        name     OS interface name ("Ethernet", "Wi-Fi", "enp3s0", "wlan0", ...)
        type     "ethernet" or "wifi"
        ip       IPv4 address ("" if none yet, e.g. waiting for DHCP)
        netmask  e.g. "255.255.255.0"
        prefix   e.g. 24
        gateway  default gateway ("" if none)
        mac      MAC address "aa:bb:cc:dd:ee:ff"
        ssid     Wi-Fi only: connected network name ("" if not known)
    """
    if sys.platform == "win32":
        entries = _windows_interfaces()
    elif sys.platform.startswith("linux"):
        entries = _linux_interfaces()
    else:
        raise OSError(f"get_ipaddress: unsupported platform {sys.platform}")
    return _assign_names(entries)


if __name__ == "__main__":
    info = get_ipaddress()
    if not info:
        print("No Ethernet or Wi-Fi interface is up")
    for key, e in info.items():
        line = f"{key}: {e['ip'] or '(no IPv4)'}"
        if e["ip"]:
            line += f"/{e['prefix']}  mask {e['netmask']}"
        if e["gateway"]:
            line += f"  gw {e['gateway']}"
        if e["type"] == "wifi":
            line += f"  ssid '{e['ssid']}'"
        print(f"{line}  [{e['name']}, {e['mac']}]")
