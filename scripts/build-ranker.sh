#!/bin/sh
set -eu
src=$1
build=$2
test "$(git -C "$src" rev-parse HEAD)" = aa16847d7c49c1094d076dc8e1cdd2413b485a98
mkdir -p work
if [ -f "$build/src/libllama.a" ]; then
    c++ -std=c++17 -O2 -I"$src/include" -I"$src/ggml/include" integrations/rank.cpp \
      "$build/src/libllama.a" "$build/ggml/src/libggml.a" "$build/ggml/src/libggml-cpu.a" \
      "$build/ggml/src/ggml-blas/libggml-blas.a" "$build/ggml/src/ggml-metal/libggml-metal.a" \
      "$build/ggml/src/libggml-base.a" -framework Accelerate -framework Foundation \
      -framework Metal -framework MetalKit -o work/rank
else
    bin=$(cd "$build/bin" && pwd)
    c++ -std=c++17 -O2 -I"$src/include" -I"$src/ggml/include" integrations/rank.cpp \
      -L"$bin" -Wl,-rpath,"$bin" -lllama -lggml -lggml-base -o work/rank
fi
