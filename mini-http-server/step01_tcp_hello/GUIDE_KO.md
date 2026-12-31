# Step 1: TCP 소켓으로 "Hello, World!" 응답하기

> **목표**: 웹 프레임워크 없이 파이썬 표준 `socket`만으로
> 브라우저나 `curl`이 이해할 수 있는 가장 단순한 HTTP/1.1 서버를 만듭니다.

---

## 1. 이번 단계의 핵심 원리 (쉬운 비유)

웹 서버를 **"작은 카페의 안내 데스크"**라고 생각해 보세요.

1. **가게 열기 (`bind` + `listen`)**
   - `127.0.0.1`은 **건물 주소**, `8080`은 **출입문 번호(포트)**입니다.
   - 문에 간판을 걸고(`bind`) 손님이 줄 설 수 있게 문을 열어 둡니다(`listen`).
2. **손님 맞이 (`accept`)**
   - 손님이 오면 안내원(`server_socket`)은 문 앞을 계속 지키면서,
     방금 온 손님과 대화할 **전용 직원(`client_socket`)**을 하나 붙여 줍니다.
3. **주문 받고 정해진 인사 건네기 (`recv` → `sendall` → `close`)**
   - Step 1에서는 손님이 무엇을 주문하든(`GET /`든 `GET /coffee`든)
     먼저 요청을 받아 읽은 뒤(`recv`),
     HTTP 규칙에 맞춘 `"Hello, World!"` 응답을 건네고(`sendall`) 대화를 마칩니다(`close`).

---

## 2. 한눈에 보는 요청 → 처리 → 응답 흐름

모바일에서도 줄이 깨지지 않도록 세로 흐름도로 정리했습니다.

```text
  [클라이언트 (브라우저 / curl)]
                │
                │ 1. TCP 연결 요청
                ▼
  [서버 문지기 소켓 (server_socket)]
   bind(127.0.0.1, 8080) → listen(5)
                │
                │ 2. accept()로 전용 소켓 생성
                ▼
  [전용 대화 소켓 (client_socket)]
                │
                ├─ 3. recv(4096)
                │     원시 HTTP 요청 바이트 수신
                │
                ├─ 4. build_http_response()
                │     상태줄 + 헤더 + \r\n\r\n + 본문 조립
                │
                ├─ 5. sendall(response_bytes)
                │     HTTP/1.1 응답 바이트 전송
                │
                └─ 6. close()
                      연결 종료 (다음 손님 대기)
                │
                ▼
  [클라이언트: "Hello, World!" 화면 표시]
```

---

## 3. 실제로 주고받는 원시 텍스트(HTTP 요청/응답)

HTTP는 마법 같은 바이너리가 아니라, **정해진 규칙대로 작성된 텍스트(바이트)**입니다.
줄 끝마다 눈에 보이지 않는 `\r\n`(CRLF)이 붙는다는 점에 주목하세요!

### 클라이언트가 서버로 보내는 원시 요청 (예시)

```text
GET / HTTP/1.1\r\n
Host: 127.0.0.1:8080\r\n
User-Agent: curl/8.5.0\r\n
Accept: */*\r\n
\r\n
```

### 우리 서버가 클라이언트로 돌려주는 원시 응답

```text
HTTP/1.1 200 OK\r\n
Content-Type: text/plain; charset=utf-8\r\n
Content-Length: 14\r\n
Connection: close\r\n
\r\n
Hello, World!\n
```

- **상태 줄**: `HTTP/1.1 200 OK` (버전 + 성공 코드 200 + 설명)
- **헤더들**: 본문의 종류(`Content-Type`), 크기(`Content-Length`), 연결 방식(`Connection`)
- **빈 줄 (`\r\n\r\n`)**: "여기까지가 헤더, 다음부터가 본문!"을 알리는 경계선
- **본문 (Body)**: `Hello, World!\n` (정확히 14바이트)

---

## 4. 새로 등장한 핵심 개념 3가지

### ① 소켓 생명주기 (`bind` → `listen` → `accept`)
- `bind((host, port))`: 이 프로그램이 사용할 IP와 포트를 OS에 등록합니다.
- `listen(backlog)`: 외부 연결 요청을 받을 수 있는 대기 상태로 전환합니다.
- `accept()`: 연결이 들어오면 **새 통신용 소켓(`client_socket`)**을 반환합니다. 문지기 소켓은 계속 살아 있어 다음 손님을 받을 수 있습니다.

### ② `Content-Length`는 '글자 수'가 아니라 '바이트 수'
- 영어 `"Hello, World!\n"`은 14글자이자 14바이트입니다.
- 하지만 한글 `"안녕!"`은 3글자이지만 UTF-8로 인코딩하면 **7바이트**(3+3+1)입니다.
- 반드시 `body.encode("utf-8")` 후 `len(body_bytes)`를 넣어야 브라우저가 응답 끝을 정확히 파악합니다.

### ③ `SO_REUSEADDR` 옵션
- 서버를 껐다가 바로 다시 실행할 때, OS가 직전 연결을 정리하는 `TIME_WAIT` 상태 때문에 `Address already in use` 에러가 날 수 있습니다.
- `setsockopt(SOL_SOCKET, SO_REUSEADDR, 1)`을 설정하면 개발 중 서버를 즉시 재시작할 수 있습니다.

---

## 5. 테스트 실행 방법 및 결과 확인 포인트

### 방법 A: 자동화 테스트 실행

저장소 루트에서 아래 명령을 실행합니다.

```bash
python3 -m unittest discover -s mini-http-server/step01_tcp_hello -v
```

**확인 포인트**:
- `Ran 5 tests ... OK`가 출력되어야 합니다.
- 한글 바이트 길이 검증(`Content-Length: 7`), 순수 TCP 소켓 통신, 파이썬 표준 `urllib` HTTP 클라이언트 호환성, 연속 요청 처리가 모두 통과하는지 확인하세요.

### 방법 B: 서버 직접 띄우고 `curl`로 원시 헤더 눈으로 보기

터미널 1에서 서버 실행:

```bash
python3 mini-http-server/step01_tcp_hello/server.py
```

터미널 2에서 요청 전송 (`-i` 옵션은 응답 헤더까지 함께 출력합니다):

```bash
curl -i http://127.0.0.1:8080/
```

**확인 포인트**:
- `HTTP/1.1 200 OK`, `Content-Type`, `Content-Length: 14`, `Connection: close` 뒤에 빈 줄과 `Hello, World!`가 출력되면 성공입니다.

---

## 6. 자가 점검 퀴즈

### Q1.
만약 `build_http_response()`에서 헤더와 본문 사이의 **빈 줄(`\r\n\r\n`)을 빼먹고 `\r\n`만 한 번** 넣으면 어떤 일이 벌어질까요?

<details>
<summary>정답 보기</summary>

브라우저나 HTTP 클라이언트는 **헤더가 아직 끝나지 않았다고 판단**합니다.
결국 본문(`Hello, World!`)까지 헤더로 오해하거나, 헤더 끝(`\r\n\r\n`)을 계속 기다리다가 파싱 오류/타임아웃이 발생합니다.

</details>

### Q2.
`server.py`에서 `client_socket.send()` 대신 **`client_socket.sendall()`**을 사용한 이유는 무엇일까요?

<details>
<summary>정답 보기</summary>

`send()`는 운영체제의 송신 버퍼 상황에 따라 **전달한 바이트 중 일부만 보내고 끝날 수** 있습니다.
반면 `sendall()`은 응답 바이트가 **끝까지 모두 전송될 때까지 내부적으로 반복 전송**해 주므로, 데이터가 중간에 잘리는 버그를 예방할 수 있습니다.

</details>
