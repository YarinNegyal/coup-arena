"""Per-decision wall-clock time limit using a persistent bot subprocess.

Works with the Windows VS Code Python workflow. Subprocesses are separate
from the engine, but are NOT a secure sandbox for untrusted files.
"""
from __future__ import annotations

import json
from pathlib import Path
import queue
import subprocess
import sys
import threading


WORKER = Path(__file__).with_name('bot_worker.py')


class BotWorker:
    def __init__(self, spec: str, timeout: float = 0.5):
        if timeout <= 0:
            raise ValueError('Decision timeout must be positive')
        self.spec = spec
        self.timeout = timeout
        self.process = None
        self.output = None

    @staticmethod
    def _reader(stream, output):
        for line in stream:
            output.put(line)
        output.put(None)

    def _start(self):
        self.process = subprocess.Popen(
            [sys.executable, '-u', str(WORKER), self.spec],
            cwd=str(WORKER.parent), stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            encoding='utf-8', bufsize=1,
        )
        self.output = queue.Queue()
        threading.Thread(target=self._reader, args=(self.process.stdout, self.output), daemon=True).start()
        try:
            handshake = self.output.get(timeout=8.0)  # startup/import is not a game decision
            packet = json.loads(handshake) if handshake else {}
            if not packet.get('ready'):
                raise RuntimeError(str(packet.get('error', 'Bot failed to start')))
        except (queue.Empty, json.JSONDecodeError) as exc:
            self.close()
            raise RuntimeError('Bot failed to start within 8 seconds') from exc

    def __call__(self, observation: dict) -> dict:
        if self.process is None or self.process.poll() is not None:
            self.close()
            self._start()
        try:
            self.process.stdin.write(json.dumps(observation, separators=(',', ':')) + '\n')
            self.process.stdin.flush()
        except (OSError, BrokenPipeError) as exc:
            self.close()
            raise RuntimeError('Bot process could not receive the decision') from exc
        try:
            line = self.output.get(timeout=self.timeout)
        except queue.Empty as exc:
            self.close()  # actually terminates a stuck bot, even on Windows
            raise TimeoutError(f'Exceeded {self.timeout:g}s decision limit') from exc
        if line is None:
            self.close()
            raise RuntimeError('Bot process exited unexpectedly')
        try:
            packet = json.loads(line)
        except json.JSONDecodeError as exc:
            self.close()
            raise RuntimeError('Bot sent an invalid response') from exc
        if 'error' in packet:
            raise RuntimeError(packet['error'])
        return packet.get('choice')

    def close(self):
        proc = self.process
        self.process = None
        self.output = None
        if proc is not None:
            if proc.poll() is None:
                proc.kill()
            try:
                proc.communicate(timeout=0.5)
            except (subprocess.TimeoutExpired, OSError, ValueError):
                pass
