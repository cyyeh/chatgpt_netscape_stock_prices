import http.client
import threading
import unittest
from http.server import ThreadingHTTPServer
from unittest.mock import patch

import main
from main import StaticHandler


class FakeServer:
    instance = None

    def __init__(self, address, handler) -> None:
        self.address = address
        self.handler = handler
        self.served = False
        self.closed = False
        FakeServer.instance = self

    def serve_forever(self) -> None:
        self.served = True

    def server_close(self) -> None:
        self.closed = True


class StaticHandlerTest(unittest.TestCase):
    def test_main_installs_downloaded_csv_before_serving(self) -> None:
        csv_bytes = b"observation_date,NASDAQCOM\n1994-12-19,751.00\n"

        with patch.object(main, "download_nasdaq_csv", return_value=csv_bytes), patch.object(
            main, "ThreadingHTTPServer", FakeServer
        ), patch.object(main, "choose_port", return_value=8766):
            main.main()

        server = FakeServer.instance
        self.assertIsNotNone(server)
        self.assertEqual(StaticHandler.csv_bytes, csv_bytes)
        self.assertEqual(server.address, ("127.0.0.1", 8766))
        self.assertIs(server.handler, StaticHandler)
        self.assertTrue(server.served)
        self.assertTrue(server.closed)

    def test_serves_bundled_csv_from_same_origin(self) -> None:
        csv_bytes = b"observation_date,NASDAQCOM\n1994-12-19,751.00\n"
        StaticHandler.csv_bytes = csv_bytes
        server = ThreadingHTTPServer(("127.0.0.1", 0), StaticHandler)
        thread = threading.Thread(target=server.handle_request)
        thread.start()

        try:
            connection = http.client.HTTPConnection(*server.server_address, timeout=5)
            connection.request("GET", "/nasdaqcom.csv")
            response = connection.getresponse()
            body = response.read()

            self.assertEqual(response.status, 200)
            self.assertEqual(response.getheader("Content-Type"), "text/csv; charset=utf-8")
            self.assertEqual(body, csv_bytes)
        finally:
            connection.close()
            thread.join(timeout=5)
            server.server_close()


if __name__ == "__main__":
    unittest.main()
