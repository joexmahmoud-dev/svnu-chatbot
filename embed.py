"""
embed.py - query embedder (low memory).
Model : int8-quantized ONNX of intfloat/multilingual-e5-small (Xenova/multilingual-e5-small, 118 MB).
It runs with onnxruntime + sentencepiece directly (graph optimisations off) so the process stays well under 512 MB.
download() fetches the model into FASTEMBED_CACHE_PATH (kept name; any writable folder works) (run at build time); get_model() loads it.
"""
import glob, os
import numpy as np

MODEL = "Xenova/multilingual-e5-small"
DIM = 384
def _writable(p):
    try:
        os.makedirs(p, exist_ok=True)
        t = os.path.join(p, ".w")
        open(t, "w").close()
        os.remove(t)
        return True
    except OSError:
        return False


CACHE = os.environ.get("FASTEMBED_CACHE_PATH") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "model_cache")
if not _writable(CACHE):   # read-only repo mount: fall back to /tmp
    CACHE = os.path.join(os.environ.get("TMPDIR", "/tmp"), "model_cache")
os.environ["FASTEMBED_CACHE_PATH"] = CACHE


def _dir():
    d = glob.glob(os.path.join(CACHE, "models--Xenova--multilingual-e5-small", "snapshots", "*", ""))
    return d[0] if d and os.path.exists(d[0] + "onnx/model_quantized.onnx") and _spm() else None


def download():
    """Fetch only the two files we need (no model is loaded here, so no RAM spike)."""
    from huggingface_hub import hf_hub_download
    hf_hub_download(MODEL, "onnx/model_quantized.onnx", cache_dir=CACHE)
    hf_hub_download("intfloat/multilingual-e5-small", "sentencepiece.bpe.model", cache_dir=CACHE)  # 5 MB tokenizer


def _spm():
    g = glob.glob(os.path.join(CACHE, "models--intfloat--multilingual-e5-small", "snapshots", "*", "sentencepiece.bpe.model"))
    return g[0] if g else None


class Embedder:
    def __init__(self, d):
        import onnxruntime as ort
        import sentencepiece
        so = ort.SessionOptions()
        so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_DISABLE_ALL
        so.enable_cpu_mem_arena = False
        so.intra_op_num_threads = 1
        self.sess = ort.InferenceSession(d + "onnx/model_quantized.onnx", so, providers=["CPUExecutionProvider"])
        # the sentencepiece tokenizer uses far less RAM than the HF "tokenizers" one (about 60 MB vs 290 MB)
        self.sp = sentencepiece.SentencePieceProcessor(model_file=_spm())
        self.names = {i.name for i in self.sess.get_inputs()}

    def embed(self, texts, batch_size=8):
        texts = list(texts)
        for i in range(0, len(texts), batch_size):
            seqs = [[0] + [t + 1 for t in self.sp.encode(x)][:510] + [2] for x in texts[i:i + batch_size]]
            n = max(len(q) for q in seqs)
            ids = np.array([q + [1] * (n - len(q)) for q in seqs], dtype=np.int64)   # XLM-R: <s>=0 <pad>=1 </s>=2
            mask = np.array([[1] * len(q) + [0] * (n - len(q)) for q in seqs], dtype=np.int64)
            feed = {"input_ids": ids, "attention_mask": mask}
            if "token_type_ids" in self.names:
                feed["token_type_ids"] = np.zeros_like(ids)
            h = self.sess.run(None, feed)[0]
            m = mask[:, :, None].astype("float32")
            v = (h * m).sum(1) / np.maximum(m.sum(1), 1e-9)
            v /= np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-12)
            for row in v.astype("float32"):
                yield row


def get_model():
    d = _dir()
    if d is None:
        download()
        d = _dir()
    return Embedder(d)
