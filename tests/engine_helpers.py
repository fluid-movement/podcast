"""A fake TTS engine: tests never load a model. Set `.behavior` to decide what a try returns."""

from podcasts.engines import Engine, Result


class FakeEngine(Engine):
    name = "fake"

    def __init__(self, identity: str = "fake-engine-1"):
        self._identity = identity
        self.model = ""  # the tts.model the factory was last called with: a different model is a different identity
        self.calls: list[dict] = []   # one record per synthesize call
        self.downloaded = 0

        def unset(text, ref_wav, ref_text, temperature, seed, language):
            raise AssertionError("test reached the TTS engine without a fake behavior")
        self.behavior = unset

    def identity(self) -> str:
        return f"{self._identity}:{self.model}"

    def download(self) -> None:
        self.downloaded += 1

    def synthesize(self, texts, voice, settings):
        self.calls.append({"texts": list(texts), "voice": voice, "settings": settings})
        out = []
        for text in texts:
            got = self.behavior(text, voice.wav, voice.text, settings.temperature, settings.seed, settings.language)
            out.append(got if isinstance(got, Result) else Result(got[0], got[1]))
        return out
