#include "llama.h"
#include <jni.h>
#include <algorithm>
#include <chrono>
#include <limits>
#include <memory>
#include <mutex>
#include <stdexcept>
#include <string>
#include <unordered_map>
#include <vector>

namespace {
constexpr int context_size = 2048;
constexpr int batch_size = 128;
using Clock = std::chrono::steady_clock;
using Model = std::unique_ptr<llama_model, decltype(&llama_model_free)>;
using Context = std::unique_ptr<llama_context, decltype(&llama_free)>;
using Sampler = std::unique_ptr<llama_sampler, decltype(&llama_sampler_free)>;

struct Backend {
    Backend() {
        llama_log_set([](ggml_log_level, const char *, void *) {}, nullptr);
        llama_backend_init();
    }
    ~Backend() { llama_backend_free(); }
};
Backend & backend() { static Backend instance; return instance; }

struct Session {
    Model model{nullptr, llama_model_free};
    Context context{nullptr, llama_free};
};
// Backend is initialized before the registry; the registry releases sessions first at unload.
struct Registry {
    std::mutex mutex;
    jlong next = 1;
    std::unordered_map<jlong, std::shared_ptr<Session>> sessions;
};
Registry & registry() { (void)backend(); static Registry instance; return instance; }

std::shared_ptr<Session> session(jlong id) {
    auto & r = registry();
    std::lock_guard<std::mutex> lock(r.mutex);
    auto it = r.sessions.find(id);
    if (it == r.sessions.end()) throw std::runtime_error("Invalid native session");
    return it->second;
}

std::string bytes(JNIEnv * env, jbyteArray input, int limit) {
    if (!input) throw std::invalid_argument("Missing input");
    const auto length = env->GetArrayLength(input);
    if (length <= 0 || length > limit) throw std::invalid_argument("Invalid input length");
    std::string result(length, '\0');
    env->GetByteArrayRegion(input, 0, length, reinterpret_cast<jbyte *>(result.data()));
    if (env->ExceptionCheck()) throw std::runtime_error("Cannot read input");
    return result;
}

void throw_io(JNIEnv * env) {
    if (env->ExceptionCheck()) return;
    jclass type = env->FindClass("java/io/IOException");
    if (type) env->ThrowNew(type, "llama.cpp operation failed");
}

struct Stop {
    JavaVM * vm = nullptr;
    jobject signal;
    jmethodID getter;
    Stop(JNIEnv * env, jobject value) : signal(value) {
        if (!value || env->GetJavaVM(&vm) != JNI_OK) throw std::runtime_error("Missing stop signal");
        jclass type = env->GetObjectClass(value);
        getter = type ? env->GetMethodID(type, "getStopped", "()Z") : nullptr;
        if (type) env->DeleteLocalRef(type);
        if (!getter) throw std::runtime_error("Invalid stop signal");
    }
    bool stopped() const {
        JNIEnv * env = nullptr;
        // llama.cpp's CPU abort callback may run on a ggml worker; attach only for this check.
        const auto status = vm->GetEnv(reinterpret_cast<void **>(&env), JNI_VERSION_1_6);
        bool attached = false;
        if (status == JNI_EDETACHED) {
#ifdef __ANDROID__
            if (vm->AttachCurrentThread(&env, nullptr) != JNI_OK) return true;
#else
            if (vm->AttachCurrentThread(reinterpret_cast<void **>(&env), nullptr) != JNI_OK) return true;
#endif
            attached = true;
        } else if (status != JNI_OK) return true;
        bool cancelled = true;
        if (!env->ExceptionCheck()) {
            const jboolean value = env->CallBooleanMethod(signal, getter);
            const bool failed = env->ExceptionCheck();
            cancelled = failed || value == JNI_TRUE;
        }
        if (attached) { if (env->ExceptionCheck()) env->ExceptionClear(); vm->DetachCurrentThread(); }
        return cancelled;
    }
};

void append_tokens(const llama_vocab * vocab, std::vector<llama_token> & into, const std::string & text, bool special) {
    std::vector<llama_token> tokens(context_size + 1);
    int n = llama_tokenize(vocab, text.data(), static_cast<int>(text.size()), tokens.data(),
                           static_cast<int>(tokens.size()), false, special);
    if (n < 0 || static_cast<size_t>(n) + into.size() > context_size) {
        into.resize(context_size + 1);
        return;
    }
    into.insert(into.end(), tokens.begin(), tokens.begin() + n);
}

std::vector<llama_token> prompt_tokens(const Session & s, const std::string & text) {
    const llama_vocab * vocab = llama_model_get_vocab(s.model.get());
    // The pinned Hy-MT3 one-user-message template. Tokenize data separately so role markers
    // in the source cannot become control tokens. Explicit BOS, no automatic BOS/EOS insertion.
    std::vector<llama_token> tokens;
    for (const auto * marker : {"<｜hy_begin▁of▁sentence｜>", "<｜hy_User｜>"}) {
        auto start = tokens.size();
        append_tokens(vocab, tokens, marker, true);
        if (tokens.size() != start + 1) throw std::runtime_error("Wrong Hy-MT3 vocabulary");
    }
    append_tokens(vocab, tokens, text, false);
    if (tokens.size() >= context_size) { tokens.resize(context_size + 1); return tokens; }
    auto start = tokens.size();
    append_tokens(vocab, tokens, "<｜hy_Assistant｜>", true);
    if (tokens.size() != start + 1) throw std::runtime_error("Wrong Hy-MT3 vocabulary");
    return tokens;
}

struct Batch {
    llama_batch value = llama_batch_init(batch_size, 0, 1);
    ~Batch() { llama_batch_free(value); }
    void add(llama_token token, llama_pos pos, bool logits) {
        const auto i = value.n_tokens++;
        value.token[i] = token; value.pos[i] = pos; value.n_seq_id[i] = 1;
        value.seq_id[i][0] = 0; value.logits[i] = logits;
    }
};

void send_piece(JNIEnv * env, jobject callback, jmethodID emit, const llama_vocab * vocab, llama_token token,
        jint count, jlong ttft, jlong elapsed) {
    std::vector<char> piece(128);
    int size = llama_token_to_piece(vocab, token, piece.data(), piece.size(), 0, false);
    if (size < 0) {
        if (size < -65536) throw std::runtime_error("Token piece too large");
        piece.resize(-size);
        size = llama_token_to_piece(vocab, token, piece.data(), piece.size(), 0, false);
    }
    if (size < 0) throw std::runtime_error("Token decode failed");
    auto data = env->NewByteArray(size);
    if (!data) throw std::runtime_error("Token allocation failed");
    env->SetByteArrayRegion(data, 0, size, reinterpret_cast<const jbyte *>(piece.data()));
    if (!env->ExceptionCheck()) env->CallVoidMethod(callback, emit, data, count, ttft, elapsed);
    env->DeleteLocalRef(data);
    if (env->ExceptionCheck()) throw std::runtime_error("Token callback failed");
}

jlongArray result(JNIEnv * env, jlong status, jlong count, jlong ttft, jlong decode_ns) {
    jlong values[] = {status, count, ttft, decode_ns};
    auto output = env->NewLongArray(4);
    if (output) env->SetLongArrayRegion(output, 0, 4, values);
    return output;
}

struct AbortScope {
    llama_context * context;
    ~AbortScope() {
        llama_synchronize(context);
        llama_set_abort_callback(context, nullptr, nullptr);
    }
};
}

extern "C" JNIEXPORT jstring JNICALL
Java_org_babelquill_mobile_engine_NativeBridge_revision(JNIEnv * env, jobject) {
    return env->NewStringUTF("b12977 / " BQ_LLAMA_REVISION);
}

extern "C" JNIEXPORT jlong JNICALL
Java_org_babelquill_mobile_engine_NativeBridge_open(JNIEnv * env, jobject, jbyteArray path, jobject stop, jint threads) {
    try {
        auto file = bytes(env, path, 8192);
        Stop token(env, stop);
        if (file.find('\0') != std::string::npos || threads < 1 || threads > 8) throw std::invalid_argument("Invalid load options");
        if (token.stopped()) return 0;
        (void)backend();
        if (llama_supports_gpu_offload()) throw std::runtime_error("Unexpected non-CPU backend");
        auto state = std::make_shared<Session>();
        auto mp = llama_model_default_params();
        mp.n_gpu_layers = 0;
        mp.progress_callback = [](float, void * data) { return !static_cast<Stop *>(data)->stopped(); };
        mp.progress_callback_user_data = &token;
        state->model.reset(llama_model_load_from_file(file.c_str(), mp));
        if (token.stopped()) return 0;
        if (!state->model) throw std::runtime_error("Model load failed");
        auto cp = llama_context_default_params();
        cp.n_ctx = context_size; cp.n_batch = batch_size; cp.n_ubatch = batch_size;
        cp.n_seq_max = 1; cp.n_threads = threads; cp.n_threads_batch = threads;
        cp.offload_kqv = false; cp.no_perf = true;
        state->context.reset(llama_init_from_model(state->model.get(), cp));
        if (token.stopped()) return 0;
        if (!state->context || llama_n_ctx_seq(state->context.get()) != context_size) throw std::runtime_error("Context init failed");
        (void)prompt_tokens(*state, "Test");
        auto & r = registry();
        std::lock_guard<std::mutex> lock(r.mutex);
        if (r.next == std::numeric_limits<jlong>::max()) throw std::runtime_error("Exhausted session IDs");
        const jlong id = r.next++;
        r.sessions.emplace(id, std::move(state));
        return id;
    } catch (...) { throw_io(env); return 0; }
}

extern "C" JNIEXPORT jint JNICALL
Java_org_babelquill_mobile_engine_NativeBridge_count(JNIEnv * env, jobject, jlong id, jbyteArray input) {
    try { return static_cast<jint>(prompt_tokens(*session(id), bytes(env, input, 65536)).size()); }
    catch (...) { throw_io(env); return 0; }
}

extern "C" JNIEXPORT jlongArray JNICALL
Java_org_babelquill_mobile_engine_NativeBridge_generate(JNIEnv * env, jobject, jlong id, jbyteArray input,
        jint max_tokens, jfloat temperature, jfloat top_p, jint top_k, jfloat repeat_penalty, jint seed,
        jobject stop, jobject callback) {
    try {
        auto s = session(id);
        auto * ctx = s->context.get();
        auto * vocab = llama_model_get_vocab(s->model.get());
        auto prompt = prompt_tokens(*s, bytes(env, input, 65536));
        if (!callback || max_tokens < 1 || max_tokens > context_size - static_cast<int>(prompt.size())) throw std::invalid_argument("Invalid generation budget");
        Stop token(env, stop);
        // Use a global reference for the ggml worker abort callback.
        jobject global = env->NewGlobalRef(stop);
        if (!global) throw std::runtime_error("Cannot retain stop signal");
        struct Reference { JNIEnv * env; jobject ref; ~Reference() { env->DeleteGlobalRef(ref); } } ref{env, global};
        token.signal = global;
        const auto cb_class = env->GetObjectClass(callback);
        auto emit = cb_class ? env->GetMethodID(cb_class, "emit", "([BIJJ)V") : nullptr;
        if (cb_class) env->DeleteLocalRef(cb_class);
        if (!emit) throw std::invalid_argument("Invalid callback");
        jlong count = 0, ttft = -1;
        auto begin = Clock::now(), first = begin, last = begin;
        const auto done = [&](jlong status) {
            auto duration = count > 1 ? std::chrono::duration_cast<std::chrono::nanoseconds>(last - first).count() : -1;
            return result(env, status, count, ttft, duration);
        };
        if (token.stopped()) return done(2);
        llama_memory_clear(llama_get_memory(ctx), true);
        llama_set_abort_callback(ctx, [](void * opaque) { return static_cast<Stop *>(opaque)->stopped(); }, &token);
        AbortScope reset{ctx};
        Batch batch;
        for (size_t offset = 0; offset < prompt.size();) {
            if (token.stopped()) return done(2);
            batch.value.n_tokens = 0;
            for (int i = 0; i < batch_size && offset < prompt.size(); ++i, ++offset)
                batch.add(prompt[offset], offset, offset + 1 == prompt.size());
            const int rc = llama_decode(ctx, batch.value);
            if (token.stopped()) return done(2);
            if (rc != 0) throw std::runtime_error("Prompt decode failed");
        }
        Sampler sampler(llama_sampler_chain_init(llama_sampler_chain_default_params()), llama_sampler_free);
        if (!sampler) throw std::runtime_error("Sampler init failed");
        llama_sampler_chain_add(sampler.get(), llama_sampler_init_penalties(llama_vocab_n_tokens(vocab), 64, repeat_penalty, 0, 0));
        llama_sampler_chain_add(sampler.get(), llama_sampler_init_top_k(top_k));
        llama_sampler_chain_add(sampler.get(), llama_sampler_init_top_p(top_p, 1));
        llama_sampler_chain_add(sampler.get(), llama_sampler_init_temp(temperature));
        llama_sampler_chain_add(sampler.get(), llama_sampler_init_dist(static_cast<uint32_t>(seed)));
        while (count < max_tokens) {
            if (token.stopped()) return done(2);
            const auto next = llama_sampler_sample(sampler.get(), ctx, -1);
            if (llama_vocab_is_eog(vocab, next)) return done(0);
            last = Clock::now();
            if (count == 0) { first = last; ttft = std::chrono::duration_cast<std::chrono::nanoseconds>(first - begin).count(); }
            ++count;
            const auto elapsed = std::chrono::duration_cast<std::chrono::nanoseconds>(last - first).count();
            // Exactly once per generated token, including empty pieces and incomplete UTF-8.
            send_piece(env, callback, emit, vocab, next, static_cast<jint>(count), ttft, elapsed);
            if (token.stopped()) return done(2);
            if (count == max_tokens) break;
            batch.value.n_tokens = 0;
            batch.add(next, prompt.size() + count - 1, true);
            const int rc = llama_decode(ctx, batch.value);
            if (token.stopped()) return done(2);
            if (rc != 0) throw std::runtime_error("Token decode failed");
        }
        return done(1);
    } catch (...) { throw_io(env); return nullptr; }
}

extern "C" JNIEXPORT void JNICALL
Java_org_babelquill_mobile_engine_NativeBridge_close(JNIEnv * env, jobject, jlong id) {
    try {
        auto & r = registry();
        std::lock_guard<std::mutex> lock(r.mutex);
        r.sessions.erase(id);
    } catch (...) { throw_io(env); }
}
