"""The admin pages for Import from Gitea, Secrets and Install Package (3.6.0) read and change
things through the platform helpers under scripts/shared, run as their own processes: the same
code the runners use, with no import of /app/scripts into the server. Each helper prints JSON."""
import json
import logging
import os
import subprocess
import sys

LOGGER = logging.getLogger('admin_tools')

HELPER_TIMEOUT_SECONDS = 120


class AdminToolError(Exception):
    def __init__(self, message, status=500):
        super().__init__(message)
        self.status = status


def app_root():
    """/app: launcher.py chdirs there. SCRIPT_SERVER_APP_ROOT overrides it, as for the scripts."""
    return os.environ.get('SCRIPT_SERVER_APP_ROOT') or os.getcwd()


def run_helper(relative_path, args=(), stdin=None, timeout=HELPER_TIMEOUT_SECONDS):
    """Runs scripts/<relative_path> with args and returns its JSON output. A helper that exits
    1 with a message on stderr is the user's mistake (422); anything else is a 500."""
    path = os.path.join(app_root(), 'scripts', relative_path)
    if not os.path.exists(path):
        raise AdminToolError(f'{relative_path} is missing from the scripts folder', 500)
    env = dict(os.environ)
    env['SCRIPT_SERVER_APP_ROOT'] = app_root()
    try:
        result = subprocess.run([sys.executable, path, *args], input=stdin, capture_output=True,
                                text=True, timeout=timeout, env=env, cwd=os.path.dirname(path))
    except subprocess.TimeoutExpired:
        raise AdminToolError(f'{relative_path} took longer than {timeout} s', 504)
    output = result.stdout.strip()
    if result.returncode != 0 and not output.startswith('{'):
        message = (result.stderr.strip().splitlines() or ['failed'])[-1]
        LOGGER.warning('%s %s exited %s: %s', relative_path, ' '.join(args), result.returncode,
                       result.stderr.strip()[-2000:])
        raise AdminToolError(message, 422 if result.returncode == 1 else 500)
    try:
        return json.loads(output.splitlines()[-1] if output else '')
    except ValueError:
        LOGGER.warning('%s %s printed no JSON: %s', relative_path, ' '.join(args), output[-2000:])
        raise AdminToolError(f'{relative_path} gave no answer it could read (is it older than 3.6.0?)')


def gitea_page(category_service):
    data = run_helper('shared/gitea_client.py', ['page-json'])
    names = {repo.get('category') for repo in data.get('repos', []) if repo.get('category')}
    icons = category_service.lookup_icons(sorted(names)) if category_service else {}
    for repo in data.get('repos', []):
        repo['icon'] = icons.get(repo.get('category')) or None
    return data


def set_default_gitea_token(key):
    if not isinstance(key, str) or not key.strip():
        raise AdminToolError('No token named', 422)
    return run_helper('shared/gitea_client.py', ['set-default-token', key.strip()])


def secrets_page():
    return run_helper('shared/secrets_store.py', ['page-json'])


def set_secret(body):
    if not isinstance(body, dict):
        raise AdminToolError('Expected a JSON object', 422)
    payload = {k: body.get(k) for k in ('product', 'key', 'value', 'description')}
    return run_helper('shared/secrets_store.py', ['set-json'], stdin=json.dumps(payload))


def delete_secret(product, key):
    if not product or not key:
        raise AdminToolError('product and key are needed', 422)
    return run_helper('shared/secrets_store.py', ['delete', product, key])


def test_secret(product):
    if not product:
        raise AdminToolError('No product named', 422)
    return run_helper('secret_test.py', ['--json', '--secret', product])


def packages_page():
    return run_helper('shared/list_optional_packages.py', ['--json'])
