"""RAPM fit hız ölçümü (sentetik, gerçek boyutta): BLAS thread sayısına duyarlılık. Kullanım:
   OMP_NUM_THREADS=N OPENBLAS_NUM_THREADS=N MKL_NUM_THREADS=N python src/scratch/bench_rapm_fit.py [obs_rows]"""
import sys, time
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))
from src.pbp import rapm
n_obs = int(sys.argv[1]) if len(sys.argv) > 1 else 250_000
rng = np.random.default_rng(0)
P, G = 520, 1230
pl = np.arange(1000, 1000 + P)
rows = []
off = rng.choice(pl, (n_obs, 5)); de = rng.choice(pl, (n_obs, 5))
obs = pd.DataFrame({"game_id": rng.integers(0, G, n_obs).astype(str).tolist(),
                    "off_players": [tuple(r) for r in off], "def_players": [tuple(r) for r in de],
                    "pts": rng.poisson(1.1, n_obs).astype(float), "poss": np.ones(n_obs)})
import numpy
try:
    from threadpoolctl import threadpool_info
    th = [(i["internal_api"], i["num_threads"]) for i in threadpool_info()]
except Exception:
    th = "threadpoolctl yok"
t = time.time(); r = rapm.fit(obs); dt = time.time() - t
print({"obs": n_obs, "players": P, "blas_threads": th, "fit_s": round(dt, 1)})
