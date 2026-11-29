"""Regression tests for Deepgram Aura-2 TTS chunking and request formatting."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import voice  # noqa: E402


class _DummyResponse:
    def __init__(self, body: bytes):
        self._body = body

    def read(self) -> bytes:
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class DeepgramVoiceTests(unittest.TestCase):
    def test_split_deepgram_chunks_short_and_long(self):
        self.assertEqual(voice.split_deepgram_chunks("Hello world."), ["Hello world."])
        self.assertEqual(voice.split_deepgram_chunks("   "), [])

        sentences = [f"Sentence {i} explains the chip architecture clearly." for i in range(40)]
        text = " ".join(sentences)
        chunks = voice.split_deepgram_chunks(text, max_chars=250)
        self.assertGreater(len(chunks), 1)
        for chunk in chunks:
            self.assertLessEqual(len(chunk), 250)
        self.assertEqual(" ".join(chunks), text)

        unbroken = "x" * 250
        self.assertEqual([len(c) for c in voice.split_deepgram_chunks(unbroken, max_chars=100)], [100, 100, 50])

    def test_synth_deepgram_strips_cues_and_sends_token_auth(self):
        seen = {}

        def fake_urlopen(req, timeout=0):
            seen["url"] = req.full_url
            seen["auth"] = req.get_header("Authorization")
            seen["body"] = json.loads(req.data.decode("utf-8"))
            return _DummyResponse(b"ID3-fake-mp3")

        with tempfile.TemporaryDirectory() as tmpdir, patch("urllib.request.urlopen", side_effect=fake_urlopen):
            out = Path(tmpdir) / "out.mp3"
            provider, model = voice.synth_deepgram("[excited] Hello (pause) world.", out, "dg-test-key", "aura-2-apollo-en")
            self.assertEqual(provider, "deepgram")
            self.assertEqual(model, "aura-2-apollo-en")
            self.assertEqual(out.read_bytes(), b"ID3-fake-mp3")

        self.assertEqual(seen["url"], "https://api.deepgram.com/v1/speak?model=aura-2-apollo-en&encoding=mp3")
        self.assertEqual(seen["auth"], "Token dg-test-key")
        self.assertEqual(seen["body"], {"text": "Hello world."})


if __name__ == "__main__":
    unittest.main()
