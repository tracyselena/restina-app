"""The app's window server must not look up the computer's name."""
import http.server
import socket
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import eyecare


class LocalServerTest(unittest.TestCase):

    def test_starting_never_looks_up_a_name(self):
        with mock.patch.object(socket, 'getfqdn') as getfqdn:
            server = eyecare.local_server(http.server.BaseHTTPRequestHandler)
            server.server_close()
        getfqdn.assert_not_called()
