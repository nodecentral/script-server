"""visible_if (3.3.0): the rule evaluator, load-time checks, and what a hidden parameter means for a run."""
import json
import os
import unittest

from auth.authorization import Authorizer, ANY_USER, EmptyGroupProvider
from auth.user import User
from config.config_service import ConfigService
from execution.executor import build_command_args, _build_env_variables
from model import visibility
from model.external_model import config_to_external
from model.model_helper import InvalidValueException
from model.script_config import ParameterLoadException
from tests import test_utils
from tests.test_utils import create_script_param_config
from utils import file_utils

CASES_PATH = os.path.join(os.path.dirname(__file__), '..', '..',
                          'web-src', 'tests', 'unit', 'main-app', 'utils', 'visibility_cases.json')


class _Param:
    def __init__(self, name, visible_if=None):
        self.name = name
        self.visible_if = visible_if


class SharedCasesTest(unittest.TestCase):
    """The same JSON cases run in visibility_test.js, so the browser and the server agree."""

    @classmethod
    def setUpClass(cls):
        with open(CASES_PATH) as f:
            cls.cases = json.load(f)

    def test_rules(self):
        for case in self.cases['rules']:
            with self.subTest(case=case):
                self.assertEqual(case['visible'], visibility.evaluate(case['rule'], case['values']))

    def test_chains(self):
        for case in self.cases['chains']:
            with self.subTest(case=case):
                parameters = [_Param(p['name'], p.get('visible_if')) for p in case['parameters']]
                hidden = visibility.compute_hidden(parameters, lambda p: case['values'].get(p.name))
                self.assertEqual(sorted(case['hidden']), sorted(hidden))


def _list(name, values, **kwargs):
    config = create_script_param_config(name, type='list', allowed_values=values)
    config.update(kwargs)
    return config


def _text(name, **kwargs):
    config = create_script_param_config(name)
    config.update(kwargs)
    return config


class ConfigModelVisibilityTest(unittest.TestCase):
    def setUp(self):
        super().setUp()
        test_utils.setup()

    def tearDown(self):
        super().tearDown()
        test_utils.cleanup()

    def _model(self, parameters, values=None):
        return test_utils.create_config_model('conf_x', parameters=parameters, parameter_values=values)

    def _backup_parameters(self):
        return [
            _list('action', ['backup', 'restore'], required=True),
            _list('dest', ['nas', 'usb'], required=True, visible_if={'action': 'backup'}),
            _text('folder', required=True, param='--folder', visible_if={'dest': 'nas'}),
            _text('note', param='--note', default='hello', visible_if={'action': 'restore'}),
        ]

    def test_hidden_required_does_not_block(self):
        model = self._model(self._backup_parameters(), {'action': 'restore'})
        self.assertEqual(['dest', 'folder'], model.hidden_parameter_names())

    def test_visible_required_still_blocks(self):
        with self.assertRaises(InvalidValueException) as ctx:
            self._model(self._backup_parameters(), {'action': 'backup', 'dest': 'nas'})
        self.assertEqual('folder', ctx.exception.param_name)

    def test_hidden_values_are_dropped(self):
        model = self._model(self._backup_parameters(),
                            {'action': 'restore', 'dest': 'nas', 'folder': '/x', 'note': 'n'})
        self.assertIsNone(model.parameter_values['dest'].user_value)
        self.assertIsNone(model.parameter_values['folder'].user_value)
        self.assertEqual('n', model.parameter_values['note'].user_value)

    def test_hidden_values_are_not_passed_to_the_script(self):
        model = self._model(self._backup_parameters(),
                            {'action': 'restore', 'dest': 'nas', 'folder': '/x', 'note': 'n'})
        script_values = {name: v.script_arg for name, v in model.parameter_values.items()}

        args = build_command_args(script_values, model)
        env = _build_env_variables(script_values, model.parameters, 'id1')

        self.assertEqual(['restore', '--note', 'n'], args)
        self.assertNotIn('PARAM_FOLDER', env)
        self.assertNotIn('PARAM_DEST', env)
        self.assertEqual('n', env['PARAM_NOTE'])

    def test_invalid_value_in_hidden_list_is_ignored(self):
        # e.g. a schedule saved before the runner changed
        model = self._model(self._backup_parameters(), {'action': 'restore', 'dest': 'gone'})
        self.assertIsNone(model.parameter_values['dest'].user_value)

    def test_hidden_default_is_not_sent(self):
        model = self._model(self._backup_parameters(), {'action': 'backup', 'dest': 'usb'})
        self.assertIsNone(model.parameter_values['note'].user_value)

    def _which_parameters(self):
        return [
            _list('which', ['one', 'all'], default='one',
                  values_ui_mapping={'one': 'One repo', 'all': 'Install all'}),
            _text('repo', param='--repo', visible_if={'which': 'one'}),
        ]

    def test_field_not_sent_counts_as_its_default(self):
        # The Gitea update button posts what an import recorded, which predates "which"
        model = self._model(self._which_parameters(), {'repo': 'me/movies'})
        self.assertEqual([], model.hidden_parameter_names())
        self.assertEqual('me/movies', model.parameter_values['repo'].user_value)

    def test_field_sent_empty_stays_empty(self):
        model = self._model(self._which_parameters(), {'which': '', 'repo': 'me/movies'})
        self.assertEqual(['repo'], model.hidden_parameter_names())

    def test_field_sent_with_other_value_hides(self):
        model = self._model(self._which_parameters(), {'which': 'Install all', 'repo': 'me/movies'})
        self.assertEqual(['repo'], model.hidden_parameter_names())

    def test_set_param_value_updates_visibility(self):
        model = self._model(self._backup_parameters())
        self.assertEqual(['dest', 'folder', 'note'], model.hidden_parameter_names())

        model.set_param_value('action', 'backup')
        self.assertEqual(['folder', 'note'], model.hidden_parameter_names())

        model.set_param_value('dest', 'nas')
        self.assertEqual(['note'], model.hidden_parameter_names())

        model.set_param_value('action', 'restore')
        self.assertEqual(['dest', 'folder'], model.hidden_parameter_names())

    def test_rule_with_script_values_matches_ui_labels(self):
        parameters = [
            _list('action', ['backup', 'restore'], values_ui_mapping={'backup': 'Back up', 'restore': 'Restore'}),
            _text('folder', param='--folder', visible_if={'action': 'backup'}),
            _text('target', param='--target', visible_if={'action': {'not': ['backup']}}),
        ]
        model = self._model(parameters, {'action': 'Back up', 'folder': '/x', 'target': '/y'})
        self.assertEqual(['target'], model.hidden_parameter_names())
        self.assertEqual('backup', model.parameter_values['action'].script_arg)

        external = config_to_external(model, 'id1')['parameters']
        self.assertEqual({'action': 'Back up'}, external[1]['visibleIf'])
        self.assertEqual({'action': {'not': ['Back up']}}, external[2]['visibleIf'])

        # a label in the rule works too
        parameters[1]['visible_if'] = {'action': 'Restore'}
        model = self._model(parameters, {'action': 'Restore'})
        self.assertEqual([], model.hidden_parameter_names())

    def test_runner_without_visible_if_is_unchanged(self):
        parameters = [_list('action', ['a', 'b']), _text('note', param='--note', default='x')]
        model = self._model(parameters, {'action': 'a', 'note': 'x'})
        self.assertEqual([], model.hidden_parameter_names())
        self.assertEqual('x', model.parameter_values['note'].user_value)

    def test_dependent_values_script_waits_while_hidden(self):
        counter = test_utils.create_file('counter.txt', text='')
        parameters = [
            _list('action', ['backup', 'restore']),
            _text('folder'),
            dict(create_script_param_config(
                'pick', type='list',
                values_script='echo x >> ' + counter + '; echo "${folder}"', values_script_shell=True),
                visible_if={'action': 'restore'}),
        ]
        model = self._model(parameters, {'action': 'backup'})
        runs_before = file_utils.read_file(counter).count('x')

        model.set_param_value('folder', 'one')
        model.set_param_value('folder', 'two')
        self.assertEqual(runs_before, file_utils.read_file(counter).count('x'))

        model.set_param_value('action', 'restore')
        self.assertEqual(runs_before + 1, file_utils.read_file(counter).count('x'))
        self.assertEqual(['two'], model.find_parameter('pick').values)

    def test_presentation_fields_reach_the_client(self):
        parameters = [_list('action', ['a', 'b'], label='Action', hint='Pick one', section='main',
                            ui={'style': 'buttons'}),
                      _text('note', placeholder='e.g. x', help_anchor='notes', visible_if={'action': 'b'})]
        config = {'summary': 'One line', 'help': 'help/x.md', 'fold_on_execute': False,
                  'fold_when_ready': False, 'clear_after_execute': True,
                  'sections': [{'id': 'main', 'title': 'Main'}, {'id': 'adv', 'collapsed': True}]}
        model = test_utils.create_config_model('conf_x', parameters=parameters, config=config)

        external = config_to_external(model, 'id1')
        self.assertEqual('One line', external['summary'])
        self.assertTrue(external['hasHelp'])
        self.assertFalse(external['foldOnExecute'])
        self.assertFalse(external['foldWhenReady'])
        self.assertTrue(external['clearAfterExecute'])
        self.assertEqual([{'id': 'main', 'title': 'Main', 'collapsed': False},
                          {'id': 'adv', 'title': 'adv', 'collapsed': True}], external['sections'])

        action, note = external['parameters']
        self.assertEqual(('Action', 'Pick one', 'main', 'buttons'),
                         (action['label'], action['hint'], action['section'], action['ui']['style']))
        self.assertEqual(('e.g. x', 'notes', {'action': 'b'}),
                         (note['placeholder'], note['helpAnchor'], note['visibleIf']))

    def test_old_style_runner_external_defaults(self):
        model = self._model([_text('note')])
        external = config_to_external(model, 'id1')
        self.assertIsNone(external['summary'])
        self.assertFalse(external['hasHelp'])
        self.assertTrue(external['foldOnExecute'])
        self.assertTrue(external['foldWhenReady'])
        self.assertFalse(external['clearAfterExecute'])
        self.assertEqual([], external['sections'])
        self.assertIsNone(external['parameters'][0]['label'])
        self.assertIsNone(external['parameters'][0]['ui']['style'])


class VisibilityRuleLoadErrorTest(unittest.TestCase):
    def setUp(self):
        super().setUp()
        test_utils.setup()

    def tearDown(self):
        super().tearDown()
        test_utils.cleanup()

    def _assert_load_error(self, parameters, parameter_name, text):
        with self.assertRaises(ParameterLoadException) as ctx:
            test_utils.create_config_model('conf_x', parameters=parameters)
        self.assertEqual(parameter_name, ctx.exception.parameter_name)
        self.assertIn(text, str(ctx.exception))

    def test_refers_to_parameter_below(self):
        self._assert_load_error([_text('a', visible_if={'b': 'x'}), _text('b')], 'a', 'not a parameter above')

    def test_refers_to_unknown_parameter(self):
        self._assert_load_error([_text('a'), _text('b', visible_if={'zzz': 'x'})], 'b', '"zzz"')

    def test_refers_to_itself(self):
        self._assert_load_error([_text('a', visible_if={'a': 'x'})], 'a', 'itself')

    def test_refers_to_secure_parameter(self):
        self._assert_load_error([_text('a', secure=True), _text('b', visible_if={'a': 'x'})], 'b', 'secure')

    def test_unknown_operator(self):
        self._assert_load_error([_text('a'), _text('b', visible_if={'a': {'equals': 'x'}})], 'b', 'supports only')

    def test_not_an_object(self):
        self._assert_load_error([_text('a'), _text('b', visible_if='a == x')], 'b', 'non-empty object')

    def test_bad_any(self):
        self._assert_load_error([_text('a'), _text('b', visible_if={'any': {'a': 'x'}})], 'b', 'non-empty list')


class HelpFileTest(unittest.TestCase):
    def setUp(self):
        super().setUp()
        test_utils.setup()
        self.user = User('user1', {})
        authorizer = Authorizer(ANY_USER, ['admin_user'], [], [], EmptyGroupProvider())
        self.config_service = ConfigService(authorizer, test_utils.temp_folder, True, test_utils.process_invoker)

        self.work_dir = os.path.join(test_utils.temp_folder, 'work')
        os.makedirs(os.path.join(self.work_dir, 'help', 'demo'))
        file_utils.write_file(os.path.join(self.work_dir, 'help', 'demo.md'), '# Guide')
        file_utils.write_file(os.path.join(self.work_dir, 'help', 'demo', 'pic.png'), 'png')
        file_utils.write_file(os.path.join(self.work_dir, 'help', 'demo', 'notes.txt'), 'txt')
        file_utils.write_file(os.path.join(self.work_dir, 'secret.png'), 'png')

    def tearDown(self):
        super().tearDown()
        test_utils.cleanup()

    def _write_runner(self, help_value):
        config = {'name': 'Demo', 'script_path': 'ls', 'working_directory': self.work_dir}
        if help_value is not None:
            config['help'] = help_value
        test_utils.write_script_config(config, 'demo')

    def test_finds_guide(self):
        self._write_runner('help/demo.md')
        path = self.config_service.find_help_file('Demo', self.user)
        self.assertEqual(os.path.realpath(os.path.join(self.work_dir, 'help', 'demo.md')), path)

    def test_no_help_field(self):
        self._write_runner(None)
        self.assertIsNone(self.config_service.find_help_file('Demo', self.user))

    def test_help_must_be_markdown(self):
        self._write_runner('../secret.png')
        self.assertIsNone(self.config_service.find_help_file('Demo', self.user))

    def test_finds_picture(self):
        self._write_runner('help/demo.md')
        path = self.config_service.find_help_file('Demo', self.user, asset='demo/pic.png')
        self.assertTrue(path.endswith(os.path.join('help', 'demo', 'pic.png')))

    def test_refuses_other_file_types(self):
        self._write_runner('help/demo.md')
        self.assertIsNone(self.config_service.find_help_file('Demo', self.user, asset='demo/notes.txt'))

    def test_refuses_paths_outside_the_guide_folder(self):
        self._write_runner('help/demo.md')
        self.assertIsNone(self.config_service.find_help_file('Demo', self.user, asset='../secret.png'))
