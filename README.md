# CleverGrep

Search files and directory trees from the command line. CleverGrep uses parallel workers, respects project ignore files and prints results in path order by default. Use `--sort none` to emit results as workers finish.

## Build and test

Install [CleverLang 0.2.3](https://github.com/cleverlang/cleverlang/releases/tag/v0.2.3) and Clang. Run these commands from the checkout on macOS. The package includes its Clever source dependencies. The smoke tests use Python 3 and its standard library.

```sh
sh build.sh
python3 test.py
./out/clevergrep -n 'fun main' src
./out/clevergrep --files -g '*.clvr' src
```

Set `CLEVER` to a compiler path if `clever` is outside your search path. The equivalent direct build is `clever c src/main.clvr --require-noabort --exe -o clevergrep`.

## Search

```sh
clevergrep --files --sort none .
clevergrep -F 'src/main.clvr' .
clevergrep -j 4 -l 'TODO|FIXME' src
clevergrep -c -i 'error' logs
clevergrep -z 'timeout' logs
```

Use paths relative to the working directory. Run the command in the project you want to search. The filesystem capability scopes access and symbolic links are skipped. Hidden files and files excluded by ignore rules are skipped by default. Use `--hidden` or `--no-ignore` to override those filters. The exit status is 0 for a match, 1 for no matches and 2 for an error.

The `-z` option decodes gzip, Zstandard and LZ4 frames in memory. Compressed files can require substantial memory. This is a file search utility with its own regular expression engine. It supports a subset of ripgrep flags and regex extensions.

## I/O builds

The release build in this checkout uses `Fs.scanRead` and the adapters in [portable.clvr](src/portable.clvr). It defaults to 16 traversal tasks and accepts `-j N`. [Benchmarks](BENCHMARKS.md) identify the build used for timing.

An optional experiment in [fast-io.patch](fast-io.patch) uses the development compiler's `Fs.scanReadNames`, `Fs.scanReadSlim`, `Fs.scanReadFile`, `scanNameEntry` and `Args.cpus`. With a compiler that provides those operations, run `sh build.sh --fast` and then `python3 test.py`. The script applies the patch in a temporary copy and leaves the checkout unchanged. The experimental API is unavailable in 0.2.3.

## Sources and attribution

- [src/walk.clvr](src/walk.clvr) handles directory scanning, ignore rules and worker coordination.
- [src/search.clvr](src/search.clvr) searches text with the helpers in `src/rgcore` and `src/regex`.
- [src/zip.clvr](src/zip.clvr) uses the bundled Clever gzip, Zstandard and LZ4 decoder sources.
- [NOTICE](NOTICE) includes the licenses for the ripgrep file type table and Unicode data generated from regex-syntax.

## macOS on Apple silicon

Download the [release archive and SHA-256 checksum](https://github.com/cleverlang/clever-rg/releases/latest), verify the checksum and unpack it. The executable is in `out/`. The binary is ad hoc signed and has not been notarized. You can also build from source as described above.

The registry verifier does not yet support all the I/O operations used here. This version is distributed through GitHub.

## Release measurements

| Task | CleverGrep | bgrep 0.1.7 | Blood time / Clever time |
|---|---:|---:|---:|
| List unsorted | 10.330 ms | 9.276 ms | 0.898× |
| List ordered | 10.257 ms | 10.167 ms | 0.991× |
| Search | 95.128 ms | 96.860 ms | 1.018× |

Apple M5 Max, macOS arm64, CleverLang 0.2.3, default repository build. Median of 16 alternating warm runs per executable. Wall time includes startup and output to the null device. Both commands use their own default scheduling unless labeled. Ratios above 1 favor Clever. Small differences can vary across runs.

[Inputs, commands and raw results](BENCHMARKS.md)

## License

[Apache 2.0 with LLVM Exceptions](LICENSE). See [NOTICE](NOTICE) for attribution.
