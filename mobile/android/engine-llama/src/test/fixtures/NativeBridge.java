package org.babelquill.mobile.engine;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Path;
import java.util.concurrent.atomic.AtomicBoolean;

/** Host-only fixture for the JNI symbols. Never included in the APK. */
public final class NativeBridge {
    private native String revision();
    private native long open(byte[] path, Stop cancel, int threads) throws IOException;
    private native int count(long handle, byte[] prompt) throws IOException;
    private native long[] generate(long handle, byte[] prompt, int budget, float temperature,
            float topP, int topK, float repeat, int seed, Stop cancel, Pieces pieces) throws IOException;
    private native void close(long handle) throws IOException;

    public static final class Stop {
        final AtomicBoolean stopped = new AtomicBoolean();
        public boolean getStopped() { return stopped.get(); }
    }

    public static final class Pieces {
        final Runnable onPiece;
        int bytes;
        int chunks;
        Pieces() { this(() -> {}); }
        Pieces(Runnable onPiece) { this.onPiece = onPiece; }
        public void emit(byte[] piece, int tokens, long ttftNanos, long decodeNanos) {
            require(tokens == chunks + 1 && ttftNanos >= 0 && decodeNanos >= 0, "native token progress");
            bytes += piece.length;
            chunks++;
            onPiece.run();
        }
    }

    private static byte[] utf8(String value) { return value.getBytes(StandardCharsets.UTF_8); }
    private static void require(boolean condition, String operation) {
        if (!condition) throw new AssertionError(operation);
    }

    public static void main(String[] args) throws IOException {
        System.load(Path.of(args[0]).toAbsolutePath().toString());
        var bridge = new NativeBridge();
        require(bridge.revision().startsWith("b12977 / "), "native revision");
        var stop = new Stop();
        byte[] file = utf8(args[1]);
        stop.stopped.set(true);
        require(bridge.open(file, stop, 2) == 0, "cancelled load");
        stop.stopped.set(false);
        try {
            bridge.open(utf8(args[1] + ".missing"), stop, 2);
            throw new AssertionError("missing model accepted");
        } catch (IOException expected) { /* Load error must cross the JNI boundary. */ }
        long handle = bridge.open(file, stop, 2);
        require(handle > 0, "load tiny GGUF");
        try {
            byte[] prompt = utf8("Test fixture");
            require(bridge.count(handle, prompt) > 3, "tokenize prompt");
            require(bridge.count(handle, utf8("a".repeat(5000))) == 2049, "context overflow sentinel");
            var pieces = new Pieces();
            long[] result = bridge.generate(handle, prompt, 1, 0.7f, 0.6f, 20, 1.05f, 42, stop, pieces);
            require(result.length == 4 && result[0] == 1 && result[1] == 1 && result[2] >= 0 && pieces.bytes > 0,
                    "one-token output limit, stream and TTFT");
            stop.stopped.set(true);
            result = bridge.generate(handle, prompt, 1, 0.7f, 0.6f, 20, 1.05f, 42, stop, new Pieces());
            require(result[0] == 2 && result[1] == 0, "cancel before generation");

            var during = new Stop();
            var first = new Pieces(() -> during.stopped.set(true));
            result = bridge.generate(handle, prompt, 4, 0.7f, 0.6f, 20, 1.05f, 42, during, first);
            require(result[0] == 2 && result[1] == 1 && first.chunks == 1 && first.bytes > 0,
                    "cancel after first chunk, before the next decode");

            var reused = new Pieces();
            result = bridge.generate(handle, prompt, 1, 0.7f, 0.6f, 20, 1.05f, 42, new Stop(), reused);
            require(result[0] == 1 && result[1] == 1 && reused.chunks == 1,
                    "generate again with the same session after cancellation");
        } finally {
            bridge.close(handle);
            bridge.close(handle);
        }
        try {
            bridge.count(handle, utf8("stale handle"));
            throw new AssertionError("closed handle accepted");
        } catch (IOException expected) { /* Closed handles remain invalid. */ }
        System.out.println("Host JNI smoke passed: load, tokenize, stream, limit, cancel before generation and after first chunk, reuse, close");
    }
}
