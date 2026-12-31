# Motor extraction on llama.cpp: how small can the model be?

A learning project. It runs the job in `jobs/T-011-1.json` (read a motor file, fill in a library record) on llama.cpp instead of Ollama, with four models. Nothing in `ops/`, `jobs/` or `data/` changes.

## Answer
None of these models can do the whole job. The largest one copies almost everything correctly once it's told how the file is laid out, but it can't do the arithmetic. **Let the model copy, and let code calculate.** For these files, code can do all of it: the repo's parser reads all ten in about 2 milliseconds.

## Results
Ten motor files, two tries each, 30–31 December 2026, on a rented 4-core computer with no graphics card. Your laptop will give different speeds.

| Model | File layout explained? | Passed the repo's check | Values copied right | Time per job | Writing speed | Peak memory |
|---|---|---|---|---|---|---|
| Qwen3 0.6B, 8-bit | no | 0/10 | 15/70 | 38 s | 37 tokens/s | not recorded |
| Qwen3 1.7B, 4-bit | no | 0/10 | 26/70 | 99 s | 17 tokens/s | not recorded |
| Qwen3 8B, 4-bit | no | 0/10 | 32/70 | 306 s | 5 tokens/s | 10.4 GB |
| Qwen3 0.6B, 8-bit | yes | 1/10 | 21/70 | 43 s | 35 tokens/s | 2.3 GB |
| Qwen3 1.7B, 4-bit | yes | 0/10 | 31/70 | 96 s | 16 tokens/s | 3.2 GB |
| Qwen3 1.7B, 8-bit | yes | 0/10 | 30/70 | 80 s | 21 tokens/s | 4.8 GB |
| **Qwen3 8B, 4-bit** | yes | 1/10 | **64/70** | 297 s | 4 tokens/s | 10.4 GB |

"Values copied right" counts seven things per file: diameter, length, two masses, burn time, highest thrust and the whole curve. The answers come from the repo's own parser. Every row is in `results.csv`.

## What it shows
- **Clear instructions doubled the 8B model's score**, from 32 to 64. The original job never explains the file's layout. The same explanation helped the small models little.
- **The arithmetic is what fails.** Total impulse is the area under the thrust curve. The 8B model copied six files perfectly and still got the impulse wrong on all six.
- **More bits didn't help here.** The 1.7B model scored the same with 4 and 8 bits per number. The 8-bit one was faster on this processor, but used 1.6 GB more memory.
- **The check passes some wrong records.** Both passes had wrong masses. For example, an AeroTech G8 with 0.083 g of propellant instead of 83 g is accepted, because the check only asks that propellant weighs less than the whole motor.

Ten files and one run per model is a small test. Read a difference of a few points as a tie.

## Run it
On Windows, `winget install llama.cpp`. Download model files (`.gguf`) from Hugging Face, then from the repo's folder:

```bash
python skills/llama-cpp/compare.py path/to/model.gguf --explain
```

Leave out `--explain` for the job's original wording. The first row appears after a minute or more.

These runs used llama.cpp built from the source inside `llama-cpp-python` 0.3.38, and the Qwen3 files from Docker Hub's `ai/qwen3`. A ready-made build that didn't use this processor's faster instructions wrote less than half as fast.
