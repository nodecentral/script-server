"""Import from Gitea (scripts/import_from_gitea.py) 5.4.0: cross-repo clashes are reported and not
copied - a file another imported repo ships, a file the image ships, a runner name already in use -
and OLDER files are only copied with allow_older. From 2026-12-21: a stale ss_finance_management
replaced 236 newer files of the two repos it had been split into."""
import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.insert(0, os.path.join(REPO, 'scripts', 'shared'))
sys.path.insert(0, os.path.join(REPO, 'scripts'))

import import_from_gitea as ifg  # noqa: E402


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        f.write(text)


def read(path):
    with open(path, encoding='utf-8') as f:
        return f.read()


def runner(name, version):
    return json.dumps({'_version': version, 'name': name, 'script_path': 'x.py'})


class SyncCategoryTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.clone = os.path.join(self.tmp, 'clone')
        self.dest = os.path.join(self.tmp, 'dest')
        self.defaults = os.path.join(self.tmp, 'defaults')
        os.makedirs(self.dest)
        os.makedirs(self.defaults)
        patches = [mock.patch.object(ifg, 'DEFAULTS_ROOT', self.defaults),
                   mock.patch.object(ifg, 'PLATFORM_MANIFEST', os.path.join(self.defaults, 'PLATFORM_FILES'))]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(shutil.rmtree, self.tmp)

    def sync(self, category, previous=(), others=None, apply=True, **kwargs):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            result = ifg.sync_category(self.clone, category, self.dest, category + '/', apply,
                                       list(previous), others or {}, **kwargs)
        self.output = out.getvalue()
        return result

    def test_file_another_repo_ships_is_a_clash_and_not_copied(self):
        write(os.path.join(self.clone, 'scripts', 'portfolio.py'), '# Version: 3.8.0\nold\n')
        write(os.path.join(self.dest, 'portfolio.py'), '# Version: 3.9.0\nnew\n')
        recorded, counts, _ = self.sync('scripts', others={'portfolio.py': 'claude/ss_investment_management'})
        self.assertEqual(counts, {'CLASH': 1})
        self.assertIn('also shipped by claude/ss_investment_management', self.output)
        self.assertIn('new', read(os.path.join(self.dest, 'portfolio.py')))
        self.assertEqual(recorded, [], 'a clashing file it never owned must not be recorded as this repo\'s')

    def test_clash_is_reported_even_when_newer(self):
        write(os.path.join(self.clone, 'scripts', 'a.py'), '# Version: 2.0.0\nmine\n')
        write(os.path.join(self.dest, 'a.py'), '# Version: 1.0.0\ntheirs\n')
        _, counts, _ = self.sync('scripts', others={'a.py': 'o/other'})
        self.assertEqual(counts, {'CLASH': 1})
        self.assertIn('theirs', read(os.path.join(self.dest, 'a.py')))

    def test_identical_shared_copy_is_still_fine(self):
        write(os.path.join(self.clone, 'scripts', 'a.py'), '# Version: 1.0.0\nsame\n')
        write(os.path.join(self.dest, 'a.py'), '# Version: 1.0.0\nsame\n')
        recorded, counts, _ = self.sync('scripts', others={'a.py': 'o/other'})
        self.assertEqual(counts, {'SAME': 1})
        self.assertIn('identical copy also shipped by o/other', self.output)
        self.assertEqual(recorded, ['a.py'])

    def test_take_over_copies_and_reports_it(self):
        write(os.path.join(self.clone, 'scripts', 'a.py'), '# Version: 2.0.0\nmine\n')
        write(os.path.join(self.dest, 'a.py'), '# Version: 1.0.0\ntheirs\n')
        recorded, counts, taken = self.sync('scripts', others={'a.py': 'o/old'}, take_over_from='o/old')
        self.assertEqual(counts, {'TAKEOVER': 1})
        self.assertEqual(taken, ['a.py'])
        self.assertEqual(recorded, ['a.py'])
        self.assertIn('mine', read(os.path.join(self.dest, 'a.py')))

    def test_take_over_only_from_the_named_repo(self):
        write(os.path.join(self.clone, 'scripts', 'a.py'), '# Version: 2.0.0\nmine\n')
        write(os.path.join(self.dest, 'a.py'), '# Version: 1.0.0\ntheirs\n')
        _, counts, taken = self.sync('scripts', others={'a.py': 'o/third'}, take_over_from='o/old')
        self.assertEqual(counts, {'CLASH': 1})
        self.assertEqual(taken, [])

    def test_older_is_not_copied_without_allow_older(self):
        write(os.path.join(self.clone, 'scripts', 'a.py'), '# Version: 1.0.0\nold\n')
        write(os.path.join(self.dest, 'a.py'), '# Version: 1.1.0\nnew\n')
        recorded, counts, _ = self.sync('scripts', previous=['a.py'])
        self.assertEqual(counts, {'OLDER': 1})
        self.assertIn('NOT copied', self.output)
        self.assertIn('new', read(os.path.join(self.dest, 'a.py')))
        self.assertEqual(recorded, ['a.py'], 'still this repo\'s file, just not downgraded')

    def test_allow_older_copies(self):
        write(os.path.join(self.clone, 'scripts', 'a.py'), '# Version: 1.0.0\nold\n')
        write(os.path.join(self.dest, 'a.py'), '# Version: 1.1.0\nnew\n')
        _, counts, _ = self.sync('scripts', previous=['a.py'], allow_older=True)
        self.assertEqual(counts, {'OLDER': 1})
        self.assertIn('old', read(os.path.join(self.dest, 'a.py')))

    def test_file_the_image_ships_is_a_clash(self):
        write(os.path.join(self.defaults, 'scripts', 'backup.py'), '# Version: 1.0.0\nimage\n')
        write(os.path.join(self.dest, 'backup.py'), '# Version: 1.0.0\nimage\n')
        write(os.path.join(self.clone, 'scripts', 'backup.py'), '# Version: 9.0.0\nmine\n')
        _, counts, _ = self.sync('scripts')
        self.assertEqual(counts, {'CLASH': 1})
        self.assertIn('Script-Server itself ships this file', self.output)
        self.assertIn('image', read(os.path.join(self.dest, 'backup.py')))

    def test_runner_name_used_by_another_file_is_a_clash(self):
        write(os.path.join(self.dest, 'portfolio_prices.json'), runner('Portfolio Prices', '3.9.0'))
        write(os.path.join(self.clone, 'runners', 'finance_prices.json'), runner('Portfolio Prices', '1.0.0'))
        recorded, counts, _ = self.sync('runners', others={'portfolio_prices.json': 'o/investment'})
        self.assertEqual(counts, {'CLASH': 1})
        self.assertIn('runner name "Portfolio Prices" is already used by portfolio_prices.json (o/investment)',
                      self.output)
        self.assertFalse(os.path.exists(os.path.join(self.dest, 'finance_prices.json')))
        self.assertEqual(recorded, [])

    def test_runner_name_from_file_name_when_no_name(self):
        write(os.path.join(self.dest, 'sub', 'hello.json'), json.dumps({'script_path': 'h.py'}))
        write(os.path.join(self.clone, 'runners', 'other.json'), runner('hello', '1.0.0'))
        _, counts, _ = self.sync('runners')
        self.assertEqual(counts, {'CLASH': 1})
        self.assertIn('not imported from Gitea', self.output)

    def test_runner_name_twice_in_one_repo(self):
        write(os.path.join(self.clone, 'runners', 'a.json'), runner('Same', '1.0.0'))
        write(os.path.join(self.clone, 'runners', 'b.json'), runner('Same', '1.0.0'))
        _, counts, _ = self.sync('runners')
        self.assertEqual(counts, {'NEW': 1, 'CLASH': 1})
        self.assertIn('also used by a.json in this repo', self.output)

    def test_own_runner_update_and_rename_are_not_clashes(self):
        write(os.path.join(self.dest, 'a.json'), runner('A', '1.0.0'))
        write(os.path.join(self.dest, 'old_b.json'), runner('B', '1.0.0'))
        write(os.path.join(self.clone, 'runners', 'a.json'), runner('A', '1.1.0'))
        write(os.path.join(self.clone, 'runners', 'b.json'), runner('B', '1.1.0'))
        _, counts, _ = self.sync('runners', previous=['a.json', 'old_b.json'])
        self.assertEqual(counts, {'UPDATE': 1, 'NEW': 1, 'REMOVED': 1})
        self.assertFalse(os.path.exists(os.path.join(self.dest, 'old_b.json')))

    def test_dry_run_reports_clash_and_copies_nothing(self):
        write(os.path.join(self.clone, 'scripts', 'a.py'), '# Version: 2.0.0\nmine\n')
        write(os.path.join(self.clone, 'scripts', 'b.py'), '# Version: 1.0.0\nnew\n')
        write(os.path.join(self.dest, 'a.py'), '# Version: 1.0.0\ntheirs\n')
        _, counts, _ = self.sync('scripts', others={'a.py': 'o/other'}, apply=False)
        self.assertEqual(counts, {'CLASH': 1, 'NEW': 1})
        self.assertFalse(os.path.exists(os.path.join(self.dest, 'b.py')))
        self.assertLess(self.output.index('CLASH  '), self.output.index('NEW  '), 'clashes are listed first')


class StateTest(unittest.TestCase):
    STATE = {
        'http://g|claude|ss_finance_management': {'scripts': ['a.py', 'b.py'], 'runners': ['a.json']},
        'http://g|claude|ss_banking_management': {'scripts': ['c.py'], 'runners': []},
    }

    def test_imported_sources(self):
        self.assertEqual(set(ifg.imported_sources(self.STATE)),
                         {'claude/ss_finance_management', 'claude/ss_banking_management'})

    def test_release_files_takes_files_out_of_the_other_record(self):
        state = json.loads(json.dumps(self.STATE))
        ifg.release_files(state, 'http://g|claude|ss_finance_management', 'scripts', ['a.py'])
        self.assertEqual(state['http://g|claude|ss_finance_management']['scripts'], ['b.py'])
        self.assertEqual(state['http://g|claude|ss_finance_management']['runners'], ['a.json'])

    def test_summary_lists_clashes_first(self):
        self.assertEqual(ifg.STATUS_ORDER[0], 'CLASH')
        self.assertEqual(set(ifg.STATUS_ORDER), set(ifg.SUMMARY_LABELS))


class RunnerTest(unittest.TestCase):
    def test_runner_has_the_new_fields(self):
        with open(os.path.join(REPO, 'conf', 'runners', 'import_from_gitea.json'), encoding='utf-8') as f:
            config = json.load(f)
        params = {p['name']: p for p in config['parameters']}
        self.assertEqual(params['take_over_from']['default'], ifg.NO_TAKEOVER)
        self.assertIn('|| echo', params['take_over_from']['values']['script'])
        self.assertTrue(params['allow_older']['no_value'])


if __name__ == '__main__':
    unittest.main()
