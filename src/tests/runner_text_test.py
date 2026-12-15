"""3.6.0: a runner's top stays short. One-line summary, at most a short description; anything
longer goes in its guide ("help"), which opens over the form."""
import json
import os
import unittest

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
RUNNERS = os.path.join(REPO, 'conf', 'runners')
MAX_SUMMARY = 120
MAX_DESCRIPTION = 200


def runners():
    for name in sorted(os.listdir(RUNNERS)):
        if name.endswith('.json'):
            with open(os.path.join(RUNNERS, name), encoding='utf-8') as f:
                yield name, json.load(f)


class RunnerTextTest(unittest.TestCase):
    def test_summary_and_short_description(self):
        for name, runner in runners():
            with self.subTest(name):
                summary = runner.get('summary') or ''
                self.assertTrue(summary, 'needs a one-line summary')
                self.assertLessEqual(len(summary), MAX_SUMMARY)
                self.assertLessEqual(len(runner.get('description') or ''), MAX_DESCRIPTION,
                                     'move the detail into its guide (help)')

    def test_guides_exist(self):
        for name, runner in runners():
            if not runner.get('help'):
                continue
            with self.subTest(name):
                path = os.path.join(REPO, 'scripts', runner['help'])
                self.assertTrue(os.path.isfile(path), runner['help'])

    def test_tools_and_settings_have_a_guide(self):
        for name, runner in runners():
            if runner.get('placement') == 'settings' or str(runner.get('group', '')).startswith('Tools'):
                with self.subTest(name):
                    self.assertTrue(runner.get('help'))


if __name__ == '__main__':
    unittest.main()
