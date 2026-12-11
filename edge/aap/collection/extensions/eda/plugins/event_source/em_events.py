"""Watch one Red Hat Edge Manager fleet and emit an event when a device's update state changes.

See ../../../../README.md for the arguments and event fields.
"""
import asyncio
import json
import ssl
import tempfile
import urllib.parse
import urllib.request


def _ssl_context(ca_pem):
    with tempfile.NamedTemporaryFile('w', suffix='.pem', delete=False) as handle:
        handle.write(ca_pem)
        path = handle.name
    return ssl.create_default_context(cafile=path)


def _get_devices(url, token, fleet, context):
    query = urllib.parse.urlencode({'labelSelector': 'fleet=' + fleet})
    request = urllib.request.Request(
        url.rstrip('/') + '/api/v1/devices?' + query,
        headers={'Authorization': 'Bearer ' + token, 'Accept': 'application/json'},
    )
    with urllib.request.urlopen(request, context=context, timeout=30) as response:
        return json.load(response).get('items', [])


def _state(fleet, device):
    status = device.get('status') or {}
    updating = next(
        (c for c in status.get('conditions') or [] if c.get('type') == 'Updating'), {}
    )
    labels = (device.get('metadata') or {}).get('labels') or {}
    return {
        'fleet': fleet,
        'device': device['metadata']['name'],
        'alias': labels.get('alias', ''),
        'site': labels.get('site', ''),
        'updated_status': (status.get('updated') or {}).get('status', ''),
        'updating_reason': updating.get('reason', ''),
        'updating_message': updating.get('message', ''),
        'os_image': (status.get('os') or {}).get('image', ''),
        'spec_image': ((device.get('spec') or {}).get('os') or {}).get('image', ''),
    }


def _key(state):
    return (state['updated_status'], state['updating_reason'], state['os_image'], state['spec_image'])


async def main(queue, args):
    url, token, fleet = args['url'], args['token'], args['fleet']
    interval = int(args.get('interval', 10))
    context = _ssl_context(args['ca_pem'])
    seen = None
    while True:
        devices = await asyncio.to_thread(_get_devices, url, token, fleet, context)
        states = {d['metadata']['name']: _state(fleet, d) for d in devices}
        if seen is not None:
            for name, state in states.items():
                if name not in seen or _key(seen[name]) != _key(state):
                    await queue.put(state)
        seen = states
        await asyncio.sleep(interval)
