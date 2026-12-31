"""Step 1: TCP 소켓으로 가장 단순한 HTTP/1.1 응답("Hello, World!") 돌려주기.

외부 웹 프레임워크나 파이썬 내장 `http.server`를 쓰지 않고,
운영체제가 제공하는 가장 낮은 수준의 네트워크 창구인 `socket`만 사용해서
웹 서버가 브라우저와 어떻게 대화하는지 원리를 직접 확인합니다.
"""

from __future__ import annotations

import socket

# 기본 응답 본문: 어떤 경로로 접속하든 Step 1에서는 이 문자열을 돌려줍니다.
DEFAULT_BODY = "Hello, World!\n"


def build_http_response(
    body: str = DEFAULT_BODY,
    content_type: str = "text/plain; charset=utf-8",
) -> bytes:
    """문자열 본문을 HTTP/1.1 규격에 맞는 원시 바이트(bytes) 응답으로 조립합니다.

    네트워크(TCP 소켓)는 파이썬 문자열(str)이 아니라 바이트(bytes)만 주고받을 수 있습니다.
    따라서 먼저 본문을 UTF-8 바이트로 바꾼 뒤, 정확한 바이트 길이를 Content-Length에 적습니다.
    """
    # 왜 len(body)가 아니라 len(body_bytes)를 쓸까요?
    # 영어 1글자는 UTF-8에서 1바이트지만, 한글 1글자는 3바이트입니다.
    # HTTP의 Content-Length는 '글자 수'가 아니라 반드시 '바이트 수'여야 하므로
    # 인코딩을 먼저 수행한 뒤 바이트 길이를 측정해야 브라우저가 응답을 끝까지 정확히 읽습니다.
    body_bytes = body.encode("utf-8")

    # HTTP/1.1 표준(RFC 9112)은 줄바꿈으로 LF(\n)가 아니라 CRLF(\r\n)를 사용합니다.
    # 특히 헤더와 본문 사이에는 반드시 '빈 줄 하나(\r\n\r\n)'가 들어가야
    # 클라이언트가 "여기까지가 헤더이고, 다음부터가 본문이구나!"라고 구분할 수 있습니다.
    header_lines = [
        "HTTP/1.1 200 OK",  # 상태 줄: 프로토콜 버전 + 상태 코드 + 상태 문구
        f"Content-Type: {content_type}",  # 본문의 형식과 문자 인코딩 안내
        f"Content-Length: {len(body_bytes)}",  # 본문이 몇 바이트인지 명시
        "Connection: close",  # Step 1은 응답 1번 후 연결을 닫는 단순 모델임을 명시
    ]
    header_block = "\r\n".join(header_lines) + "\r\n\r\n"

    # HTTP 헤더는 ASCII(또는 ISO-8859-1) 호환 바이트로 인코딩하고, 뒤에 본문 바이트를 붙입니다.
    return header_block.encode("utf-8") + body_bytes


def handle_client(
    client_socket: socket.socket,
    body: str = DEFAULT_BODY,
) -> None:
    """연결된 클라이언트 1명의 요청을 읽고 고정된 HTTP 응답을 보낸 뒤 연결을 닫습니다."""
    # with 문을 쓰면 중간에 예외가 발생해도 소켓이 자동으로 close() 되어
    # 파일 디스크립터(연결 자원)가 새는(leak) 문제를 막을 수 있습니다.
    with client_socket:
        # 1단계(요청 수신): 클라이언트가 보낸 원시 HTTP 요청 바이트를 최대 4096바이트 읽습니다.
        # Step 1에서는 요청 내용을 분석하지 않지만, 데이터를 읽지 않고 바로 닫으면
        # 일부 클라이언트에서 TCP RST(연결 강제 초기화) 오류가 날 수 있어 먼저 읽어줍니다.
        request_bytes = client_socket.recv(4096)
        if not request_bytes:
            # 클라이언트가 아무 데이터도 보내지 않고 연결을 먼저 끊은 경우 조용히 종료합니다.
            return

        # 2단계(응답 생성): HTTP/1.1 규격에 맞는 바이트 응답을 만듭니다.
        response_bytes = build_http_response(body=body)

        # 3단계(응답 전송): send() 대신 sendall()을 쓰는 이유!
        # send()는 운영체제 버퍼가 꽉 차면 일부 바이트만 보내고 반환할 수 있습니다.
        # sendall()은 모든 바이트가 완전히 전송될 때까지 내부적으로 반복해서 보내줍니다.
        client_socket.sendall(response_bytes)


class SimpleHttpServer:
    """가장 기본적인 단일 스레드 TCP 기반 HTTP 서버."""

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 8080,
        body: str = DEFAULT_BODY,
    ) -> None:
        # 127.0.0.1(localhost)은 내 컴퓨터 내부에서만 접속 가능한 루프백 주소입니다.
        self.host = host
        # port=0을 넘기면 운영체제가 비어 있는 임시 포트를 자동으로 배정해 줍니다(테스트에 유용).
        self.port = port
        self.body = body
        self._server_socket: socket.socket | None = None
        self._running = False

    def start(self) -> None:
        """서버 소켓을 생성하고 지정한 (host, port)에서 연결 대기를 시작합니다."""
        # AF_INET: IPv4 주소 체계 사용
        # SOCK_STREAM: 신뢰성 있는 바이트 스트림 전송을 보장하는 TCP 프로토콜 사용
        server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)

        # SO_REUSEADDR 옵션을 켜는 이유:
        # 서버를 껐다가 바로 다시 켤 때, 직전 연결이 OS의 TIME_WAIT 상태에 남아 있으면
        # "Address already in use" 에러가 발생합니다. 이 옵션을 켜면 같은 포트를 즉시 재사용할 수 있습니다.
        server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)

        # 1) bind: 이 소켓에 IP 주소와 포트 번호(가게 주소와 문 번호)를 할당합니다.
        server_socket.bind((self.host, self.port))

        # 2) listen: 클라이언트의 연결 요청을 받을 수 있는 '수신 대기' 상태로 전환합니다.
        # 인자 5는 아직 accept()되지 못한 대기 연결을 OS 커널 큐에 몇 개까지 쌓아둘지(backlog) 뜻합니다.
        server_socket.listen(5)

        # accept()가 영원히 멈춰(block) 있으면 stop()이나 Ctrl+C에 반응하기 어렵습니다.
        # 0.5초마다 타임아웃이 발생하게 두면 루프가 self._running 상태를 주기적으로 확인할 수 있습니다.
        server_socket.settimeout(0.5)

        # port=0으로 시작했을 때 OS가 실제로 배정한 포트 번호를 getsockname()으로 확인해 저장합니다.
        _, actual_port = server_socket.getsockname()
        self.port = actual_port
        self._server_socket = server_socket
        self._running = True

    def serve_forever(self) -> None:
        """클라이언트 연결을 무한 반복으로 수락하고 순차적으로 처리합니다."""
        if self._server_socket is None:
            self.start()

        assert self._server_socket is not None
        print(f"[Step 1] 미니 HTTP 서버 시작: http://{self.host}:{self.port}")

        try:
            while self._running:
                try:
                    # 3) accept: 대기 중인 클라이언트 연결 1건을 수락합니다.
                    # 이때 '문지기 소켓(server_socket)'은 계속 새 손님을 기다리고,
                    # 실제 손님과 대화할 '전용 소켓(client_socket)'이 새로 만들어져 반환됩니다.
                    client_socket, client_address = self._server_socket.accept()
                except socket.timeout:
                    # 0.5초 동안 새 손님이 없었을 뿐이므로, self._running을 다시 확인하고 계속 대기합니다.
                    continue
                except OSError:
                    # stop() 호출로 서버 소켓이 닫힌 경우 루프를 빠져나갑니다.
                    break

                print(f"[접속] 클라이언트 연결됨: {client_address}")
                handle_client(client_socket, body=self.body)
        except KeyboardInterrupt:
            print("\n[종료] 사용자 요청(Ctrl+C)으로 서버를 종료합니다.")
        finally:
            self.stop()

    def stop(self) -> None:
        """서버 루프를 중단하고 문지기 소켓을 닫아 포트를 OS에 반납합니다."""
        self._running = False
        if self._server_socket is not None:
            try:
                self._server_socket.close()
            finally:
                self._server_socket = None


if __name__ == "__main__":
    # 이 파일을 직접 실행(`python3 server.py`)하면 8080 포트에서 서버가 열립니다.
    server = SimpleHttpServer(host="127.0.0.1", port=8080)
    server.serve_forever()
