"""Encryption on the customer's machine. Nobody else ever sees a readable byte.

The live server holds only a public key. It can lock files and never unlock them, so whoever steals its
credentials, or an agent that uses them, can neither read old backups nor destroy the key that opens them.

Sealed file: 32 byte one-time X25519 public key, then AES-256-GCM segments (ephemeral-static Diffie-Hellman and
HKDF, the outline of RFC 9180). The nonce is the segment number plus an end mark, so segments cannot be
reordered, repeated or cut off (the STREAM construction, Hoang et al., 2015).

Encryption matters for the proof too: a miner cannot shrink the bytes or make them up again on demand.
"""
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.hashes import SHA256
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

START, TAG, HEAD, SEGMENT = 32, 16, 8, 1 << 20  # SEGMENT counts sealed bytes


def _cipher(shared, once, lock):
    return AESGCM(HKDF(SHA256(), 32, once + lock, b"antipode file key").derive(shared))


def _nonce(number, last):
    return number.to_bytes(11, "big") + bytes([last])


def seal(data, lock):
    """`lock` is the 32 byte public half of the recovery key."""
    once, room = X25519PrivateKey.generate(), SEGMENT - TAG
    start = once.public_key().public_bytes_raw()
    body = len(data).to_bytes(HEAD, "big") + data
    segments = 1  # sealed size is a whole number of MiB: hides the exact size, and leaves no tiny files
    while (total := -(-(START + len(body) + segments * TAG) // SEGMENT) * SEGMENT) - START > segments * SEGMENT:
        segments += 1
    body += bytes(total - START - segments * TAG - len(body))  # fill the last MiB
    cipher = _cipher(once.exchange(X25519PublicKey.from_public_bytes(lock)), start, lock)
    return start + b"".join(cipher.encrypt(_nonce(i, i == segments - 1), body[i * room:(i + 1) * room], None)
                           for i in range(segments))


def unseal(sealed, key):
    """`key` is the X25519 private key. Raises cryptography.exceptions.InvalidTag if a single bit is wrong."""
    start, sealed = bytes(sealed[:START]), memoryview(sealed)[START:]
    cipher = _cipher(key.exchange(X25519PublicKey.from_public_bytes(start)), start, key.public_key().public_bytes_raw())
    count = -(-len(sealed) // SEGMENT)
    body = b"".join(cipher.decrypt(_nonce(i, i == count - 1), sealed[i * SEGMENT:(i + 1) * SEGMENT], None)
                    for i in range(count))
    return body[HEAD:HEAD + int.from_bytes(body[:HEAD], "big")]
