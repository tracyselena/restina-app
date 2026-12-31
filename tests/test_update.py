"""An update is installed only if it was signed with the release key."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import eyecare


def openssl(*args):
    subprocess.run(['openssl', *args], check=True, capture_output=True)


class SignatureTest(unittest.TestCase):

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        d = Path(tmp.name)
        key, public = d / 'private.pem', d / 'public.pem'
        openssl('genrsa', '-out', str(key), '2048')
        openssl('rsa', '-in', str(key), '-pubout', '-out', str(public))
        self.file, self.sig = d / 'Restina.dmg', d / 'Restina.dmg.sig'
        self.file.write_bytes(b'a release')
        openssl('dgst', '-sha256', '-sign', str(key), '-out', str(self.sig),
                str(self.file))
        self.public = public.read_text()

    def good(self, key=None):
        return eyecare.signature_is_good(self.file, self.sig, key or self.public)

    def test_accepts_the_signed_file(self):
        self.assertTrue(self.good())

    def test_refuses_a_changed_file(self):
        self.file.write_bytes(b'something else')
        self.assertFalse(self.good())

    def test_refuses_another_key(self):
        self.assertFalse(self.good(eyecare.UPDATE_PUBLIC_KEY))
