"""Loopback-only fixture for language_ui.cjs, with actual settings and no workers."""
import json
import logging
import os
from pathlib import Path
import socket
import sys
import threading

from werkzeug.serving import make_server

os.environ.pop('SUPERVISOR_TOKEN', None)


def offline(*_args, **_kwargs):
    raise OSError('Outbound connections disabled during language tests')


socket.socket.connect = offline
socket.create_connection = offline
logging.getLogger('werkzeug').disabled = True
addon, mode = sys.argv[1:3]
if addon not in ('fastshare_play', 'workflow_fastshare') or mode not in ('clean', 'upgrade'):
    raise ValueError('Unknown fixture')
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / addon))
# Only the caller's new, disposable workspace is used; nothing is imported from HA.
data = Path.cwd() / 'test-state'
play = addon == 'fastshare_play'
queue = data / 'downloader' if play else data
if not data.exists() and mode == 'upgrade':
    movies = queue / 'movies'
    movies.mkdir(parents=True)
    (movies / 'Settings.2020.mp4').write_bytes(b'local sample')
    (movies / 'Settings.2020.cs.srt').write_bytes(b'1\n00:00:00,000 --> 00:00:01,000\nSettings\n')
    (queue / 'settings.json').write_text(json.dumps({
        'language': 'cs', 'paused': True, 'mqtt_enabled': False,
        'download_dir': str(movies), 'viewer_enabled': False,
    }), encoding='utf-8')
if play:
    from player_app.service import create_service
    app, core, player = create_service(data, start=False)
    player.extensions['catalog'].scan()
else:
    from fastshare_app.app import create_app
    app = core = create_app(data, start=False)

with make_server('127.0.0.1', 0, app, threaded=True) as server:
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    print(server.server_port, flush=True)
    try:
        sys.stdin.readline()
    finally:
        server.shutdown()
        worker.join()
        core.extensions['engine'].close()
        core.extensions['store'].db.close()
        if play:
            player.extensions['catalog'].close()
            player.extensions['catalog'].db.close()
