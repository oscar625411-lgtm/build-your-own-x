"""Step 1 미니 HTTP 서버의 동작을 검증하는 자동화 테스트.

외부 테스트 라이브러리를 설치하지 않고도 실행할 수 있도록
파이썬 표준 라이브러리 `unittest`만 사용했습니다.
"""

from __future__ import annotations

import socket
import threading
import unittest
import urllib.request

from server import DEFAULT_BODY, SimpleHttpServer, build_http_response


class TestBuildHttpResponse(unittest.TestCase):
    """HTTP 응답 조립 함수(build_http_response)의 단위 테스트."""

    def test_default_response_structure(self) -> None:
        r"""기본 응답이 HTTP/1.1 상태 줄, 필수 헤더, 빈 줄(\r\n\r\n), 본문 구조를 지키는지 검증합니다."""
        raw = build_http_response()

        # 헤더와 본문은 반드시 \r\n\r\n 으로 구분되어야 합니다.
        self.assertIn(b"\r\n\r\n", raw)
        header_bytes, body_bytes = raw.split(b"\r\n\r\n", maxsplit=1)
        header_text = header_bytes.decode("utf-8")

        self.assertTrue(header_text.startswith("HTTP/1.1 200 OK\r\n"))
        self.assertIn("Content-Type: text/plain; charset=utf-8", header_text)
        self.assertIn(f"Content-Length: {len(DEFAULT_BODY.encode('utf-8'))}", header_text)
        self.assertIn("Connection: close", header_text)
        self.assertEqual(body_bytes, DEFAULT_BODY.encode("utf-8"))

    def test_content_length_uses_utf8_byte_length_not_char_length(self) -> None:
        """한글처럼 멀티바이트 문자가 포함될 때 Content-Length가 글자 수가 아닌 바이트 수인지 검증합니다."""
        korean_body = "안녕!"  # 글자 수는 3이지만, UTF-8 바이트 수는 3 + 3 + 1 = 7바이트입니다.
        raw = build_http_response(body=korean_body)
        header_bytes, body_bytes = raw.split(b"\r\n\r\n", maxsplit=1)
        header_text = header_bytes.decode("utf-8")

        self.assertEqual(len(korean_body), 3)
        self.assertEqual(len(body_bytes), 7)
        self.assertIn("Content-Length: 7", header_text)


class TestSimpleHttpServer(unittest.TestCase):
    """실제 TCP 소켓을 열고 통신하는 통합 테스트."""

    def setUp(self) -> None:
        """각 테스트 실행 전 임시 포트(port=0)에 서버를 띄우고 백그라운드 스레드에서 실행합니다."""
        # port=0을 쓰면 OS가 비어 있는 포트를 자동 배정하므로,
        # 이미 8080 포트가 사용 중이어도 테스트가 충돌하지 않습니다.
        self.server = SimpleHttpServer(host="127.0.0.1", port=0)
        self.server.start()

        # 테스트 코드는 메인 스레드에서 클라이언트로 접속해야 하므로,
        # 서버의 무한 루프(serve_forever)는 별도 데몬 스레드에서 실행합니다.
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        """각 테스트가 끝나면 서버를 안전하게 종료하고 스레드가 끝날 때까지 기다립니다."""
        self.server.stop()
        self.thread.join(timeout=2.0)

    def test_raw_tcp_socket_exchange(self) -> None:
        """순수 TCP 소켓으로 원시 HTTP 요청을 보냈을 때 올바른 원시 HTTP 응답이 오는지 확인합니다."""
        raw_request = (
            b"GET / HTTP/1.1\r\n"
            b"Host: 127.0.0.1\r\n"
            b"\r\n"
        )

        # 클라이언트 소켓을 열어 원시 HTTP 요청 바이트를 직접 전송합니다.
        with socket.create_connection((self.server.host, self.server.port), timeout=2.0) as sock:
            sock.sendall(raw_request)

            # 서버가 Connection: close 로 응답 후 연결을 닫으므로,
            # 빈 바이트(b"")가 올 때까지 조각(chunk)을 모두 모아 읽습니다.
            chunks: list[bytes] = []
            while True:
                chunk = sock.recv(4096)
                if not chunk:
                    break
                chunks.append(chunk)

        raw_response = b"".join(chunks)
        expected = build_http_response(DEFAULT_BODY)
        self.assertEqual(raw_response, expected)

    def test_standard_http_client_can_parse_response(self) -> None:
        """실제 표준 HTTP 클라이언트(urllib)가 우리 서버의 응답을 정상 파싱하는지 검증합니다."""
        url = f"http://{self.server.host}:{self.server.port}/hello"
        with urllib.request.urlopen(url, timeout=2.0) as response:
            self.assertEqual(response.status, 200)
            self.assertEqual(response.headers.get("Content-Type"), "text/plain; charset=utf-8")
            self.assertEqual(response.read().decode("utf-8"), DEFAULT_BODY)

    def test_multiple_sequential_requests(self) -> None:
        """첫 번째 요청 처리 후에도 서버가 종료되지 않고 다음 요청들을 계속 처리하는지 확인합니다."""
        for i in range(3):
            url = f"http://{self.server.host}:{self.server.port}/request-{i}"
            with urllib.request.urlopen(url, timeout=2.0) as response:
                self.assertEqual(response.status, 200)
                self.assertEqual(response.read().decode("utf-8"), DEFAULT_BODY)


if __name__ == "__main__":
    unittest.main(verbosity=2)
