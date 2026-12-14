"""Settings > Customisation (3.3.0): generated theme.css, app icon, manifest, category editing."""
import base64
import json
import os
import struct
import tempfile
import unittest
import zlib

from config.category_service import CategoryService, InvalidCategoriesException
from features import customisation
from features.customisation import AppearanceService, InvalidCustomisationException, generate_theme_css


def png(size):
    """A real, minimal size x size PNG."""
    def chunk(kind, data):
        return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data) & 0xffffffff)

    raw = b''.join(b'\x00' + b'\x00\x00\x00' * size for _ in range(size))
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', size, size, 8, 2, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(raw)) + chunk(b'IEND', b''))


def icons():
    return {str(size): 'data:image/png;base64,' + base64.b64encode(png(size)).decode() for size in customisation.ICON_SIZES}


class ThemeCssTest(unittest.TestCase):
    def test_default_is_indigo_light(self):
        css = generate_theme_css({})
        self.assertIn('--primary-color: #3F51B5;', css)
        self.assertIn('--primary-color-dark-color: #283593;', css)
        self.assertIn('text_color_yellow', css)   # light mode keeps the readable terminal colours
        self.assertIn(customisation.GENERATED_MARKER, css)

    def test_every_preset_generates(self):
        for preset in customisation.PRESET_IDS:
            for mode in ('light', 'dark', 'auto'):
                css = generate_theme_css({'colour': preset, 'mode': mode})
                self.assertIn('--primary-color:', css)

    def test_light_colour_gets_dark_text(self):
        css = generate_theme_css({'colour': 'amber'})
        self.assertIn('--font-on-primary-color-main: rgba(0, 0, 0, 0.87);', css)

    def test_dark_colour_gets_white_text(self):
        css = generate_theme_css({'colour': 'indigo'})
        self.assertIn('--font-on-primary-color-main: rgba(255, 255, 255, 0.87);', css)

    def test_dark_mode(self):
        css = generate_theme_css({'mode': 'dark'})
        self.assertIn('--background-color: #242424;', css)
        self.assertNotIn('text_color_yellow', css)

    def test_auto_mode_has_both_palettes(self):
        css = generate_theme_css({'mode': 'auto'})
        media = css.index('@media (prefers-color-scheme: dark)')
        light_part, dark_part = css[:media], css[media:]

        self.assertIn('--primary-color: #3F51B5;', light_part)
        self.assertNotIn('--background-color: #242424;', light_part)
        self.assertIn('color-scheme: light dark;', light_part)
        self.assertIn('--background-color: #242424;', dark_part)
        self.assertIn('color-scheme: dark;', dark_part)
        self.assertIn('automatic light/dark mode', css)

    def test_auto_mode_light_terminal_colours_only_when_light(self):
        css = generate_theme_css({'mode': 'auto'})
        light_only = css.index('@media not all and (prefers-color-scheme: dark)')
        self.assertLess(light_only, css.index('text_color_yellow'))
        self.assertEqual(css.count('{'), css.count('}'))

    def test_light_and_dark_set_color_scheme(self):
        self.assertIn('color-scheme: light;', generate_theme_css({'mode': 'light'}))
        self.assertIn('color-scheme: dark;', generate_theme_css({'mode': 'dark'}))

    def test_custom_colour(self):
        css = generate_theme_css({'colour': 'custom', 'custom_colour': '#00aa55'})
        self.assertIn('--primary-color: #00AA55;', css)

    def test_plain_banner(self):
        css = generate_theme_css({'banner': 'plain'})
        self.assertIn('--script-header-background: #E8EAF6;', css)

    def test_invalid(self):
        for bad in ({'colour': 'pink'}, {'colour': 'custom', 'custom_colour': 'red'}, {'mode': 'dim'},
                    {'banner': 'photo'}, {'app_icon': {'background': 'blue'}}):
            self.assertRaises(InvalidCustomisationException, generate_theme_css, bad)


class AppearanceServiceTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.conf = self.temp.name
        self.shipped = os.path.join(self.conf, 'shipped.css')
        with open(self.shipped, 'w') as f:
            f.write('/* shipped */')
        self.service = AppearanceService(self.conf, self.shipped)

    def tearDown(self):
        self.temp.cleanup()

    def theme_path(self, name='theme.css'):
        return os.path.join(self.conf, 'theme', name)

    def write_theme(self, content):
        os.makedirs(os.path.dirname(self.theme_path()), exist_ok=True)
        with open(self.theme_path(), 'w') as f:
            f.write(content)

    def test_states(self):
        self.assertEqual('none', self.service.theme_state())
        self.write_theme('/* shipped */')
        self.assertEqual('shipped', self.service.theme_state())
        self.write_theme('html:root { --primary-color: red; }')
        self.assertEqual('hand-edited', self.service.theme_state())
        self.service.save_theme({'colour': 'green'})
        self.assertEqual('generated', self.service.theme_state())

    def test_save_theme_keeps_backup_and_settings(self):
        self.write_theme('my own css')
        self.service.save_theme({'colour': 'rose', 'mode': 'dark'})

        with open(self.theme_path('theme.css.bak')) as f:
            self.assertEqual('my own css', f.read())
        with open(self.theme_path()) as f:
            self.assertIn('Rose, dark mode', f.read())
        self.assertEqual('rose', self.service.read_settings()['colour'])
        self.assertEqual('dark', self.service.describe()['settings']['mode'])

    def test_save_app_icon(self):
        self.assertFalse(self.service.has_custom_icon())
        self.service.save_app({'app_name': 'NAS scripts', 'standalone': True,
                               'app_icon': {'icon': 'home', 'background': '#112233', 'foreground': '#ffffff'}},
                              icons())
        self.assertTrue(self.service.has_custom_icon())
        settings = self.service.read_settings()
        self.assertEqual('NAS scripts', settings['app_name'])
        self.assertEqual('#112233', settings['app_icon']['background'])

        manifest = self.service.manifest('Server title')
        self.assertEqual('NAS scripts', manifest['name'])
        self.assertEqual('standalone', manifest['display'])

        self.service.reset_app_icon()
        self.assertFalse(self.service.has_custom_icon())

    def test_icon_checks(self):
        wrong_size = icons()
        wrong_size['180'] = 'data:image/png;base64,' + base64.b64encode(png(64)).decode()
        not_png = icons()
        not_png['32'] = 'data:image/png;base64,' + base64.b64encode(b'GIF89a....').decode()
        for bad in (wrong_size, not_png, {'32': icons()['32']}):
            self.assertRaises(InvalidCustomisationException, self.service.save_app, {}, bad)
        self.assertFalse(self.service.has_custom_icon())

    def test_manifest_defaults_to_server_title(self):
        manifest = self.service.manifest('Home NAS')
        self.assertEqual('Home NAS', manifest['name'])
        self.assertEqual('browser', manifest['display'])
        self.assertEqual('#3F51B5', manifest['theme_color'])

    def test_save_theme_does_not_touch_app_settings(self):
        self.service.save_app({'app_name': 'Kept'}, None)
        self.service.save_theme({'colour': 'blue'})
        self.assertEqual('Kept', self.service.read_settings()['app_name'])


class CategoryAdminTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.temp.name, 'categories.json')
        with open(self.path, 'w') as f:
            json.dump({'_comment': 'keep me', 'default_icon': 'label',
                       'uncategorised': {'name': 'Uncategorised', 'icon': 'label_outline'},
                       'categories': [{'name': 'Finance', 'icon': '£'}, {'name': 'Energy', 'icon': 'label'},
                                      {'name': 'Spare', 'icon': 'label'}]}, f)
        defaults = os.path.join(self.temp.name, 'image.json')
        with open(defaults, 'w') as f:
            json.dump({'categories': [{'name': 'Energy', 'icon': 'flash_on'}]}, f)
        self.service = CategoryService(self.temp.name, defaults)
        self.usage = {'finance': ['Budget'], 'energy': ['Tariffs', 'Meter']}

    def tearDown(self):
        self.temp.cleanup()

    def read(self):
        with open(self.path) as f:
            return json.load(f)

    def test_admin_view(self):
        view = self.service.admin_view(['Finance', 'Energy'], self.usage)
        energy = view['categories'][1]
        self.assertEqual(['Meter', 'Tariffs'], energy['scripts'])
        self.assertEqual('flash_on', energy['imageIcon'])
        self.assertEqual('label', view['defaultIcon'])

    def test_reorder_and_change_icon(self):
        self.service.save_admin([{'name': 'Energy', 'icon': 'flash_on'}, {'name': 'Finance', 'icon': '£'},
                                 {'name': 'Spare', 'icon': 'label'}], self.usage)
        content = self.read()
        self.assertEqual(['Energy', 'Finance', 'Spare'], [c['name'] for c in content['categories']])
        self.assertEqual('flash_on', content['categories'][0]['icon'])
        self.assertEqual('keep me', content['_comment'])
        self.assertTrue(os.path.exists(self.path + '.bak'))

    def test_add_and_remove_unused(self):
        self.service.save_admin([{'name': 'Finance', 'icon': '£'}, {'name': 'Energy', 'icon': 'label'},
                                 {'name': 'Garden', 'icon': 'local_florist'}], self.usage)
        self.assertEqual(['Finance', 'Energy', 'Garden'], [c['name'] for c in self.read()['categories']])

    def test_refuses_removing_used(self):
        with self.assertRaisesRegex(InvalidCategoriesException, 'Energy is used by 2'):
            self.service.save_admin([{'name': 'Finance', 'icon': '£'}], self.usage)
        self.assertEqual(3, len(self.read()['categories']))

    def test_refuses_bad_entries(self):
        for bad in ([{'name': 'Finance', 'icon': 'not_an_icon_xyz'}],
                    [{'name': 'Finance', 'icon': 'text'}],
                    [{'name': 'Finance', 'icon': '£'}, {'name': 'finance', 'icon': '£'}],
                    [{'name': '', 'icon': '£'}],
                    [{'name': 'Uncategorised', 'icon': 'label'}]):
            entries = bad + [{'name': 'Energy', 'icon': 'label'}]
            self.assertRaises(InvalidCategoriesException, self.service.save_admin, entries, self.usage)

    def test_uncategorised_icon(self):
        self.service.save_admin([{'name': 'Finance', 'icon': '£'}, {'name': 'Energy', 'icon': 'label'}],
                                self.usage, 'help_outline')
        self.assertEqual('help_outline', self.read()['uncategorised']['icon'])
