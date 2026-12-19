// Local constrained proposal model, built against the pinned llama.cpp batch API.
// Input is one ASCII line per question. Only the eight action logits leave the process.
#include "llama.h"
#include <array>
#include <cmath>
#include <iostream>
#include <string>
#include <vector>

int main(int argc, char **argv) {
    if (argc != 2) return 2;
    llama_backend_init();
    auto options = llama_model_default_params();
    ggml_backend_dev_t cpu[] = { nullptr };
    options.devices = cpu;
    options.n_gpu_layers = 0;
    options.use_extra_bufts = false;
    auto model = llama_model_load_from_file(argv[1], options);
    if (!model) return 3;
    const auto *vocab = llama_model_get_vocab(model);
    auto params = llama_context_default_params();
    constexpr int budget = 384;
    params.n_ctx = 512;
    params.n_batch = 512;
    params.n_threads_batch = 2;
    params.n_threads = 1;
    auto ctx = llama_init_from_model(model, params);
    if (!ctx) return 4;
    std::array<llama_token, 9> labels{};
    for (int i = 0; i <= 8; ++i) {
        char c = i == 8 ? '\n' : 'A' + i;
        if (llama_tokenize(vocab, &c, 1, &labels[i], 1, false, false) != 1) return 5;
    }
    auto batch = llama_batch_ext_init(ctx);
    std::string line;
    while (std::getline(std::cin, line)) {
        std::string prompt = "<|im_start|>user\n" + line +
            "<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n";
        std::vector<llama_token> tokens(budget);
        int used = llama_tokenize(vocab, prompt.data(), prompt.size(), tokens.data(),
                                  budget, false, true);
        if (used <= 0) { std::cout << "{\"error\":\"token budget\"}" << std::endl; continue; }
        llama_memory_clear(llama_get_memory(ctx), true);
        llama_batch_ext_clear(batch);
        for (int pos = 0; pos < budget; ++pos) {
            int index = pos - (budget - used);
            auto id = index < 0 ? labels[8] : tokens[index];
            int row = llama_batch_ext_add_token(batch, 0, id);
            llama_batch_ext_set_pos(batch, row, &pos);
        }
        llama_batch_ext_set_output_logits(batch, budget - 1, true);
        if (llama_process(ctx, LLAMA_PROCESS_TYPE_DECODE, batch)) return 6;
        float *scores = llama_get_logits_ith(ctx, -1);
        if (!scores) return 7;
        std::cout << "{\"tokens\":" << budget << ",\"unpadded\":" << used << ",\"logits\":[";
        for (int i = 0; i < 8; ++i) {
            float value = scores[labels[i]];
            if (!std::isfinite(value)) return 8;
            std::cout << (i ? "," : "") << value;
        }
        std::cout << "]}" << std::endl;
    }
    llama_batch_ext_free(batch);
    llama_free(ctx);
    llama_model_free(model);
    llama_backend_free();
}
