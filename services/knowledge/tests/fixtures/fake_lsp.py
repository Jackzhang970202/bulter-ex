"""Tiny LSP server used by tests (Content-Length JSON-RPC over stdio)."""
import json
import sys


def read_message():
    length = 0
    while True:
        line = sys.stdin.buffer.readline()
        if not line:
            return None
        line = line.strip()
        if not line:
            break
        if line.lower().startswith(b"content-length:"):
            length = int(line.split(b":", 1)[1])
    body = sys.stdin.buffer.read(length)
    return json.loads(body.decode("utf-8"))


def send(payload):
    body = json.dumps(payload).encode("utf-8")
    sys.stdout.buffer.write(b"Content-Length: " + str(len(body)).encode() +
                            b"\r\n\r\n" + body)
    sys.stdout.buffer.flush()


def main():
    while True:
        message = read_message()
        if message is None:
            break
        method = message.get("method")
        if "id" not in message:
            continue
        if method == "initialize":
            result = {"capabilities": {"hoverProvider": True,
                                       "definitionProvider": True}}
        elif method == "textDocument/hover":
            result = {"contents": {"kind": "plaintext",
                                   "value": "HOVER-OK"}}
        elif method == "textDocument/definition":
            result = [{"uri": "file:///fake.py",
                       "range": {"start": {"line": 0, "character": 0},
                                 "end": {"line": 0, "character": 4}}}]
        else:
            result = None
        send({"jsonrpc": "2.0", "id": message["id"], "result": result})


if __name__ == "__main__":
    main()