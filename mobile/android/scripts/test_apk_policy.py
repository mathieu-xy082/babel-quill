"""Regression fixtures for the XML decoded from the packaged APK."""

import unittest
from xml.etree import ElementTree as ET

from apk_policy import verify_backup, verify_permissions

ANDROID_NS = "http://schemas.android.com/apk/res/android"
RECEIVER = "org.babelquill.mobile.DYNAMIC_RECEIVER_NOT_EXPORTED_PERMISSION"
DOMAINS = (
    "root",
    "file",
    "database",
    "sharedpref",
    "external",
    "device_root",
    "device_file",
    "device_database",
    "device_sharedpref",
)


def manifest(extra="", protection="0x2", allow_backup="false", requested=RECEIVER):
    return ET.fromstring(f"""
        <manifest xmlns:android="{ANDROID_NS}" package="org.babelquill.mobile">
            <permission android:name="{RECEIVER}" android:protectionLevel="{protection}" />
            <uses-permission android:name="{requested}" />
            {extra}
            <application android:allowBackup="{allow_backup}"
                         android:dataExtractionRules="@ref/0x7f0b0000">
                <receiver android:permission="android.permission.DUMP" />
            </application>
        </manifest>
    """)


def rules(cloud=DOMAINS, transfer=DOMAINS):
    def exclusions(domains):
        return "".join(f'<exclude domain="{domain}" path="." />' for domain in domains)

    return ET.fromstring(f"""
        <data-extraction-rules>
            <cloud-backup>{exclusions(cloud)}</cloud-backup>
            <device-transfer>{exclusions(transfer)}</device-transfer>
        </data-extraction-rules>
    """)


class PermissionsTest(unittest.TestCase):
    def test_accepts_only_androidx_signature_permission(self):
        verify_permissions(manifest())

    def test_rejects_unexpected_requested_permissions(self):
        for name in ("INTERNET", "READ_MEDIA_IMAGES", "POST_NOTIFICATIONS"):
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, name):
                verify_permissions(
                    manifest(extra=f'<uses-permission android:name="android.permission.{name}" />')
                )

    def test_rejects_sdk_scoped_permission(self):
        with self.assertRaisesRegex(ValueError, "READ_MEDIA_IMAGES"):
            verify_permissions(
                manifest(
                    extra="<uses-permission-sdk-23 "
                    'android:name="android.permission.READ_MEDIA_IMAGES" />'
                )
            )

    def test_rejects_unexpected_declared_permission(self):
        with self.assertRaisesRegex(ValueError, "org.example.NEW_PERMISSION"):
            verify_permissions(
                manifest(extra='<permission android:name="org.example.NEW_PERMISSION" />')
            )

    def test_rejects_androidx_permission_with_weaker_protection(self):
        with self.assertRaisesRegex(ValueError, "signature"):
            verify_permissions(manifest(protection="0x0"))

    def test_rejects_similar_name_in_another_namespace(self):
        with self.assertRaisesRegex(ValueError, "org.other"):
            verify_permissions(
                manifest(requested="org.other.DYNAMIC_RECEIVER_NOT_EXPORTED_PERMISSION")
            )


class BackupTest(unittest.TestCase):
    def test_accepts_exact_exclusions_and_disabled_backup(self):
        verify_backup(manifest(), rules(), "@ref/0x7f0b0000")

    def test_rejects_missing_domain_in_each_section(self):
        for section in ("cloud-backup", "device-transfer"):
            with self.subTest(section=section), self.assertRaisesRegex(ValueError, section):
                domains = DOMAINS[:-1]
                config = rules(**{"cloud" if section == "cloud-backup" else "transfer": domains})
                verify_backup(manifest(), config, "@ref/0x7f0b0000")

    def test_rejects_path_other_than_entire_domain(self):
        config = rules()
        first_exclusion = config.find("device-transfer/exclude")
        assert first_exclusion is not None
        first_exclusion.set("path", "partial")
        with self.assertRaisesRegex(ValueError, "device-transfer"):
            verify_backup(manifest(), config, "@ref/0x7f0b0000")

    def test_rejects_enabled_backup(self):
        with self.assertRaisesRegex(ValueError, "allowBackup"):
            verify_backup(manifest(allow_backup="true"), rules(), "@ref/0x7f0b0000")

    def test_rejects_manifest_pointing_to_other_rules(self):
        with self.assertRaisesRegex(ValueError, "dataExtractionRules"):
            verify_backup(manifest(), rules(), "@ref/0x7f0b0001")


if __name__ == "__main__":
    unittest.main()
