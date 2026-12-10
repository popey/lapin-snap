#!/usr/bin/env python3
"""Check real campaign serialization and terminal interaction of the installed app."""
import errno
import fcntl
import json
import os
from pathlib import Path
import pty
import re
import select
import signal
import struct
import subprocess
import sys
import tempfile
import termios
import time

COMMAND = sys.argv[1:]
if COMMAND[:1] == ['--']:
    COMMAND.pop(0)
if not COMMAND:
    raise SystemExit('Usage: installed-test.py -- snap run lapin')
RESULTS = Path('test-results').resolve()
RESULTS.mkdir(exist_ok=True)
ANSI = re.compile(rb'\x1b\[[0-?]*[ -/]*[@-~]')


def run(directory, *args):
    result = subprocess.run(COMMAND + list(args), cwd=directory, capture_output=True,
                            text=True, timeout=30, check=True)
    # Upstream reports application errors with exit code zero.
    if 'Error:' in result.stdout or 'panicked' in result.stderr:
        raise AssertionError(result.stdout + result.stderr)
    return result.stdout


def terminal(directory, name, args, steps):
    pid, fd = pty.fork()
    if pid == 0:
        os.chdir(directory)
        os.environ['TERM'] = 'xterm-256color'
        os.environ['XDG_CONFIG_HOME'] = str(directory / 'config')
        os.environ['XDG_DATA_HOME'] = str(directory / 'data')
        os.execvp(COMMAND[0], COMMAND + args)
    fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack('HHHH', 40, 100, 0, 0))
    transcript = bytearray()
    status = None
    try:
        for expected, keys in steps:
            start = len(transcript)
            deadline = time.monotonic() + 20
            while expected.encode() not in ANSI.sub(b'', bytes(transcript[start:])):
                if time.monotonic() > deadline:
                    raise AssertionError(f'{name}: terminal did not show {expected!r}')
                if not select.select([fd], [], [], 0.2)[0]:
                    continue
                try:
                    data = os.read(fd, 65536)
                except OSError as error:
                    if error.errno == errno.EIO:
                        raise AssertionError(f'{name}: exited before {expected!r}') from error
                    raise
                if not data:
                    raise AssertionError(f'{name}: closed before {expected!r}')
                transcript.extend(data)
                if b'\x1b[6n' in data:
                    os.write(fd, b'\x1b[1;1R')
            os.write(fd, keys)
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            exited, status = os.waitpid(pid, os.WNOHANG)
            if exited:
                assert os.waitstatus_to_exitcode(status) == 0, f'{name}: failed exit'
                break
            time.sleep(0.1)
        else:
            status = None
            raise AssertionError(f'{name}: did not quit')
        assert b'Error:' not in transcript and b'panicked' not in transcript
    finally:
        (RESULTS / (name + '.terminal')).write_bytes(transcript)
        if status is None:
            os.kill(pid, signal.SIGKILL)
            os.waitpid(pid, 0)
        os.close(fd)


with tempfile.TemporaryDirectory(prefix='lapin-check-', dir=Path.home()) as temporary:
    directory = Path(temporary)
    assert 'campaign' in run(directory, '--help')
    run(directory, 'campaign', 'new', 'campaign.json')
    created = json.loads((directory / 'campaign.json').read_text())
    assert created['campaigns'][0]['name'] == 'Unnamed Campaign'
    assert created['campaigns'][0]['levels'] == [] and created['levels'] == {}
    campaign = dict(name='Snapstead campaign', description='Installed round-trip fixture',
                    allow_all_levels=True, levels=['meadow'])
    level = dict(name='Snapstead meadow', default_terrain='Mud',
                 terrains=[dict(pos=dict(x=1, y=0), v='Grass')],
                 actors=[dict(kind='Lapin', pos=dict(x=0, y=0))], items=[])
    (directory / 'campaign.json').write_text(json.dumps(dict(campaigns=[campaign], levels={})))
    (directory / 'meadow.json').write_text(json.dumps(dict(campaigns=[], levels={'meadow': level})))
    run(directory, 'campaign', 'pack', 'campaign.json', 'packed.mpack')
    assert (directory / 'packed.mpack').stat().st_size > 0
    # Remove the external level: unpacking must now use embedded resources.
    (directory / 'meadow.json').unlink()
    run(directory, 'campaign', 'pack', 'packed.mpack', 'roundtrip.json')
    assert json.loads((directory / 'roundtrip.json').read_text()) == dict(campaigns=[campaign], levels={'meadow': level})
    terminal(directory, 'campaign-help', ['play', 'packed.mpack'],
             [('Hit arrows to move', b'?'), ("You're a cute rabbit", b'q')])
    terminal(directory, 'campaign-win', ['play', 'packed.mpack'],
             [('Hit arrows to move', b'\x1b[C'), ('WIN', b'q')])
    wins = (directory / 'data/lapin/wins').read_text().splitlines()
    assert len(wins) == 1 and re.fullmatch(r'[0-9a-f]{40}', wins[0]), 'Win was not saved'
    terminal(directory, 'included-campaign', [], [('to quit', b'q')])
    (RESULTS / 'result.json').write_text(json.dumps(dict(
        command=COMMAND, passed=True,
        checks=['help', 'campaign creation', 'external level packing',
                'MessagePack to JSON round-trip without external files',
                'custom campaign terminal launch and help', 'move to grass and persist win',
                'included campaign terminal launch',
                'clean terminal quit']), indent=2) + '\n')
print('Lapin installed workflow checks passed')
