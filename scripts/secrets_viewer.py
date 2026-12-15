#!/usr/bin/env python3
# Name: secrets_viewer.py
# Version: 1.10.0
# Description: Renders the categorized secrets store (/app/data/secrets.json,
#              managed via Secrets Manager) as a styled HTML page - product,
#              key, description, and when it was last set. Never shows
#              values, not even partially - only a character-count hint.
#              Colours/fonts match Script-Server's own theme
#              (web-src/src/assets/css/shared.css's --primary-color,
#              --surface-color etc.) since output_format html_iframe
#              renders in an isolated document that doesn't inherit the
#              app's stylesheet. Also lists every expected secret that
#              doesn't have a value yet - curated ones from
#              conf/secrets_defaults.json plus ones a script registered
#              itself by calling get_secret() and missing
#              (/app/data/secrets_discovered.json) - so a missing secret is
#              visible and ready to fill in. Neither source is secrets.json
#              itself, and this page says so explicitly (both as a banner
#              when secrets.json doesn't exist at all, and as a permanent
#              caption on the Not Yet Configured section) since it's easy
#              to mistake for real stored data otherwise.
#              render_body() is reused directly by secrets_manager.py to
#              show the up-to-date store right after a change, alongside
#              its own confirmation banner. Run standalone
#              (./secrets_viewer.py) or from Script-Server.
#              1.10.0: a Test button on each product that has a test (Test a Secret's own
#              checks, or a sample URL the requesting script registered) and all its keys
#              set. It runs Test a Secret for that product and shows the result in place.

import html
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'shared'))
from secrets_store import STORE_PATH, list_entries_metadata, list_known_placeholders  # noqa: E402

TEST_RUNNER = 'Test a Secret'


def testable_products():
    """{product: (dropdown line for Test a Secret, keys it needs)}; {} if Test a Secret is
    missing or older than 1.2.0."""
    try:
        import secret_test
        checks = secret_test.all_checks()
        lines = {line.split(' | ')[0]: line for line in secret_test.choices()}
    except Exception:
        return {}
    return {product: (lines[product], keys) for product, (_l, _g, keys, _c) in checks.items()
            if product in lines}

# Matches web-src/src/assets/css/shared.css's :root variables (light theme
# defaults) so this page looks like part of the app rather than a bare table.
STYLE = """
<style>
  :root {
    --primary-color: #26a69a;
    --font-on-primary-color-main: rgba(255, 255, 255, 0.87);
    --surface-color: #eeeeee;
    --background-color: #ffffff;
    --background-color-slight-emphasis: rgba(0, 0, 0, 0.025);
    --hover-color: rgba(0, 0, 0, 0.04);
    --separator-color: #dddddd;
    --font-color-main: rgba(0, 0, 0, 0.87);
    --font-color-medium: rgba(0, 0, 0, 0.56);
    --shadow-4dp: 0 4px 5px 0 rgba(0, 0, 0, 0.14), 0 1px 10px 0 rgba(0, 0, 0, 0.12),
      0 2px 4px -1px rgba(0, 0, 0, 0.20);
  }
  body {
    margin: 0;
    padding: 24px;
    background: var(--surface-color);
    color: var(--font-color-main);
    font-family: "Roboto", "Helvetica Neue", Arial, sans-serif;
  }
  .intro {
    margin-bottom: 16px;
    font-size: 0.9rem;
    color: var(--font-color-medium);
  }
  details.group {
    background: var(--background-color);
    border-radius: 2px;
    box-shadow: var(--shadow-4dp);
    margin-bottom: 14px;
  }
  details.group summary {
    cursor: pointer;
    list-style: none;
    background: var(--primary-color);
    color: var(--font-on-primary-color-main);
    padding: 10px 20px;
    font-size: 1.1rem;
    font-weight: 400;
    border-radius: 2px;
  }
  details.group[open] summary {
    border-radius: 2px 2px 0 0;
  }
  details.group summary::-webkit-details-marker { display: none; }
  details.group summary::before {
    content: '\\25B6';
    display: inline-block;
    margin-right: 10px;
    transition: transform 0.15s;
  }
  details.group[open] summary::before {
    transform: rotate(90deg);
  }
  .table-scroll {
    overflow-x: auto;
    border-radius: 0 0 2px 2px;
  }
  table {
    border-collapse: collapse;
    width: 100%;
  }
  th, td {
    text-align: left;
    padding: 10px 20px;
    white-space: nowrap;
  }
  th {
    font-size: 0.75rem;
    text-transform: uppercase;
    letter-spacing: 0.03em;
    color: var(--font-color-medium);
    border-bottom: 1px solid var(--separator-color);
  }
  tbody tr:nth-child(odd) { background: var(--background-color-slight-emphasis); }
  tbody tr:hover { background: var(--hover-color); }
  td {
    border-bottom: 1px solid var(--separator-color);
    font-size: 0.9rem;
  }
  .mono { font-family: "Roboto Mono", "Courier New", monospace; }
  .set-chip {
    display: inline-block;
    padding: 2px 10px;
    border-radius: 12px;
    background: var(--primary-color);
    color: var(--font-on-primary-color-main);
    font-size: 0.85rem;
  }
  .empty-state {
    padding: 40px 20px;
    text-align: center;
    color: var(--font-color-medium);
  }
  .missing { color: #c62828; font-weight: 500; }
  .unset-chip {
    display: inline-block;
    padding: 2px 10px;
    border-radius: 12px;
    background: #c62828;
    color: rgba(255, 255, 255, 0.87);
    font-size: 0.85rem;
  }
  .info-banner {
    background: #fff8e1;
    border-left: 4px solid #f9a825;
    border-radius: 2px;
    padding: 12px 16px;
    margin-bottom: 16px;
    font-size: 0.9rem;
  }
  .action-banner {
    background: #e8f5e9;
    border-left: 4px solid var(--primary-color);
    border-radius: 2px;
    padding: 12px 16px;
    margin-bottom: 16px;
    font-size: 0.95rem;
  }
  .action-banner.error {
    background: #ffebee;
    border-left-color: #c62828;
  }
  .section-note {
    padding: 10px 20px;
    font-size: 0.82rem;
    font-style: italic;
    color: var(--font-color-medium);
    background: var(--background-color);
    border-bottom: 1px solid var(--separator-color);
  }
  .desc {
    display: block;
    max-width: 320px;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
    color: var(--font-color-medium);
  }
  .na { color: var(--font-color-medium); }
</style>
"""


def render_empty(message):
    print('<div class="intro">Secrets Viewer</div>')
    print(f'<div class="empty-state">{html.escape(message)}</div>')


def render_file_status_banner():
    if os.path.exists(STORE_PATH):
        return
    print(
        '<div class="info-banner">'
        f'No file exists yet at <span class="mono">{html.escape(STORE_PATH)}</span> - no value has '
        'ever been saved. Everything below is a list of placeholders - secrets scripts expect - '
        'not stored values. Use <b>Secrets Manager</b> to set a real value - that is what '
        'actually creates the file.'
        '</div>'
    )


def render_placeholders_group(placeholders):
    print(f'<details class="group" open><summary>Not Yet Configured ({len(placeholders)})</summary>')
    print('<div class="section-note">Placeholders, not stored values - from '
          'conf/secrets_defaults.json (curated, checked into git) and from scripts that asked for '
          'a secret via get_secret() and found it missing (/app/data/secrets_discovered.json). '
          'Pick one in Secrets Manager to set its value.</div>')
    print('<div class="table-scroll"><table><thead><tr>'
          '<th>Product</th><th>Key</th><th>Value</th><th>Source</th><th>Needed For</th>'
          '</tr></thead><tbody>')
    for product, key, description, source in placeholders:
        source_label = 'requested by a script' if source == 'requested' else 'defaults'
        print(
            '<tr>'
            f'<td class="mono">{html.escape(product)}</td>'
            f'<td class="mono">{html.escape(key)}</td>'
            f'<td><span class="unset-chip">not set</span></td>'
            f'<td>{source_label}</td>'
            f'<td>{html.escape(description)}</td>'
            '</tr>'
        )
    print('</tbody></table></div></details>')


def render_body():
    """Prints the current store as HTML body content (STYLE not included - the caller is
    responsible for that, see main() below). Reused by secrets_manager.py to show the up-to-date
    store right after a change, alongside its own confirmation banner."""
    entries = list_entries_metadata()
    placeholders = list_known_placeholders()

    if not entries and not placeholders:
        render_empty('No secrets set yet - use Secrets Manager to add one.')
        return

    groups = {}
    for product, key, updated_at, length, description in entries:
        groups.setdefault(product, []).append((key, updated_at, length, description))

    total = len(entries)
    render_file_status_banner()
    intro = (f'Secrets Viewer - {total} real entr{"y" if total == 1 else "ies"} '
             f'across {len(groups)} product{"" if len(groups) == 1 else "s"} actually stored in '
             f'<span class="mono">{html.escape(STORE_PATH)}</span>.')
    if placeholders:
        intro += (f' <span class="missing">{len(placeholders)} expected secret(s) '
                  'not yet configured.</span>')
    intro += ' Values are never shown here - use Secrets Manager to change one.'
    print(f'<div class="intro">{intro}</div>')

    if placeholders:
        render_placeholders_group(placeholders)

    testable = testable_products()
    for product in sorted(groups.keys()):
        rows = groups[product]
        print(f'<details class="group" open><summary>{html.escape(product)} ({len(rows)})</summary>')
        if product in testable:
            line, keys = testable[product]
            stored = {row[0] for row in rows}
            missing = [k for k in keys if k not in stored]
            if missing:
                print(f'<div class="test-row"><span class="test-note">To test it, set '
                      f'{html.escape(", ".join(missing))} too.</span></div>')
            else:
                print(f'<div class="test-row"><button class="test-button" type="button" '
                      f'data-secret="{html.escape(line)}">Test</button>'
                      f'<span class="test-note">Tries {html.escape(product)} against its service with '
                      'these keys.</span></div><div class="test-result"></div>')
        print('<div class="table-scroll"><table><thead><tr>'
              '<th>Key</th><th>Value</th><th>Description</th><th>Last Set</th></tr></thead><tbody>')
        for key, updated_at, length, description in rows:
            desc_html = (f'<span class="desc" title="{html.escape(description)}">'
                         f'{html.escape(description)}</span>') if description else (
                         '<span class="na">&mdash;</span>')
            print(
                '<tr>'
                f'<td class="mono">{html.escape(key)}</td>'
                f'<td><span class="set-chip">set &middot; {length} chars</span></td>'
                f'<td>{desc_html}</td>'
                f'<td>{html.escape(updated_at)}</td>'
                '</tr>'
            )
        print('</tbody></table></div></details>')


TEST_SCRIPT = """
<script>
(function () {
  function cookie(name) {
    var m = document.cookie.match('(?:^|; )' + name + '=([^;]*)');
    return m ? decodeURIComponent(m[1]) : '';
  }
  function request(method, url, body) {
    var headers = {'X-Requested-With': 'XMLHttpRequest'};
    var xsrf = cookie('_xsrf');
    if (xsrf) { headers['X-XSRFToken'] = xsrf; }
    return fetch(url, {method: method, body: body, headers: headers, credentials: 'same-origin'})
      .then(function (r) {
        if (!r.ok) { return r.text().then(function (t) { throw new Error(t || r.statusText); }); }
        return r.text().then(function (t) {
          try { return JSON.parse(t); } catch (e) { return t; }
        });
      });
  }
  function sleep(ms) { return new Promise(function (r) { setTimeout(r, ms); }); }
  async function run(button) {
    var box = button.parentNode.nextElementSibling;
    button.disabled = true; button.textContent = 'Testing…';
    box.style.display = 'block'; box.textContent = 'Running Test a Secret…';
    var id = null;
    try {
      var form = new FormData();
      form.append('__script_name', '%s');
      form.append('Secret', button.getAttribute('data-secret'));
      id = await request('POST', '/executions/start', form);
      for (var i = 0; i < 120; i++) {
        await sleep(1000);
        if (await request('GET', '/executions/status/' + id) === 'finished') { break; }
      }
      var execution = await request('GET', '/history/execution_log/long/' + id);
      var frame = document.createElement('iframe');
      frame.className = 'test-frame';
      frame.srcdoc = execution.log || '(no output)';
      frame.onload = function () {
        frame.style.height = (frame.contentDocument.body.scrollHeight + 16) + 'px';
      };
      box.textContent = '';
      box.appendChild(frame);
    } catch (e) {
      box.textContent = 'Could not run the test: ' + e.message;
    } finally {
      if (id !== null) { request('POST', '/executions/cleanup/' + id).catch(function () {}); }
      button.disabled = false; button.textContent = 'Test again';
    }
  }
  document.querySelectorAll('.test-button').forEach(function (b) {
    b.addEventListener('click', function () { run(b); });
  });
})();
</script>
""" % TEST_RUNNER

TEST_STYLE = """
<style>
  .test-row { display: flex; align-items: center; gap: 12px; padding: 8px 16px 4px; }
  .test-button { border: none; border-radius: 4px; padding: 6px 16px; cursor: pointer;
                 background: var(--primary-color); color: #fff; font: 500 0.85rem Roboto, Arial, sans-serif;
                 text-transform: uppercase; letter-spacing: .5px; }
  .test-button:disabled { opacity: .6; cursor: default; }
  .test-note { font-size: 0.85rem; color: var(--font-color-medium); }
  .test-result { display: none; margin: 4px 16px 8px; font-size: 0.85rem; }
  .test-frame { width: 100%; border: none; min-height: 120px; }
</style>
"""


def main():
    print(STYLE)
    print(TEST_STYLE)
    render_body()
    print(TEST_SCRIPT)


if __name__ == '__main__':
    main()
