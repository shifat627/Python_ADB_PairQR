# pairqr (Python port)

A command-line tool to pair Android devices for wireless ADB debugging by
scanning a QR code, just like Android Studio.

This is a Python port of [pairqr](https://github.com/richard-fairthorne/pairqr)
(originally written in Rust).

## Requirements

- Python 3.9+
- ADB installed and in your `PATH`
- Dependencies: `qrcode`, `zeroconf`

## Installation

```bash
pip install -r requirements.txt
```

## Usage

1. Enable **Wireless Debugging** in your Android device's Developer Options
2. Run:

   ```bash
   python3 pairqr.py
   ```
3. Tap **Pair device with QR code** on your device and scan

## Notes on the port

- QR code generation/rendering uses the `qrcode` library, with the same
  half-block Unicode terminal renderer as the original (2 QR rows packed
  per terminal row).
- mDNS/DNS-SD discovery of the `_adb-tls-pairing._tcp.local.` service uses
  `zeroconf` instead of Rust's `mdns-sd`.
- Random name/password generation uses Python's `random`/`string` modules
  instead of `rand`.
- Ctrl+C handling uses a standard `KeyboardInterrupt` catch instead of the
  `ctrlc` crate.
- `adb pair` / `adb devices` are invoked the same way, via `subprocess`
  instead of `std::process::Command`.
