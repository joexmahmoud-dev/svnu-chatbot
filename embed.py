"""
Step 3: Embedding
Input : data/chunks.jsonl
Output: data/embeddings.npy (float32, one row per chunk), data/embedding_ids.json
Model : intfloat/multilingual-e5-small (Arabic + English, local, free, no API key) via fastembed
Safe to stop (Ctrl+C) and run again: it continues from where it stopped.
Run   : python embed.py
"""
import json, os, time, hashlib, shutil
import numpy as np
from fastembed import TextEmbedding
from fastembed.common.model_description import PoolingType, ModelSource

MODEL = "intfloat/multilingual-e5-small"
DIM = 384
DATA = "data"
CHUNKS = os.path.join(DATA, "chunks.jsonl")
OUT_NPY = os.path.join(DATA, "embeddings.npy")
OUT_IDS = os.path.join(DATA, "embedding_ids.json")
PART = os.path.join(DATA, "embed_parts")
PART_SIZE = 500
BATCH = 8


def get_model():
    try:
        TextEmbedding.add_custom_model(model=MODEL, pooling=PoolingType.MEAN, normalization=True,
                                       sources=ModelSource(hf=MODEL), dim=DIM, model_file="onnx/model.onnx")
    except ValueError:
        pass  # already registered
    return TextEmbedding(MODEL)


def main():
    rows = [json.loads(l) for l in open(CHUNKS, encoding="utf-8")]
    ids = [r["chunk_id"] for r in rows]
    print(f"{len(rows)} chunks")
    # if chunks changed since the last run, old saved parts are stale -> start clean
    h = hashlib.md5(open(CHUNKS, "rb").read()).hexdigest()
    hf = os.path.join(DATA, "chunks.hash")
    if not os.path.exists(hf) or open(hf).read() != h:
        shutil.rmtree(PART, ignore_errors=True)
        open(hf, "w").write(h)
    os.makedirs(PART, exist_ok=True)
    model = get_model()
    t0 = time.time()
    nparts = (len(rows) + PART_SIZE - 1) // PART_SIZE
    for p in range(nparts):
        f = os.path.join(PART, f"part_{p:03d}.npy")
        if os.path.exists(f):
            continue
        chunk = rows[p * PART_SIZE:(p + 1) * PART_SIZE]
        # e5 models need the "passage: " prefix for documents
        vecs = np.array(list(model.embed(["passage: " + r["text"] for r in chunk], batch_size=BATCH)), dtype="float32")
        np.save(f + ".tmp.npy", vecs)
        os.replace(f + ".tmp.npy", f)
        done = min((p + 1) * PART_SIZE, len(rows))
        print(f"{done}/{len(rows)}  ({(time.time() - t0) / 60:.1f} min)", flush=True)
    emb = np.vstack([np.load(os.path.join(PART, f"part_{p:03d}.npy")) for p in range(nparts)])
    assert emb.shape == (len(rows), DIM), emb.shape
    np.save(OUT_NPY, emb)
    json.dump(ids, open(OUT_IDS, "w"))
    print("done:", emb.shape, "->", OUT_NPY)


if __name__ == "__main__":
    main()
