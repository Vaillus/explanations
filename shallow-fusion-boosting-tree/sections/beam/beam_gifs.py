"""The GIFs of section 3 (beam search). Render each scene twice, THEME=dark and
THEME=light, with ~/code/skills/scripts/manim-render.sh --gif.
The GIFs of Greedy, Sampling and BeamBuild are made from the 1080p mp4 with the same
palette pipeline (16 fps, 960 px wide), cropped to the top of the frame their content
fills (crop=iw*0.93:ih*0.35:0:0 for Greedy, ih*0.39 for Sampling, whose bar is taller
than three candidates, iw:ih*0.66:0:0 for BeamBuild, iw:ih*0.44:0:0 for BeamRank). The highlight of a step surrounds
the token alone, and becomes the frame the token picked keeps in the transcript. In
Sampling, a bar left of the candidates is cut into one region per token, as tall as the
token's probability, with a last region for the tokens not listed; an arrow runs down it
several times, fast at first and slowing to its stop, and the token whose region it
points at is the one surrounded.
BeamBuild draws each hypothesis as a row built like the transcript of Greedy. At each
step the rows of the beam move apart, the two best next tokens of each are listed right
of it, each next token gets a row of its own, the rows are sorted on their cumulative
logprob, a dashed line is drawn under the second row, the rows below it are pruned, and
the line leaves with them: it is on screen only while a step prunes. Beside the step number, the phase of
the step: « extension » until the rows are sorted, « pruning » from the sorting on. At step 3 a row of the second hypothesis ranks
above a row of the first, so the sorting moves rows.
BeamRank draws two finished hypotheses as rows of BeamBuild, the end-of-text token
included, sorted on their cumulative logprob. The tokens of each row are then counted,
the end-of-text token left out as in openai-whisper, each sum is divided by its count,
and the rows are sorted again on the result.

All log-probabilities are made up; the tokens are Whisper's real tokens.
"""

import math
import os

from manim import *

THEME = os.environ.get("THEME", "dark")
PAL = {
    "dark": dict(bg="#16181d", ink="#d6dae0", dim="#8a919b", faint="#3a3f47", ok="#7ad9a5",
                 acc="#f2a65a", info="#6cb6ff", raised="#22262d"),
    "light": dict(bg="#fbfbf9", ink="#1f2328", dim="#6e7781", faint="#d0d4d9", ok="#1a7f37",
                  acc="#c4561d", info="#0969da", raised="#eef0f2"),
}[THEME]

# Menlo on macOS; on Linux DejaVu Sans Mono, the font Menlo is drawn from
import manimpango

Text.set_default(font="Menlo" if "Menlo" in manimpango.list_fonts() else "DejaVu Sans Mono")
EOT = "⏎"


def T(s, size, color=None):
    """Rendered large, then scaled down: Pango squeezes spaces at small sizes."""
    if s == EOT:
        size *= 1.5
    return Text(s, font_size=40, color=color or PAL["ink"]).scale(size / 40)


def fmt(x):
    return ("−" if x < -1e-9 else "") + f"{abs(x):.1f}"


def tok(t):
    return EOT if t == EOT else f'"{t}"'


def left_at(m, x, y):
    m.move_to([x + m.width / 2, y, 0])
    return m


# ---------------------------------------------------------------- decoding
class _Decode(Scene):
    """The transcript grows on one row, each token's log-probability under it, joined
    by « + ». The candidates of a step are a list of probabilities right of the last
    token, and the sum sits on the right of the frame, under « cumulative logprob »."""
    MODE = "greedy"
    STEPS = []  # (candidates [(token, p)], index picked)
    RX = 3.5  # left edge of the cumulative logprob, right of the widest candidate list

    def construct(self):
        self.camera.background_color = PAL["bg"]
        X0, TY = -6.7, 3.2  # left edge; height of the transcript
        hi = PAL["ok"] if self.MODE == "greedy" else PAL["acc"]
        probe = SurroundingRectangle(T('" le"', 20), buff=0.1).move_to([0, TY, 0])
        LY = T(fmt(-0.2), 16).next_to(probe, DOWN, buff=0.08).get_center()[1]  # the log-prob line
        self.add(left_at(T("cumulative logprob", 16, PAL["dim"]), self.RX, TY))
        sum_m = None
        x, total, prev_new = X0, 0.0, None
        for i, (cands, pick) in enumerate(self.STEPS):
            f = 1.0 if i < 2 else 0.65
            sampling = self.MODE == "sampling"
            bx = x + (0.3 if i else 0.1)  # left edge of the arrow and its bar (sampling)
            # 0.1: the box of the first token starts where its frame stays
            lx = bx + 0.8 if sampling else x + (0.3 if i else 0.1)
            # sampling: the probability left to the tokens not listed gets a row and a region
            rest = 1 - sum(p for _, p in cands)
            listed = list(cands)
            if sampling and rest > 0.005:
                listed.append((None, rest))
            labs = [T("others", 20, PAL["dim"]) if t is None else T(tok(t), 20) for t, _ in listed]
            nx = lx + max(m.width for m in labs) + 0.35
            rows = VGroup()
            for k, ((t, p), lab) in enumerate(zip(listed, labs)):
                y = TY - 0.55 * k
                left_at(lab, lx, y)
                num = left_at(T(f"{p:.2f}", 18, PAL["dim"]), nx, y)
                rows.add(VGroup(lab, num))
            if sampling:
                BH = 0.55 * 3 + probe.height  # the bar is as tall as four rows, whatever the step
                top = TY + probe.height / 2
                segs, cum, bounds = VGroup(), 0.0, []
                for t, p in listed:
                    h = max(p * BH - 0.025, 0.02)
                    seg = Rectangle(width=0.2, height=h, stroke_width=0,
                                    fill_color=PAL["raised"] if t is None else PAL["faint"],
                                    fill_opacity=1)
                    seg.move_to([bx + 0.5, top - (cum + p / 2) * BH, 0])
                    segs.add(seg)
                    cum += p
                    bounds.append(cum)
                rows.add(segs)
            self.play(LaggedStart(*[FadeIn(r, shift=0.1 * RIGHT) for r in rows], lag_ratio=0.15),
                      run_time=0.7 * f)
            picked = rows[pick]
            # the highlight: a box around the token alone, the probability outside it,
            # so the box of the token picked is the frame the token keeps in the transcript
            boxes = [RoundedRectangle(width=lab.width + 0.2, height=probe.height,
                                      corner_radius=0.06, stroke_color=hi, stroke_width=3)
                     .move_to([lab.get_center()[0], TY - 0.55 * k, 0])
                     for k, lab in enumerate(labs)]
            box = boxes[pick]
            others = [r for k, r in enumerate(rows) if k != pick]
            if self.MODE == "greedy":
                self.wait(0.7 * f)
                self.play(Create(box), run_time=0.7 * f)
            else:
                # an arrow runs down the bar several times; the token whose region it points
                # at is surrounded; it stops in the region of the token drawn
                tr = ValueTracker(0.0)
                arrow = Triangle(color=PAL["ink"], fill_opacity=1, stroke_width=0)
                arrow.scale(0.1).rotate(-PI / 2)
                for b in boxes:
                    b.set_stroke(PAL["dim"], opacity=0)

                def point(_, arrow=arrow, tr=tr, segs=segs, boxes=boxes, bounds=bounds,
                          listed=listed, bx=bx, top=top, BH=BH):
                    u = tr.get_value() % 1
                    arrow.move_to([bx + 0.2, top - u * BH, 0])
                    at = next((k for k, b in enumerate(bounds) if u < b), len(bounds) - 1)
                    for k, (t, _) in enumerate(listed):
                        on = k == at
                        if t is None:
                            segs[k].set_fill(PAL["dim"] if on else PAL["raised"], opacity=1)
                        else:
                            segs[k].set_fill(hi if on else PAL["faint"], opacity=1)
                        boxes[k].set_stroke(opacity=1 if on else 0)

                # the regions and the boxes change with the arrow: one group carries the
                # updater, so manim redraws all of them at each frame
                arrow.set_opacity(0)
                self.remove(segs)
                dyn = VGroup(segs, *boxes, arrow)
                self.add(dyn)
                point(dyn)
                self.play(arrow.animate.set_opacity(1), run_time=0.3 * f)
                dyn.add_updater(point)
                # one run: several turns down the bar, fast at first, slowing to the stop
                turns = 3 if i < 2 else 2
                lo = bounds[pick - 1] if pick else 0.0
                stop = lo + 0.6 * (bounds[pick] - lo)
                self.play(tr.animate.set_value(turns + stop),
                          rate_func=lambda a: 1 - (1 - a) ** 3,
                          run_time=1.9 if i < 2 else 1.4)
                dyn.clear_updaters()
                self.remove(dyn)
                self.add(segs, box, arrow)
                box.set_stroke(hi, opacity=1)
                others.append(arrow)
            self.play(picked[1].animate.set_color(hi), run_time=0.3 * f)
            self.wait(0.7 * f)
            # the picked token slides left into the transcript
            t, p = cands[pick]
            lp = round(math.log(p), 1)
            word = T(tok(t), 20)
            frame = RoundedRectangle(width=word.width + 0.2, height=probe.height,
                                     corner_radius=0.06, stroke_color=PAL["dim"], stroke_width=2)
            word.move_to(frame)
            VGroup(frame, word).move_to([x + frame.width / 2, TY, 0])
            lpm = T(fmt(lp), 16, PAL["acc"]).move_to([frame.get_center()[0], LY, 0])
            total += lp
            new_sum = left_at(T("= " + fmt(total), 20), self.RX, LY)
            # the other candidates leave first: the log-probability appears where they stood
            # (the box stays on the token and travels with it)
            self.play(FadeOut(picked[1]), *[FadeOut(r) for r in others], run_time=0.35 * f)
            anims = [ReplacementTransform(picked[0], word), ReplacementTransform(box, frame),
                     FadeIn(lpm), FadeIn(new_sum)]
            if sum_m is not None:
                anims.append(FadeOut(sum_m))
            if prev_new is not None:
                plus = T("+", 16, PAL["dim"]).move_to(
                    [(prev_new.get_right()[0] + lpm.get_left()[0]) / 2, LY, 0])
                anims += [FadeIn(plus), prev_new.animate.set_color(PAL["dim"])]
            self.play(*anims, run_time=0.8 * f)
            x += frame.width + 0.3
            prev_new = lpm
            sum_m = new_sum
            self.wait(1.1 * f)
        self.wait(3.5)


class Greedy(_Decode):
    MODE = "greedy"
    STEPS = [
        ([(" the", 0.82), (" The", 0.15), (" a", 0.03)], 0),
        ([(" stri", 0.41), (" St", 0.15), (" strike", 0.09)], 0),
        ([("ker", 0.74), ("king", 0.11), ("kes", 0.03)], 0),
        ([(" is", 0.67), (" was", 0.22), (EOT, 0.11)], 0),
        ([(" moving", 0.50), (EOT, 0.08), (" moved", 0.05)], 0),
    ]


class Sampling(_Decode):
    MODE = "sampling"
    STEPS = [
        ([(" the", 0.82), (" The", 0.15), (" a", 0.03)], 0),
        ([(" stri", 0.41), (" St", 0.15), (" strike", 0.09)], 2),
        ([(" is", 0.45), (" was", 0.07), ("s", 0.05)], 0),
        ([(" moving", 0.40), (" over", 0.20), (" on", 0.10)], 1),
    ]


# ---------------------------------------------------------------- beam search
class BeamBuild(Scene):
    """Each hypothesis is a row: its tokens framed, each token's log-probability under
    it, the sum on the right. At each step the rows of the beam move apart, the next tokens
    of each are listed right of it with their probabilities, the row is copied once per
    next token after the first, each token joins its row, the rows are sorted on their
    sum, a dashed line is drawn under the second row, and the rows below it fade out
    with the line."""
    X0, RX, TY, PITCH, GAP = -6.7, 3.5, 2.7, 0.95, 0.4
    # per step, per hypothesis of the beam (in rank order): (token, log-prob, token of « Stryker »)
    STEPS = [
        [[(" the", -0.2, False), (" The", -1.9, False), (" a", -3.5, False)]],
        [[(" stri", -0.9, False), (" St", -1.9, True)], [(" stri", -0.8, False), (" St", -1.7, True)]],
        [[("ker", -0.3, False), ("king", -2.2, False)], [("ry", -0.9, True), ("ri", -2.3, False)]],
        [[(" is", -0.4, False), (" was", -1.5, False)], [("ker", -0.6, True), ("k", -2.5, False)]],
    ]

    def construct(self):
        self.camera.background_color = PAL["bg"]
        X0, RX = self.X0, self.RX
        probe = SurroundingRectangle(T('" le"', 20), buff=0.1)
        H = probe.height
        DLY = (T(fmt(-0.2), 16).next_to(probe, DOWN, buff=0.08).get_center()[1]
               - probe.get_center()[1])  # from a row's tokens down to its log-probabilities

        def sy(k):
            return self.TY - self.PITCH * k - (self.GAP if k >= 2 else 0)

        step_lab = left_at(T("step 1", 20), X0, 3.6)
        PX = X0 + 1.35  # the phase of the step, right of its number

        def phase(name):
            return left_at(T("· " + name, 20, PAL["info"]), PX, 3.6)

        phase_lab = phase("extension")
        self.add(step_lab, phase_lab, left_at(T("cumulative logprob", 16, PAL["dim"]), RX, 3.6))
        cy = (sy(1) + DLY - 0.15 + sy(2) + H / 2) / 2

        def cut_line():
            # drawn anew at each pruning: the line is on screen only while a step prunes
            return (DashedLine([X0 - 0.1, cy, 0], [RX + 1.25, cy, 0], color=PAL["dim"],
                               stroke_width=2, dash_length=0.1),
                    left_at(T("beam width 2", 15, PAL["dim"]), RX + 1.45, cy))

        # a hypothesis: frames and texts of its tokens, its sum, where its next token goes
        beam = [dict(frames=VGroup(), texts=VGroup(), sum=None, last=None, x=X0, y=sy(0), total=0.0)]
        for si, step in enumerate(self.STEPS):
            f = 1.0 if si < 2 else 0.65
            if si:
                self.play(Transform(step_lab, left_at(T(f"step {si + 1}", 20), X0, 3.6)),
                          Transform(phase_lab, phase("extension")), run_time=0.3)
            # 1. the rows of the beam move apart: each one leaves under it the rows its
            #    other next tokens will take
            exts, spread, copies, slot = [], [], [], 0
            for hyp, cands in zip(beam, step):
                base = sy(slot)
                for c, (t, lp, key) in enumerate(cands):
                    y = sy(slot)
                    slot += 1
                    if c == 0:
                        fr, tx, sm = hyp["frames"], hyp["texts"], hyp["sum"]
                        if len(fr) and abs(y - hyp["y"]) > 1e-6:
                            spread += [m.animate.shift((y - hyp["y"]) * UP) for m in (fr, tx, sm)]
                    else:
                        fr, tx = hyp["frames"].copy(), hyp["texts"].copy()
                        sm = hyp["sum"].copy() if hyp["sum"] is not None else None
                        if len(fr):
                            # a copy of the row, which starts on the row once moved
                            g = VGroup(fr, tx, sm).shift((base - hyp["y"]) * UP)
                            copies.append((g, (y - base) * UP))
                    word = T(tok(t), 20, PAL["acc"] if key else PAL["ink"])
                    frame = RoundedRectangle(width=word.width + 0.2, height=H, corner_radius=0.06,
                                             stroke_color=PAL["ok"], stroke_width=3)
                    VGroup(frame, word).move_to([hyp["x"] + frame.width / 2, y, 0])
                    prob = left_at(T(f"{math.exp(lp):.2f}", 18, PAL["dim"]),
                                   frame.get_right()[0] + 0.2, y)
                    lpm = T(fmt(lp), 16, PAL["acc"]).move_to([frame.get_center()[0], y + DLY, 0])
                    plus = None
                    if hyp["last"] is not None:
                        px = (hyp["last"].get_right()[0] + lpm.get_left()[0]) / 2
                        plus = T("+", 16, PAL["dim"]).move_to([px, y + DLY, 0])
                    total = round(hyp["total"] + lp, 1)
                    new_sum = left_at(T("= " + fmt(total), 20), RX, y + DLY)
                    exts.append(dict(frames=fr, texts=tx, old_sum=sm, word=word, frame=frame,
                                     prob=prob, lpm=lpm, plus=plus, new_sum=new_sum, total=total,
                                     x=hyp["x"] + frame.width + 0.3, y=y))
            if spread:
                self.play(*spread, run_time=0.7 * f)
                self.wait(0.3 * f)
            # 2. the next tokens arrive, each with its probability
            self.play(LaggedStart(*[FadeIn(VGroup(e["word"], e["prob"]), shift=0.1 * RIGHT)
                                    for e in exts], lag_ratio=0.15), run_time=0.8 * f)
            self.wait(1.1 * f)
            # 3. one row per next token: the row is copied under itself
            if copies:
                self.add(*[g for g, _ in copies])
                self.play(*[g.animate.shift(d) for g, d in copies], run_time=0.6 * f)
                self.wait(0.3 * f)
            # 4. each token joins its row: its log-probability goes under it and into the sum
            anims = []
            for e in exts:
                anims += [FadeOut(e["prob"]), Create(e["frame"]), FadeIn(e["lpm"]), FadeIn(e["new_sum"])]
                if e["plus"] is not None:
                    anims.append(FadeIn(e["plus"]))
                if e["old_sum"] is not None:
                    anims.append(FadeOut(e["old_sum"]))
            self.play(*anims, run_time=0.7 * f)
            self.wait(0.9 * f)
            # 5. the rows are sorted on their sum: the pruning starts
            self.play(Transform(phase_lab, phase("pruning")), run_time=0.3)
            order = sorted(range(len(exts)), key=lambda k: -exts[k]["total"])
            sort = []
            for pos, k in enumerate(order):
                e = exts[k]
                e["texts"].add(e["word"], e["lpm"], e["new_sum"], *([e["plus"]] if e["plus"] else []))
                e["frames"].add(e["frame"])
                if abs(sy(pos) - e["y"]) > 1e-6:
                    sort += [m.animate.shift((sy(pos) - e["y"]) * UP) for m in (e["frames"], e["texts"])]
                e["y"] = sy(pos)
            if sort:
                self.play(*sort, run_time=1.0)
                self.wait(0.5)
            # 6. the dashed line is drawn under the second row, and the rows below it are pruned
            kept, pruned = [exts[k] for k in order[:2]], [exts[k] for k in order[2:]]
            settle = []
            for e in kept:
                settle += [e["frame"].animate.set_stroke(PAL["dim"], width=2),
                           e["lpm"].animate.set_color(PAL["dim"])]
            for e in pruned:
                settle += [e["texts"].animate.set_opacity(0.3),
                           e["frames"].animate.set_stroke(opacity=0.3)]
            cut, cut_lab = cut_line()
            self.play(Create(cut), FadeIn(cut_lab), run_time=0.5)
            self.wait(0.3 * f)
            self.play(*settle, run_time=0.5 * f)
            self.wait(1.3 * f)
            self.play(*[FadeOut(VGroup(e["frames"], e["texts"])) for e in pruned],
                      FadeOut(cut), FadeOut(cut_lab), run_time=0.4)
            beam = []
            for e in kept:
                e["texts"].remove(e["new_sum"])
                beam.append(dict(frames=e["frames"], texts=e["texts"], sum=e["new_sum"],
                                 last=e["lpm"], x=e["x"], y=e["y"], total=e["total"]))
        self.wait(4.0)


# ---------------------------------------------------------------- finished hypotheses
class BeamFinish(Scene):
    def construct(self):
        self.camera.background_color = PAL["bg"]
        self.add(left_at(T("steps 3 to 6 · end-of-text extensions shown · beam width 2", 20,
                           PAL["dim"]), -6.8, 3.65))
        pool_title = left_at(T("pool of finished hypotheses", 18, PAL["info"]), 2.0, 2.95)
        pool_box = Rectangle(width=5.0, height=1.6, stroke_color=PAL["info"], stroke_width=2)
        left_at(pool_box, 1.9, 1.95)
        self.add(pool_title, pool_box)
        pool_n = left_at(T("0 / 2", 18, PAL["info"]), 2.0, 0.85)
        self.add(pool_n)
        pool_items = []

        LE, CHAR = (" le", -0.2), (" char", -0.4)
        LE2, CHAR2 = (" Le", -1.9), (" char", -0.2)  # the second hypothesis of step 2, « Le char »
        STEPS = [
            ([LE, CHAR], [LE2, CHAR2],
             [([LE, CHAR, (" le", -1.2)]), ([LE, CHAR, (EOT, -2.2)]), ([LE, CHAR, (" Le", -2.3)]),
              ([LE2, CHAR2, (" le", -1.3)]), ([LE2, CHAR2, (" Le", -2.4)])]),
            ([LE, CHAR, (" le", -1.2)], [LE, CHAR, (" Le", -2.3)],
             [[LE, CHAR, (" le", -1.2), (" cl", -0.9)], [LE, CHAR, (" le", -1.2), (" clair", -2.0)],
              [LE, CHAR, (" Le", -2.3), ("c", -1.6)], [LE, CHAR, (" Le", -2.3), (" cl", -2.2)],
              [LE, CHAR, (" le", -1.2), (EOT, -3.5)]]),
            ([LE, CHAR, (" le", -1.2), (" cl", -0.9)], [LE, CHAR, (" le", -1.2), (" clair", -2.0)],
             [[LE, CHAR, (" le", -1.2), (" clair", -2.0), (" arrive", -0.4)],
              [LE, CHAR, (" le", -1.2), (" cl", -0.9), ("ient", -2.4)],
              [LE, CHAR, (" le", -1.2), (" clair", -2.0), (EOT, -1.9)],
              [LE, CHAR, (" le", -1.2), (" cl", -0.9), ("ou", -3.5)]]),
            ([LE, CHAR, (" le", -1.2), (" clair", -2.0), (" arrive", -0.4)],
             [LE, CHAR, (" le", -1.2), (" cl", -0.9), ("ient", -2.4)],
             [[LE, CHAR, (" le", -1.2), (" clair", -2.0), (" arrive", -0.4), (EOT, -0.6)],
              [LE, CHAR, (" le", -1.2), (" clair", -2.0), (" arrive", -0.4), (".", -1.1)],
              [LE, CHAR, (" le", -1.2), (" cl", -0.9), ("ient", -2.4), (" arrive", -0.7)],
              [LE, CHAR, (" le", -1.2), (" cl", -0.9), ("ient", -2.4), (EOT, -2.5)]]),
        ]
        CAPS = [
            "« le char ⏎ » ranks 2nd: finished, it leaves for the pool;\n« le char Le » takes the free place.",
            "« le char le ⏎ » ranks after the beam is full: pruned.",
            "Both end-of-text extensions come after the beam is full.",
            "The pool holds 2 finished hypotheses, the beam width: decoding stops.",
        ]

        def text(ts):
            return "".join(t if t != EOT else " " + EOT for t, _ in ts).strip()

        def score(ts):
            return round(sum(lp for _, lp in ts), 1)

        beam_lab = left_at(T("beam", 18, PAL["dim"]), -6.8, 2.95)
        self.add(beam_lab)
        chips = VGroup()
        step_lab = VGroup()
        cap = VGroup()
        for si, (b1, b2, exts) in enumerate(STEPS):
            f = 1.0 if si == 0 else 0.6
            new_chips = VGroup()
            for k, b in enumerate([b1, b2]):
                c = T(f"{text(b)}  {fmt(score(b))}", 17, PAL["ink"])
                fr = SurroundingRectangle(c, color=PAL["dim"], buff=0.1, corner_radius=0.06,
                                          stroke_width=2)
                g = left_at(VGroup(fr, c), -6.8, 2.35 - 0.6 * k)
                new_chips.add(g)
            nsl = left_at(T(f"step {si + 3}", 20, PAL["ink"]), -6.8, 0.85)
            self.play(FadeOut(chips), FadeIn(new_chips), Transform(step_lab, nsl) if si else FadeIn(nsl),
                      FadeOut(cap), run_time=0.5)
            if not si:
                step_lab = nsl
            chips = new_chips
            rows = sorted(exts, key=lambda ts: -score(ts))
            rms = VGroup()
            for k, ts in enumerate(rows):
                y = 0.2 - 0.55 * k
                last = ts[-1][0]
                body = text(ts[:-1])
                a = T(body, 18, PAL["ink"])
                b = T(" " + (EOT if last == EOT else last.strip() if last.startswith(" ") else last), 18,
                      PAL["info"] if last == EOT else PAL["acc"])
                if last.startswith(" ") or last == EOT:
                    g = VGroup(a, b).arrange(RIGHT, buff=0.12)
                else:
                    b = T(last, 18, PAL["acc"])
                    g = VGroup(a, b).arrange(RIGHT, buff=0.02)
                left_at(g, -6.4, y)
                sc = T(fmt(score(ts)), 18, PAL["dim"]).move_to([-0.6, y, 0])
                rms.add(VGroup(g, sc))
            self.play(LaggedStart(*[FadeIn(r) for r in rms], lag_ratio=0.12), run_time=0.7 * f)
            ptr = Triangle(color=PAL["ink"], fill_opacity=1).scale(0.1).rotate(-PI / 2)
            ptr.move_to([-6.65, 0.2, 0])
            self.play(FadeIn(ptr), run_time=0.2)
            placed, tags = 0, VGroup()
            for k, ts in enumerate(rows):
                y = 0.2 - 0.55 * k
                self.play(ptr.animate.move_to([-6.65, y, 0]), run_time=0.3 * f)
                if placed >= 2:
                    tg = T("pruned", 16, PAL["dim"]).move_to([0.6, y, 0])
                    self.play(FadeIn(tg), rms[k].animate.set_opacity(0.35), run_time=0.3 * f)
                elif ts[-1][0] == EOT:
                    tg = T("finished", 16, PAL["info"]).move_to([0.6, y, 0])
                    it = left_at(T(f"{text(ts[:-1])}  {fmt(score(ts))}", 16, PAL["info"]),
                                 2.1, 2.45 - 0.5 * len(pool_items))
                    pool_items.append(it)
                    npn = left_at(T(f"{len(pool_items)} / 2", 18, PAL["info"]), 2.0, 0.85)
                    self.play(FadeIn(tg), TransformFromCopy(rms[k][0], it), Transform(pool_n, npn),
                              run_time=0.8 * f)
                else:
                    placed += 1
                    tg = T("kept", 16, PAL["ok"]).move_to([0.6, y, 0])
                    self.play(FadeIn(tg), run_time=0.3 * f)
                    if placed == 2:
                        cut = DashedLine([-6.4, y - 0.28, 0], [1.2, y - 0.28, 0], color=PAL["dim"],
                                         stroke_width=2, dash_length=0.1)
                        cl = left_at(T("beam full", 14, PAL["dim"]), 1.35, y - 0.28)
                        self.play(Create(cut), FadeIn(cl), run_time=0.3 * f)
                        tags.add(cut, cl)
                tags.add(tg)
            cap = left_at(T(CAPS[si], 18, PAL["acc"]), -6.8, -2.9)
            self.play(FadeIn(cap), run_time=0.4)
            self.wait(3.0 if si in (0, 3) else 1.8)
            if si < len(STEPS) - 1:
                self.play(FadeOut(rms), FadeOut(tags), FadeOut(ptr), run_time=0.4)
        self.wait(1.5)


# ---------------------------------------------------------------- final ranking
class BeamRank(Scene):
    """Two finished hypotheses, each a row as in BeamBuild with its end-of-text token.
    The rows are sorted on their sum; the tokens of each are counted (the end-of-text
    token is not, as in openai-whisper); each sum is divided by its count; the rows
    are sorted on the result."""
    X0, RX, TY, PITCH = -6.7, 2.2, 2.55, 1.35
    ROWS = [
        [(" the", -0.2), (" stri", -0.9), ("ker", -0.3), (EOT, -2.2)],
        [(" the", -0.2), (" stri", -0.9), ("ker", -0.3), (" is", -0.4), (" moving", -0.7),
         (EOT, -1.6)],
    ]

    def construct(self):
        self.camera.background_color = PAL["bg"]
        X0, RX = self.X0, self.RX
        probe = SurroundingRectangle(T('" le"', 20), buff=0.1)
        H = probe.height
        DLY = (T(fmt(-0.2), 16).next_to(probe, DOWN, buff=0.08).get_center()[1]
               - probe.get_center()[1])

        def sy(k):
            return self.TY - self.PITCH * k

        head = left_at(T("sorted on the cumulative logprob", 20), X0, 3.6)
        col = left_at(T("cumulative logprob", 16, PAL["dim"]), RX, 3.6)
        rows = []
        for k, toks in enumerate(self.ROWS):
            y, x, last = sy(k), X0, None
            frames, texts, counted = VGroup(), VGroup(), []
            for t, lp in toks:
                word = T(tok(t), 20)
                frame = RoundedRectangle(width=word.width + 0.2, height=H, corner_radius=0.06,
                                         stroke_color=PAL["dim"], stroke_width=2)
                VGroup(frame, word).move_to([x + frame.width / 2, y, 0])
                lpm = T(fmt(lp), 16, PAL["dim"]).move_to([frame.get_center()[0], y + DLY, 0])
                texts.add(word, lpm)
                if last is not None:
                    texts.add(T("+", 16, PAL["dim"]).move_to(
                        [(last.get_right()[0] + lpm.get_left()[0]) / 2, y + DLY, 0]))
                frames.add(frame)
                if t != EOT:
                    counted.append(frame)
                x += frame.width + 0.3
                last = lpm
            assert x < RX, "the row runs into the sums"
            total = round(sum(lp for _, lp in toks), 1)
            n = len(counted)
            sm = left_at(T("= " + fmt(total), 20), RX, y + DLY)
            div = left_at(T("÷", 20, PAL["dim"]), sm.get_right()[0] + 0.25, y + DLY)
            cnt = left_at(T(str(n), 20, PAL["acc"]), div.get_right()[0] + 0.2, y + DLY)
            avg = left_at(T("= " + ("−" if total < 0 else "") + f"{abs(total) / n:.2f}", 20),
                          cnt.get_right()[0] + 0.25, y + DLY)
            assert avg.get_right()[0] < 6.9, "the average runs out of the frame"
            rows.append(dict(frames=frames, texts=texts, counted=counted, sum=sm, div=div, cnt=cnt,
                             avg=avg, y=y, n=n, total=total, extra=VGroup()))

        def mark(row):
            # the row the ranking picks: its frames and its score in green
            return [row["frames"].animate.set_stroke(PAL["ok"], width=3)]

        def unmark(row):
            return [row["frames"].animate.set_stroke(PAL["dim"], width=2)]

        self.add(head, col)
        self.play(LaggedStart(*[FadeIn(VGroup(r["frames"], r["texts"], r["sum"])) for r in rows],
                              lag_ratio=0.3), run_time=1.0)
        self.wait(0.6)
        self.play(*mark(rows[0]), rows[0]["sum"].animate.set_color(PAL["ok"]), run_time=0.5)
        self.wait(2.2)
        self.play(*unmark(rows[0]), rows[0]["sum"].animate.set_color(PAL["ink"]), run_time=0.4)

        # the tokens of each row are counted, the end-of-text token left out
        for r in rows:
            nums = VGroup()
            for i, fr in enumerate(r["counted"]):
                num = T(str(i + 1), 16, PAL["acc"]).next_to(fr, UP, buff=0.1)
                nums.add(num)
                self.play(FadeIn(num, shift=0.08 * UP), run_time=0.28)
            lab = T("tokens", 16, PAL["acc"]).next_to(nums[-1], RIGHT, buff=0.15)
            self.play(FadeIn(lab), run_time=0.3)
            r["extra"].add(nums, lab)
            self.wait(0.5)
            # the count goes under the sum
            self.play(FadeIn(r["div"]), TransformFromCopy(nums[-1], r["cnt"]), run_time=0.7)
            self.play(FadeIn(r["avg"]), run_time=0.4)
            self.wait(0.9)
        new_col = left_at(T("average logprob", 16, PAL["dim"]), RX, 3.6)
        new_head = left_at(T("sorted on the average logprob", 20), X0, 3.6)
        self.play(Transform(col, new_col), Transform(head, new_head),
                  *[r["sum"].animate.set_color(PAL["dim"]) for r in rows], run_time=0.5)
        self.wait(0.8)
        # the rows are sorted on the average
        d = rows[0]["y"] - rows[1]["y"]
        g0 = VGroup(*[rows[0][k] for k in ("frames", "texts", "sum", "div", "cnt", "avg", "extra")])
        g1 = VGroup(*[rows[1][k] for k in ("frames", "texts", "sum", "div", "cnt", "avg", "extra")])
        self.play(g0.animate.shift(d * DOWN), g1.animate.shift(d * UP), run_time=1.0)
        self.wait(0.4)
        self.play(*mark(rows[1]), rows[1]["avg"].animate.set_color(PAL["ok"]), run_time=0.5)
        self.wait(4.5)
