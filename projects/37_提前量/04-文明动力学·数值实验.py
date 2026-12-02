# -*- coding: utf-8 -*-
"""
《提前量》文明动力学·含时演化方程数值实验（v5 定稿）
====================================================

状态变量 x(t) = (E, O, D)，t 以年计。
  E 能流密度（无量纲指数）  O 组织度（无量纲指数）  D 分利度（0-1）

演化方程（除边界与强迫项外自治；"含时"由 Emax(t)、Db(t)、w(t)、信念强迫项进入）：
  Y     = Y0·E^α·O^β
  dE/dt = cE·(1-D)·Y·(1 - E/Emax(t)) - dE·E
  dO/dt = cO·(1-D)·Y/E - dO·O - γ·(Ė/E)² - χ·D·O
  dD/dt = ρ·D·(1-D)·(1+η·D) - w(t)·O·(D - Db(t)) + π·r(t)·(1-r(t))
  r(t)  = r0 / (1 + exp(-(t-t_p)/τr))   信念扩散（仅发布后 r>0 生效）

边界条件与强迫：
  Emax(t)：能量天花板，2129 年自 1.60 跳至 2.40（能级跃迁＝移动边界）；
  Db(t)：纠错基线，2129 年跳至 0.23 并以每年 0.018 漂移（"换量加一层手续"）；
  w(t)：通道宽度。单秤 w0；互校 k 处 w = w0·(1+κ√(k-1))；发布 → 动员(w↑一年)＋信念扩散(D↑)。

两个判据（第九章的"读数"）：
  读数 margin(t) = D*(t) - D(t)，D* 为鞍点（定盘星阈值）的 D 坐标；
  t_annih：好平衡与鞍点相撞（鞍结分岔）——读数失效之刻（阈值消失先于越阈）；
  D_crit：消失前最后一刻的鞍位（阈值的遗言）；
  t_escape：D 越过 D_crit 之刻——城越阈（预言对象）。

自足可运行：python "04-文明动力学·数值实验.py"
结果写入 04-文明动力学·数值实验结果.txt（UTF-8）。
示例标定只属于虚构世界（换粮市与城，2126-2140），不构成任何现实预测或建议。
"""
import math
import random

# ---------------- 参数（虚构世界示例标定） ----------------
P = dict(
    Y0=1.00, alpha=0.35, beta=0.30,      # 产出弹性
    cE=0.18, dE=0.06,                    # 能量资本：再投资/折旧
    cO=0.24, dO=0.05, gamma=0.10,        # 组织度：建造/折旧/跃迁应力
    chi=0.58,                            # 分利对信任的侵蚀（螺旋发动机）
    rho=0.080, eta=1.20,                 # 分利自增殖
    Db1=0.20, Db2=0.23, t_Db=2129.0,     # 纠错基线（换量加层）
    db_drift=0.018,                      # 换量之后，手续逐年加厚
    w0=0.35, kappa=0.60,                 # 通道宽度与互校收益
    c_cost=0.012,                        # 互校效率代价：Y×c_cost·√(k-1)
    E0=1.00, O0=0.62, D0=0.31,           # 初值（2126.0）
    Emax1=1.60, Emax2=2.40, t_step=2129.0,
    w_bump=0.03,                         # 发布的动员项（通道加宽一年）
    r0=0.90, tau_r=1.5, pi=0.06,         # 信念扩散：终值/时标/强度
)


def Emax(t):
    return P["Emax1"] if t < P["t_step"] else P["Emax2"]


def Db(t):
    if t < P["t_Db"]:
        return P["Db1"]
    return P["Db2"] + P["db_drift"] * (t - P["t_Db"])


def make_w(kind, t_publish=None):
    w_multi = P["w0"] * (1 + P["kappa"] * math.sqrt(10))
    cost = P["c_cost"] * math.sqrt(10) if kind == "multi" else 0.0

    def w(t):
        val = w_multi if kind == "multi" else P["w0"]
        if t_publish is not None and t_publish <= t < t_publish + 1.0:
            val += P["w_bump"]
        return val
    return w, cost


def make_belief(t_publish):
    if t_publish is None:
        return lambda t: 0.0

    def belief(t):
        if t < t_publish:
            return 0.0
        return P["r0"] / (1.0 + math.exp(-(t - t_publish) / P["tau_r"]))
    return belief


def derivs(t, x, w, belief):
    E, O, D = x
    Y = P["Y0"] * (E ** P["alpha"]) * (O ** P["beta"])
    dE = P["cE"] * (1 - D) * Y * (1 - E / Emax(t)) - P["dE"] * E
    dO = (P["cO"] * (1 - D) * Y / E - P["dO"] * O
          - P["gamma"] * (dE / E) ** 2 - P["chi"] * D * O)
    dD = (P["rho"] * D * (1 - D) * (1 + P["eta"] * D)
          - w(t) * O * (D - Db(t)) + P["pi"] * belief(t) * (1 - belief(t)))
    return dE, dO, dD


# ---------------- (O,D) 子系统：场、雅可比、平衡点 ----------------
H = 1e-5


def od_field(E, w_now, t, O, D, belief):
    Y = P["Y0"] * (E ** P["alpha"]) * (O ** P["beta"])
    dEdt = P["cE"] * (1 - D) * Y * (1 - E / Emax(t)) - P["dE"] * E
    dO = (P["cO"] * (1 - D) * Y / E - P["dO"] * O
          - P["gamma"] * (dEdt / E) ** 2 - P["chi"] * D * O)
    dD = (P["rho"] * D * (1 - D) * (1 + P["eta"] * D)
          - w_now * O * (D - Db(t)) + P["pi"] * belief(t) * (1 - belief(t)))
    return dO, dD


def jac(E, w_now, t, O, D, belief):
    f1, f2 = od_field(E, w_now, t, O, D, belief)
    a11 = (od_field(E, w_now, t, O + H, D, belief)[0] - f1) / H
    a12 = (od_field(E, w_now, t, O, D + H, belief)[0] - f1) / H
    a21 = (od_field(E, w_now, t, O + H, D, belief)[1] - f2) / H
    a22 = (od_field(E, w_now, t, O, D + H, belief)[1] - f2) / H
    return a11, a12, a21, a22


def newton(E, w_now, t, O0, D0, belief, iters=120):
    O, D = O0, D0
    for _ in range(iters):
        f1, f2 = od_field(E, w_now, t, O, D, belief)
        if abs(f1) < 1e-10 and abs(f2) < 1e-10:
            return O, D
        a11, a12, a21, a22 = jac(E, w_now, t, O, D, belief)
        det = a11 * a22 - a12 * a21
        if abs(det) < 1e-16:
            return None
        dO = (a22 * f1 - a12 * f2) / det
        dD = (a11 * f2 - a21 * f1) / det
        O -= 0.9 * dO
        D -= 0.9 * dD
        if not (0.01 < O < 1.5 and 0.0 <= D <= 0.99):
            return None
    f1, f2 = od_field(E, w_now, t, O, D, belief)
    return (O, D) if (abs(f1) < 1e-7 and abs(f2) < 1e-7) else None


def classify(E, w_now, t, O, D, belief):
    a11, a12, a21, a22 = jac(E, w_now, t, O, D, belief)
    tr = a11 + a22
    det = a11 * a22 - a12 * a21
    disc = max(tr * tr - 4 * det, 0.0)
    lam_max = (tr + math.sqrt(disc)) / 2
    if det < 0:
        return "saddle", lam_max
    return ("stable", lam_max) if lam_max < 0 else ("unstable", lam_max)


def scan_equilibria(E, w_now, t, belief):
    found = []
    for O0 in [0.06 + 0.04 * i for i in range(25)]:
        for D0 in [0.04 + 0.04 * i for i in range(24)]:
            r = newton(E, w_now, t, O0, D0, belief)
            if r is None:
                continue
            O, D = r
            if not (0.01 < O < 1.2 and 0.0 <= D < 0.99):
                continue
            if any(abs(O - o) < 0.005 and abs(D - d) < 0.005 for o, d, _, _ in found):
                continue
            typ, lam = classify(E, w_now, t, O, D, belief)
            found.append((O, D, typ, lam))
    return found


ZERO = lambda t: 0.0


def integrate(kind, t_publish=None, t_end=2140.0, dt=0.002, iv=None):
    """返回 rows, t_annih(读数失效), d_crit(阈值遗言), t_escape(城越阈), cost"""
    w, cost = make_w(kind, t_publish)
    belief = make_belief(t_publish)
    E, O, D = iv or (P["E0"], P["O0"], P["D0"])
    t, t_annih, d_crit, t_escape, rows = 2126.0, None, None, None, []
    g_state, s_state = None, None
    while t < t_end - 1e-9:
        bl = belief(t) if t_publish is not None else 0.0
        dE, dO, dD = derivs(t, (E, O, D), w, belief)
        E += dE * dt; O += dO * dt; D += dD * dt
        D = min(max(D, 0.0), 0.99); E = max(E, 0.05)
        blD = bl if t_publish is not None else None
        g = track_eq("stable", g_state, min(E, Emax(t)), w(t), t,
                     belief if t_publish is not None else ZERO, traj=(O, D))
        if g is None and t_annih is None:
            t_annih = t
        g_state = g if g else g_state
        s = track_eq("saddle", s_state, min(E, Emax(t)), w(t), t,
                     belief if t_publish is not None else ZERO, traj=(O, D))
        if s and g and s[1] > g[1] + 0.02:
            s_state = s
            d_crit = s[1]
        if t_escape is None and d_crit is not None and D >= d_crit - 0.002:
            t_escape = t
        if abs(t - round(t)) < dt / 2:
            rows.append((round(t), E, O, D))
        t += dt
    return rows, t_annih, d_crit, t_escape, cost


def track_eq(kind_wanted, prev, E, w_now, t, belief, traj=None):
    seeds = []
    if prev is not None:
        seeds.append((prev[0], prev[1]))
    if traj is not None:
        seeds.append(traj)
    if kind_wanted == "stable":
        seeds += [(0.70, 0.28), (0.75, 0.25), (0.65, 0.28), (0.45, 0.33), (0.30, 0.30)]
    else:
        seeds += [(0.46, 0.36), (0.40, 0.45), (0.35, 0.55), (0.30, 0.60), (0.50, 0.50)]
    for (O0, D0) in seeds:
        r = newton(E, w_now, t, O0, D0, belief)
        if r and 0.01 < r[0] < 1.2 and 0.0 <= r[1] < 0.99:
            typ, lam = classify(E, w_now, t, r[0], r[1], belief)
            if typ == kind_wanted:
                return (r[0], r[1], lam)
    return None


def recovery_time(E_fix, O, D, t_probe, kind, dt=0.001):
    """临界慢化（定格测量）：冻结 probe 年的 Db/Emax/w/信念，对 (O,D) 子系统扰 +0.01，
    量偏差包络减半所需年数。若漂移世界里测不完（200 年内未减半），返回 None——
    这本身是一个读数：还没缓过来，地就没了。"""
    w, _ = make_w(kind)
    w_now = w(t_probe)
    g = track_eq("stable", None, E_fix, w_now, t_probe, ZERO, traj=(O, D))
    if g is None:
        return None
    D += 0.01
    env0 = 0.01
    tau = 0.0
    while tau < 200:
        dO, dD = od_field(E_fix, w_now, t_probe, O, D, ZERO)
        O += dO * dt; D += dD * dt; tau += dt
        dev = max(abs(D - g[1]), abs(O - g[0]) * 0.3)
        if dev <= 0.5 * env0 and tau > 0.05:
            return tau
    return None


def mc_interval(kind, n=300, seed=7, dt=0.004):
    rnd = random.Random(seed)
    hits = []
    for _ in range(n):
        iv = (P["E0"] * rnd.uniform(0.97, 1.03),
              P["O0"] * rnd.uniform(0.94, 1.06),
              min(0.6, P["D0"] + rnd.uniform(-0.02, 0.02)))
        saved = P["rho"]
        P["rho"] *= rnd.uniform(0.95, 1.05)
        _, _, _, te, _ = integrate(kind, t_end=2140.0, iv=iv, dt=dt)
        P["rho"] = saved
        if te is not None:
            hits.append(te)
    if not hits:
        return None, 0
    hits.sort()
    return (hits[int(0.1 * len(hits))], hits[int(0.9 * len(hits))]), len(hits)


if __name__ == "__main__":
    out = []
    say = out.append

    eqs = scan_equilibria(P["E0"], P["w0"], 2126.0, ZERO)
    say("── 2126 相图（单秤 w0=0.35，E=1.00，未发布）──")
    for (O, D, typ, lam) in sorted(eqs, key=lambda e: e[1]):
        say(f"  ({typ:<8} O={O:.2f} D={D:.2f} λmax={lam:+.4f})")
    say("")

    scen = [
        ("A 单秤·不发布", "single", None),
        ("B 单秤·2127 发布", "single", 2127.0),
        ("C 单秤·2130 发布", "single", 2130.0),
        ("D 互校11·不发布", "multi", None),
        ("E 互校11·2128 发布", "multi", 2128.0),
    ]
    say("── 场景（初值 2126，积分至 2140）──")
    say("场景               读数失效   阈值遗言D*  城越阈    提前量(越阈-发布)")
    esc = {}
    for name, kind, tp in scen:
        rows, ta, dc, te, cost = integrate(kind, tp)
        esc[name] = (te, tp)
        lead = ("%.1f 年" % (te - tp)) if (te and tp) else "——"
        say(f"{name:<16} "
            f"{('%.1f' % ta) if ta else '未失效':<8} "
            f"{('%.3f' % dc) if dc else '——':<10} "
            f"{('%.1f' % te) if te else '未越阈':<8} {lead}")
    say("")

    say("── 场景 A 年度轨迹（单秤）──")
    say("年份    E     O     D      D*    λ(好平衡)  τ(恢复年)")
    rows, ta, dc, te, _ = integrate("single")
    for (yr, E, O, D) in rows:
        if 2126 <= yr <= 2134:
            s = track_eq("saddle", None, min(E, Emax(yr)), P["w0"], float(yr), ZERO, traj=(O, D))
            g = track_eq("stable", None, min(E, Emax(yr)), P["w0"], float(yr), ZERO, traj=(O, D))
            dstar = f"{s[1]:.2f}" if s else "  ——"
            lam = f"{g[2]:+.4f}" if g else "  ——"
            tau = recovery_time(min(E, Emax(yr)), O, D, float(yr), "single")
            taus = f"{tau:5.1f}" if tau is not None else "  ——"
            say(f"{yr}  {E:5.2f}  {O:5.2f}  {D:5.2f}   {dstar}    {lam}    {taus}")
    say("  … 越阈之后：")
    for (yr, E, O, D) in rows:
        if 2135 <= yr <= 2140 and (yr - 2135) % 2 == 0:
            say(f"{yr}  {E:5.2f}  {O:5.2f}  {D:5.2f}    ——      ——")
    say("")

    say("── 场景 D 年度轨迹（互校 11 处记账，第三通道支）──")
    say("年份    E     O     D      Y相对")
    rows, ta, dc, te, _ = integrate("multi")
    for (yr, E, O, D) in rows:
        if 2126 <= yr <= 2134:
            Y = P["Y0"] * E ** P["alpha"] * O ** P["beta"] * (1 - P["c_cost"] * math.sqrt(10))
            say(f"{yr}  {E:5.2f}  {O:5.2f}  {D:5.2f}   {Y:5.2f}")
    say("")

    for name, kind in [("A 单秤", "single"), ("D 互校11", "multi")]:
        iv, n = mc_interval(kind)
        if iv:
            say(f"{name} 城越阈区间（MC {n} 次，10%-90% 分位）：{iv[0]:.1f} — {iv[1]:.1f}")
        else:
            say(f"{name} 城越阈区间（MC {n} 次）：预报期内未越阈")

    text = "\n".join(out) + "\n"
    with open("projects/37_提前量/04-文明动力学·数值实验结果.txt", "w", encoding="utf-8") as f:
        f.write(text)
    print("done")
