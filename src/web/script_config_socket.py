#!/usr/bin/env python3
import functools
import json
import logging.config
import threading
import uuid
from collections import deque
from concurrent.futures.thread import ThreadPoolExecutor

import tornado.concurrent
import tornado.escape
import tornado.ioloop
import tornado.web
import tornado.websocket
from tornado import gen

from auth.user import User
from concurrency.threading_decorators import threaded
from config.config_service import ConfigNotAllowedException, CorruptConfigFileException
from model import external_model
from model.external_model import parameter_to_external
from model.model_helper import read_bool
from model.script_config import ConfigModel
from utils.process_utils import ExecutionException
from web.web_auth_utils import check_authorization
from web.web_utils import wrap_to_server_event, inject_user

LOGGER = logging.getLogger('web.script_config_socket')

active_config_models = {}


class ParameterUpdateQueue:
    """The order of a form's queued tasks, so an update can see it was superseded.

    Each tick of a multiselect is sent at once, and every field whose values or default
    use it re-runs its script, one task at a time. When the very next queued task sets the
    same field again, this one would only be overwritten, so it can be skipped. Tasks for
    other fields are never skipped and keep their order (3.7.0)."""

    def __init__(self):
        self._lock = threading.Lock()
        self._queue = deque()

    def add(self, key):
        token = object()
        with self._lock:
            self._queue.append((key, token))
        return token

    def take(self, token):
        """Call as the task starts. True if the next queued task sets the same field."""
        with self._lock:
            while self._queue:
                key, queued_token = self._queue.popleft()
                if queued_token is token:
                    return key is not None and bool(self._queue) and self._queue[0][0] == key
            return False


class ScriptConfigSocket(tornado.websocket.WebSocketHandler):
    user: User
    config_mode: ConfigModel

    # noinspection PyTypeChecker
    def __init__(self, application, request, **kwargs):
        super().__init__(application, request, **kwargs)

        self.config_model = None
        self.config_name = None
        self.user = None
        self.config_id = str(uuid.uuid4())

        self.init_with_values = read_bool(self.get_query_argument('initWithValues', default='false'))

        self.parameters_listener = self._create_parameters_listener()
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix='-model-' + self.config_id)
        self._parameter_events_queue = []
        self._latest_client_state_version = None
        self._update_queue = ParameterUpdateQueue()

    @check_authorization
    @inject_user
    @gen.coroutine
    def open(self, user, config_name):
        self.config_name = config_name
        self.user = user
        self.ioloop = tornado.ioloop.IOLoop.current()

        if self.init_with_values:
            return

        yield self._prepare_and_send_model(event_type='initialConfig')

    @gen.coroutine
    def on_message(self, text):
        try:
            message = json.loads(text)

            type = message.get('event')
            data = message.get('data')

            if type == 'parameterValue':
                param = data.get('parameter')
                set_parameter_func = functools.partial(
                    self._set_parameter_value,
                    param,
                    data.get('value'),
                    data.get('clientStateVersion'))

                def handle_future_exception(result):
                    if result.exception():
                        LOGGER.exception(f'Failed to set parameter {param} value', exc_info=result.exception())

                future = self._start_task(set_parameter_func, skip_key=param)
                future.add_done_callback(handle_future_exception)

                return
            elif type == 'reloadModelValues':
                parameter_values = data.get('parameterValues')
                external_id = data.get('clientModelId')

                yield self._prepare_and_send_model(parameter_values=parameter_values,
                                                   external_id=external_id,
                                                   event_type='reloadedConfig',
                                                   client_state_version=data.get('clientStateVersion'))
                return
            elif type == 'initialValues':
                if not self.init_with_values:
                    logging.warning('Received initial values, but not expected. Ignoring')
                    return
                if self.config_model:
                    logging.warning('Received initial values, but model is already initialized. Ignoring')
                    return
                parameter_values = data.get('parameterValues')

                yield self._prepare_and_send_model(parameter_values=parameter_values,
                                                   event_type='initialConfig')
                return

            LOGGER.warning('Unknown message received in ScriptConfigSocket: ' + text)
        except:
            LOGGER.exception('Failed to process message ' + text)

    def _start_task(self, func, skip_key=None):
        token = self._update_queue.add(skip_key)

        def run():
            if self._update_queue.take(token):
                LOGGER.debug(f'Skipped a superseded value of {skip_key}')
                return None
            return func()

        future = tornado.ioloop.IOLoop.current().run_in_executor(
            executor=self._executor,
            func=run)

        return future

    def _set_parameter_value(self, parameter, value, client_state_version):
        self._latest_client_state_version = client_state_version
        self.config_model.set_param_value(parameter, value)
        self._send_parameter_event('clientStateVersionAccepted', {})

    def on_close(self):
        if self.config_id in active_config_models:
            del active_config_models[self.config_id]

    def safe_write(self, message):
        if self.ws_connection is not None:
            self.ioloop.add_callback(self.write_message, message)

    def _send_parameter_changed(self, parameter):
        external_param = parameter_to_external(parameter)
        if external_param is None:
            return

        self._send_parameter_event('parameterChanged', external_param)

    def _send_parameter_event(self, event_type, data):
        event = self._create_event(event_type, data)

        self.safe_write(event)

    def _subscribe_on_parameter(self, parameter):
        parameter.subscribe(lambda prop, old, new: self._send_parameter_changed(parameter))

    def _set_model(self, config_model: ConfigModel):
        if self.config_model is not None:
            self.config_model.parameters.unsubscribe(self.parameters_listener)

        self.config_model = config_model
        self.config_model.parameters.subscribe(self.parameters_listener)

        active_config_models[self.config_id] = {'model': self.config_model, 'user_id': self.user.user_id}

        for parameter in self.config_model.parameters:
            self._subscribe_on_parameter(parameter)

    def _create_parameters_listener(self):
        socket = self

        class ParameterListener:
            def on_add(self, parameter, index):
                external_parameter = parameter_to_external(parameter)
                if external_parameter is not None:
                    socket._send_parameter_event('parameterAdded', external_parameter)
                    socket._subscribe_on_parameter(parameter)

            def on_remove(self, parameter):
                external_parameter = parameter_to_external(parameter)
                if external_parameter is not None:
                    socket._send_parameter_event('parameterRemoved', {'parameterName': external_parameter['name']})

        return ParameterListener()

    @gen.coroutine
    def _prepare_model(self, config_name, user, parameter_values=None, skip_invalid_parameters=False) -> ConfigModel:
        try:
            socket = self

            def load_model():
                model = socket.application.config_service.load_config_model(config_name, user,
                                                                            parameter_values=parameter_values,
                                                                            skip_invalid_parameters=skip_invalid_parameters)

                socket._parameter_events_queue.clear()
                return model

            config_model = yield (self._start_task(load_model))

        except ConfigNotAllowedException:
            self.close(code=403, reason='Access to the script is denied')
            return None
        except CorruptConfigFileException as e:
            self.safe_write(wrap_to_server_event(event_type='loadError', data={'message': str(e)}))
            self.ioloop.add_callback(self.close, CorruptConfigFileException.HTTP_CODE, _truncate_utf8(str(e), 120))
            return None
        except Exception as e:
            message = 'Failed to load script config ' + str(config_name)
            LOGGER.exception(message)
            # The close reason is capped at 123 bytes, so the full detail goes
            # in an event first; the page shows it instead of a bare
            # "Failed to connect to the server".
            detail = describe_load_error(e)
            self.safe_write(wrap_to_server_event(event_type='loadError', data={'message': detail}))
            self.ioloop.add_callback(self.close, 500, _truncate_utf8(message, 120))
            return None

        if not config_model:
            self.close(code=404, reason='Could not find a script by name')
            return None

        raise gen.Return(config_model)

    @gen.coroutine
    def _prepare_and_send_model(self, *, parameter_values=None, external_id=None, event_type,
                                client_state_version=None):
        config_model = yield self._prepare_model(self.config_name,
                                                 self.user,
                                                 parameter_values,
                                                 skip_invalid_parameters=True)
        if not config_model:
            return
        if client_state_version:
            self._latest_client_state_version = client_state_version

        self._set_model(config_model)

        new_config = external_model.config_to_external(config_model, self.config_id, external_id)
        self.safe_write(self._create_event(event_type, new_config))

        config_model.preload_script_prop.subscribe(self._send_preload_script)
        self._send_preload_script(None, None)

    def _create_event(self, event_type, data):
        data['clientStateVersion'] = self._latest_client_state_version
        return wrap_to_server_event(event_type=event_type, data=data)

    @threaded
    def _send_preload_script(self, _, __):
        if not self.config_model.preload_script:
            return

        try:
            text = self.config_model.run_preload_script()
            format = self.config_model.get_preload_script_format()

            self.safe_write(self._create_event('preloadScript', {'output': text, 'format': format}))
        except Exception as e:
            # Any failure, including a script that can't even start (no execute bit): show why
            # where the banner would be, instead of an empty space and a server-log traceback.
            LOGGER.exception('Failed to execute preload script for ' + self.config_model.name)
            self.safe_write(self._create_event('preloadScript', {
                'output': describe_preload_error(e), 'format': 'terminal'}))


def describe_preload_error(error):
    """The banner shown instead of a preload script's output when it fails."""
    text = '\x1b[1;31mThe banner script failed\x1b[0m: ' + describe_load_error(error, max_length=1500)
    if isinstance(error, PermissionError):
        text += ('\n\x1b[90mHint: call it through its interpreter in the runner\'s preload_script, '
                 'e.g. python3 /app/scripts/preload/name.py, so it doesn\'t need the execute bit.\x1b[0m')
    return text + '\n'


def describe_load_error(error, max_length=2000):
    """What went wrong loading a runner, for the person looking at the page.

    Follows the exception chain (e.g. a parameter wrapping a failed values
    script) and keeps each distinct message once, so a failing dropdown script
    reads as: Parameter "repo": Execution failed. Code 126: ... Permission denied
    """
    parts = []
    seen = set()
    current = error
    while current is not None and len(parts) < 5:
        text = str(current).strip() or type(current).__name__
        if not any(text in p for p in parts) and text not in seen:
            parts.append(text)
        seen.add(text)
        current = current.__cause__ or current.__context__

    detail = parts[0] if parts else 'Unknown error'
    for extra in parts[1:]:
        if extra not in detail:
            detail += '\nCaused by: ' + extra

    if len(detail) > max_length:
        detail = detail[:max_length] + '...'
    return detail


def _truncate_utf8(text, max_bytes):
    encoded = text.encode('utf-8')
    if len(encoded) <= max_bytes:
        return text
    return encoded[:max_bytes].decode('utf-8', errors='ignore')
