"""Process-interruption evidence for an explicitly enabled registered system run."""
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
import time


_ACTIVE = ContextVar('mechanical_r2_checkpoint_writer', default=None)
_SEGMENT = re.compile(r'[A-Za-z0-9]+(?:[-_][A-Za-z0-9]+)*')
_BINDING_FIELDS = ('source_commit', 'stage_id', 'run_id', 'frozen_descriptor_canonical_sha256', 'checkpoints')
MAX_CHUNK_BYTES = 4 * 1024 * 1024


def _segments(name):
    if not isinstance(name, str):
        raise ValueError(f'Unsafe checkpoint name: {name!r}')
    parts = name.split('/')
    if not all(_SEGMENT.fullmatch(part) for part in parts):
        raise ValueError(f'Unsafe checkpoint name: {name!r}')
    return parts


def checkpoint_path(root, run_id):
    if len(_segments(run_id)) != 1:
        raise ValueError(f'Unsafe checkpoint run ID: {run_id!r}')
    return Path(root) / '.tools' / 'mechanical-r2-runner' / (run_id + '-checkpoints')


def require_fresh_checkpoint(path):
    if path.exists() or path.is_symlink():
        raise FileExistsError(f'Run checkpoints must not already exist: {path}')


def _json_line(value):
    return (json.dumps(value, separators=(',', ':'), allow_nan=False) + '\n').encode()


def _publish(path, content):
    # A same-directory hard link publishes the complete file without replacing
    # a prior artifact. After an interruption an orphan .pending file is raw.
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix='.pending-', delete=False) as tmp:
        pending = Path(tmp.name)
        try:
            tmp.write(content)
            tmp.flush()
            os.fsync(tmp.fileno())
            os.link(pending, path)
        finally:
            pending.unlink()


class _Writer:
    def __init__(self, target, binding, max_chunk_bytes):
        self.target = target
        self.binding = binding
        self.max_chunk_bytes = max_chunk_bytes
        self.chunk = None
        self.chunk_number = 0
        self.chunk_bytes = 0
        self.current_phase = ''
        self.started = time.monotonic()

    def close(self):
        if self.chunk is not None:
            self.chunk.close()

    def event(self, event, **detail):
        line = _json_line(dict(event=event, phase=self.current_phase,
                               run_seconds=time.monotonic() - self.started, **detail))
        if len(line) > self.max_chunk_bytes:
            raise ValueError('A checkpoint event exceeds the journal chunk limit')
        if self.chunk is None or self.chunk_bytes + len(line) > self.max_chunk_bytes:
            self.close()
            self.chunk_number += 1
            self.chunk = (self.target / f'journal-{self.chunk_number:08d}.jsonl').open('xb')
            self.chunk_bytes = 0
        self.chunk.write(line)
        self.chunk.flush()
        self.chunk_bytes += len(line)


@contextmanager
def recording(target, start, manifest, *, max_chunk_bytes=MAX_CHUNK_BYTES):
    if not 0 < max_chunk_bytes <= MAX_CHUNK_BYTES:
        raise ValueError('Invalid checkpoint journal chunk limit')
    if manifest.get('checkpoints') is not True:
        raise ValueError('Checkpoint journal requires an enabled start record')
    start_bytes = start.read_bytes()
    stored = json.loads(start_bytes)
    binding = {key: manifest[key] for key in _BINDING_FIELDS}
    if any(type(stored.get(key)) is not type(value) or stored[key] != value for key, value in binding.items()):
        raise ValueError('Checkpoint provenance disagrees with the registered start record')
    binding.update(schema_version=1, start_record=start.name,
                   start_record_sha256=hashlib.sha256(start_bytes).hexdigest(),
                   journal_start_utc=datetime.now(timezone.utc).isoformat(), max_chunk_bytes=max_chunk_bytes)
    target.mkdir(exist_ok=False)
    _publish(target / 'binding.json', _json_line(binding))
    writer = _Writer(target, binding, max_chunk_bytes)
    token = _ACTIVE.set(writer)
    try:
        yield
    finally:
        _ACTIVE.reset(token)
        writer.close()


@contextmanager
def phase(name):
    writer = _ACTIVE.get()
    if writer is None:
        yield
        return
    _segments(name)
    previous = writer.current_phase
    writer.current_phase = f'{previous}/{name}' if previous else name
    started = time.monotonic()
    try:
        writer.event('phase-start')
        yield
        writer.event('phase-end', elapsed_seconds=time.monotonic() - started)
    finally:
        writer.current_phase = previous


def snapshot(name, data, *, scope='PRE-EXPORT/PARTIAL'):
    writer = _ACTIVE.get()
    if writer is None:
        return
    path = writer.target / ('partial-' + '--'.join(_segments(name)) + '.json')
    _publish(path, _json_line(dict(scope=scope, eligible_final_verdict=False, checkpoint=name,
                                   start_record_sha256=writer.binding['start_record_sha256'], data=data)))


def measured(name, operation, *args, save=False, **kwargs):
    with phase(name):
        result = operation(*args, **kwargs)
        if save:
            snapshot(name, result)
        return result


def pair_started(i, j):
    writer = _ACTIVE.get()
    if writer is not None:
        writer.event('pair-start', pair=[i, j])


def pair_ended(i, j, query_error):
    writer = _ACTIVE.get()
    if writer is not None:
        writer.event('pair-end', pair=[i, j], query_error=query_error)
