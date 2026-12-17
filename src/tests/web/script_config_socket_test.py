import json
import os
from urllib.parse import quote

import tornado.concurrent
import tornado.escape
import tornado.ioloop
import tornado.web
import tornado.websocket
from tornado import testing, httpserver

from auth.authorization import Authorizer, ANY_USER, EmptyGroupProvider
from auth.identification import IpBasedIdentification
from auth.tornado_auth import TornadoAuth
from config.config_service import ConfigService
from model.trusted_ips import TrustedIpValidator
from tests import test_utils
from web.script_config_socket import ScriptConfigSocket


class ScriptConfigSocketTest(testing.AsyncTestCase):
    @testing.gen_test
    def test_initial_config(self):
        self.socket = yield self._connect('Test script 1')
        response = yield self.socket.read_message()
        self.assertIsNone(self.socket.close_reason)

        self.assert_model(response, 'initialConfig')

    @testing.gen_test
    def test_initial_config_when_init_with_values(self):
        self.socket = yield self._connect('Test script 1', init_with_values=True)
        self.assert_no_messages()

        self.socket.write_message(json.dumps({
            'event': 'initialValues',
            'data': {'parameterValues': {'list 1': 'B', 'file 1': 'y', 'list 2': 'y3.txt'}}}))

        response = yield self.socket.read_message()
        self.assertIsNone(self.socket.close_reason)

        self.assert_model(response, 'initialConfig', list2_values=['y1.txt', 'y2.txt', 'y3.txt'])

    @testing.gen_test
    def test_reload_model(self):
        self.socket = yield self._connect('Test script 1')

        message1 = yield self.socket.read_message()
        self._assert_message_type(message1, 'initialConfig')

        message2 = yield self.socket.read_message()
        self._assert_message_type(message2, 'preloadScript')

        self.socket.write_message(json.dumps({
            'event': 'reloadModelValues',
            'data': {'clientModelId': 'abcd',
                     'parameterValues': {'list 1': 'Value a', 'file 1': 'z', 'list 2': 'z1.txt'}}}))

        response = yield self.socket.read_message()
        self.assertIsNone(self.socket.close_reason)

        self.assert_model(response, 'reloadedConfig',
                          list2_values=['z1.txt', 'z2.txt', 'z3.txt'],
                          external_model_id='abcd')

    @testing.gen_test
    def test_client_version(self):
        self.socket = yield self._connect('Test script 1')

        message1 = yield self.socket.read_message()
        self._assert_message_type(message1, 'initialConfig')

        message2 = yield self.socket.read_message()
        self._assert_message_type(message2, 'preloadScript')

        self.socket.write_message(json.dumps({
            'event': 'parameterValue',
            'data': {'parameter': 'file 1',
                     'value': 'x',
                     'clientStateVersion': 2}}))

        self.socket.write_message(json.dumps({
            'event': 'parameterValue',
            'data': {'parameter': 'text 1',
                     'value': 'included',
                     'clientStateVersion': 3}}))

        self.socket.write_message(json.dumps({
            'event': 'parameterValue',
            'data': {'parameter': 'file 1',
                     'value': 'z',
                     'clientStateVersion': 4}}))

        # the same value again, for another field: only a version beat. (Two updates of one
        # field in a row may be merged, see test_superseded_updates_of_one_field_are_skipped)
        self.socket.write_message(json.dumps({
            'event': 'parameterValue',
            'data': {'parameter': 'list 1',
                     'value': 'Customer',
                     'clientStateVersion': 5}}))

        self.socket.write_message(json.dumps({
            'event': 'parameterValue',
            'data': {'parameter': 'text 1',
                     'value': 'inc',
                     'clientStateVersion': 6}}))

        self.socket.write_message(json.dumps({
            'event': 'reloadModelValues',
            'data': {'clientModelId': 'abcd',
                     'parameterValues': {'list 1': 'Value a', 'file 1': 'y', 'list 2': 'y1.txt'},
                     'clientStateVersion': 7}}))

        self._assert_parameter_change((yield self.socket.read_message()),
                                      _list2(['x1.txt', 'x2.txt', 'x3.txt']), 2)
        self._assert_version_beat((yield self.socket.read_message()), 2)

        self._assert_parameter_added((yield self.socket.read_message()), _included_text2(), 3)
        self._assert_version_beat((yield self.socket.read_message()), 3)

        self._assert_parameter_change((yield self.socket.read_message()),
                                      _list2(['z1.txt', 'z2.txt', 'z3.txt']), 4)
        self._assert_version_beat((yield self.socket.read_message()), 4)

        self._assert_version_beat((yield self.socket.read_message()), 5)

        self._assert_parameter_removed((yield self.socket.read_message()), _included_text2()['name'], 6)
        self._assert_version_beat((yield self.socket.read_message()), 6)

        response3 = yield self.socket.read_message()
        self.assert_model(response3, 'reloadedConfig',
                          list2_values=['y1.txt', 'y2.txt', 'y3.txt'],
                          external_model_id='abcd',
                          client_version=7)

    @testing.gen_test
    def test_superseded_updates_of_one_field_are_skipped(self):
        self.socket = yield self._connect('Test script 1')
        self._assert_message_type((yield self.socket.read_message()), 'initialConfig')
        self._assert_message_type((yield self.socket.read_message()), 'preloadScript')

        # ticks of one field, sent at once: however many run, the page ends on the last one
        for version, value in enumerate(['x', 'y', 'z', 'x', 'z'], start=2):
            self.socket.write_message(json.dumps({
                'event': 'parameterValue',
                'data': {'parameter': 'file 1', 'value': value, 'clientStateVersion': version}}))

        last_change = None
        while True:
            event = json.loads((yield self.socket.read_message()))
            if event['event'] == 'parameterChanged':
                last_change = event
            elif event['data']['clientStateVersion'] == 6:
                break

        self.assertEqual(['z1.txt', 'z2.txt', 'z3.txt'], last_change['data']['values'])

    @testing.gen_test
    def test_preload_script(self):
        self.socket = yield self._connect('Test script 1')

        message1 = yield self.socket.read_message()
        self._assert_message_type(message1, 'initialConfig')

        message2 = yield self.socket.read_message()
        event = json.loads(message2)

        self.assertEqual(
            {'event': 'preloadScript',
             'data': {
                 'clientStateVersion': None,
                 'output': '123\n',
                 'format': 'terminal'
             }},
            event)

    @testing.gen_test
    def test_failing_preload_script_shows_why(self):
        self.socket = yield self._connect('Failing preload')
        self._assert_message_type((yield self.socket.read_message()), 'initialConfig')

        event = json.loads((yield self.socket.read_message()))
        self.assertEqual('preloadScript', event['event'])
        self.assertEqual('terminal', event['data']['format'])
        self.assertIn('The banner script failed', event['data']['output'])
        self.assertIn('Code 3', event['data']['output'])
        self.assertIn('oops', event['data']['output'])

    @testing.gen_test
    def test_unrunnable_preload_script_shows_why_and_a_hint(self):
        self.socket = yield self._connect('Unrunnable preload')
        self._assert_message_type((yield self.socket.read_message()), 'initialConfig')

        event = json.loads((yield self.socket.read_message()))
        self.assertIn('The banner script failed', event['data']['output'])
        self.assertIn('Permission denied', event['data']['output'])
        self.assertIn('call it through its interpreter', event['data']['output'])

    def assert_model(self, response, event_type, external_model_id=None, list2_values=None,
                     client_version=None):
        event = json.loads(response)
        if 'id' in event['data']:
            del event['data']['id']

        if list2_values is None:
            list2_values = []

        self.assertEqual(
            {'event': event_type,
             'data': {'clientModelId': external_model_id, 'name': 'Test script 1', 'outputFormat': 'terminal',
                      'description': None, 'schedulable': False,
                      'summary': None, 'hasHelp': False, 'sections': [], 'foldOnExecute': True, 'foldWhenReady': True,
                      'clearAfterExecute': False,
                      'preloadCollapsed': False, 'parameters': [
                     _text1(),
                     _list1(),
                     _file1(),
                     _list2(list2_values)],
                      'clientStateVersion': client_version}},
            event)

    def _assert_parameter_change(self, response, parameter, client_version=None):
        event = json.loads(response)

        data = dict(parameter)
        data['clientStateVersion'] = client_version

        self.assertEqual(
            {'event': 'parameterChanged',
             'data': data},
            event)

    def _assert_parameter_added(self, response, parameter, client_version=None):
        event = json.loads(response)

        data = dict(parameter)
        data['clientStateVersion'] = client_version

        self.assertEqual(
            {'event': 'parameterAdded',
             'data': data},
            event)

    def _assert_parameter_removed(self, response, parameter_name, client_version=None):
        event = json.loads(response)

        self.assertEqual(
            {'event': 'parameterRemoved',
             'data': {
                 'clientStateVersion': client_version,
                 'parameterName': parameter_name
             }},
            event)

    def _assert_version_beat(self, response, client_version):
        event = json.loads(response)

        self.assertEqual(
            {'data': {'clientStateVersion': client_version}, 'event': 'clientStateVersionAccepted'},
            event)

    def _assert_message_type(self, message, expected_type):
        event = json.loads(message)

        self.assertEqual(event.get('event'), expected_type)

    def _connect(self, script_name, init_with_values=False):
        url = 'ws://localhost:{}/scripts/{}'.format(self.port, quote(script_name))
        if init_with_values:
            url += '?initWithValues=True'

        return tornado.websocket.websocket_connect(url)

    def setUp(self):
        super().setUp()

        self.socket = None

        application = tornado.web.Application([(r'/scripts/([^/]*)', ScriptConfigSocket)],
                                              login_url='/login.html',
                                              cookie_secret='12345')
        application.auth = TornadoAuth(None)
        application.authorizer = Authorizer(ANY_USER, [], [], [], EmptyGroupProvider())
        application.identification = IpBasedIdentification(TrustedIpValidator(['127.0.0.1']), None)
        application.config_service = ConfigService(
            application.authorizer, test_utils.temp_folder, True, test_utils.process_invoker)

        server = httpserver.HTTPServer(application)
        socket, self.port = testing.bind_unused_port()
        server.add_socket(socket)

        test_utils.setup()

        for dir in ['x', 'y', 'z']:
            for file in range(1, 4):
                filename = dir + str(file) + '.txt'
                test_utils.create_file(os.path.join('test1_files', dir, filename))

        test1_files_path = os.path.join(test_utils.temp_folder, 'test1_files')
        test_utils.write_script_config(
            {'name': 'Failing preload', 'script_path': 'ls',
             'preload_script': {'script': 'sh -c "echo oops >&2; exit 3"'}},
            'failing_preload')
        unrunnable = test_utils.create_file('not_executable.sh', text='#!/bin/sh\necho hi\n')
        os.chmod(unrunnable, 0o644)
        test_utils.write_script_config(
            {'name': 'Unrunnable preload', 'script_path': 'ls',
             'preload_script': {'script': unrunnable}},
            'unrunnable_preload')

        test_utils.write_script_config(
            {'name': 'Test script 1',
             'script_path': 'ls',
             'include': '${text 1}.json',
             'preload_script': {
                 'script': 'echo 123'
             },
             'parameters': [
                 test_utils.create_script_param_config('text 1', required=True),
                 test_utils.create_script_param_config('list 1', type='list',
                                                       allowed_values=['A', 'B', 'C'],
                                                       values_ui_mapping={'A': 'Value a', 'C': 'Customer'},
                                                       default='C'),
                 test_utils.create_script_param_config('file 1', type='server_file',
                                                       file_dir=test1_files_path,
                                                       ui_separator_type='line',
                                                       ui_separator_title='Some title'),
                 test_utils.create_script_param_config('list 2', type='list',
                                                       values_script='ls ${file 1}')
             ]},
            'test_script_1')

        test_utils.write_script_config(
            {
                'parameters': [
                    test_utils.create_script_param_config('included constant', constant=True, default='abc'),
                    test_utils.create_script_param_config('included text 2'),
                ]},
            'included')

    def tearDown(self) -> None:
        if self.socket:
            self.socket.close()

        super().tearDown()
        test_utils.cleanup()

    def assert_no_messages(self):
        try:
            response = yield self.socket.read_queue.get(timeout=50)
            self.fail('Non-expected message received: ' + response)
        except TimeoutError:
            self.assertIsNone(self.socket.close_reason)


def _presentation_defaults():
    return {'label': None, 'hint': None, 'placeholder': None, 'helpAnchor': None, 'section': None,
            'visibleIf': None}


def _text1():
    return {'name': 'text 1', 'description': None, 'withoutValue': False, 'required': True, 'default': None,
            'type': 'text', 'min': None, 'max': None, 'max_length': None, 'values': None, 'secure': False,
            'fileRecursive': False, 'fileType': None,
            'requiredParameters': [],
            'regex': None,
            'copyFrom': None,
            **_presentation_defaults(),
            'ui': {'style': None, 'separatorBefore': None, 'widthWeight': None}}


def _list1():
    return {'name': 'list 1', 'description': None, 'withoutValue': False, 'required': False, 'default': 'Customer',
            'type': 'list', 'min': None, 'max': None, 'max_length': None, 'values': ['Value a', 'B', 'Customer'],
            'secure': False, 'fileRecursive': False, 'fileType': None,
            'requiredParameters': [],
            'regex': None,
            'copyFrom': None,
            **_presentation_defaults(),
            'ui': {'style': None, 'separatorBefore': None, 'widthWeight': None}}


def _file1():
    return {'name': 'file 1', 'description': None, 'withoutValue': False, 'required': False, 'default': None,
            'type': 'server_file', 'min': None, 'max': None, 'max_length': None, 'values': ['x', 'y', 'z'],
            'secure': False, 'fileRecursive': False, 'fileType': None,
            'requiredParameters': [],
            'regex': None,
            'copyFrom': None,
            **_presentation_defaults(),
            'ui': {'style': None,
                'separatorBefore': {
                    'type': 'line',
                    'title': 'Some title'
                },
                'widthWeight': None}}


def _list2(list2_values):
    return {'name': 'list 2', 'description': None, 'withoutValue': False, 'required': False, 'default': None,
            'type': 'list', 'min': None, 'max': None, 'max_length': None, 'values': list2_values,
            'secure': False,
            'fileRecursive': False, 'fileType': None,
            'requiredParameters': ['file 1'],
            'regex': None,
            'copyFrom': None,
            **_presentation_defaults(),
            'ui': {'style': None, 'separatorBefore': None, 'widthWeight': None}}


def _included_text2():
    return {'name': 'included text 2', 'description': None, 'withoutValue': False, 'required': False, 'default': None,
            'type': 'text', 'min': None, 'max': None, 'max_length': None, 'values': None, 'secure': False,
            'fileRecursive': False, 'fileType': None,
            'requiredParameters': [],
            'regex': None,
            'copyFrom': None,
            **_presentation_defaults(),
            'ui': {'style': None, 'separatorBefore': None, 'widthWeight': None}
            }


class ParameterUpdateQueueTest(testing.AsyncTestCase):
    def setUp(self):
        super().setUp()
        from web.script_config_socket import ParameterUpdateQueue
        self.queue = ParameterUpdateQueue()

    def test_next_task_for_the_same_field_supersedes(self):
        first = self.queue.add('names')
        second = self.queue.add('names')
        self.assertTrue(self.queue.take(first))
        self.assertFalse(self.queue.take(second))

    def test_another_field_in_between_keeps_the_order(self):
        tokens = [self.queue.add(key) for key in ['names', 'action', 'names']]
        self.assertEqual([False, False, False], [self.queue.take(t) for t in tokens])

    def test_tasks_without_a_key_are_never_skipped_and_block_merging(self):
        tokens = [self.queue.add(key) for key in [None, None, 'names', None, 'names']]
        self.assertEqual([False] * 5, [self.queue.take(t) for t in tokens])

    def test_only_the_last_of_a_run_is_kept(self):
        tokens = [self.queue.add('names') for _ in range(4)]
        self.assertEqual([True, True, True, False], [self.queue.take(t) for t in tokens])
