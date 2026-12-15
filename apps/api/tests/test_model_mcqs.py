from app.services.model_mcqs import Batch, Draft, Request, Verified, compose, supported


def test_partial_verified_set():
    item = Draft(
        passage=7,
        stem="Which is a colour?",
        options=["blue", "day", "hill", "water"],
        answer=1,
        quote="Blue is a colour.",
        explanation="Blue is a colour.",
        difficulty="easy",
    )
    passages = {7: item.quote}
    assert supported(item, passages, "mixed")
    for fields in [
        dict(options=["Blue", "blue", "day", "hill"]),
        dict(answer=0),
        dict(quote="Red is a colour."),
        dict(passage=2),
    ]:
        assert not supported(item.model_copy(update=fields), passages, "easy")

    class Fake:
        calls = 0

        def request(self, system, text, schema, **kwargs):
            self.calls += 1
            if schema == Batch:
                return Batch(items=[item, item.model_copy(update={"stem": "Other question"})])
            return Verified(accepted_indices=[0])

    model = Fake()
    req = Request(
        subject_id=1, chapter_id=7, count=5, difficulty="easy", model="gemini-3.5-flash-lite"
    )
    assert compose(model, req, "Colours", passages) == [item]
    assert model.calls == 4
