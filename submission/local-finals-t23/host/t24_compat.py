"""Python 3.8 host compatibility for the frozen T23 verifier."""
import hashlib


def is_relative(path, parent):
    try:
        path.relative_to(parent)
    except ValueError:
        return False
    return True


def sha256_stream(stream):
    digest = hashlib.sha256()
    for block in iter(lambda: stream.read(1024 * 1024), b""):
        digest.update(block)
    return digest.hexdigest()
