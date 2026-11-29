"""The thirteen locks: the order of checks in `gtm prospect`, drawn as a canal. Run: python locks.py out.svg

Accounts travel left to right through thirteen lock gates, the same order as docs/ARCHITECTURE.md.
Nine gates are free; the water turns red at gate ten, where credits are spent. Skipped accounts leave
by the spillways into the skip pond, where every one is logged and none is charged.
"""
import math
import sys

from inkkit import INK, RED, PAPER, Rand, frame, jitter_line, paper, path_d, rect_pts, stroke, svg, text

W, H = 1800, 860
WATER = "#2f4f5f"
out = [paper(W, H, seed=23)]


def line(pts, w, seed, color=INK, amp=1.0, taper=0.2, opacity=1.0):
    return stroke(jitter_line(pts, amp, seed), w, seed, color=color, taper=taper, opacity=opacity)


GATES = [("Hard filters", "and score"), ("Tier", "gate"), ("Cooldown", "from the ledger"), ("Suppression", "by domain"),
         ("CRM lookup", "domain, then name"), ("Stage", "gate"), ("People", "preview, free"), ("Persona and", "name check"),
         ("Budget", "gate"), ("Waterfall", "reveal"), ("Email check", "suppression, CRM"), ("CRM writes", "and SDR tasks"),
         ("Ledger", "line")]
SKIPS = {0: "outside ICP", 1: "below tier", 2: "cooling down", 3: "suppressed", 5: "customer or open deal"}
x0, x1, cy = 150, 1560, 430
step = (x1 - x0) / (len(GATES) - 1)
gx = [x0 + i * step for i in range(len(GATES))]
paid_from = (gx[8] + gx[9]) / 2

# canal banks and water
top = [(x, cy - 26 + 3 * math.sin(x / 90)) for x in range(110, 1620, 20)]
bot = [(x, cy + 26 + 3 * math.sin(x / 90 + 1)) for x in range(110, 1620, 20)]
free = [p for p in top if p[0] <= paid_from] + [p for p in bot if p[0] <= paid_from][::-1]
paid = [p for p in top if p[0] >= paid_from - 20] + [p for p in bot if p[0] >= paid_from - 20][::-1]
out.append('<path d="%s" fill="%s" fill-opacity="0.22"/>' % (path_d(free, True), WATER))
out.append('<path d="%s" fill="%s" fill-opacity="0.22"/>' % (path_d(paid, True), RED))
out.append(line(top, 2.6, "banktop", amp=1.5, taper=0.02))
out.append(line(bot, 2.6, "bankbot", amp=1.5, taper=0.02))
r = Rand("ripples")
for k in range(60):
    x = r.uni(130, 1600)
    y = cy + r.uni(-12, 12)
    out.append(line([(x, y), (x + 9, y - 2), (x + 18, y)], 0.9, f"rp{k}", color=RED if x > paid_from else WATER, amp=0.2, opacity=0.6))

# the gates
for i, x in enumerate(gx):
    color = RED if i == 9 else INK
    for dx in (-6, 6):
        out.append(line([(x + dx, cy - 40), (x + dx, cy + 40)], 4.2, f"post{i}{dx}", color=color, amp=0.4, taper=0))
    out.append(line([(x - 16, cy - 40), (x + 16, cy - 40)], 2.4, f"beam{i}", color=color, amp=0.2, taper=0))
    num = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII", "XIII"][i]
    up = i % 2 == 0
    ty = cy - 70 if up else cy + 88
    out.append(text(x, ty - (44 if up else 0), num, "sc", 22, color, "middle", spacing=1))
    a, b = GATES[i]
    out.append(text(x, ty - (20 if up else -24), a, "sc", 18, color, "middle", spacing=0.6))
    out.append(text(x, ty + (2 if up else 46), b, "italic", 16, color, "middle", opacity=0.85))

# credits mark at gate ten
cx = gx[9]
for k, dy in enumerate((-150, -168, -186)):
    out.append('<ellipse cx="%s" cy="%s" rx="15" ry="5" fill="%s" stroke="%s" stroke-width="1.4"/>' % (cx + 46, cy + dy, PAPER, RED))
out.append(text(cx + 70, cy - 162, "credits are spent here,", "italic", 19, RED, "start"))
out.append(text(cx + 70, cy - 140, "and only here", "italic", 19, RED, "start"))

# brackets: free and paid
def bracket(xa, xb, y, label, color):
    out.append(line([(xa, y + 10), (xa, y), (xb, y), (xb, y + 10)], 1.6, f"br{label}", color=color, amp=0.4, taper=0))
    out.append(text((xa + xb) / 2, y - 12, label, "italic", 20, color, "middle"))

bracket(gx[0] - 20, gx[8] + 20, 230, "nine free gates: filters, memory, suppression, the CRM, the budget", INK)

# spillways to the skip pond
pond = (560, 690)
for i, why in SKIPS.items():
    x = gx[i]
    pts = [(x + 18, cy + 28), (x + 58, cy + 90), (x + 62, cy + 165), ((x + 62 + pond[0]) / 2, 620), (pond[0] + (i - 2.5) * 34, pond[1] - 36)]
    out.append(line(pts, 1.8, f"sp{i}", color=WATER, amp=2, opacity=0.8))
ring = [(pond[0] + 200 * math.cos(t / 40 * 2 * math.pi), pond[1] + 42 * math.sin(t / 40 * 2 * math.pi)) for t in range(41)]
out.append('<path d="%s" fill="%s" fill-opacity="0.2"/>' % (path_d(ring, True), WATER))
out.append(line(ring, 2.2, "pond", amp=0.8, taper=0))
out.append(text(pond[0], pond[1] + 9, "The Skip Pond", "sc", 26, INK, "middle", spacing=1.5))
out.append(text(pond[0], pond[1] + 66, "outside ICP, below tier, cooling down, suppressed, customer or open deal", "italic", 17, INK, "middle", opacity=0.85))
out.append(text(pond[0], pond[1] + 92, "every skip is a ledger line, none is charged", "italic", 18, RED, "middle"))

# drops after the reveal
x = gx[10]
out.append(line([(x + 10, cy + 30), (x + 40, cy + 170), (x + 90, cy + 250)], 1.8, "drop", color=RED, amp=1.5, opacity=0.8))
out.append(text(x + 96, cy + 262, "dropped after reveal:", "italic", 17, INK, "start"))
out.append(text(x + 96, cy + 283, "no valid phone, email already in CRM", "italic", 17, INK, "start", opacity=0.85))

# exit: dialer quay and the return of call outcomes
ex = gx[-1] + 60
out.append(line([(ex, cy), (ex + 60, cy + 70), (ex + 70, cy + 150)], 2.4, "quay", amp=0.8))
out.append(text(ex + 70, cy + 178, "Dialer quay", "sc", 20, INK, "middle", spacing=1))
out.append(text(ex + 70, cy + 200, "tier A only", "italic", 16, INK, "middle", opacity=0.85))
out.append(line([(ex + 92, cy + 150), (ex + 118, cy + 60), (ex + 50, cy + 2), (gx[11] + 24, cy - 6)], 1.6, "return", color=RED, amp=1.0, opacity=0.85))
out.append(text(ex + 125, cy + 228, "call outcomes return to gate XII", "italic", 16, RED, "end"))

# cartouche
cx0, cy0, cw, ch = 70, 62, 640, 128
out.append('<path d="%s" fill="%s" fill-opacity="0.93"/>' % (path_d(rect_pts(cx0, cy0, cw, ch), True), PAPER))
out.append(stroke(jitter_line(rect_pts(cx0, cy0, cw, ch), 1, "cart"), 2.4, "cart", taper=0))
out.append(text(cx0 + 26, cy0 + 56, "THE THIRTEEN LOCKS", "sc", 44, INK, "start", spacing=5))
out.append(text(cx0 + 26, cy0 + 96, "gtm-prospecting-engine: every check before the first credit", "italic", 21, INK, "start"))

out.append(frame(W, H, 30, "lockframe", bars=False))
out.append(text(W - 64, H - 54, "drawn for Claude, 2026", "italic", 17, INK, "end", opacity=0.7))
open(sys.argv[1], "w").write(svg(W, H, "\n".join(out)))
