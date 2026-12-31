"""Build an isolated English source preview from pinned overlay inputs."""
import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[3]
SOURCE = ROOT / "rom/localization"
PKG = "com.nearme.instant.platform"
# Reviewed against the default strings in the staged Instant.apk using aapt2.
EDITS = {
    "abnormal_launch_msg_black_white_list": "Open this mini game?",
    "abnormal_launch_msg_freq_control": "Mini games have been opening frequently. Open this one?",
    "abnormal_launch_title_black_white_list": "Confirm launch",
    "abnormal_launch_title_freq_control": "Frequent launches detected",
    "account_title_login": "Please sign in",
    "account_title_logout": "Signed in",
    "ad_close": "Close",
    "added_to_blacklist": "Added to blocklist",
    "aiapp_menu_add_launcher": "Add to Home screen",
    "aiapp_menu_authority_management": "Manage permissions",
    "aiapp_menu_game_restart": "Restart mini game",
    "aiapp_menu_my_applet": "My mini apps",
    "aiapp_menu_text_add_page_favorite": "Add to favorites",
    "aiapp_menu_text_cancel_favorite": "Following",
    "aiapp_menu_text_favorite": "Follow",
    "eg_sdk_floating_bar_text_help": "Swipe in from the edge to show the floating shortcut",
    "eg_update_by_wlan_toast": "Quick Apps will update automatically over Wi-Fi",
    "exit_guide_message": "Add frequently used Quick Apps to your Home screen to open them directly next time.",
    "pull_up_app_manage": "Manage Quick App launches",
}


def preview():
    catalog = json.loads((SOURCE / "catalog.json").read_text())
    entry, = [e for e in catalog["entries"] if e["package"] == PKG]
    raw = (SOURCE / entry["source"] / "strings.xml").read_bytes()
    if hashlib.sha256(raw).hexdigest() != entry["xml_sha256"]:
        raise ValueError("Source changed, review against donor before continuing")
    doc = ET.fromstring(raw)
    for name, replacement in EDITS.items():
        node, = doc.findall(f"./string[@name='{name}']")
        if len(node) or "%" in node.text or node.text.startswith(("@", "?")):
            raise ValueError(name)
        node.text = '"' + replacement + '"'
    return ET.tostring(doc, encoding="utf-8", xml_declaration=True)


if __name__ == "__main__":
    import sys
    sys.stdout.buffer.write(preview())
