"""Newline-delimited JSON framing for TCP byte streams."""

import json


DEFAULT_MAX_MESSAGE_BYTES = 64 * 1024


class FramingError(ValueError):
    pass


def encode_json_line(message, max_message_bytes=DEFAULT_MAX_MESSAGE_BYTES):
    try:
        encoded = json.dumps(
            message,
            ensure_ascii=False,
            separators=(",", ":"),
        ).encode("utf-8") + b"\n"
    except (TypeError, ValueError) as error:
        raise FramingError("Message is not JSON serializable") from error
    if len(encoded) - 1 > max_message_bytes:
        raise FramingError("Message exceeds the maximum size")
    return encoded


def send_json_line(sock, message, max_message_bytes=DEFAULT_MAX_MESSAGE_BYTES):
    sock.sendall(encode_json_line(message, max_message_bytes))


class JsonLineFramer:
    """Accumulate arbitrary TCP chunks and return complete JSON values."""

    def __init__(self, max_message_bytes=DEFAULT_MAX_MESSAGE_BYTES):
        self.max_message_bytes = max_message_bytes
        self._buffer = bytearray()

    def feed(self, data):
        if not isinstance(data, (bytes, bytearray, memoryview)):
            raise TypeError("TCP framing input must be bytes")
        self._buffer.extend(data)
        messages = []
        while True:
            try:
                newline_index = self._buffer.index(10)
            except ValueError:
                if len(self._buffer) > self.max_message_bytes:
                    raise FramingError("Message exceeds the maximum size")
                break

            line = bytes(self._buffer[:newline_index])
            del self._buffer[:newline_index + 1]
            if not line:
                raise FramingError("Empty JSON message")
            if len(line) > self.max_message_bytes:
                raise FramingError("Message exceeds the maximum size")
            try:
                text = line.decode("utf-8")
                messages.append(json.loads(text))
            except (UnicodeDecodeError, json.JSONDecodeError) as error:
                raise FramingError("Invalid UTF-8 JSON message") from error
        return messages
