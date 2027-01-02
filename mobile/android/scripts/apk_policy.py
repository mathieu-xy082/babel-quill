"""Check privacy policy in the decoded manifest and backup XML of the APK."""

import argparse
from xml.etree import ElementTree as ET

ANDROID = "{http://schemas.android.com/apk/res/android}"
PACKAGE = "org.babelquill.mobile"
RECEIVER_PERMISSION = f"{PACKAGE}.DYNAMIC_RECEIVER_NOT_EXPORTED_PERMISSION"
REQUESTED_PERMISSIONS = {
    RECEIVER_PERMISSION,
    "android.permission.FOREGROUND_SERVICE",
    "android.permission.FOREGROUND_SERVICE_SPECIAL_USE",
    "android.permission.POST_NOTIFICATIONS",
}
BACKUP_DOMAINS = {
    "root",
    "file",
    "database",
    "sharedpref",
    "external",
    "device_root",
    "device_file",
    "device_database",
    "device_sharedpref",
}


def verify_permissions(manifest: ET.Element) -> None:
    if manifest.tag != "manifest" or manifest.get("package") != PACKAGE:
        raise ValueError(f"Expected a manifest for {PACKAGE}")

    declarations = []
    requests = []
    for node in manifest:
        if not node.tag.startswith(("permission", "uses-permission")):
            continue
        name = node.get(ANDROID + "name")
        if node.tag == "permission" and name == RECEIVER_PERMISSION:
            if node.get(ANDROID + "protectionLevel") not in {"0x2", "signature"}:
                raise ValueError(f"{name} must have signature protection")
            declarations.append(name)
        elif node.tag == "uses-permission" and name in REQUESTED_PERMISSIONS:
            if set(node.attrib) != {ANDROID + "name"}:
                raise ValueError(f"Unexpected attributes on APK permission {name}")
            requests.append(name)
        else:
            raise ValueError(f"Unexpected APK permission: <{node.tag}> {name!r}")
    if declarations != [RECEIVER_PERMISSION] or sorted(requests) != sorted(REQUESTED_PERMISSIONS):
        raise ValueError("Missing or duplicate APK permissions")


def verify_services(manifest: ET.Element) -> None:
    services = manifest.findall("application/service")
    if len(services) != 1:
        raise ValueError("Expected exactly one private translation service")
    service = services[0]
    if (
        service.get(ANDROID + "name")
        not in (".TranslationService", f"{PACKAGE}.TranslationService")
        or service.get(ANDROID + "exported") != "false"
        or service.get(ANDROID + "foregroundServiceType") not in {"specialUse", "0x40000000"}
        or any(service.get(ANDROID + key) is not None for key in ("process", "isolatedProcess"))
        or len(service) != 1
    ):
        raise ValueError("Translation service must be internal, same process and specialUse only")
    prop = service[0]
    if (
        prop.tag != "property"
        or prop.get(ANDROID + "name") != "android.app.PROPERTY_SPECIAL_USE_FGS_SUBTYPE"
        or prop.get(ANDROID + "value") != "user_initiated_offline_text_translation"
    ):
        raise ValueError("Missing or unexpected translation service subtype")


def verify_backup(manifest: ET.Element, rules: ET.Element, rules_ref: str) -> None:
    application = manifest.find("application")
    if application is None or application.get(ANDROID + "allowBackup") != "false":
        raise ValueError("Packaged manifest must set android:allowBackup=false")
    if not rules_ref or application.get(ANDROID + "dataExtractionRules") != rules_ref:
        raise ValueError("android:dataExtractionRules must reference the checked resource")

    if rules.tag != "data-extraction-rules" or sorted(child.tag for child in rules) != [
        "cloud-backup",
        "device-transfer",
    ]:
        raise ValueError("Expected exactly one cloud-backup and one device-transfer section")
    for section in rules:
        domains = []
        for entry in section:
            domain = entry.get("domain", "")
            if entry.tag != "exclude" or entry.get("path") != "." or domain not in BACKUP_DOMAINS:
                raise ValueError(f"Invalid backup exclusion in {section.tag}: {entry.attrib}")
            domains.append(domain)
        if set(domains) != BACKUP_DOMAINS or len(domains) != len(BACKUP_DOMAINS):
            missing = ", ".join(sorted(BACKUP_DOMAINS - set(domains))) or "none"
            raise ValueError(
                f"Incomplete or duplicate exclusions in {section.tag}; missing: {missing}"
            )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest")
    parser.add_argument("rules")
    parser.add_argument("rules_ref")
    args = parser.parse_args()
    try:
        manifest = ET.parse(args.manifest).getroot()
        verify_permissions(manifest)
        verify_services(manifest)
        verify_backup(manifest, ET.parse(args.rules).getroot(), args.rules_ref)
    except (ValueError, ET.ParseError, OSError) as exc:
        parser.exit(1, f"APK privacy check failed: {exc}\n")
    print(f"APK permissions: {', '.join(sorted(REQUESTED_PERMISSIONS))}")
    print("APK service: private translation, specialUse only")
    print(
        f"APK backup: disabled; {len(BACKUP_DOMAINS)} domains excluded in cloud and device transfer"
    )


if __name__ == "__main__":
    main()
