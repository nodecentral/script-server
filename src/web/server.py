#!/usr/bin/env python3
import asyncio
import json
import logging.config
import os
import signal
import ssl
import time
import urllib
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlencode

import tornado.concurrent
import tornado.escape
import tornado.httpserver as httpserver
import tornado.ioloop
import tornado.routing
import tornado.web
import tornado.websocket

from auth.identification import AuthBasedIdentification, IpBasedIdentification
from auth.tornado_auth import TornadoAuth
from communications.alerts_service import AlertsService
from config.config_service import ConfigService, ConfigNotAllowedException, HELP_ASSET_TYPES, InvalidAccessException, \
    CorruptConfigFileException
from config.exceptions import InvalidConfigException
from config.category_service import CategoryService, default_categories_file, to_external as category_to_external, \
    InvalidCategoriesException
from execution.execution_service import ExecutionService
from execution.logging import ExecutionLoggingService, InvalidCursorException
from features import gitea_origin
from features import admin_tools, customisation
from features.customisation import AppearanceService, InvalidCustomisationException, shipped_theme_file, \
    default_icon_file
from features.file_download_feature import FileDownloadFeature
from features.file_upload_feature import FileUploadFeature
from model import external_model
from model.external_model import to_short_execution_log, to_long_execution_log
from model.model_helper import is_empty, InvalidFileException, AccessProhibitedException
from model.parameter_config import WrongParameterUsageException
from model.script_config import InvalidValueException, ParameterNotFoundException
from model.server_conf import ServerConfig, XSRF_PROTECTION_TOKEN, XSRF_PROTECTION_DISABLED, XSRF_PROTECTION_HEADER
from scheduling.schedule_service import ScheduleService, UnavailableScriptException, InvalidScheduleException, \
    ScheduleNotFoundException
from utils import file_utils as file_utils
from utils import date_utils
from utils import tornado_utils, os_utils, env_utils, custom_json
from utils.audit_utils import get_audit_name_from_request
from utils.exceptions.missing_arg_exception import MissingArgumentException
from utils.exceptions.not_found_exception import NotFoundException
from utils.tornado_utils import respond_error, redirect_relative, get_form_file
from web.script_config_socket import ScriptConfigSocket, active_config_models
from web.streaming_form_reader import StreamingFormReader
from web.web_auth_utils import check_authorization, check_authorization_sync
from web.web_utils import wrap_to_server_event, identify_user, inject_user, get_user
from web.xheader_app_wrapper import autoapply_xheaders

BYTES_IN_MB = 1024 * 1024

LOGGER = logging.getLogger('web_server')


def requires_admin_rights(func):
    def wrapper(self, *args, **kwargs):
        if not has_admin_rights(self):
            user_id = identify_user(self)
            LOGGER.warning('User %s (%s) tried to access admin REST service %s',
                           user_id, get_audit_name_from_request(self), self.request.path)
            raise tornado.web.HTTPError(403, 'Access denied')

        return func(self, *args, **kwargs)

    return wrapper


def has_admin_rights(request_handler):
    user_id = identify_user(request_handler)
    return request_handler.application.authorizer.is_admin(user_id)


class ProxiedRedirectHandler(tornado.web.RedirectHandler):
    def get(self, *args):
        redirect_relative(self._url.format(*args), self, *args)


def exception_to_code_and_message(exception):
    if isinstance(exception, AccessProhibitedException):
        return 403, str(exception)
    if isinstance(exception, MissingArgumentException):
        return 400, str(exception)
    if isinstance(exception, NotFoundException):
        return 404, str(exception)

    return None, None


class BaseRequestHandler(tornado.web.RequestHandler):
    def set_default_headers(self):
        self.set_header('X-Frame-Options', 'DENY')

        if self.application.server_config.xsrf_protection == XSRF_PROTECTION_TOKEN:
            # This is needed to initialize cookie (by default tornado does it only on html template rendering)
            # noinspection PyStatementEffect
            self.xsrf_token

    def check_xsrf_cookie(self):
        xsrf_protection = self.application.server_config.xsrf_protection
        if xsrf_protection == XSRF_PROTECTION_TOKEN:
            return super().check_xsrf_cookie()

        elif xsrf_protection == XSRF_PROTECTION_HEADER:
            requested_with = self.request.headers.get('X-Requested-With')
            if not requested_with:
                raise tornado.web.HTTPError(403, 'X-Requested-With header is missing for XSRF protection')
            return

    def write_error(self, status_code, **kwargs):
        if ('exc_info' in kwargs) and (kwargs['exc_info']):
            (type, value, traceback) = kwargs['exc_info']
            (custom_code, custom_message) = exception_to_code_and_message(value)

            if custom_code:
                respond_error(self, custom_code, custom_message)
                return

        respond_error(self, status_code, self._reason)


class BaseStaticHandler(tornado.web.StaticFileHandler):
    def set_default_headers(self):
        self.set_header('X-Frame-Options', 'DENY')


class GetServerConf(BaseRequestHandler):
    @check_authorization
    def get(self):
        self.write(external_model.server_conf_to_external(
            self.application.server_config,
            self.application.server_version))


class GetChangelog(BaseRequestHandler):
    """CHANGELOG.md from the app folder (next to version.txt), shown in the UI's "What's new" page."""

    @check_authorization
    def get(self):
        changelog_path = os.path.join(os.getcwd(), 'CHANGELOG.md')
        if not os.path.exists(changelog_path):
            raise tornado.web.HTTPError(404, 'CHANGELOG.md not found')

        self.set_header('Content-Type', 'text/markdown; charset=utf-8')
        self.write(file_utils.read_file(changelog_path))


class GetScripts(BaseRequestHandler):
    @check_authorization
    @inject_user
    def get(self, user):
        mode = self.get_query_argument('mode', default=None)

        configs = self.application.config_service.list_configs(user, mode)

        category_service = self.application.category_service
        resolved_categories = category_service.resolve(conf.category for conf in configs)

        scripts = [{'name': conf.name,
                    'group': conf.group,
                    'category': category_service.canonical_name(conf.category, resolved_categories),
                    'placement': conf.placement,
                    'parsing_failed': conf.parsing_failed}
                   for conf in configs]

        self.write(json.dumps({'scripts': scripts, **category_to_external(resolved_categories)}))


class AdminUpdateScriptEndpoint(BaseRequestHandler):
    @requires_admin_rights
    @inject_user
    def post(self, user):
        (config, _, uploaded_script) = self.read_config_parameters()

        try:
            self.application.config_service.create_config(user, config, uploaded_script)
        except InvalidConfigException as e:
            logging.warning('Failed to create script config', exc_info=True)
            raise tornado.web.HTTPError(422, reason=str(e))
        except InvalidAccessException as e:
            logging.warning('Failed to create script config', exc_info=True)
            raise tornado.web.HTTPError(403, reason=str(e))

    @requires_admin_rights
    @inject_user
    def put(self, user):
        (config, filename, uploaded_script) = self.read_config_parameters()

        try:
            self.application.config_service.update_config(user, config, filename, uploaded_script)
        except (InvalidConfigException, InvalidFileException) as e:
            raise tornado.web.HTTPError(422, str(e))
        except ConfigNotAllowedException:
            LOGGER.warning('Admin access to the script "' + config['name'] + '" is denied for ' + user.get_audit_name())
            respond_error(self, 403, 'Access to the script is denied')
            return
        except InvalidAccessException as e:
            raise tornado.web.HTTPError(403, reason=str(e))

    def read_config_parameters(self):
        config = json.loads(self.get_argument('config'))
        filename = self.get_argument('filename', default=None)
        uploaded_script = get_form_file(self, 'uploadedScript')

        return config, filename, uploaded_script


class AdminScriptEndpoint(BaseRequestHandler):
    @requires_admin_rights
    @inject_user
    def get(self, user, script_name):
        try:
            config = self.application.config_service.load_config(script_name, user)
        except ConfigNotAllowedException:
            LOGGER.warning('Admin access to the script "' + script_name + '" is denied for ' + user.get_audit_name())
            respond_error(self, 403, 'Access to the script is denied')
            return
        except CorruptConfigFileException as e:
            respond_error(self, CorruptConfigFileException.HTTP_CODE, str(e))
            return

        if config is None:
            raise tornado.web.HTTPError(404, str('Failed to find config for name: ' + script_name))

        self.write(json.dumps(config))

    @requires_admin_rights
    @inject_user
    def delete(self, user, script_name):
        try:
            self.application.config_service.delete_config(user, script_name)
        except ConfigNotAllowedException:
            LOGGER.warning(
                f'Admin access to the script "{script_name}" is denied for {user.get_audit_name()}'
            )
            respond_error(self, 403, 'Access to the script is denied')
            return
        except NotFoundException as e:
            LOGGER.warning(f'Failed to delete script {script_name}', exc_info=True)
            respond_error(self, 404, str(e))
            return
        except InvalidAccessException as e:
            raise tornado.web.HTTPError(403, reason=str(e)) from e


class AdminScriptOriginEndpoint(BaseRequestHandler):
    """Where a script's runner came from - currently only "imported from Gitea" - so the script
    header can offer a one-tap update. {"origin": null} for scripts with no recorded origin."""

    @requires_admin_rights
    @inject_user
    def get(self, user, script_name):
        try:
            runner_relpath = self.application.config_service.find_runner_relpath(script_name, user)
        except CorruptConfigFileException:
            runner_relpath = None

        if runner_relpath is None:
            raise tornado.web.HTTPError(404, 'Failed to find config for name: ' + script_name)

        self.write(json.dumps({'origin': gitea_origin.find_origin(runner_relpath)}))


class AdminGetScriptCodeEndpoint(BaseRequestHandler):
    @requires_admin_rights
    @inject_user
    def get(self, user, script_name):
        try:
            loaded_script = self.application.config_service.load_script_code(script_name, user)
        except ConfigNotAllowedException:
            LOGGER.warning('Admin access to the script "' + script_name + '" is denied for ' + user.get_audit_name())
            respond_error(self, 403, 'Access to the script is denied')
            return
        except InvalidFileException as e:
            LOGGER.warning('Failed to load script code for script ' + script_name, exc_info=True)
            respond_error(self, 422, str(e))
            return
        except InvalidAccessException as e:
            raise tornado.web.HTTPError(403, reason=str(e))

        if loaded_script is None:
            raise tornado.web.HTTPError(404, str('Failed to find config for name: ' + script_name))

        self.write(json.dumps(loaded_script))


class ScriptStop(BaseRequestHandler):
    @check_authorization
    @inject_user
    def post(self, user, execution_id):
        self.application.execution_service.stop_script(execution_id, user)


class ScriptKill(BaseRequestHandler):
    @check_authorization
    @inject_user
    def post(self, user, execution_id):
        self.application.execution_service.kill_script(execution_id, user)


class ScriptStreamSocket(tornado.websocket.WebSocketHandler):
    def __init__(self, application, request, **kwargs):
        super().__init__(application, request, **kwargs)

        self.executor = None

    @check_authorization
    @inject_user
    def open(self, user, execution_id):
        execution_service = self.application.execution_service

        try:
            self.executor = execution_service.get_active_executor(execution_id, get_user(self))
        except Exception as e:
            self.handle_exception_on_open(e)
            return

        self.ioloop = tornado.ioloop.IOLoop.current()

        self.write_message(wrap_to_server_event('input', 'your input >>'))

        user_id = identify_user(self)

        output_stream = execution_service.get_raw_output_stream(execution_id, user_id)
        pipe_output_to_http(output_stream, self.safe_write)

        file_download_feature = self.application.file_download_feature
        web_socket = self

        def finished():
            try:
                downloadable_files = file_download_feature.get_downloadable_files(execution_id)

                for file in downloadable_files:
                    filename = os.path.basename(file)
                    url_path = web_socket.prepare_download_url(file)

                    web_socket.safe_write(wrap_to_server_event(
                        'file',
                        {'url': url_path, 'filename': filename}))
            except:
                LOGGER.exception('Could not prepare downloadable files')

            connection = web_socket.ws_connection
            if (connection is not None) and (hasattr(connection, 'ping_callback')):
                # we need to stop callback explicitly and as soon as possible, to avoid sending ping after close
                connection.ping_callback.stop()

            output_stream.wait_close(timeout=5)
            web_socket.ioloop.add_callback(web_socket.close, code=1000)

        file_download_feature.subscribe_on_inline_images(execution_id, self.send_inline_image)

        execution_service.add_finish_listener(finished, execution_id)

    def on_message(self, text):
        self.executor.write_to_input(text)

    def on_close(self):
        audit_name = get_audit_name_from_request(self)
        LOGGER.info(audit_name + ' disconnected')

    def safe_write(self, message):
        if self.ws_connection is not None:
            self.ioloop.add_callback(self.write_message, message)

    def send_inline_image(self, original_path, download_path):
        self.safe_write(wrap_to_server_event(
            'inline-image',
            {'output_path': original_path, 'download_url': self.prepare_download_url(download_path)}))

    def prepare_download_url(self, file):
        downloads_folder = self.application.downloads_folder
        relative_path = file_utils.relative_path(file, downloads_folder)

        filename = tornado.escape.url_escape(os.path.basename(relative_path))
        relative_dir = os.path.dirname(relative_path).replace(os.path.sep, '/')

        url_path = relative_dir + '/' + filename

        return 'result_files/' + url_path

    def handle_exception_on_open(self, e):
        (status_code, message) = exception_to_code_and_message(e)
        if status_code:
            self.close(code=status_code, reason=message)
            return
        raise e


@tornado.web.stream_request_body
class StreamUploadRequestHandler(BaseRequestHandler):
    def __init__(self, application, request, **kwargs):
        super().__init__(application, request, **kwargs)

        self.form_reader = None

    @check_authorization
    def prepare(self):
        if self.request.method != 'POST':
            respond_error(self, 405, 'Method not allowed')
            return

        audit_name = get_audit_name_from_request(self)

        file_upload_feature = self.application.file_upload_feature
        upload_folder = file_upload_feature.prepare_new_folder(audit_name)

        self.request.connection.set_max_body_size(self.application.max_request_size_mb * BYTES_IN_MB)
        self.form_reader = StreamingFormReader(self.request.headers, upload_folder)

    def data_received(self, chunk):
        self.form_reader.read(chunk)


class ScriptExecute(StreamUploadRequestHandler):
    def __init__(self, application, request, **kwargs):
        super().__init__(application, request, **kwargs)

    @inject_user
    async def post(self, user):
        script_name = None

        audit_name = user.get_audit_name()

        try:
            arguments = self.form_reader.values
            execution_info = external_model.to_execution_info(arguments)

            script_name = execution_info.script

            parameter_values = execution_info.param_values

            if self.form_reader.files:
                for key, value in self.form_reader.files.items():
                    parameter_values[key] = value.path

            all_audit_names = user.audit_names
            LOGGER.info('Calling script %s. User %s', script_name, all_audit_names)

            # Loading the runner re-runs every dropdown and default script. Do it on a
            # worker thread (as the config websocket does), so a slow helper delays
            # only this request, not every other page on the server.
            def load_and_fill():
                model = self.application.config_service.load_config_model(script_name, user)
                if model:
                    model.set_all_param_values(parameter_values)
                return model

            config_model = await run_off_ioloop(load_and_fill)

            if not config_model:
                message = 'Script with name "' + str(script_name) + '" not found'
                LOGGER.error(message)
                respond_error(self, 400, message)
                return

            execution_id = self.application.execution_service.start_script(config_model, user)

            self.write(str(execution_id))

        except InvalidValueException as e:
            message = 'Invalid parameter %s value: %s' % (e.param_name, str(e))
            LOGGER.error(message)
            respond_error(self, 422, message)
            return

        except ConfigNotAllowedException:
            LOGGER.warning('Access to the script "' + script_name + '" is denied for ' + audit_name)
            respond_error(self, 403, 'Access to the script is denied')
            return

        except CorruptConfigFileException as e:
            respond_error(self, CorruptConfigFileException.HTTP_CODE, str(e))
            return None

        except Exception as e:
            LOGGER.exception("Error while calling the script")

            if hasattr(e, "strerror") and e.strerror:
                error_output = e.strerror
            else:
                error_output = "Unknown error occurred, contact the administrator"

            result = " ---  ERRORS  --- \n"
            result += error_output

            if script_name:
                script = str(script_name)
            else:
                script = "Some script"

            audit_name = audit_name
            self.application.alerts_service.send_alert(
                script + ' NOT STARTED',
                "Couldn't start the script " + script + ' by ' + audit_name + '.\n\n'
                + result)

            respond_error(self, 500, result)


class GetActiveExecutionIds(BaseRequestHandler):
    @check_authorization
    def get(self):
        user_id = identify_user(self)
        execution_service = self.application.execution_service

        active_executions = execution_service.get_active_executions(user_id)

        self.write(json.dumps(active_executions))


class GetExecutingScriptConfig(BaseRequestHandler):
    @check_authorization
    @inject_user
    def get(self, user, execution_id):
        config = self.application.execution_service.get_config(execution_id, user)

        values = dict(self.application.execution_service.get_user_parameter_values(execution_id))

        for parameter in config.parameters:
            parameter_name = parameter.name
            if (parameter_name in values) and (parameter.type == 'file_upload'):
                del values[parameter_name]

        self.write({
            'scriptName': config.name,
            'parameterValues': values
        })


class CleanupExecutingScript(BaseRequestHandler):
    @check_authorization
    @inject_user
    def post(self, user, execution_id):
        self.application.execution_service.cleanup_execution(execution_id, user)


class GetExecutionStatus(BaseRequestHandler):
    @check_authorization
    @inject_user
    def get(self, user, execution_id):
        running = self.application.execution_service.is_running(execution_id, user)
        self.write(external_model.running_flag_to_status(running))


class AuthorizedStaticFileHandler(BaseStaticHandler):
    admin_files = ['admin.html', 'css/admin.css', 'admin.js', 'admin-deps.css']

    @check_authorization_sync
    def validate_absolute_path(self, root, absolute_path):
        if not self.application.auth.is_enabled() and (absolute_path.endswith("/login.html")):
            raise tornado.web.HTTPError(404)

        relative_path = file_utils.relative_path(absolute_path, root)
        if self.is_admin_file(relative_path):
            if not has_admin_rights(self):
                user_id = identify_user(self)
                LOGGER.warning('User %s (%s) tried to access admin static file %s',
                               user_id, get_audit_name_from_request(self), relative_path)
                raise tornado.web.HTTPError(403)

        return super(AuthorizedStaticFileHandler, self).validate_absolute_path(root, absolute_path)

    @classmethod
    def get_absolute_path(cls, root, path):
        path = path.lstrip('/')
        return super().get_absolute_path(root, path)

    def is_admin_file(self, relative_path):
        for admin_file in self.admin_files:
            if admin_file.endswith('*'):
                if relative_path.startswith(admin_file[:-1]):
                    return True
            elif relative_path == admin_file:
                return True

        return False


class ThemeStaticFileHandler(AuthorizedStaticFileHandler):

    async def get(self, path: str, include_body: bool = True) -> None:
        if path.startswith('app-icon-') and not os.path.exists(os.path.join(self.root, path)):
            # no icon saved in Customisation yet: the built-in one (3.3.0)
            default_path = default_icon_file(self.application.web_folder, path)
            if default_path is None:
                raise tornado.web.HTTPError(404)
            self.absolute_path = default_path  # tornado's etag is computed from it
            self.set_header('Content-Type', 'image/png')
            self.set_header('Cache-Control', 'no-cache')
            with open(default_path, 'rb') as f:
                self.write(f.read())
            return

        if path == 'theme.css':
            self.absolute_path = self.get_absolute_path(self.root, path)
            if not os.path.exists(self.absolute_path):
                # if custom theme doesn't exist, return empty body
                return

        return await super().get(path, include_body)


class GetScriptHelp(BaseRequestHandler):
    """A runner's guide: its "help" Markdown file (3.3.0)."""

    @check_authorization
    @inject_user
    def get(self, user, script_name):
        try:
            path = self.application.config_service.find_help_file(script_name, user)
        except ConfigNotAllowedException:
            raise tornado.web.HTTPError(403, 'Access to the script is denied')
        if path is None:
            raise tornado.web.HTTPError(404, 'This script has no guide')

        self.set_header('Content-Type', 'text/markdown; charset=utf-8')
        self.set_header('Cache-Control', 'no-cache')
        self.write(file_utils.read_file(path))


class GetScriptHelpAsset(BaseRequestHandler):
    """A picture from a runner's guide folder."""

    @check_authorization
    @inject_user
    def get(self, user, script_name, asset):
        try:
            path = self.application.config_service.find_help_file(script_name, user, asset=asset)
        except ConfigNotAllowedException:
            raise tornado.web.HTTPError(403, 'Access to the script is denied')
        if path is None:
            raise tornado.web.HTTPError(404, 'Not found')

        self.set_header('Content-Type', HELP_ASSET_TYPES[os.path.splitext(path)[1].lower()])
        self.set_header('Cache-Control', 'no-cache')
        with open(path, 'rb') as f:
            self.write(f.read())


class ScriptParameterListFiles(BaseRequestHandler):

    @check_authorization
    @inject_user
    def get(self, user, script_name, parameter_name):
        id = self.get_query_argument('id')

        if not id:
            respond_error(self, 400, 'Model id is not specified')
            return

        if id not in active_config_models:
            respond_error(self, 400, 'Model with id=' + str(id) + ' does not exist')
            return

        active_model = active_config_models[id]
        config_user_id = active_model['user_id']

        if config_user_id != user.user_id:
            LOGGER.warning('User ' + str(user) + ' tried to access config '
                           + script_name + ' of user #' + config_user_id)
            respond_error(self, 400, 'Model with id=' + str(id) + ' does not exist')
            return

        config_model = active_model['model']

        if config_model.name != script_name:
            LOGGER.warning(
                'Config name differences for #' + str(id) + '. Expected ' + config_model.name + ', got ' + script_name)
            respond_error(self, 500, 'Failed to load script by name')
            return

        path = self.get_query_arguments('path')
        try:
            files = config_model.list_files_for_param(parameter_name, path)
            self.write(json.dumps(files))

        except ParameterNotFoundException as e:
            respond_error(self, 404, 'Parameter ' + e.param_name + ' does not exist')
            return
        except (InvalidValueException, WrongParameterUsageException) as e:
            respond_error(self, 400, str(e))
            return


class LoginHandler(BaseRequestHandler):
    def post(self):
        auth = self.application.auth
        return auth.authenticate(self)


class AuthInfoHandler(BaseRequestHandler):
    @check_authorization
    @inject_user
    def get(self, user):
        auth = self.application.auth
        authorizer = self.application.authorizer

        username = None
        if auth.is_enabled():
            username = auth.get_username(self)

        try:
            admin_rights = has_admin_rights(self)
        except Exception:
            admin_rights = False

        info = {
            'enabled': auth.is_enabled(),
            'username': username,
            'admin': admin_rights,
            'canEditCode': authorizer.can_edit_code(user.user_id)
        }

        self.write(info)


class AuthConfigHandler(BaseRequestHandler):
    def get(self):
        auth = self.application.auth
        if not auth.is_enabled():
            raise tornado.web.HTTPError(404)

        self.write(auth.get_client_visible_config())


class LogoutHandler(BaseRequestHandler):
    @check_authorization
    def post(self):
        auth = self.application.auth

        auth.logout(self)


class DownloadResultFile(AuthorizedStaticFileHandler):
    def set_extra_headers(self, path):
        super().set_extra_headers(path)

        filename = os.path.basename(path)
        encoded_filename = urllib.parse.quote(filename, encoding='utf-8')
        self.set_header('Content-Disposition', 'attachment; filename*=UTF-8\'\'' + encoded_filename + '')

    @check_authorization_sync
    def validate_absolute_path(self, root, absolute_path):
        audit_name = get_audit_name_from_request(self)
        user_id = identify_user(self)

        file_download_feature = self.application.file_download_feature

        file_path = file_utils.relative_path(absolute_path, os.path.abspath(root))
        if not file_download_feature.allowed_to_download(file_path, user_id):
            LOGGER.warning('Access attempt from ' + user_id + '(' + audit_name + ') to ' + absolute_path)
            raise tornado.web.HTTPError(403)

        return super(AuthorizedStaticFileHandler, self).validate_absolute_path(root, absolute_path)


# Use for testing only
class ReceiveAlertHandler(BaseRequestHandler):
    def post(self):
        body = tornado_utils.get_request_body(self)

        files = body.get('files', {})
        if files:
            del body['files']

        LOGGER.info('ReceiveAlertHandler. Received alert: ' + str(body))

        for key, value in files.items():
            filename = str(time.time()) + '_' + key

            LOGGER.info('ReceiveAlertHandler. Writing file ' + filename)

            file_path = os.path.join('logs', 'alerts', filename)
            file_utils.write_file(file_path, value)


def _parse_limit(limit_arg):
    if limit_arg is None:
        return None

    try:
        return int(limit_arg)
    except ValueError:
        raise ValueError('limit should be an integer')


class GetShortHistoryEntriesHandler(BaseRequestHandler):
    @check_authorization
    @inject_user
    def get(self, user):
        try:
            page = self.application.execution_logging_service.get_history_page(
                user.user_id,
                search=self.get_argument('search', None),
                sort=self.get_argument('sort', None),
                order=self.get_argument('order', None),
                limit=_parse_limit(self.get_argument('limit', None)),
                after=self.get_argument('after', None))
        except (ValueError, InvalidCursorException) as e:
            respond_error(self, 400, str(e))
            return

        running_script_ids = [entry.id for entry in page.records
                              if self.application.execution_service.is_running(entry.id, user)]

        self.write(json.dumps({
            'records': to_short_execution_log(page.records, running_script_ids),
            'total': page.total,
            'nextCursor': page.next_cursor
        }))


class GetLongHistoryEntryHandler(BaseRequestHandler):
    @check_authorization
    @inject_user
    def get(self, user, execution_id):
        if is_empty(execution_id):
            respond_error(self, 400, 'Execution id is not specified')
            return

        try:
            history_entry = self.application.execution_logging_service.find_history_entry(execution_id, user.user_id)
        except AccessProhibitedException:
            respond_error(self, 403, 'Access to execution #' + str(execution_id) + ' is prohibited')
            return

        if history_entry is None:
            respond_error(self, 400, 'No history found for id ' + execution_id)
            return

        log = self.application.execution_logging_service.find_log(execution_id)
        if is_empty(log):
            LOGGER.warning('No log found for execution ' + execution_id)

        running = self.application.execution_service.is_running(history_entry.id, user)
        long_log = to_long_execution_log(history_entry, log, running)
        self.write(json.dumps(long_log))


@tornado.web.stream_request_body
class AddSchedule(StreamUploadRequestHandler):

    def __init__(self, application, request, **kwargs):
        super().__init__(application, request, **kwargs)

    @inject_user
    async def post(self, user):
        arguments = self.form_reader.values
        execution_info = external_model.to_execution_info(arguments)
        parameter_values = execution_info.param_values

        if self.form_reader.files:
            for key, value in self.form_reader.files.items():
                parameter_values[key] = value.path

        schedule_config = custom_json.loads(parameter_values['__schedule_config'])
        del parameter_values['__schedule_config']
        alert_on_failure = schedule_config.pop('alertOnFailure', '') if isinstance(schedule_config, dict) else ''

        try:
            # loads the runner too (dropdown and default scripts), so off the IOLoop
            id = await run_off_ioloop(
                self.application.schedule_service.create_job,
                execution_info.script,
                parameter_values,
                external_model.parse_external_schedule(schedule_config),
                user,
                alert_on_failure)
        except (UnavailableScriptException, InvalidScheduleException) as e:
            raise tornado.web.HTTPError(422, reason=str(e))
        except InvalidValueException as e:
            raise tornado.web.HTTPError(422, reason=e.get_user_message())

        self.write(json.dumps({'id': id}))


def _read_json_body(handler):
    try:
        body = json.loads(handler.request.body or b'{}')
    except ValueError:
        raise tornado.web.HTTPError(400, reason='Request body should be JSON')
    if not isinstance(body, dict):
        raise tornado.web.HTTPError(400, reason='Request body should be a JSON object')
    return body


# --- Settings > Customisation (3.3.0) ---

def _category_usage(application, user):
    """(category names as runners give them, {lowercased name: [script names]})"""
    configs = application.config_service.list_configs(user, 'edit')
    used_names = []
    usage = {}
    for conf in configs:
        name = (conf.category or '').strip()
        if not name:
            continue
        used_names.append(name)
        usage.setdefault(name.lower(), []).append(conf.name)
    return used_names, usage


class AdminCategoriesEndpoint(BaseRequestHandler):
    @requires_admin_rights
    @inject_user
    def get(self, user):
        used_names, usage = _category_usage(self.application, user)
        self.write(json.dumps(self.application.category_service.admin_view(used_names, usage)))

    @requires_admin_rights
    @inject_user
    def put(self, user):
        body = _read_json_body(self)
        used_names, usage = _category_usage(self.application, user)
        # usage keys follow the canonical spelling, as CategoryService matches names case-insensitively
        try:
            self.application.category_service.save_admin(
                body.get('categories'), usage, body.get('uncategorisedIcon'))
        except InvalidCategoriesException as e:
            raise tornado.web.HTTPError(422, reason=str(e))
        self.write(json.dumps(self.application.category_service.admin_view(used_names, usage)))


class AdminAppearanceEndpoint(BaseRequestHandler):
    @requires_admin_rights
    def get(self):
        self.write(json.dumps(self.application.appearance_service.describe()))


class AdminThemeEndpoint(BaseRequestHandler):
    @requires_admin_rights
    def post(self):
        """Preview: the theme.css these choices would give, without saving."""
        body = _read_json_body(self)
        service = self.application.appearance_service
        settings = {**service.read_settings(), **{k: v for k, v in body.items() if v is not None}}
        try:
            css = customisation.generate_theme_css(settings)
        except InvalidCustomisationException as e:
            raise tornado.web.HTTPError(422, reason=str(e))
        self.set_header('Content-Type', 'text/css; charset=utf-8')
        self.write(css)

    @requires_admin_rights
    def put(self):
        body = _read_json_body(self)
        try:
            self.application.appearance_service.save_theme(body)
        except InvalidCustomisationException as e:
            raise tornado.web.HTTPError(422, reason=str(e))
        self.write(json.dumps(self.application.appearance_service.describe()))


class AdminAppIconEndpoint(BaseRequestHandler):
    @requires_admin_rights
    def put(self):
        body = _read_json_body(self)
        try:
            self.application.appearance_service.save_app(body.get('settings') or {}, body.get('icons'))
        except InvalidCustomisationException as e:
            raise tornado.web.HTTPError(422, reason=str(e))
        self.write(json.dumps(self.application.appearance_service.describe()))

    @requires_admin_rights
    def delete(self):
        self.application.appearance_service.reset_app_icon()
        self.write(json.dumps(self.application.appearance_service.describe()))


class GetWebManifest(BaseRequestHandler):
    """The web app manifest: the name and icon a browser uses when the page is added to a home
    screen. Not behind login - it holds only the name, colours and icon paths."""

    def get(self):
        manifest = self.application.appearance_service.manifest(self.application.server_config.title)
        self.set_header('Content-Type', 'application/manifest+json; charset=utf-8')
        self.set_header('Cache-Control', 'no-cache')
        self.write(json.dumps(manifest))


# --- Settings > Schedules (3.3.0) ---

def _schedule_to_external(job, next_time):
    schedule = job.schedule
    end_arg = schedule.end_arg
    if schedule.end_option == 'end_datetime' and end_arg is not None:
        end_arg = date_utils.to_iso_string(end_arg)

    if not job.enabled:
        status = 'paused'
    elif next_time is None:
        status = 'finished'
    else:
        status = 'scheduled'

    return {
        'id': job.id,
        'scriptName': job.script_name,
        'user': job.user.get_audit_name(),
        'enabled': job.enabled,
        'alertOnFailure': job.alert_on_failure,
        'status': status,
        'nextRun': date_utils.to_iso_string(next_time) if next_time else None,
        'parameterValues': job.parameter_values,
        'schedule': {
            'repeatable': schedule.repeatable,
            'startDatetime': date_utils.to_iso_string(schedule.start_datetime),
            'endOption': schedule.end_option,
            'endArg': end_arg,
            'repeatUnit': schedule.repeat_unit,
            'repeatPeriod': schedule.repeat_period,
            'weekDays': schedule.weekdays,
            'executionsCount': schedule.executions_count,
        }
    }


def _load_schedule_form(config_service, job, parameter_values):
    """The script's parameters (choices filled in for these values) and the values as the script
    model normalises them. Invalid values are skipped, so a stale schedule can still be edited."""
    model = config_service.load_config_model(job.script_name, job.user, parameter_values,
                                             skip_invalid_parameters=True)
    if model is None:
        raise UnavailableScriptException('Script "' + job.script_name + '" no longer exists')

    external = external_model.config_to_external(model, None)
    values = {}
    for name, wrapper in model.parameter_values.items():
        if wrapper.user_value is not None:
            values[name] = wrapper.user_value
    return {'parameters': external['parameters'], 'values': values, 'sections': external['sections']}


class AdminSchedulesEndpoint(BaseRequestHandler):
    @requires_admin_rights
    def get(self):
        jobs = self.application.schedule_service.list_jobs()
        self.write(json.dumps({'schedules': [_schedule_to_external(job, next_time) for job, next_time in jobs]},
                              default=str))


class AdminScheduleEndpoint(BaseRequestHandler):
    def _job(self, job_id):
        try:
            return self.application.schedule_service.get_job(job_id)
        except ScheduleNotFoundException as e:
            raise tornado.web.HTTPError(404, reason=str(e))

    @requires_admin_rights
    async def get(self, job_id):
        job = self._job(job_id)
        service = self.application.schedule_service
        try:
            form = await run_off_ioloop(_load_schedule_form, self.application.config_service, job,
                                        job.parameter_values)
        except (UnavailableScriptException, ConfigNotAllowedException) as e:
            form = {'parameters': [], 'values': job.parameter_values, 'sections': [],
                    'error': str(e) or 'The script is not available'}
        self.write(json.dumps({'schedule': _schedule_to_external(job, service.next_run_time(job)), 'form': form},
                              default=str))

    @requires_admin_rights
    async def put(self, job_id):
        body = _read_json_body(self)
        service = self.application.schedule_service
        self._job(job_id)

        schedule = body.get('schedule')
        try:
            job = await run_off_ioloop(
                service.update_job,
                job_id,
                body.get('parameterValues'),
                external_model.parse_external_schedule(schedule) if schedule is not None else None,
                body.get('enabled'),
                body.get('alertOnFailure'))
        except ScheduleNotFoundException as e:
            raise tornado.web.HTTPError(404, reason=str(e))
        except (UnavailableScriptException, InvalidScheduleException) as e:
            raise tornado.web.HTTPError(422, reason=str(e))
        except InvalidValueException as e:
            raise tornado.web.HTTPError(422, reason=e.get_user_message())

        self.write(json.dumps({'schedule': _schedule_to_external(job, service.next_run_time(job))}, default=str))

    @requires_admin_rights
    def delete(self, job_id):
        try:
            self.application.schedule_service.delete_job(job_id)
        except ScheduleNotFoundException as e:
            raise tornado.web.HTTPError(404, reason=str(e))


class AdminScheduleFormEndpoint(BaseRequestHandler):
    """The edit form again for changed values, so dependent dropdowns follow the new picks."""

    @requires_admin_rights
    async def post(self, job_id):
        body = _read_json_body(self)
        try:
            job = self.application.schedule_service.get_job(job_id)
        except ScheduleNotFoundException as e:
            raise tornado.web.HTTPError(404, reason=str(e))
        try:
            form = await run_off_ioloop(_load_schedule_form, self.application.config_service, job,
                                        body.get('parameterValues') or {})
        except (UnavailableScriptException, ConfigNotAllowedException) as e:
            raise tornado.web.HTTPError(422, reason=str(e) or 'The script is not available')
        self.write(json.dumps(form, default=str))


class AdminScheduleRunEndpoint(BaseRequestHandler):
    @requires_admin_rights
    async def post(self, job_id):
        try:
            execution_id = await run_off_ioloop(self.application.schedule_service.run_now, job_id)
        except ScheduleNotFoundException as e:
            raise tornado.web.HTTPError(404, reason=str(e))
        except UnavailableScriptException as e:
            raise tornado.web.HTTPError(422, reason=str(e))
        except InvalidValueException as e:
            raise tornado.web.HTTPError(422, reason=e.get_user_message())
        self.write(json.dumps({'executionId': execution_id}))


# --- Settings: Import from Gitea, Secrets Manager and Install Package pages (3.6.0) ---

class AdminToolEndpoint(BaseRequestHandler):
    """Runs an admin_tools call off the IOLoop; a failure is a JSON {"error": message}."""

    async def respond(self, func, *args):
        try:
            result = await run_off_ioloop(func, *args)
        except admin_tools.AdminToolError as e:
            self.set_status(e.status)
            self.write(json.dumps({'error': str(e)}))
            return
        self.write(json.dumps(result))


class AdminGiteaEndpoint(AdminToolEndpoint):
    @requires_admin_rights
    async def get(self):
        await self.respond(admin_tools.gitea_page, self.application.category_service)


class AdminGiteaDefaultTokenEndpoint(AdminToolEndpoint):
    @requires_admin_rights
    async def put(self):
        await self.respond(admin_tools.set_default_gitea_token, _read_json_body(self).get('key'))


class AdminSecretsEndpoint(AdminToolEndpoint):
    @requires_admin_rights
    async def get(self):
        await self.respond(admin_tools.secrets_page)

    @requires_admin_rights
    async def put(self):
        body = _read_json_body(self)
        audit = get_audit_name_from_request(self)
        LOGGER.info('%s set secret %s.%s on the Secrets page', audit, body.get('product'), body.get('key'))
        await self.respond(admin_tools.set_secret, body)

    @requires_admin_rights
    async def delete(self):
        product = self.get_argument('product', '')
        key = self.get_argument('key', '')
        LOGGER.info('%s deleted secret %s.%s on the Secrets page', get_audit_name_from_request(self), product, key)
        await self.respond(admin_tools.delete_secret, product, key)


class AdminSecretTestEndpoint(AdminToolEndpoint):
    @requires_admin_rights
    async def post(self):
        await self.respond(admin_tools.test_secret, _read_json_body(self).get('product'))


class AdminPackagesEndpoint(AdminToolEndpoint):
    @requires_admin_rights
    async def get(self):
        await self.respond(admin_tools.packages_page)


_model_load_executor = ThreadPoolExecutor(max_workers=4, thread_name_prefix='model-load')


def run_off_ioloop(func, *args):
    """Runs func(*args) on a worker thread and returns an awaitable for its result.

    For work that runs runner scripts (dropdown values, defaults): those are plain
    blocking subprocess calls, and on the IOLoop thread they stall every request."""
    return tornado.ioloop.IOLoop.current().run_in_executor(_model_load_executor, func, *args)


def pipe_output_to_http(output_stream, write_callback):
    class OutputToHttpListener:
        def on_next(self, output):
            write_callback(wrap_to_server_event('output', output))

        def on_close(self):
            pass

    output_stream.subscribe(OutputToHttpListener())


def intercept_stop_when_running_scripts(io_loop, execution_service):
    def signal_handler(signum, frame):
        can_stop = True

        running_processes = execution_service.get_running_executions()
        if len(running_processes) > 0:
            try:
                user_input = input('Some scripts are still running. Do you want to stop server anyway? Y/N: \n')
                can_stop = (user_input.strip().lower()[0] == 'y')
            except EOFError:
                # EOF happens, when input is not available (e.g. when run under systemd)
                LOGGER.warning('Some scripts are still running, killing them forcefully')
                can_stop = True

            if can_stop:
                try:
                    LOGGER.info('Killing the running processes: ' + str(running_processes))
                    for id in running_processes:
                        execution_service.kill_script_by_system(id)
                except:
                    LOGGER.exception('Could not kill running scripts, trying to stop the server')

        if can_stop:
            LOGGER.info('Stopping server on interrupt')
            io_loop.add_callback_from_signal(io_loop.stop)

    signal.signal(signal.SIGINT, signal_handler)


_http_server = None


def init(server_config: ServerConfig,
         authenticator,
         authorizer,
         execution_service: ExecutionService,
         schedule_service: ScheduleService,
         execution_logging_service: ExecutionLoggingService,
         config_service: ConfigService,
         alerts_service: AlertsService,
         file_upload_feature: FileUploadFeature,
         file_download_feature: FileDownloadFeature,
         secret,
         server_version,
         conf_folder,
         *,
         start_server=True):
    ssl_context = None
    if server_config.is_ssl():
        ssl_context = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
        ssl_context.load_cert_chain(server_config.get_ssl_cert_path(),
                                    server_config.get_ssl_key_path())

    auth = TornadoAuth(authenticator)
    if auth.is_enabled():
        identification = AuthBasedIdentification(auth)
    else:
        identification = IpBasedIdentification(server_config.ip_validator,
                                               server_config.user_header_name,
                                               user_header_secret=server_config.user_header_secret)

    downloads_folder = file_download_feature.get_result_files_folder()

    handlers = [(r'/conf', GetServerConf),
                (r'/changelog', GetChangelog),
                (r'/scripts', GetScripts),
                (r'/scripts/([^/]*)', ScriptConfigSocket),
                (r'/scripts/([^/]*)/([^/]*)/list-files', ScriptParameterListFiles),
                (r'/scripts/([^/]*)/help', GetScriptHelp),
                (r'/scripts/([^/]*)/help/(.+)', GetScriptHelpAsset),
                (r'/executions/start', ScriptExecute),
                (r'/executions/stop/(.*)', ScriptStop),
                (r'/executions/kill/(.*)', ScriptKill),
                (r'/executions/io/(.*)', ScriptStreamSocket),
                (r'/executions/active', GetActiveExecutionIds),
                (r'/executions/config/(.*)', GetExecutingScriptConfig),
                (r'/executions/cleanup/(.*)', CleanupExecutingScript),
                (r'/executions/status/(.*)', GetExecutionStatus),
                (r'/history/execution_log/short', GetShortHistoryEntriesHandler),
                (r'/history/execution_log/long/(.*)', GetLongHistoryEntryHandler),
                (r'/schedule', AddSchedule),
                (r'/auth/info', AuthInfoHandler),
                (r'/result_files/(.*)',
                 DownloadResultFile,
                 {'path': downloads_folder}),
                (r'/admin/scripts', AdminUpdateScriptEndpoint),
                (r'/admin/scripts/([^/]+)', AdminScriptEndpoint),
                (r'/admin/scripts/([^/]*)/code', AdminGetScriptCodeEndpoint),
                (r'/admin/scripts/([^/]*)/origin', AdminScriptOriginEndpoint),
                (r'/admin/customisation/categories', AdminCategoriesEndpoint),
                (r'/admin/customisation/appearance', AdminAppearanceEndpoint),
                (r'/admin/customisation/theme', AdminThemeEndpoint),
                (r'/admin/customisation/app-icon', AdminAppIconEndpoint),
                (r'/admin/tools/gitea', AdminGiteaEndpoint),
                (r'/admin/tools/gitea/default-token', AdminGiteaDefaultTokenEndpoint),
                (r'/admin/tools/secrets', AdminSecretsEndpoint),
                (r'/admin/tools/secrets/test', AdminSecretTestEndpoint),
                (r'/admin/tools/packages', AdminPackagesEndpoint),
                (r'/admin/schedules', AdminSchedulesEndpoint),
                (r'/admin/schedules/([^/]+)', AdminScheduleEndpoint),
                (r'/admin/schedules/([^/]+)/form', AdminScheduleFormEndpoint),
                (r'/admin/schedules/([^/]+)/run', AdminScheduleRunEndpoint),
                (r'/manifest.webmanifest', GetWebManifest),
                (r"/", ProxiedRedirectHandler, {"url": "/index.html"})]

    if auth.is_enabled():
        handlers.append((r'/login', LoginHandler))
        handlers.append((r'/auth/config', AuthConfigHandler))
        handlers.append((r'/logout', LogoutHandler))

    handlers.append((r'/theme/(.*)', ThemeStaticFileHandler, {'path': os.path.join(conf_folder, 'theme')}))
    handlers.append((r"/(.*)", AuthorizedStaticFileHandler, {"path": "web"}))

    settings = {
        'cookie_secret': secret,
        "login_url": "/login.html",
        'websocket_ping_interval': 30,
        'websocket_ping_timeout': 300,
        'compress_response': True,
        'xsrf_cookies': server_config.xsrf_protection != XSRF_PROTECTION_DISABLED,
        # _xsrf must NOT be httponly: the frontend reads it from document.cookie
        # and sends it back as the X-XSRFToken header (double-submit pattern)
        'xsrf_cookie_kwargs': {
            'secure': server_config.cookie_secure,
            'samesite': 'Lax'
        },
    }

    application = tornado.web.Application(handlers, **settings)
    autoapply_xheaders(application)

    application.auth = auth

    application.server_config = server_config
    application.server_version = server_version
    application.authorizer = authorizer
    application.downloads_folder = downloads_folder
    application.file_download_feature = file_download_feature
    application.file_upload_feature = file_upload_feature
    application.execution_service = execution_service
    application.schedule_service = schedule_service
    application.execution_logging_service = execution_logging_service
    application.config_service = config_service
    application.category_service = CategoryService(conf_folder, default_categories_file())
    application.appearance_service = AppearanceService(conf_folder, shipped_theme_file())
    application.web_folder = 'web'
    application.alerts_service = alerts_service
    application.identification = identification
    application.max_request_size_mb = server_config.max_request_size_mb

    if os_utils.is_win() and env_utils.is_min_version('3.8'):
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    io_loop = tornado.ioloop.IOLoop.current()

    global _http_server
    _http_server = httpserver.HTTPServer(
        application,
        ssl_options=ssl_context,
        max_buffer_size=10 * BYTES_IN_MB)
    _http_server.listen(server_config.port, address=server_config.address)

    intercept_stop_when_running_scripts(io_loop, execution_service)

    http_protocol = 'https' if server_config.ssl else 'http'
    print('Server is running on: %s://%s:%s' % (http_protocol, server_config.address, server_config.port))

    if start_server:
        io_loop.start()
