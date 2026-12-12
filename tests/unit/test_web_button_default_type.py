"""The shared <Button> component must default to type="button".

Found 2026-12-03: components/ui.tsx rendered <Button> without a type
attribute, so any <Button> placed inside a <form> defaulted to
type="submit" and submitted the form on click — a classic accidental-submit
defect for buttons meant to cancel, toggle, or open dialogs. The component
now renders type="button" by default; consumers opt into submission with an
explicit type="submit" prop (spread after the default, so it wins).
Verified: no <form> in the app contains a <Button> without an explicit type,
so the default change alters no current submit behavior.
"""
from __future__ import annotations

import re
import unittest
from pathlib import Path

UI = Path(__file__).resolve().parents[2] / "apps/web/src/components/ui.tsx"


class TestButtonDefaultType(unittest.TestCase):
    def test_button_component_defaults_to_type_button(self):
        src = UI.read_text()
        # The shared Button's opening tag carries type="button" before {...rest}
        self.assertRegex(src, re.compile(r'<button type="button" className=\{`btn btn-\$\{variant\}`\} \{\.\.\.rest\}'))

    def test_rest_spread_after_default_allows_override(self):
        src = UI.read_text()
        tag = next(l for l in src.splitlines() if "btn btn-" in l and "<button" in l)
        self.assertLess(tag.index('type="button"'), tag.index("{...rest}"))


if __name__ == "__main__":
    unittest.main()
