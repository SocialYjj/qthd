# -*- coding: utf-8 -*-
"""Build the interactive visualization page (index.html) for the qthd project.

Reads results.xlsx produced by qthd.py (IEEE 33-bus, forward-backward sweep)
and emits a self-contained index.html: SVG topology, voltage profile chart,
node/branch tables and summary cards. No external dependencies.
"""
import json
import math
import os

import pandas as pd

BASE = os.path.dirname(os.path.abspath(__file__))

BUS = pd.read_excel(os.path.join(BASE, "results.xlsx"), sheet_name="Bus")
BRANCH = pd.read_excel(os.path.join(BASE, "results.xlsx"), sheet_name="Branch")
SUMMARY = pd.read_excel(os.path.join(BASE, "results.xlsx"), sheet_name="Summary")

V = BUS["V_pu"].tolist()
ANGLE = BUS["Angle_deg"].tolist()
PD = BUS["Pd_MW"].tolist()
QD = BUS["Qd_MVar"].tolist()
N_BUS = len(V)

SUM = {row["Item"]: row["Value"] for _, row in SUMMARY.iterrows()}

# ---- topology layout: main feeder 1..18 horizontal, laterals as rows below ----
# laterals: 2->19..22, 3->23..25, 6->26..33
XS, YS = 64, 62
pos = {}
for i in range(1, 19):
    pos[i] = ((i - 1) * XS, 0)
for k, b in enumerate([19, 20, 21, 22]):
    pos[b] = ((1 + k) * XS, YS)
for k, b in enumerate([23, 24, 25]):
    pos[b] = ((2 + k) * XS, 2 * YS)
for k, b in enumerate([26, 27, 28, 29, 30, 31, 32, 33]):
    pos[b] = ((5 + k) * XS, 3 * YS)

W = 17 * XS + 90
H = 3 * YS + 110


def vcolor(v):
    if v >= 0.95:
        return "#16a34a"
    if v >= 0.93:
        return "#d97706"
    if v >= 0.90:
        return "#ea580c"
    return "#dc2626"


def fmt(x, nd=4):
    return f"{x:.{nd}f}"


# ---- topology SVG ----
max_p = max(BRANCH["P_from_MW"].tolist())
lines = []
for _, r in BRANCH.iterrows():
    a, b = int(r["From"]), int(r["To"])
    x1, y1 = pos[a]
    x2, y2 = pos[b]
    w = 1.0 + 4.0 * abs(r["P_from_MW"]) / max_p
    lines.append(
        f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" '
        f'stroke="#94a3b8" stroke-width="{w:.1f}" stroke-linecap="round" '
        f'class="br" data-line="{int(r["Line"])}"/>'
    )
nodes = []
for i in range(1, N_BUS + 1):
    x, y = pos[i]
    c = vcolor(V[i - 1])
    r = 11 if PD[i - 1] > 0.15 else 9
    label = f"节点 {i}  电压 {V[i-1]:.4f} p.u.（{V[i-1]*12.66:.2f} kV）  相角 {ANGLE[i-1]:.2f}°  负荷 {PD[i-1]:.3f} MW / {QD[i-1]:.3f} MVar"
    nodes.append(
        f'<g class="nd" data-bus="{i}"><title>{label}</title>'
        f'<circle cx="{x}" cy="{y}" r="{r}" fill="{c}" stroke="#fff" stroke-width="2"/>'
        f'<text x="{x}" y="{y + 4}" text-anchor="middle" class="nlab">{i}</text></g>'
    )
# root label
nodes.append(f'<text x="{pos[1][0]}" y="{pos[1][1] - 22}" text-anchor="middle" class="rootlab">电源点</text>')

topo_svg = (
    f'<svg viewBox="{-50} {-40} {W} {H}" class="topo" role="img" '
    f'aria-label="IEEE 33 节点配电网拓扑图">'
    + "".join(lines) + "".join(nodes) + "</svg>"
)

# ---- voltage profile chart SVG ----
CW, CH = 1080, 300
PL, PR, PT, PB = 56, 20, 18, 42
vmin, vmax = 0.88, 1.02
def cx(i):
    return PL + (i - 1) / (N_BUS - 1) * (CW - PL - PR)
def cy(v):
    return PT + (vmax - v) / (vmax - vmin) * (CH - PT - PB)
pts = " ".join(f"{cx(i+1):.1f},{cy(v):.1f}" for i, v in enumerate(V))
dots = "".join(
    f'<circle cx="{cx(i+1):.1f}" cy="{cy(v):.1f}" r="4" fill="{vcolor(v)}" stroke="#fff" stroke-width="1.5">'
    f"<title>节点 {i+1}：{v:.4f} p.u.</title></circle>"
    for i, v in enumerate(V)
)
min_bus = int(SUM["最低电压节点"])
min_v = float(SUM["最低电压 (p.u.)"])
grid = ""
for gv in [0.90, 0.95, 1.00]:
    grid += (f'<line x1="{PL}" y1="{cy(gv):.1f}" x2="{CW-PR}" y2="{cy(gv):.1f}" stroke="#e2e8f0"/>'
             f'<text x="{PL-8}" y="{cy(gv)+4:.1f}" text-anchor="end" class="ax">{gv:.2f}</text>')
xticks = "".join(
    f'<text x="{cx(i):.1f}" y="{CH-14}" text-anchor="middle" class="ax">{i}</text>'
    for i in [1, 5, 10, 15, 20, 25, 30, 33]
)
chart_svg = (
    f'<svg viewBox="0 0 {CW} {CH}" class="chart">'
    f"{grid}"
    f'<line x1="{PL}" y1="{cy(0.90):.1f}" x2="{CW-PR}" y2="{cy(0.90):.1f}" stroke="#dc2626" stroke-dasharray="6 4" stroke-width="1.5"/>'
    f'<text x="{CW-PR}" y="{cy(0.90)-8:.1f}" text-anchor="end" class="lim">电压下限 0.90 p.u.</text>'
    f'<polyline points="{pts}" fill="none" stroke="#1d4ed8" stroke-width="2.5"/>'
    f"{dots}"
    f'<text x="{cx(min_bus):.1f}" y="{cy(min_v)-14:.1f}" text-anchor="middle" class="minlab">最低电压 Bus {min_bus}：{min_v:.4f} p.u.</text>'
    f"{xticks}"
    f'<text x="{(PL+CW-PR)/2:.0f}" y="{CH-0}" text-anchor="middle" class="axlab"></text>'
    "</svg>"
)

# ---- tables ----
bus_rows = "".join(
    f"<tr data-bus=\"{i}\"><td>{i}</td><td>{V[i-1]:.4f}</td><td>{V[i-1]*12.66:.4f}</td>"
    f"<td>{ANGLE[i-1]:.2f}</td><td>{PD[i-1]:.3f}</td><td>{QD[i-1]:.3f}</td></tr>"
    for i in range(1, N_BUS + 1)
)
br_rows = "".join(
    f"<tr><td>{int(r['Line'])}</td><td>{int(r['From'])} → {int(r['To'])}</td>"
    f"<td>{r['P_from_MW']:.4f}</td><td>{r['Q_from_MVar']:.4f}</td>"
    f"<td>{r['P_to_MW']:.4f}</td><td>{r['Q_to_MVar']:.4f}</td>"
    f"<td>{r['P_loss_MW']:.4f}</td><td>{r['Q_loss_MVar']:.4f}</td>"
    f"<td>{r['I_from_A']:.2f}</td></tr>"
    for _, r in BRANCH.iterrows()
)

data = {
    "bus": [
        {"bus": i, "v": round(V[i - 1], 4), "vkV": round(V[i - 1] * 12.66, 4),
         "ang": round(ANGLE[i - 1], 2), "pd": round(PD[i - 1], 4), "qd": round(QD[i - 1], 4)}
        for i in range(1, N_BUS + 1)
    ],
    "branch": [
        {"line": int(r["Line"]), "from": int(r["From"]), "to": int(r["To"]),
         "p_from": round(float(r["P_from_MW"]), 4), "q_from": round(float(r["Q_from_MVar"]), 4),
         "p_to": round(float(r["P_to_MW"]), 4), "q_to": round(float(r["Q_to_MVar"]), 4),
         "p_loss": round(float(r["P_loss_MW"]), 4), "q_loss": round(float(r["Q_loss_MVar"]), 4),
         "i": round(float(r["I_from_A"]), 2)}
        for _, r in BRANCH.iterrows()
    ],
}
data_json = json.dumps(data, ensure_ascii=False)

html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>IEEE 33 节点配电网潮流计算可视化</title>
<style>
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; font-family: SimSun, "Times New Roman", serif; color: #1e293b; background: #f8fafc; }}
  header {{ background: #0f2a4a; color: #fff; padding: 28px 24px; }}
  header h1 {{ margin: 0 0 8px; font-size: 26px; }}
  header p {{ margin: 0; color: #cbd5e1; font-size: 15px; }}
  main {{ max-width: 1180px; margin: 0 auto; padding: 20px 16px 48px; }}
  .cards {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 12px; margin: 4px 0 20px; }}
  .card {{ background: #fff; border: 1px solid #e2e8f0; border-radius: 10px; padding: 14px; }}
  .card .k {{ color: #64748b; font-size: 13px; }}
  .card .v {{ font-size: 22px; font-weight: bold; margin-top: 4px; }}
  .card .u {{ color: #64748b; font-size: 13px; }}
  section {{ background: #fff; border: 1px solid #e2e8f0; border-radius: 10px; padding: 18px; margin-bottom: 20px; }}
  h2 {{ margin: 0 0 6px; font-size: 19px; }}
  .sub {{ color: #64748b; font-size: 14px; margin: 0 0 12px; }}
  .topo {{ width: 100%; height: auto; display: block; }}
  .topo .nlab {{ fill: #fff; font-size: 10px; font-weight: bold; pointer-events: none; }}
  .topo .rootlab {{ fill: #0f2a4a; font-size: 13px; font-weight: bold; }}
  .topo .nd {{ cursor: pointer; }}
  .topo .nd.sel circle {{ stroke: #0f2a4a; stroke-width: 3; }}
  .chart {{ width: 100%; height: auto; display: block; }}
  .chart .ax {{ fill: #64748b; font-size: 12px; }}
  .chart .lim {{ fill: #dc2626; font-size: 12px; }}
  .chart .minlab {{ fill: #dc2626; font-size: 13px; font-weight: bold; }}
  .legend {{ display: flex; flex-wrap: wrap; gap: 16px; font-size: 14px; color: #475569; margin-top: 8px; }}
  .legend i {{ display: inline-block; width: 12px; height: 12px; border-radius: 50%; margin-right: 5px; vertical-align: -1px; }}
  #detail {{ background: #f1f5f9; border-radius: 8px; padding: 12px 16px; font-size: 15px; line-height: 1.9; }}
  table {{ border-collapse: collapse; width: 100%; font-size: 14px; }}
  th, td {{ border-bottom: 1px solid #e2e8f0; padding: 6px 8px; text-align: right; }}
  th:first-child, td:first-child {{ text-align: center; }}
  th {{ background: #f1f5f9; position: sticky; top: 0; }}
  tbody tr:hover {{ background: #eff6ff; cursor: pointer; }}
  .twrap {{ max-height: 420px; overflow: auto; }}
  footer {{ color: #64748b; font-size: 13px; line-height: 1.8; }}
  code {{ font-family: "Times New Roman", serif; }}
</style>
</head>
<body>
<header>
  <h1>IEEE 33 节点配电网潮流计算可视化</h1>
  <p>前推回代法（Backward / Forward Sweep）&nbsp;·&nbsp;基准功率 10 MVA&nbsp;·&nbsp;基准电压 12.66 kV&nbsp;·&nbsp;数据来源：MATPOWER 33 节点算例</p>
</header>
<main>
  <div class="cards">
    <div class="card"><div class="k">迭代次数</div><div class="v">{int(SUM['迭代次数'])}</div><div class="u">收敛状态：{SUM['收敛状态']}</div></div>
    <div class="card"><div class="k">总负荷有功</div><div class="v">{float(SUM['总负荷有功 Pd (MW)']):.3f}</div><div class="u">MW（无功 {float(SUM['总负荷无功 Qd (MVar)']):.3f} MVar）</div></div>
    <div class="card"><div class="k">网络有功损耗</div><div class="v">{float(SUM['网络有功损耗 (MW)']):.4f}</div><div class="u">MW（无功 {float(SUM['网络无功损耗 (MVar)']):.4f} MVar）</div></div>
    <div class="card"><div class="k">网损率</div><div class="v">{float(SUM['网损率 (%)']):.2f}%</div><div class="u">有功损耗 / 总有功负荷</div></div>
    <div class="card"><div class="k">最低电压</div><div class="v">{float(SUM['最低电压 (p.u.)']):.4f} <span class="u">p.u.</span></div><div class="u">Bus {int(SUM['最低电压节点'])}，{float(SUM['最低电压 (kV)']):.2f} kV</div></div>
  </div>

  <section>
    <h2>网络拓扑</h2>
    <p class="sub">点击节点查看该节点电压、相角与负荷；支路粗细表示首端有功大小。节点颜色按电压：绿 ≥0.95 p.u.，黄 0.93–0.95，橙 0.90–0.93，红 &lt;0.90。</p>
    {topo_svg}
    <div class="legend">
      <span><i style="background:#16a34a"></i>≥ 0.95 p.u.</span>
      <span><i style="background:#d97706"></i>0.93–0.95 p.u.</span>
      <span><i style="background:#ea580c"></i>0.90–0.93 p.u.</span>
      <span><i style="background:#dc2626"></i>&lt; 0.90 p.u.</span>
    </div>
    <div id="detail">点击上方任一节点查看详情。</div>
  </section>

  <section>
    <h2>节点电压分布</h2>
    <p class="sub">33 个节点电压全部在 0.90 p.u. 以上，最低点为 Bus 18（0.9131 p.u.），电压沿主干馈线（1→18）单调下降，支路末端最低。</p>
    {chart_svg}
  </section>

  <section>
    <h2>节点潮流结果</h2>
    <div class="twrap"><table>
      <thead><tr><th>节点</th><th>电压 (p.u.)</th><th>电压 (kV)</th><th>相角 (°)</th><th>有功负荷 (MW)</th><th>无功负荷 (MVar)</th></tr></thead>
      <tbody>{bus_rows}</tbody>
    </table></div>
  </section>

  <section>
    <h2>支路潮流结果</h2>
    <div class="twrap"><table>
      <thead><tr><th>支路</th><th>首 → 末</th><th>首端 P (MW)</th><th>首端 Q (MVar)</th><th>末端 P (MW)</th><th>末端 Q (MVar)</th><th>有功损耗 (MW)</th><th>无功损耗 (MVar)</th><th>首端电流 (A)</th></tr></thead>
      <tbody>{br_rows}</tbody>
    </table></div>
  </section>

  <footer>
    <p>方法：前推回代法，收敛判据 max|ΔV| &lt; 1e-8，{int(SUM['迭代次数'])} 次迭代收敛。联络支路（21–8、9–15、12–22、18–33、25–29）处于断开状态，未计入主干潮流；支路电阻、电抗已按基准阻抗归一化为标幺值。</p>
    <p>运行：<code>python qthd.py</code>，输入 <code>mpc_bus_data.csv</code>、<code>mpc_branch_data.csv</code>，输出 <code>results.xlsx</code>（节点 / 支路 / 汇总）与电压曲线图；本页由 <code>build_viz.py</code> 根据 <code>results.xlsx</code> 生成。</p>
  </footer>
</main>
<script>
const DATA = {data_json};
function showBus(n) {{
  const b = DATA.bus[n - 1];
  const brs = DATA.branch.filter(r => r.from === n || r.to === n)
    .map(r => r.line + " 号支路（" + r.from + "→" + r.to + "）：首端 " + r.p_from + " MW，损耗 " + r.p_loss + " MW").join("；");
  document.getElementById("detail").innerHTML =
    "<b>节点 " + n + "</b>：电压 " + b.v + " p.u.（" + b.vkV + " kV），相角 " + b.ang + "°，"
    + "有功负荷 " + b.pd + " MW，无功负荷 " + b.qd + " MVar。<br>关联支路：" + (brs || "无");
  document.querySelectorAll(".topo .nd").forEach(g => g.classList.toggle("sel", +g.dataset.bus === n));
}}
document.querySelectorAll(".topo .nd").forEach(g => g.addEventListener("click", () => showBus(+g.dataset.bus)));
document.querySelectorAll("tbody tr[data-bus]").forEach(tr => tr.addEventListener("click", () => showBus(+tr.dataset.bus)));
showBus(18);
</script>
</body>
</html>
"""

with open(os.path.join(BASE, "index.html"), "w", encoding="utf-8") as f:
    f.write(html)
print("index.html written:", len(html), "bytes")
print("summary:", SUM)
