#!/usr/bin/env python3
"""Write lab-guest-access.html: the explore-along guide for Red Hat colleagues watching the "Software is part of
the arsenal" guided demo. One step per beat of the demo, each with the product, where to click and what it
shows. Guest logins only (10-guest-accounts.py), never an admin login. Fleet Readiness 1.0 is linked
(20-fleet-readiness-versions.py); 1.1 is left for the presenter to share when the demo reaches it, from
fleet-readiness-v1.1-link.txt beside the page. Both files are mode 600 and carry the guest password: share the
page inside Red Hat only (a domain-restricted Drive or Report Hub link), never in the repo.

  KUBECONFIG=~/.kube/lab-ai-lab.config lab/ai-lab/guests/30-guest-guide.py <folder> --retires 'Sat Dec 12, 1:37 PM EST'

The retire time is the one the Red Hat Demo Platform shows on the service page; the AAP and Edge Manager hosts from the edge lab state (EDGE_STATE_DIR, default
~/.config/edge-lab). Prints only which links answered, never a value.
"""
import argparse, base64, html, json, os, ssl, subprocess, time, urllib.error, urllib.request
from pathlib import Path
import yaml

EDGE_CFG = Path(os.environ.get('EDGE_STATE_DIR', Path.home() / '.config/edge-lab'))


def oc(*args):
    return subprocess.run(['oc', *args], capture_output=True, text=True, check=True, timeout=60).stdout


def up(url):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, method='GET'), timeout=8,
                                    context=ssl.create_default_context()) as r:
            return r.status < 500
    except urllib.error.HTTPError as e:
        return e.code < 500
    except Exception:
        return False


def link(url, text):
    return f'<a href="{html.escape(url)}" target="_blank" rel="noopener">{html.escape(text)}</a>'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('folder', help='where to write the page and the 1.1 link, outside any repo')
    ap.add_argument('--retires', required=True, help='when the lab retires, as the service page shows it')
    a = ap.parse_args()
    retires = a.retires
    apps = oc('get', 'ingresses.config.openshift.io', 'cluster', '-o', 'jsonpath={.spec.domain}')
    pw = base64.b64decode(oc('get', 'secret', 'guest-accounts', '-n', 'openshift-gitops',
                             '-o', 'jsonpath={.data.password}')).decode()
    guests = json.loads(oc('get', 'group', 'guests', '-o', 'json'))['users']
    cl = yaml.safe_load((EDGE_CFG / 'cluster.yml').read_text())
    fr = lambda v: 'https://' + oc('get', 'route', f'fleet-readiness-{v}', '-n', 'fleet-readiness-explore',
                                   '-o', 'jsonpath={.spec.host}') + '/'
    v10, v11 = fr('v1-0'), fr('v1-1')
    urls = {
        'fr10': v10, 'console': f'https://console-openshift-console.{apps}',
        'rhdh': f'https://backstage-developer-hub-rhdh21.{apps}', 'devspaces': f'https://devspaces.{apps}',
        'quay': f'https://quay.{apps}/repository/fleet/fleet-readiness?tab=tags',
        'acs': f'https://central-stackrox.{apps}', 'tpa': f'https://server-trusted-profile-analyzer.{apps}',
        'gitlab': f'https://gitlab-gitlab.{apps}/fleet/fleet-readiness-manifests/-/commits/main',
        'aap': f"https://{cl['aap_host']}", 'em': f"https://{cl['rhem_host']}", 'ai': f'https://rh-ai.{apps}',
    }
    sso = 'choose <b>rhbk</b>, then your guest login'
    # (beat of the demo, product links, where to click, what it shows)
    steps = [
        ('29 NOV, the forward site on version 1.0',
         link(urls['fr10'], 'Fleet Readiness 1.0') + ' (Aircraft Status Board)', 'No sign-in. <b>Fleet board</b>, then <b>Waiting on parts</b>; the footer shows the version and the link down since 0520.',
         'The unit\'s app the day the plan took nine hours: aircraft down for parts, the link to the system of record '
         'down, and nothing that helps plan a controlled exchange.'),
        ('The catalog',
         link(urls['rhdh'], 'Developer Hub'), 'Click <b>Enter</b>. <b>Catalog</b> &gt; <b>Fleet Readiness</b>. Then open the '
         '<b>Intelligent Assistant</b> and ask: "Who owns Fleet Readiness and how is it deployed?"',
         'The service, its owner and its docs in one catalog; the assistant answers from the model running in this lab.'),
        ('The workspace',
         link(urls['devspaces'], 'Dev Spaces'), f'Sign in: {sso}. <b>Create Workspace</b> &gt; <b>Empty Workspace</b>. '
         'In a terminal: <code>env | grep OPENAI</code>, then <code>curl -m 5 https://github.com</code>.',
         'Your own browser workspace, already wired to the lab\'s model; the internet call fails because egress is blocked.'),
        ('The quality gate',
         link(urls['console'], 'OpenShift console'), f'Sign in: {sso}. <b>Pipelines</b> &gt; <b>PipelineRuns</b>, '
         'project <b>fleet-readiness-build</b>. Open a <b>fleet-readiness-push</b> run.',
         'Every push builds, runs the <b>sonar-scan</b> quality gate, then builds and rolls out to dev.'),
        ('Every release, the same inspection',
         ' · '.join([link(urls['console'], 'Console'), link(urls['quay'], 'Quay'), link(urls['acs'], 'ACS'), link(urls['tpa'], 'TPA')]),
         'Console: the <b>fleet-readiness-tag-promote</b> run marked Succeeded. Quay: tag <b>1.0.14</b> and its signature. '
         f'ACS: choose <b>OpenShift</b>, then {sso}; <b>Vulnerability Management</b>, search fleet-readiness. '
         'TPA (guest login): <b>SBOMs</b> &gt; <b>fleet-readiness</b> &gt; <b>Vulnerabilities</b>.',
         'The release is signed, scanned and checked against policy, and its SBOM is on record.'),
        ('Reviewed, promoted, on record',
         link(urls['gitlab'], 'GitLab'), 'Guest login (Standard tab). The <b>fleet-readiness-manifests</b> history; open '
         '<b>app/values/values-prod.yaml</b>.',
         'Production changes only through Git: the prod release tag lives in that file, and its history is the change record.'),
        ('To a site with no link',
         link(urls['em'], 'Edge Manager') + ' · ' + link(urls['aap'], 'AAP'),
         'Edge Manager: log in through AAP with your guest login, choose organization <b>Fleet Readiness</b>, then '
         '<b>Fleets</b> and <b>Devices</b>. AAP: <b>Templates</b> &gt; <b>Edge - Promote patch</b>; '
         '<b>Automation Decisions</b> &gt; <b>Edge - Canary watch</b>.',
         'Four kits on image mode for RHEL, each on one signed OS image; the canary-then-field rollout, and the '
         'rulebook that holds the fleet if a health check fails.'),
        ('10 DEC, version 1.1', 'Link shared in the chat', 'Watch the chat when the demo reaches version 1.1.',
         'The fix the soldiers asked for: the controlled exchange, and the plan in 45 minutes.'),
    ]

    checked = {k: up(u) for k, u in {**urls, 'fr11': v11}.items()}
    for k, ok in checked.items():
        print(f'{k}: {"up" if ok else "no answer"}')
    rows = ''.join(f'<tr><td class="n">{i}</td><td><b>{html.escape(beat)}</b><br>{prod}</td><td>{click}</td><td>{shows}</td></tr>'
                   for i, (beat, prod, click, shows) in enumerate(steps, 1))
    now = time.strftime('%a %b %d, %-I:%M %p %Z')
    page = f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Software is part of the arsenal: explore the lab</title>
<meta name="robots" content="noindex"><meta name="viewport" content="width=device-width, initial-scale=1"><style>
body{{font:16px/1.5 "Red Hat Text",system-ui,sans-serif;margin:32px auto;max-width:1120px;padding:0 24px;color:#151515}}
h1{{font:600 30px "Red Hat Display",system-ui,sans-serif;margin:0 0 6px}} h2{{font:600 21px "Red Hat Display",system-ui,sans-serif;margin:28px 0 8px}}
p{{margin:0 0 10px}} .note{{color:#4d4d4d}} table{{border-collapse:collapse;width:100%}}
th,td{{text-align:left;vertical-align:top;padding:9px 10px;border-bottom:1px solid #d2d2d2}} th{{font-weight:600;background:#f2f2f2}}
td.n{{font:600 18px "Red Hat Display",system-ui,sans-serif;color:#a60000;width:1.5em}}
code{{font:14px "Red Hat Mono",ui-monospace,monospace;background:#f2f2f2;padding:1px 5px}} a{{color:#0066cc}}
dl{{display:grid;grid-template-columns:max-content 1fr;gap:4px 18px;margin:0 0 8px}} dt{{font-weight:600}}
</style></head><body>
<h1>Software is part of the arsenal: explore the lab</h1>
<p class="note">Red Hat internal: Red Hat colleagues only. Every screen in the guided demo is a real product running in
one Red Hat Demo Platform lab. Follow along step by step with the demo, or jump to whatever you are curious about.
Fictional unit, aircraft and parts. The lab retires {html.escape(retires)}.</p>

<h2>Your login</h2>
<dl><dt>Username</dt><dd>Pick one of <code>{html.escape(guests[0])}</code> to <code>{html.escape(guests[-1])}</code>; one per person keeps Dev Spaces workspaces apart</dd>
<dt>Password</dt><dd><code>{html.escape(pw)}</code> (every guest login)</dd></dl>
<p class="note">Guest logins are view-only everywhere except your own Dev Spaces workspace, so click freely: you cannot
change the demo.</p>

<h2>Follow the demo</h2>
<table><tr><th></th><th>Beat and product</th><th>Where to click</th><th>What it shows</th></tr>
{rows}
</table>
<p class="note">Curious about the model itself? {link(urls['ai'], 'OpenShift AI')} (sign in: {sso}): <b>Models</b> shows
gpt-oss-20b on the lab GPU, the model behind Developer Hub and Dev Spaces. Links checked {html.escape(now)}.</p>
</body></html>
'''
    folder = Path(a.folder)
    for name, text in (('lab-guest-access.html', page),
                       ('fleet-readiness-v1.1-link.txt',
                        f'Fleet Readiness 1.1 is live, the version the soldiers asked for (no sign-in). Open Controlled exchange in the left menu: {v11}\n')):
        dest = folder / name
        fd = os.open(dest, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, 'w') as f: f.write(text)
        os.chmod(dest, 0o600)
        print(f'wrote {dest} (mode 600)')
    print(f'{sum(checked.values())} of {len(checked)} links answered')


if __name__ == '__main__':
    main()
