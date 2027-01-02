# Test-only diagnostic for foreground lifetime, color and log cancellation.
import asyncio
import os
import signal
import subprocess
import sys
import time
from contextlib import aclosing, closing
from functools import partial

import docker as docker_sdk
from docker.types import Mount

from almasi import a


NAME = os.environ['ALMASI_TEST_NAME']
FIXTURE = os.environ['ALMASI_TEST_FIXTURE']
IMAGE = 'python:3.11-bookworm'
LABEL = {'almasi.cli.foreground.test': NAME}

SOURCE = '''
import logging
import signal
import sys
import time
from uvicorn.config import Config

async def app(scope, receive, send):
    ...

Config(app, use_colors=True).configure_logging()
logging.getLogger('uvicorn.error').info('FOREGROUND_START_COLOR')
print('FOREGROUND_STDOUT', flush=True)
print('FOREGROUND_STDERR', file=sys.stderr, flush=True)
def stop(sig, frame):
    print('FOREGROUND_STOP', flush=True)
    sys.exit(0)
signal.signal(signal.SIGTERM, stop)
signal.signal(signal.SIGINT, stop)
print('FOREGROUND_HANDLER_READY', flush=True)
time.sleep(4)
open('/tmp/foreground-ready', 'w').close()
print('FOREGROUND_READY', flush=True)
while True:
    time.sleep(1)
'''


def create(suffix):
    with closing(docker_sdk.from_env()) as client:
        return client.containers.create(
            IMAGE, name=NAME + '-' + suffix, command=['python', '-u', '-c', SOURCE],
            labels=LABEL, init=True, tty=False,
            environment={'PYTHONPATH': '/fixture/python'},
            mounts=[Mount('/fixture', FIXTURE, type='bind', read_only=True)],
            healthcheck={'test': ['CMD', 'test', '-f', '/tmp/foreground-ready'],
                'interval': 10**9, 'timeout': 10**9, 'start_period': 20 * 10**9, 'retries': 1})


def stop_observer(process):
    if process.poll() is None:
        process.terminate()
    return process.communicate(timeout=8)


def check_before_start():
    native = create('startup')
    observers = {
        'logs': subprocess.Popen(['docker', 'logs', '--follow', native.id],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE),
        'attach': subprocess.Popen(['docker', 'attach', '--no-stdin', '--sig-proxy=false', native.id],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    }
    try:
        time.sleep(0.5)
        for name, process in observers.items():
            print('BEFORE_START', name, 'alive', process.poll() is None, flush=True)
        native.start()
        time.sleep(1.5)
        for name, process in observers.items():
            out, err = stop_observer(process)
            print('EARLY_OUTPUT', name, 'stdout', repr(out), 'stderr', repr(err), flush=True)
        native.reload()
        assert native.attrs['State']['Running']
        assert native.attrs['State']['Health']['Status'] == 'starting'
        process = subprocess.Popen(['docker', 'logs', '--follow', native.id],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        time.sleep(0.5)
        out, err = stop_observer(process)
        assert b'FOREGROUND_STDOUT' in out and b'FOREGROUND_STDERR' in err
        assert b'\x1b[' in err and b'FOREGROUND_START_COLOR' in err
        native.reload()
        assert native.attrs['State']['Running']
        print('PASS native log observer cancellation and ANSI color without TTY, separate stdout/stderr', flush=True)
    finally:
        for process in observers.values():
            stop_observer(process)
        native.stop(timeout=5)
        assert b'FOREGROUND_STOP' in native.logs()
        native.remove()


async def check_core_tail(identifier):
    container = await a.Container.get(identifier, labels=LABEL)
    async with aclosing(container.tail('stdout')) as output:
        async with asyncio.timeout(10):
            while b'FOREGROUND_READY' not in await anext(output):
                ...
        caller_thread = a.Thread.get_current()
        next_future = caller_thread.run(anext, output)
        await a.sleep(0.2)
        assert not next_future.is_done()
        async with asyncio.timeout(5):
            await next_future.acancel()
        assert next_future.status == a.Future.CANCELLED
    assert (await container.execute(['true'])).exit_code == 0
    print('PASS current Core tail quiet cancellation with running container', flush=True)


async def foreground(identifier):
    container = await a.Container.get(identifier, labels=LABEL)
    try:
        lifetime_future = await container.start()
        print('LIFETIME_READY', flush=True)
        await lifetime_future
    finally:
        await container.stop()


async def observe(identifier):
    container = await a.Container.get(identifier, labels=LABEL)
    async with aclosing(container.tail()) as output:
        async for chunk in output:
            sys.stdout.buffer.write(chunk)
            sys.stdout.buffer.flush()


def run_child(operation, identifier):
    worker_thread = a.Thread()
    lifetime_future = worker_thread.start(partial(operation, identifier))
    try:
        lifetime_future.get_result()
    except KeyboardInterrupt:
        lifetime_future.cancel()
    finally:
        worker_thread.stop()


def verify_foreground(phase):
    native = create(phase)
    child = subprocess.Popen([sys.executable, __file__, 'foreground', native.id],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            native.reload()
            status = native.attrs['State']
            if status['Running'] and status['Health']['Status'] == (
                    'starting' if phase == 'startup-interrupt' else 'healthy'):
                if b'FOREGROUND_HANDLER_READY' in native.logs():
                    break
            if child.poll() is not None:
                raise AssertionError(child.communicate())
            time.sleep(0.1)
        else:
            raise AssertionError('Never reached ' + phase)
        child.send_signal(signal.SIGINT)
        out, err = child.communicate(timeout=20)
        assert child.returncode == 0, (out, err)
        native.reload()
        assert not native.attrs['State']['Running']
        assert b'FOREGROUND_STOP' in native.logs(), (native.attrs['State'], native.logs(), out, err)
        print('PASS Ctrl-C stops native lifetime in ' + phase, flush=True)
    finally:
        if child.poll() is None:
            child.kill()
            child.communicate()
        native.remove(force=True)


def main():
    check_before_start()
    native = create('quiet')
    try:
        native.start()
        result = subprocess.run([sys.executable, __file__, 'tail', native.id],
            capture_output=True, timeout=25)
        print('CORE_TAIL_RESULT', result.returncode, result.stdout.decode(), result.stderr.decode(), flush=True)
        assert result.returncode == 0
    except subprocess.TimeoutExpired as error:
        print('CORE_TAIL_TIMEOUT', repr(error.stdout), repr(error.stderr), flush=True)
    finally:
        native.remove(force=True)
    verify_foreground('startup-interrupt')
    verify_foreground('ready-interrupt')
    native = create('tail-cli')
    try:
        native.start()
        child = subprocess.Popen([sys.executable, __file__, 'observe', native.id],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            deadline = time.monotonic() + 20
            while time.monotonic() < deadline:
                if b'FOREGROUND_READY' in native.logs():
                    break
                time.sleep(0.1)
            else:
                raise AssertionError('Application never reached idle')
            time.sleep(0.5)
            child.send_signal(signal.SIGINT)
            out, err = child.communicate(timeout=10)
            assert child.returncode == 0 and b'FOREGROUND_READY' in out, (out, err)
            native.reload()
            assert native.attrs['State']['Running']
            print('PASS standalone tail command SIGINT on idle native logs leaves container running', flush=True)
        finally:
            if child.poll() is None:
                child.kill()
                child.communicate()
    finally:
        native.remove(force=True)
    print('EXPERIMENT_COMPLETE', flush=True)


if __name__ == '__main__':
    if len(sys.argv) == 3:
        _, operation, identifier = sys.argv
        run_child({'foreground': foreground, 'tail': check_core_tail, 'observe': observe}[operation], identifier)
    else:
        main()
