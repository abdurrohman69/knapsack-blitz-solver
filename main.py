"""Exact adaptive 0/1 knapsack solver.

Each case is dispatched by estimated packed-integer work to capacity DP,
value DP, a sparse Pareto frontier, or encoded meet-in-the-middle. The
packed DP paths evaluate many states in parallel inside Python integers.
"""

import os
import sys
from bisect import bisect_right

_masks = {}


def _get_masks(fields, s):
    key = (fields, s)
    m = _masks.get(key)
    if m is None:
        b = s >> 3
        ones = int.from_bytes((b"\x01" + b"\x00" * (b - 1)) * fields, "little")
        full = int.from_bytes(b"\xff" * (b * fields), "little")
        m = (ones, ones << (s - 1), full)
        if fields <= 100000:
            _masks[key] = m
    return m


def _swar_cap(items, W, tv):
    s = 16
    while tv >= (1 << (s - 1)):
        s += 8
    ones, H, full = _get_masks(W + 1, s)
    dp = 0
    sh = s - 1
    for w, v in items:
        cand = ((dp + v * ones) << (w * s)) & full
        t = (dp | H) - cand
        m = t & H
        dp = cand + ((t ^ H) & (m - (m >> sh)))
    return (dp >> (W * s)) & ((1 << s) - 1)


def _swar_val(items, W, tv):
    s = 16
    while (1 << (s - 3)) <= W:
        s += 8
    B = 1 << (s - 3)
    ones, H, full = _get_masks(tv + 1, s)
    dp = B * ones + B
    sh = s - 1
    for w, v in items:
        cand = ((dp - w * ones) << (v * s)) & full
        t = (dp | H) - cand
        m = t & H
        dp = cand + ((t ^ H) & (m - (m >> sh)))
    thr = (2 * B - W) * ones
    t = (dp | H) - thr
    m = t & H
    return (m.bit_length() - 1) // s if m else 0


def _sparse(items, W, cap=3500):
    fw = [0]
    fv = [0]
    for w, v in items:
        nw = []
        nv = []
        i = j = 0
        lf = len(fw)
        best = -1
        while i < lf or j < lf:
            sw = fw[j] + w if j < lf else None
            if sw is not None and sw > W:
                sw = None
                j = lf
                if i >= lf:
                    break
            if sw is None or (i < lf and fw[i] < sw):
                cw, cv = fw[i], fv[i]
                i += 1
            elif i >= lf or sw < fw[i]:
                cw, cv = sw, fv[j] + v
                j += 1
            else:
                cw = fw[i]
                a = fv[i]
                b = fv[j] + v
                cv = a if a >= b else b
                i += 1
                j += 1
            if cv > best:
                best = cv
                nw.append(cw)
                nv.append(cv)
        if len(nw) > cap:
            return None
        fw, fv = nw, nv
    return fv[-1]


def _mitm(items, W, tv):
    n = len(items)
    h = n // 2
    B = tv.bit_length()
    mask = (1 << B) - 1

    def enum(part):
        xs = [0]
        for w, v in part:
            d = (w << B) + v
            xs += [x + d for x in xs]
        return xs

    x1 = enum(items[:h])
    x2 = enum(items[h:])
    x2.sort()
    pw = []
    pv = []
    best = -1
    for x in x2:
        w = x >> B
        if w > W:
            break
        v = x & mask
        if v > best:
            best = v
            pw.append(w)
            pv.append(v)
    ans = 0
    br = bisect_right
    for x in x1:
        w = x >> B
        if w <= W:
            t = (x & mask) + pv[br(pw, W - w) - 1]
            if t > ans:
                ans = t
    return ans


def _reduce_cap(items, W):
    g = {}
    for w, v in items:
        if w in g:
            g[w].append(v)
        else:
            g[w] = [v]
    out = []
    for w, vs in g.items():
        if len(vs) > W // w:
            vs.sort(reverse=True)
            vs = vs[: W // w]
        out += [(w, v) for v in vs]
    return out


def _reduce_val(items, W):
    g = {}
    for w, v in items:
        if v in g:
            g[v].append(w)
        else:
            g[v] = [w]
    out = []
    for v, ws in g.items():
        ws.sort()
        tot = 0
        for w in ws:
            tot += w
            if tot > W:
                break
            out.append((w, v))
    return out


def solve_case(items, W, tw=None, tv=None):
    n = len(items)
    if n == 0:
        return 0
    if tw is None or tv is None:
        tw = 0
        tv = 0
        for w, v in items:
            tw += w
            tv += v
    if tw <= W:
        return tv
    s_cap = 16
    while tv >= (1 << (s_cap - 1)):
        s_cap += 8
    s_val = 16
    while (1 << (s_val - 3)) <= W:
        s_val += 8
    est_cap = n * (W + 1) * s_cap
    est_val = n * (tv + 1) * s_val
    if n <= 30 and est_cap > 3000000 and est_val > 3000000:
        dmin = min(v / w for w, v in items)
        dmax = max(v / w for w, v in items)
        if dmax > 1.8 * dmin:
            r = _sparse(items, W)
            if r is not None:
                return r
        return _mitm(items, W, tv)
    if est_cap > 2000000000 and est_val > 2000000000:
        r = _sparse(items, W, cap=200000)
        if r is not None:
            return r
        if n <= 40:
            return _mitm(items, W, tv)
        return _sparse(items, W, cap=1 << 62)
    if est_cap <= est_val:
        if n > 2 * (W + 1):
            items = _reduce_cap(items, W)
            tv = sum(v for w, v in items)
        return _swar_cap(items, W, tv)
    if n > 2 * (tv + 1):
        items = _reduce_val(items, W)
        tv = sum(v for w, v in items)
    return _swar_val(items, W, tv)


def solve(data):
    ints = list(map(int, data.split()))
    if not ints:
        return []
    T = ints[0]
    idx = 1
    out = []
    for _ in range(T):
        N = ints[idx]
        W = ints[idx + 1]
        idx += 2
        if N == 0:
            out.append(0)
            continue
        ws = ints[idx : idx + 2 * N : 2]
        vs = ints[idx + 1 : idx + 2 * N : 2]
        idx += 2 * N
        if sum(ws) <= W:
            out.append(sum(vs))
            continue
        items = [(w, v) for w, v in zip(ws, vs) if w <= W and v]
        tw = sum(w for w, _ in items)
        tv = sum(v for _, v in items)
        out.append(solve_case(items, W, tw, tv))
    return out


def main():
    try:
        names = [x for x in os.listdir("/input") if x.endswith(".in")]
    except OSError:
        names = []
    if names:
        name = names[0]
        with open("/input/" + name, "rb") as f:
            data = f.read()
        ans = solve(data)
        os.makedirs("/output", exist_ok=True)
        with open("/output/" + name[:-3] + ".out", "w") as f:
            f.write("\n".join(map(str, ans)))
            if ans:
                f.write("\n")
    else:
        data = sys.stdin.buffer.read()
        ans = solve(data)
        sys.stdout.write("\n".join(map(str, ans)))
        if ans:
            sys.stdout.write("\n")


if __name__ == "__main__":
    main()
