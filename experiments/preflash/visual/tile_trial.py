"""Build a separate Settings discovery manifest for the existing Pixel Tweaks activity."""
from pathlib import Path
import argparse
import xml.etree.ElementTree as ET

BASE = Path(__file__).resolve().parents[3] / "rom/tweaks/AndroidManifest.xml"
NS = "http://schemas.android.com/apk/res/android"
ET.register_namespace("android", NS)
NAME = f"{{{NS}}}name"
VALUE = f"{{{NS}}}value"
ACTION = "com.android.settings.action.IA_SETTINGS"


def render(source):
    root = ET.fromstring(source)
    if root.get("package") != "dev.coloros.panther.tweaks":
        raise ValueError("Unexpected package")
    activities = [x for x in root.findall("application/activity") if x.get(NAME) == ".MainActivity"]
    if len(activities) != 1 or activities[0].get(f"{{{NS}}}exported") != "true":
        raise ValueError("Expected one exported MainActivity")
    activity = activities[0]
    if activity.findall("meta-data") or any(x.get(NAME) == ACTION for x in activity.iter("action")):
        raise ValueError("Review existing Settings metadata")
    discovery = ET.SubElement(activity, "intent-filter")
    ET.SubElement(discovery, "action", {NAME: ACTION})
    ET.SubElement(discovery, "category", {NAME: "android.intent.category.DEFAULT"})
    for suffix, value in (("category", "com.android.settings.category.ia.system"),
                          ("title", "Pixel Tweaks")):
        ET.SubElement(activity, "meta-data", {NAME: "com.android.settings." + suffix, VALUE: value})
    ET.indent(root)
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = render(BASE.read_bytes())
    with args.output.open("xb") as stream:
        stream.write(result)
