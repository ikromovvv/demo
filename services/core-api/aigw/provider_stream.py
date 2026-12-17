"""Bounded SSE framing for the upstream chat providers."""

import json
from time import monotonic

import httpx2

from .gateway import AiBusy, AiError, Completion

MAX_BYTES = 2 * 1024 * 1024
MAX_FRAME_BYTES = 64 * 1024
MAX_FRAMES = 4096
# Leave room in the 128 KiB downstream line for grounding warnings and metadata.
MAX_TEXT_JSON_BYTES = 32 * 1024
MAX_SECONDS = 120
READ_SECONDS = 15


def sse_events(chunks, deadline):
    """Decode only complete SSE events. Providers use LF or CRLF."""
    used = frames = frame_bytes = 0
    pending = bytearray()
    data = []
    chunks = iter(chunks)
    while monotonic() < deadline:
        chunk = next(chunks, None)
        if chunk is None:
            return
        if monotonic() >= deadline:
            raise AiBusy("The AI response timed out.")
        used += len(chunk)
        if used > MAX_BYTES:
            raise AiError("The AI response exceeded its size limit.")
        lines = chunk.split(b"\n")
        if len(lines) == 1:
            pending.extend(chunk)
            if frame_bytes + len(pending) > MAX_FRAME_BYTES:
                raise AiError("The AI provider frame exceeded its size limit.")
            continue
        if pending:
            pending.extend(lines[0])
            lines[0] = bytes(pending)
            pending.clear()
        pending.extend(lines.pop())
        for line in lines:
            frame_bytes += len(line) + 1
            if frame_bytes > MAX_FRAME_BYTES:
                raise AiError("The AI provider frame exceeded its size limit.")
            line = line.removesuffix(b"\r")
            if not line:
                if data:
                    frames += 1
                    if frames > MAX_FRAMES:
                        raise AiError("The AI response exceeded its frame limit.")
                    if monotonic() >= deadline:
                        raise AiBusy("The AI response timed out.")
                    yield b"\n".join(data)
                    data.clear()
                frame_bytes = 0
            elif line.startswith(b"data:"):
                data.append(line[5:].removeprefix(b" "))
    raise AiBusy("The AI response timed out.")


def object_event(raw):
    try:
        event = json.loads(raw)
        if isinstance(event, dict):
            return event
    except (ValueError, RecursionError):
        pass
    raise AiError("The AI provider returned an invalid response.")


def valid_usage(*counts):
    return all(type(n) is int and 0 <= n <= 1_000_000 for n in counts)


def anthropic_events(chunks, request_id, deadline):
    """Accumulate text and final cumulative usage from the Messages SSE protocol."""
    usage, model = {}, None
    output = StreamText()
    completion = None
    valid_text = True
    finished = False
    try:
        for raw in sse_events(chunks, deadline):
            event = object_event(raw)
            kind = event.get("type")
            if completion is not None:
                # Only the final stop (and heartbeat events) may follow reported final usage.
                if kind == "message_stop":
                    finished = True
                    break
                if kind == "ping":
                    continue
                raise AiError("The AI provider returned an invalid response.")
            if kind == "message_start":
                message = event["message"]
                if model is not None or not isinstance(message["model"], str) or not message["model"]:
                    raise AiError("The AI provider returned an invalid response.")
                model = message["model"]
                usage = dict(message["usage"])
                usage.pop("output_tokens", None)  # The initial snapshot does not confirm final output.
            elif kind == "message_delta":
                snapshot = event["usage"]
                usage.update({key: count for key, count in snapshot.items() if count is not None})
                finish = event["delta"].get("stop_reason")
                if finish is None:
                    continue
                counts = (usage.get("input_tokens"), snapshot.get("output_tokens"),
                          _optional_usage(usage, "cache_read_input_tokens"),
                          _optional_usage(usage, "cache_creation_input_tokens"))
                if not model or not valid_usage(*counts):
                    raise AiError("The AI provider returned invalid usage.")
                completion = Completion(
                    text=output.text, model=model,
                    input_tokens=counts[0], output_tokens=counts[1], cache_read_tokens=counts[2],
                    cache_write_tokens=counts[3], request_id=request_id,
                    refused=finish == "refusal", invalid_response=not valid_text or output.exceeded or finish not in ("end_turn", "stop_sequence", "refusal"),
                )
            elif kind in ("content_block_start", "content_block_delta"):
                key = "content_block" if kind == "content_block_start" else "delta"
                part = event.get(key)
                if not isinstance(part, dict):
                    valid_text = False
                    continue
                if part.get("type") in ("text", "text_delta"):
                    piece = part.get("text")
                    if not isinstance(piece, str) or model is None:
                        valid_text = False
                        continue
                    if piece and output.append(piece):
                        yield output.characters
            elif kind == "error":
                raise AiBusy("The AI provider interrupted the response.")
            elif kind == "message_stop":
                break
    except (AiError, httpx2.RequestError):
        if completion is None:
            raise
    if completion is None:
        raise AiError("The AI response ended without final usage.")
    completion.invalid_response |= not finished
    yield completion


def _optional_usage(usage, key):
    value = usage.get(key)
    return 0 if value is None else value



class StreamText:
    def __init__(self):
        self._pieces = []
        self._json_bytes = 0
        self.characters = 0
        self.exceeded = False

    def append(self, piece):
        if self.exceeded:
            return False
        self._json_bytes += len(json.dumps(piece)) - 2
        if self._json_bytes > MAX_TEXT_JSON_BYTES:
            self.exceeded = True
            self._pieces.clear()
            return False
        self._pieces.append(piece)
        self.characters += len(piece)
        return True

    @property
    def text(self):
        return "".join(self._pieces).strip()
