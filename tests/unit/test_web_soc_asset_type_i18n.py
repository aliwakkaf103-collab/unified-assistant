"""SOC asset-type dropdown options must be localized.

The register-asset form rendered raw API values (domain, ip_cidr, ...) as its
option labels while the rest of the screen localizes badges via SOC_LABEL_KEYS.
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCREEN = ROOT / "apps" / "web" / "src" / "screens" / "SocSecurityScreen.tsx"
TRANSLATIONS = ROOT / "apps" / "web" / "src" / "i18n" / "translations.ts"

KEYS = ["socAssetTypeDomain", "socAssetTypeIpCidr", "socAssetTypeService", "socAssetTypeCloudAccount", "socAssetTypeRepository"]


def test_no_raw_asset_type_option_labels():
    src = SCREEN.read_text(encoding="utf-8")
    for raw in ['>domain<', '>ip_cidr<', '>cloud_account<', '>repository<', '>service<']:
        assert raw not in src, f"raw option label {raw} still rendered"


def test_asset_type_keys_present_in_both_locales():
    t = TRANSLATIONS.read_text(encoding="utf-8")
    for k in KEYS:
        assert len(re.findall(rf"\b{k}:", t)) == 2, f"{k} must exist in ar and en"


def test_label_map_covers_asset_types():
    src = SCREEN.read_text(encoding="utf-8")
    for v in ["domain", "ip_cidr", "service", "cloud_account", "repository"]:
        assert f'{v}: "socAssetType' in src
