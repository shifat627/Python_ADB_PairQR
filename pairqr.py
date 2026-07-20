#!/usr/bin/env python3
"""ADB QR Code Pairing Tool

Generates a QR code that your Android device can scan to pair for wireless
debugging. Based on: https://gist.github.com/benigumocom/a6a87fc1cb690c3c4e3a7642ebf2be6f

Python port of https://github.com/richard-fairthorne/pairqr
"""

from __future__ import annotations

import ipaddress
import random
import string
import subprocess
import sys
import threading
import time

import qrcode
from zeroconf import ServiceBrowser, ServiceListener, Zeroconf

__version__ = "0.1.14"

# mDNS service type for ADB pairing
PAIRING_SERVICE = "_adb-tls-pairing._tcp.local."

# Characters for random name generation
NAME_CHARS = string.ascii_letters + string.digits

# Characters for random password generation
PASS_CHARS = string.ascii_letters + string.digits + "!@#$%"


def random_string(chars: str, length: int) -> str:
    """Generate a random string from the given character set."""
    return "".join(random.choice(chars) for _ in range(length))


def display_qr_code(data: str) -> None:
    """Display QR code in terminal using half-block Unicode characters.

    This packs 2 QR rows into 1 terminal row, producing a compact output
    like Python's qrcode library (terminal renderer) but inverted to match
    the original Rust tool's dark-terminal color scheme.
    """
    qr = qrcode.QRCode(border=0)
    qr.add_data(data)
    qr.make(fit=True)
    matrix = qr.get_matrix()  # list[list[bool]], True = dark module
    width = len(matrix)

    border = 2

    def is_dark(row: int, col: int) -> bool:
        if row < 0 or col < 0 or row >= width or col >= width:
            return False
        return matrix[row][col]

    total_rows = width + border * 2
    total_cols = width + border * 2

    lines = []
    for row_pair in range(0, total_rows, 2):
        chars = []
        for col in range(total_cols):
            qr_row_top = row_pair - border
            qr_row_bot = qr_row_top + 1
            qr_col = col - border

            top_dark = is_dark(qr_row_top, qr_col)
            bot_dark = is_dark(qr_row_bot, qr_col)

            # Invert: dark QR modules -> dark background, light -> light foreground
            if top_dark and bot_dark:
                ch = " "  # both dark -> background
            elif top_dark and not bot_dark:
                ch = "\u2584"  # lower half block
            elif not top_dark and bot_dark:
                ch = "\u2580"  # upper half block
            else:
                ch = "\u2588"  # full block
            chars.append(ch)
        lines.append("".join(chars))

    print("\n".join(lines))


def adb_pair(ip: str, port: int, password: str) -> tuple[bool, str | None]:
    """Run `adb pair`. Returns (success, guid)."""
    print(f"\n[*] Running: adb pair {ip}:{port} {password}")

    try:
        result = subprocess.run(
            ["adb", "pair", f"{ip}:{port}", password],
            capture_output=True,
            text=True,
        )
    except OSError as e:
        print(f"[-] Failed to run adb: {e}")
        return False, None

    stdout = result.stdout.strip()
    stderr = result.stderr.strip()

    if stdout:
        print(f"    adb: {stdout}")
    if stderr:
        print(f"    adb err: {stderr}")

    if "Successfully paired" in stdout:
        print("[+] Pairing successful!")

        guid = None
        marker = "[guid="
        idx = stdout.find(marker)
        if idx != -1:
            rest = stdout[idx + len(marker):]
            guid = rest.split("]", 1)[0]

        return True, guid

    print("[-] Pairing may have failed")
    return False, None


def get_preferred_ip(addresses: list[str]) -> str | None:
    """Get the preferred IP address (IPv4 over IPv6), formatted for ADB."""
    if not addresses:
        return None

    ipv4_addrs = [a for a in addresses if ipaddress.ip_address(a).version == 4]
    addr = ipv4_addrs[0] if ipv4_addrs else addresses[0]

    if ipaddress.ip_address(addr).version == 6:
        return f"[{addr}]"
    return addr


def show_devices() -> None:
    """Show connected devices."""
    print("\n[*] Connected devices:")
    try:
        subprocess.run(["adb", "devices", "-l"])
    except OSError:
        pass


class PairingListener(ServiceListener):
    """Listens for the ADB pairing mDNS service and attempts to pair."""

    def __init__(self, password: str, paired_event: threading.Event):
        self.password = password
        self.paired_event = paired_event
        self.guid: str | None = None

    def add_service(self, zc: Zeroconf, type_: str, name: str) -> None:
        self._resolve_and_pair(zc, type_, name)

    def update_service(self, zc: Zeroconf, type_: str, name: str) -> None:
        pass

    def remove_service(self, zc: Zeroconf, type_: str, name: str) -> None:
        print(f"\n[!] Service removed: {name}")

    def _resolve_and_pair(self, zc: Zeroconf, type_: str, name: str) -> None:
        if self.paired_event.is_set():
            return

        info = zc.get_service_info(type_, name)
        if info is None:
            return

        print(f"\n[+] Device found: {name}")

        addresses = info.parsed_addresses()
        ip = get_preferred_ip(addresses)
        if not ip:
            return

        port = info.port
        server = info.server or ""

        print(f"    Server: {server}")
        print(f"    Port: {port}")

        success, guid = adb_pair(ip, port, self.password)
        if success:
            self.guid = guid
            self.paired_event.set()


def main() -> None:
    # Generate random credentials (like Android Studio does)
    name = f"studio-{random_string(NAME_CHARS, 10)}"
    password = random_string(PASS_CHARS, 10)

    # QR code format (same as Android Studio)
    qr_text = f"WIFI:T:ADB;S:{name};P:{password};;"

    print("=" * 50)
    print(f"  pairqr v{__version__} - ADB Wireless Debugging (Python)")
    print("=" * 50)
    print()

    # Display QR code
    display_qr_code(qr_text)

    print()
    print("On your Android device:")
    print("  1. Settings > Developer Options > Wireless Debugging")
    print("  2. Tap 'Pair device with QR code'")
    print("  3. Scan the QR code above")
    print()
    print("[*] Waiting for device to scan QR code...")
    print("    (Press Ctrl+C to exit)")
    print()

    paired_event = threading.Event()
    listener = PairingListener(password, paired_event)

    zc = Zeroconf()
    browser = ServiceBrowser(zc, PAIRING_SERVICE, listener)

    cancelled = False
    try:
        while not paired_event.is_set():
            time.sleep(0.1)
    except KeyboardInterrupt:
        cancelled = True
    finally:
        browser.cancel()
        zc.close()

    if cancelled:
        print("\n\n[*] Cancelled by user")
        return

    if not paired_event.is_set():
        return

    # ADB auto-connects via its built-in mDNS when it sees the
    # _adb-tls-connect service. Just wait briefly and verify the connection.
    print("\n[*] Waiting for ADB to auto-connect via mDNS...")

    connected = False
    start = time.monotonic()

    try:
        while not connected and (time.monotonic() - start) < 10:
            time.sleep(0.5)

            try:
                result = subprocess.run(
                    ["adb", "devices"], capture_output=True, text=True
                )
                lines = result.stdout.splitlines()[1:]
                for line in lines:
                    if "device" in line and "offline" not in line:
                        connected = True
                        print("[+] Connected!")
                        break
            except OSError:
                pass
    except KeyboardInterrupt:
        pass

    if not connected:
        print("[-] ADB did not auto-connect. You may need to connect manually:")
        print("    adb connect <device-ip>:<port>")
        print()
        print("    Find the IP and port in your device's Wireless Debugging settings.")

    show_devices()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\n[*] Cancelled by user")
        sys.exit(0)
