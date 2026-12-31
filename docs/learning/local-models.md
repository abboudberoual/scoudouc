# Running a language model on your own computer

**What is it?** A model is a large file of numbers. llama.cpp is a program that loads the file and does the sums on an ordinary processor. Ollama is built on the same kind of engine and adds easy downloads.

**Why does the project need it?** Small extraction jobs can run on the owner's laptop for free, instead of using a paid model.

**Three ideas to know**
- **Size.** "8B" means about 8 billion numbers. More numbers usually means better answers, more memory and slower writing. To write each token (a piece of a word), the computer goes through nearly the whole file.
- **Quantization.** Storing each number with 4 or 8 bits instead of 16. The file shrinks to a quarter or a half, and the answers get slightly worse.
- **Grammar.** llama.cpp can block any token that would break the job's JSON shape. That guarantees the shape, not the truth: a wrong number is still valid JSON.

**What can go wrong?** The model writes a believable wrong number. In our test it copied six motor files perfectly and got the total impulse wrong on all six. So code does the arithmetic, and a check compares the result with something the model didn't write.

**Read next:** [our results](../../skills/llama-cpp/README.md), then the [llama.cpp server guide](https://github.com/ggml-org/llama.cpp/tree/master/tools/server).
