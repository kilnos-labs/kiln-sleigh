#!/usr/bin/python3
"""The game's entry in Mainsail's side menu: .theme/navi.json in the config
folder, a JSON list. Only our own entry (its href is HREF) is ever added or
removed; everybody else's stay as they are, in their order. A file that is not
a JSON list, or is a link, is left alone. Fluidd (1.38) has no such file.

The Moonraker part adds the entry; root/uninstall.sh runs
    navi.py remove CONFIG_DIR
as user klipper."""
import json
import os
import sys
import tempfile

HREF = "/server/sleigh/page"
ENTRY = {
    "title": "Sleigh the Demons", "href": HREF, "target": "_self",
    # a snowflake drawn with lines
    "icon": ("M11,2H13V9.3L19.3,5.7L20.3,7.4L14,11L14,13L20.3,16.6L19.3,18.3"
             "L13,14.7V22H11V14.7L4.7,18.3L3.7,16.6L10,13L10,11L3.7,7.4"
             "L4.7,5.7L11,9.3V2Z"),
    "position": 95}


def path_of(config_dir):
    return os.path.join(config_dir, ".theme", "navi.json")


def read(path):
    """The list, [] when there is no file, None when it isn't ours to touch"""
    if os.path.islink(path):
        return None
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        return []
    except (OSError, ValueError):
        return None
    return data if isinstance(data, list) else None


def ours(e):
    return isinstance(e, dict) and str(e.get("href", "")).rstrip("/") == HREF


def write(path, data):
    d = os.path.dirname(path)
    os.makedirs(d, exist_ok=True)
    mode = os.stat(path).st_mode & 0o777 if os.path.exists(path) else 0o644
    fd, tmp = tempfile.mkstemp(dir=d, prefix=".navi-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except OSError:
        os.unlink(tmp)
        raise


def add(config_dir):
    path = path_of(config_dir)
    data = read(path)
    if data is None:
        return "left alone (not a JSON list)"
    if any(ours(e) for e in data):
        return "there already"
    write(path, data + [ENTRY])
    return "added"


def remove(config_dir):
    path = path_of(config_dir)
    data = read(path)
    rest = [e for e in data or [] if not ours(e)]
    if not data or len(rest) == len(data):
        return "nothing of ours"
    if rest:
        write(path, rest)
        return "removed"
    os.unlink(path)
    try:
        os.rmdir(os.path.dirname(path))
    except OSError:
        pass
    return "removed, the file was only ours"


def plugin_off(config_dir):
    """plugins.cfg is there and doesn't list this plugin"""
    try:
        with open(os.path.join(config_dir, "plugins.cfg")) as f:
            return not any(ln.strip().startswith("[include") and
                           "/sleigh/plugi" in ln for ln in f)
    except OSError:
        return False


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] != "remove":
        sys.exit("usage: navi.py remove CONFIG_DIR")
    print("sleigh: Mainsail menu: " + remove(sys.argv[2]))
