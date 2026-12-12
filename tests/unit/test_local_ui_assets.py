"""Packaged UI delivery preserves dependency boundaries and catalog metadata."""
from html.parser import HTMLParser
import json
import re
import unittest

from towr.adapters._local_ui_page import PAGE, UI_ASSET_PATHS, read_ui_asset
from towr.domain.talent_catalog import TALENT_DEFINITIONS


class PageAssets(HTMLParser):
    def __init__(self):
        super().__init__()
        self.scripts = []
        self.styles = []
        self.inline_styles = 0

    def handle_starttag(self, tag, attributes):
        attributes = dict(attributes)
        if tag == 'script':
            self.scripts.append(attributes)
        elif tag == 'link' and attributes.get('rel') == 'stylesheet':
            self.styles.append(attributes['href'])
        elif tag == 'style':
            self.inline_styles += 1


class LocalUiAssetsTests(unittest.TestCase):
    def test_real_html_uses_early_theme_and_one_atomic_classic_application_script(self):
        page = PageAssets()
        page.feed(PAGE)
        self.assertEqual(page.scripts, [dict(src='/assets/theme-init.js'), dict(src='/assets/ui.js')])
        self.assertEqual(page.styles, ['/assets/ui.css'])
        self.assertEqual(page.inline_styles, 0)
        self.assertLess(PAGE.index('/assets/theme-init.js'), PAGE.index('/assets/ui.css'))
        self.assertLess(PAGE.index('</main>'), PAGE.index('/assets/ui.js'))
        for path in UI_ASSET_PATHS:
            body, media_type = read_ui_asset(path)
            self.assertTrue(body)
            self.assertIn('charset=utf-8', media_type)

    def test_served_inventory_uses_current_domain_talent_metadata(self):
        script = read_ui_asset('/assets/ui.js')[0].decode('utf-8')
        self.assertNotIn('__TALENT_METADATA__', script)
        metadata = json.loads(re.search(r'const talentMetadata=(.*?);\n', script).group(1))
        self.assertEqual(tuple(metadata), tuple(entry.id.value for entry in TALENT_DEFINITIONS))
        for entry in TALENT_DEFINITIONS:
            self.assertEqual(metadata[entry.id.value]['name'], entry.name)
            self.assertEqual(metadata[entry.id.value]['page'], entry.page)
        for talent in ('longbeard','vouch_for_them'):
            self.assertTrue(metadata[talent]['generated_executable'])
            self.assertIsNone(metadata[talent]['generated_order'])

    def test_resource_loader_only_accepts_exact_public_asset_names(self):
        for path in ('/assets/default-request.json', '/assets/base.js', '/assets/../local_ui.py',
                '/assets/%2e%2e/local_ui.py', '/assets/ui.js?other=1', '/assets/UI.js', '/api/request'):
            with self.subTest(path=path):
                self.assertIsNone(read_ui_asset(path))
