# CleverGrep benchmarks

| Task | CleverGrep | bgrep 0.1.7 | Blood time / Clever time |
|---|---:|---:|---:|
| List unsorted | 10.330 ms | 9.276 ms | 0.898× |
| List ordered | 10.257 ms | 10.167 ms | 0.991× |
| Search | 95.128 ms | 96.860 ms | 1.018× |

Apple M5 Max, macOS arm64, CleverLang 0.2.3, default repository build. Median of 16 alternating warm runs per executable. Wall time includes startup and output to the null device. Both commands use their own default scheduling unless labeled. Ratios above 1 favor Clever. Small differences can vary across runs.

The script generates 16,384 files in 512 directories under 32 groups. Ordered listings match byte for byte. For unsorted listings and matching file paths the check sorts the lines first. The search lists files containing the literal `function 100 ` with a trailing space.

Build the default executable as described in the README. Install bgrep 0.1.7 on PATH and run the following from the checkout with Python 3. The harness checks output before timing and writes a fresh results file.

```sh
python3 benchmark.py ./out/clevergrep bgrep
```

[Recorded samples in milliseconds](benchmarks/samples.json). In each pair of arrays the first belongs to CleverGrep and the second to bgrep 0.1.7.

The [previous benchmark harness and reports](https://github.com/cleverlang/clever-rg/tree/2f660a50cdc759c3faf208cb5796426e869876aa/bench) target the previous layout.
