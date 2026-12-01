"""One trusted-friends bot process, speaking JSON-lines over stdin/stdout.

Isolation is for ordinary crash/timeout containment, NOT a security sandbox.
Python bots can still access the filesystem or network if they try.
"""
from __future__ import annotations

import importlib
import json
import sys


def main() -> None:
    if len(sys.argv) != 2 or ':' not in sys.argv[1]:
        raise ValueError('Expected module:function argument')
    module_name, function_name = sys.argv[1].split(':', 1)
    protocol = sys.stdout
    sys.stdout = sys.stderr  # ordinary bot prints must not corrupt the protocol
    try:
        decide = getattr(importlib.import_module(module_name), function_name)
        if not callable(decide):
            raise TypeError(f'{sys.argv[1]} is not callable')
    except Exception as exc:
        protocol.write(json.dumps({'error': f'Import failed: {type(exc).__name__}: {str(exc)[:160]}'}) + '\n')
        protocol.flush()
        return
    protocol.write(json.dumps({'ready': True}) + '\n')
    protocol.flush()
    for line in sys.stdin:
        try:
            result = {'choice': decide(json.loads(line))}
        except BaseException as exc:
            result = {'error': f'{type(exc).__name__}: {str(exc)[:160]}'}
        protocol.write(json.dumps(result, ensure_ascii=False, default=str) + '\n')
        protocol.flush()


if __name__ == '__main__':
    main()
