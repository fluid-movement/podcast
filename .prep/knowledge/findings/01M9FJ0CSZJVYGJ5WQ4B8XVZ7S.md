---
type: finding
title: Mutation results
description: I deleted `__pycache__` before each run.
date: "2026-12-10"
issue: 01M9FGY3BEHMTCGFGNXZ9SDB5H
---

- **"proxy never scales" (`co_name == "nope"`):** `test_adapter_raises_the_cap_the_library_applies` fails. The old test passed under this mutation.
- **"proxy never installed" (`if False: model.tokenizer = proxy`):** the same test fails.
- **Guard test:** `test_pinned_library_still_computes_its_row_cap_from_encode_lengths` reads `Model.batch_generate` source from the pinned `mlx_audio` via `inspect.getsource`, with no model load. It asserts the `max(75, len(self.tokenizer.encode(text)) * 6)` comprehension is still there. It is skipped if `mlx_audio` can't be imported. I changed its expected `* 6` to `* 7` and it failed.
- **New fake `batch_generate`:** it computes its row cap in a comprehension inside a method named `batch_generate`. A "MID" take wants 200 tokens, against a cap of 120 at factor 1 and 240 at factor 2. So `hit_cap` is True at factor 1 and False at factor 2. The test also checks that the prompt encoding saw the real length (20) and that the real tokenizer is restored afterwards.
