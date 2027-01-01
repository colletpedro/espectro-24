"""Poder do critério final: r2 × r1 (primário), publicáveis r2 ÷ API (secundário) e largura do
IC de r2 × API (descritivo). 3 buckets de síntese por filme. US$ 0, segundos de execução.
`x` = fração dos NÃO empates em que o r2 é preferido. `icc` = correlação entre buckets do mesmo filme."""
import numpy as np

rng = np.random.default_rng(20261231)
S, B, M = 4000, 1000, 3

def pesos(F):
    return (rng.multinomial(F, [1 / F] * F, size=B) / F).T

def pref(x, e, icc, F, W):
    base = np.maximum([(1 - e) * x, e, (1 - e) * (1 - x)], 1e-9)
    q = np.tile(base, (S, F, 1)) if icc == 0 else rng.gamma(base * (1 - icc) / icc, size=(S, F, 3)) + 1e-300
    q = q / q.sum(-1, keepdims=True)
    v = rng.binomial(M, q[..., 0])
    emp = rng.binomial(M - v, np.clip(q[..., 1] / np.maximum(1 - q[..., 0], 1e-12), 0, 1))
    s = (v + emp / 2) / M
    lo, hi = np.percentile(s @ W, [2.5, 97.5], axis=1)
    return s.mean(1), lo, hi

def publ(p, F, icc=.1):
    pr = np.full((S, F), p) if p in (0, 1) else rng.beta(p * (1 - icc) / icc, (1 - p) * (1 - icc) / icc, size=(S, F))
    return rng.binomial(M, pr).sum(1)

if __name__ == "__main__":
    Ws = {F: pesos(F) for F in (20, 30, 40)}
    print("PRIMARIO P(limite inferior > 50%)")
    for icc in (0, .1, .2):
        for x in (.5, .6, .65, .7, .75, .8):
            print(f"icc={icc} x={x}", {F: round(float((pref(x, 0, icc, F, Ws[F])[1] > .5 + 1e-9).mean()), 2) for F in Ws},
                  "empate 20%:", {F: round(float((pref(x, .2, icc, F, Ws[F])[1] > .5 + 1e-9).mean()), 2) for F in Ws})
    print("SECUNDARIO P(r2 >= 0,85 x API)")
    for r2, api in ((.96, 1), (.9, .97), (.85, .97), (.8, .97), (.7, .97)):
        print(r2, api, {F: round(float((publ(r2, F) >= .85 * publ(api, F) - 1e-9).mean()), 2) for F in Ws})
    print("DESCRITIVO meia-largura do IC (icc 0,1)")
    for x in (.08, .25, .5):
        print(x, {F: round(float(np.mean((lambda r: (r[2] - r[1]) / 2)(pref(x, 0, .1, F, Ws[F])))), 3) for F in Ws})
    for x in (.15, .2, .25, .3):
        print("P(IC de r2 x API exclui 8%) r2 pref", x, {F: round(float((pref(x, 0, .1, F, Ws[F])[1] > .0833).mean()), 2) for F in Ws})
